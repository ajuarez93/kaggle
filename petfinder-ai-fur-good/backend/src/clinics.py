"""Clinic panel (S5): claim a seed clinic, verify it against the demo registry, totals per appeal, payouts with receipts.

Registry: `artifacts/clinic_registry.json` (generated copy of ../artifacts/clinic_registry.json) lists fictional
registration numbers in the Malaysian Veterinary Council style (`VC/<serial>/<year>`): the seed clinics marked
verified plus a few extra numbers. The unverified seed clinics are absent on purpose, so the demo can show the
verify flow failing with the clinic's own number and succeeding with a registry number.

Access: `POST /clinic/claim` needs only a signed-in user. The other clinic routes need the caller to be linked to a
clinic (`cognitoSubs` of the `CLINIC#id / META` row) and, outside DemoMode, the Cognito group `clinic`. In DemoMode the
group is not required, so a judge becomes a clinic by claiming one; several judges may claim the same clinic.
"""
import json
import os
from typing import Dict, List, Optional, Tuple

import auth
import campaigns
from common import ApiError, DEMO_MODE, as_str, new_id, now_iso, sha256
from store import table

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "artifacts", "clinic_registry.json")) as _f:
    REGISTRY = json.load(_f)


def normalize(reg) -> str:
    return "".join(str(reg or "").upper().split())


REGISTRY_BY_NUMBER: Dict[str, dict] = {normalize(e["registration"]): e for e in REGISTRY["entries"]}
SEED_BY_REGISTRATION: Dict[str, dict] = {normalize(c["registration"]): c for c in campaigns.CLINICS}
ESCROW_KINDS = ("donation", "sponsor_match")


def registry_entry(reg) -> Optional[dict]:
    return REGISTRY_BY_NUMBER.get(normalize(reg))


def registry_hint() -> Optional[str]:
    """A registry number that belongs to no seed clinic (shown on the page in DemoMode so the verify flow can succeed)."""
    for e in REGISTRY["entries"]:
        if normalize(e["registration"]) not in SEED_BY_REGISTRATION:
            return e["registration"]
    return None


# ----------------------------------------------------------------------------------------------- access
def linked_clinic(user: dict) -> Optional[dict]:
    """The clinic record the caller is linked to (USER.clinicId pointer confirmed by CLINIC.cognitoSubs), else None."""
    cid = user.get("clinicId")
    rec = campaigns.clinic_record(cid) if cid else None
    return rec if rec and user["sub"] in (rec.get("cognitoSubs") or []) else None


def require_clinic(event: dict) -> Tuple[dict, dict]:
    user = auth.require_user(event)
    if not DEMO_MODE and not auth.has_group(user, "clinic"):
        raise ApiError(403, "forbidden", "clinic group required")
    rec = linked_clinic(user)
    if rec is None:
        raise ApiError(403, "clinic_not_claimed", "call POST /clinic/claim first")
    return user, rec


def _save(rec: dict) -> dict:
    table().put(rec)
    return rec


# ----------------------------------------------------------------------------------------------- POST /clinic/claim
def claim(user: dict, body: dict) -> dict:
    reg = as_str((body or {}).get("registration"), "registration", 40)
    seed = SEED_BY_REGISTRATION.get(normalize(reg))
    if seed is None:
        raise ApiError(404, "registration_unknown", "no clinic with registration %r" % reg)
    rec = campaigns.clinic_record(seed["id"])
    subs = list(rec.get("cognitoSubs") or [])
    if user["sub"] not in subs:
        if subs and not DEMO_MODE:
            raise ApiError(409, "clinic_already_claimed", "this clinic is already linked to another account")
        prev_id = user.get("clinicId")
        if prev_id and prev_id != rec["id"]:
            if not DEMO_MODE:
                raise ApiError(409, "already_linked", "this account is already linked to clinic %s" % prev_id, clinicId=prev_id)
            prev = campaigns.clinic_record(prev_id)
            if prev and user["sub"] in (prev.get("cognitoSubs") or []):
                prev["cognitoSubs"] = [x for x in prev["cognitoSubs"] if x != user["sub"]]
                _save(prev)
        subs.append(user["sub"])
    rec["cognitoSubs"] = subs
    if not rec.get("verified") and registry_entry(rec["registration"]):
        rec["verified"], rec["verifiedAt"] = True, now_iso()
    _save(rec)
    table().update(user["PK"], user["SK"], {"clinicId": rec["id"]})
    return {"clinic": campaigns.clinic_view(rec), "verified": bool(rec["verified"])}


# ----------------------------------------------------------------------------------------------- POST /clinic/verify
def verify(user: dict, rec: dict, body: dict) -> dict:
    reg = as_str((body or {}).get("registration"), "registration", 40)
    entry = registry_entry(reg)
    if entry is None:
        extra = {"hint": registry_hint()} if DEMO_MODE else {}
        raise ApiError(422, "registration_not_in_registry", "%r is not in the veterinary registry" % reg, **extra)
    now = now_iso()
    rec.update({"verified": True, "verifiedAt": rec.get("verifiedAt") or now, "registration": entry["registration"], "verifiedRegistration": entry["registration"]})
    _save(rec)
    t = table()
    released = 0
    for e in t.query("LEDGER"):
        if e.get("clinicId") == rec["id"] and e.get("held"):
            t.update(e["PK"], e["SK"], {"held": False, "releasedAt": now})
            released += 1
    reevaluated = 0
    for c in campaigns.all_campaigns(clinic_id=rec["id"]):
        if c["trust"]["rules"].get("clinic_unverified", {}).get("fired"):
            campaigns.reevaluate_trust(c, rec)
            reevaluated += 1
    return {"clinic": campaigns.clinic_view(rec), "released": released, "reevaluated": reevaluated}


# ----------------------------------------------------------------------------------------------- GET /clinic/me
def held_by_item(ledger: List[dict], campaign_id: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for e in ledger:
        if e.get("campaignId") == campaign_id and e.get("held") and e.get("kind") in ESCROW_KINDS and e.get("itemId"):
            out[e["itemId"]] = out.get(e["itemId"], 0) + int(e["amount_myr"])
    return out


def appeal_view(c: dict, ledger: List[dict]) -> dict:
    held = held_by_item(ledger, c["id"])
    goal = sum(int(i["amount_myr"]) for i in c["items"])
    raised = sum(int(i["raised_myr"]) for i in c["items"])
    paid = sum(int(i.get("paid_out_myr", 0)) for i in c["items"])
    held_total = sum(held.values())
    cover = next((p for p in c.get("photos") or [] if p.get("photoId") == c.get("cover")), None)
    return {"id": c["id"], "name": c["name"], "species": c["species"], "cover": c.get("cover"), "coverUrl": cover["url"] if cover else None,
            "createdAt": c["createdAt"], "status": c["status"], "trust": c["trust"], "goal_myr": goal, "raised_myr": raised,
            "paidOut_myr": paid, "held_myr": held_total, "available_myr": max(0, raised - paid - held_total)}


def payout_view(row: dict) -> dict:
    return {k: row.get(k) for k in ("id", "campaignId", "clinicId", "amount_myr", "lines", "date", "receiptHash", "simulated")}


def payouts_of(clinic_id: str) -> List[dict]:
    return [payout_view(r) for r in table().query("CLINIC#" + clinic_id, sk_prefix="PAYOUT#", newest_first=True)]


def me(user: dict, rec: dict) -> dict:
    ledger = table().query("LEDGER")
    return {"clinic": campaigns.clinic_view(rec), "appeals": [appeal_view(c, ledger) for c in campaigns.all_campaigns(clinic_id=rec["id"])],
            "payouts": payouts_of(rec["id"]), "registryHint": registry_hint() if DEMO_MODE else None}


# ----------------------------------------------------------------------------------------------- POST /clinic/payouts
def receipt_hash(payout_id: str, lines: List[dict]) -> str:
    return sha256(payout_id + ":" + json.dumps(lines, sort_keys=True, separators=(",", ":")))


def create_payout(user: dict, rec: dict, body: dict) -> dict:
    cid = as_str((body or {}).get("campaignId"), "campaignId", 40)
    c = campaigns.get_campaign(cid, include_hidden=True)
    if c.get("clinicId") != rec["id"]:
        raise ApiError(403, "forbidden", "this appeal belongs to another clinic")
    if not rec.get("verified"):
        raise ApiError(409, "clinic_unverified", "verify the clinic before paying out")
    if c["trust"]["status"] == "blocked":
        raise ApiError(409, "campaign_blocked", "blocked appeals are never paid out")
    t = table()
    held = held_by_item(t.query("LEDGER"), c["id"])
    lines = []
    for it in c["items"]:
        amount = int(it["raised_myr"]) - int(it.get("paid_out_myr", 0)) - held.get(it["id"], 0)
        if amount > 0:
            lines.append({"itemId": it["id"], "name": it["name"], "amount_myr": amount})
    total = sum(line["amount_myr"] for line in lines)
    if total <= 0:
        raise ApiError(409, "nothing_to_pay_out", "every raised ringgit of this appeal is already paid out or still held")
    pid, date = new_id("po", 8), now_iso()
    payout = {"id": pid, "campaignId": c["id"], "clinicId": rec["id"], "amount_myr": total, "lines": lines, "date": date,
              "receiptHash": receipt_hash(pid, lines), "simulated": True}
    sk = "PAYOUT#%s#%s" % (date, pid)
    t.put(dict(payout, PK="CLINIC#" + rec["id"], SK=sk, entity="PAYOUT", GSI1PK="PAYOUTS", GSI1SK="%s#%s" % (date, pid)))
    t.put({"PK": "PAYOUT#" + pid, "SK": "META", "entity": "PAYOUT_REF", "clinicId": rec["id"], "payoutSK": sk})
    t.put({"PK": "LEDGER", "SK": "ENTRY#%s#%s" % (date, pid), "entity": "LEDGER", "id": pid, "campaignId": c["id"], "itemId": None, "kind": "payout",
           "amount_myr": total, "date": date, "clinicId": rec["id"], "receiptHash": payout["receiptHash"], "method": "payout", "simulated": True, "held": False})
    by_item = {line["itemId"]: line["amount_myr"] for line in lines}
    for r in campaigns.item_rows(c["id"]):
        if r["itemId"] in by_item:
            t.update(r["PK"], r["SK"], {"paid_out_myr": int(r.get("paid_out_myr", 0)) + by_item[r["itemId"]]})
    return payout


# ----------------------------------------------------------------------------------------------- GET /payouts/{id}
def get_payout(payout_id: str) -> dict:
    ref = table().get("PAYOUT#" + payout_id, "META")
    row = table().get("CLINIC#" + ref["clinicId"], ref["payoutSK"]) if ref else None
    if row is None:
        raise ApiError(404, "payout_not_found")
    return payout_view(row)
