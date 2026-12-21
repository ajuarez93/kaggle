"""Clinics, sponsor, procedures, campaigns, /me and /admin/alerts.

Clinic state: the seed (`demo_seed.json`) gives id, name, city, state, registration and the fixture `verified` flag; the
`CLINIC#id / META` item (written by the seed and changed by /clinic/claim and /clinic/verify) carries the live
`verified`, `verifiedAt`, `registration` and `cognitoSubs`. `clinic_record()` merges both, so every rule and every
donation sees the live flag.
"""
import json
import os
from typing import Dict, List, Optional

import auth
import dupindex
import photos
import signals
import trust_rules
from common import ApiError, DEMO_MODE, as_int, as_str, new_id, now_iso
from store import table

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "artifacts", "demo_seed.json")) as _f:
    SEED = json.load(_f)
CLINICS: List[dict] = SEED["clinics"]
SPONSOR: dict = SEED["sponsor"]
CLINIC_BY_ID: Dict[str, dict] = {c["id"]: c for c in CLINICS}
MAX_LIST = 200


CLINIC_VIEW_KEYS = ("id", "name", "city", "state", "verified", "verifiedAt", "registration", "fictional")


def clinic_meta_item(seed: dict, verified: bool = None, verified_at: str = None, subs: List[str] = None) -> dict:
    """The `CLINIC#id / META` row (seed + live fields); `cognitoSubs` never leaves the server."""
    v = seed["verified"] if verified is None else bool(verified)
    return {"PK": "CLINIC#" + seed["id"], "SK": "META", "entity": "CLINIC", "GSI1PK": "CLINICS", "GSI1SK": seed["id"],
            "id": seed["id"], "name": seed["name"], "city": seed["city"], "state": seed["state"], "fictional": bool(seed.get("fictional", True)),
            "registration": seed["registration"], "seedRegistration": seed["registration"], "verified": v,
            "verifiedAt": verified_at, "cognitoSubs": list(subs or [])}


def clinic_record(clinic_id: str) -> Optional[dict]:
    """Seed clinic merged with its stored META (live verified/registration/cognitoSubs); None for unknown ids."""
    seed = CLINIC_BY_ID.get(clinic_id)
    if seed is None:
        return None
    meta = table().get("CLINIC#" + clinic_id, "META")
    return dict(meta) if meta else clinic_meta_item(seed)


def clinic_verified(clinic_id: str) -> bool:
    rec = clinic_record(clinic_id)
    return bool(rec and rec.get("verified"))


def clinic_view(rec: dict) -> dict:
    return {k: rec.get(k) for k in CLINIC_VIEW_KEYS}


def clinics() -> List[dict]:
    metas = {r["id"]: r for r in table().query("CLINICS", index="GSI1")}
    return [clinic_view(metas.get(c["id"]) or clinic_meta_item(c)) for c in CLINICS]


def sponsor() -> dict:
    """Seed sponsor + live match totals from the ledger (held matches count: they are matched, only in escrow)."""
    out = dict(SPONSOR)
    per: Dict[str, int] = {}
    for e in table().query("LEDGER"):
        if e.get("kind") == "sponsor_match":
            per[e["campaignId"]] = per.get(e["campaignId"], 0) + int(e["amount_myr"])
    names = {r["id"]: r.get("name") for r in table().query("CAMPAIGNS", index="GSI1") if r["SK"] == "META"}
    cap = int(SPONSOR["capPerCampaignMyr"])
    out["matches"] = sorted(({"campaignId": cid, "name": names.get(cid), "matched_myr": m, "cap_myr": cap} for cid, m in per.items()),
                            key=lambda x: (-x["matched_myr"], x["campaignId"]))
    out["matchedTotal_myr"] = sum(per.values())
    out["appealsMatched"] = len(per)
    return out


def procedures() -> List[dict]:
    return signals.procedures()


# ----------------------------------------------------------------------------------------------- storage <-> API
def _rows_to_campaign(rows: List[dict]) -> Optional[dict]:
    meta = next((r for r in rows if r["SK"] == "META"), None)
    if meta is None:
        return None
    items = sorted((r for r in rows if r["SK"].startswith("ITEM#")), key=lambda r: int(r["SK"][5:]))
    c = {k: meta.get(k) for k in ("id", "name", "species", "location", "rescuerAlias", "accountAgeDays", "createdAt", "description",
                                 "descriptionSource", "photos", "cover", "clinicId", "status", "trust", "scenarioId", "demoVariant", "demo")}
    c["items"] = [{"id": r["itemId"], "name": r["name"], "procedure": r.get("procedure"), "amount_myr": int(r["amount_myr"]),
                   "raised_myr": int(r.get("raised_myr", 0)), "paid_out_myr": int(r.get("paid_out_myr", 0))} for r in items]
    return c


def _group_rows(rows: List[dict]) -> List[List[dict]]:
    by_id: Dict[str, List[dict]] = {}
    order: List[str] = []
    for r in rows:
        cid = r["PK"][len("CAMPAIGN#"):]
        if cid not in by_id:
            by_id[cid], order = [], order + [cid]
        by_id[cid].append(r)
    return [by_id[cid] for cid in order]


def all_campaigns(clinic_id: Optional[str] = None) -> List[dict]:
    """Every stored campaign, newest first, blocked ones included (clinic panel and admin only)."""
    out = []
    for rows in _group_rows(table().query("CAMPAIGNS", index="GSI1", newest_first=True)):
        c = _rows_to_campaign(rows)
        if c and (clinic_id is None or c.get("clinicId") == clinic_id):
            out.append(c)
    return out


def _visible(c: dict) -> bool:
    """Blocked campaigns are never listed publicly; in DEMO_MODE the seeded demo examples stay visible so the gallery can
    show every rule firing."""
    if c.get("trust", {}).get("status") != "blocked":
        return True
    return DEMO_MODE and bool(c.get("demo"))


def list_campaigns() -> List[dict]:
    rows = table().query("CAMPAIGNS", index="GSI1", newest_first=True, limit=MAX_LIST * 8)
    out = []
    for group in _group_rows(rows):
        c = _rows_to_campaign(group)
        if c and _visible(c):
            out.append(c)
        if len(out) >= MAX_LIST:
            break
    return out


def get_campaign(campaign_id: str, include_hidden: bool = False) -> dict:
    c = _rows_to_campaign(table().query("CAMPAIGN#" + campaign_id))
    if c is None or (not include_hidden and not _visible(c)):
        raise ApiError(404, "campaign_not_found")
    return c


def item_rows(campaign_id: str) -> List[dict]:
    return [r for r in table().query("CAMPAIGN#" + campaign_id, sk_prefix="ITEM#")]


def write_campaign(c: dict, owner: str, items: List[dict]) -> None:
    """Stores META + ITEM#n (both on GSI1 under CAMPAIGNS so the public list is one query) and the owner pointer."""
    t = table()
    pk = "CAMPAIGN#" + c["id"]
    meta = dict(c)
    meta.pop("items", None)
    meta.update({"PK": pk, "SK": "META", "entity": "CAMPAIGN", "owner": owner, "GSI1PK": "CAMPAIGNS", "GSI1SK": c["createdAt"] + "#META"})
    t.put(meta)
    for n, it in enumerate(items, 1):
        t.put({"PK": pk, "SK": "ITEM#%d" % n, "entity": "ITEM", "itemId": it["id"], "name": it["name"], "procedure": it.get("procedure"),
               "amount_myr": int(it["amount_myr"]), "raised_myr": int(it.get("raised_myr", 0)), "paid_out_myr": int(it.get("paid_out_myr", 0)), "campaignId": c["id"],
               "GSI1PK": "CAMPAIGNS", "GSI1SK": "%s#ITEM#%d" % (c["createdAt"], n)})
    t.put({"PK": "USER#" + owner, "SK": "CAMPAIGN#%s#%s" % (c["createdAt"], c["id"]), "entity": "USER_CAMPAIGN", "campaignId": c["id"],
           "status": c["status"], "trustStatus": c["trust"]["status"]})


def active_campaigns(owner: str) -> int:
    return len([r for r in table().query("USER#" + owner, sk_prefix="CAMPAIGN#") if r.get("status") == "open" and r.get("trustStatus") != "blocked"])


# ----------------------------------------------------------------------------------------------- /me
def me(user: dict) -> dict:
    return {"alias": user["alias"], "accountAgeDays": auth.account_age_days(user), "activeCampaigns": active_campaigns(user["sub"])}


def patch_me(user: dict, body: dict) -> dict:
    if not DEMO_MODE:
        raise ApiError(403, "demo_only", "the account age can only be changed when DEMO_MODE=true")
    days = as_int((body or {}).get("accountAgeDays"), "accountAgeDays", 0, 36500)
    user = table().update(user["PK"], user["SK"], {"accountAgeOverrideDays": days})
    return me(user)


# ----------------------------------------------------------------------------------------------- POST /campaigns
def _validate_items(raw) -> List[dict]:
    if not isinstance(raw, list) or not raw or len(raw) > 20:
        raise ApiError(400, "invalid_field", "items must have 1 to 20 entries")
    known = signals.PRICE_REFERENCE["procedures"]
    items = []
    for k, it in enumerate(raw, 1):
        if not isinstance(it, dict):
            raise ApiError(400, "invalid_field", "items[] must be objects")
        proc = it.get("procedure") or None
        if proc is not None and proc not in known:
            raise ApiError(400, "invalid_field", "unknown procedure %r" % proc)
        items.append({"id": "it-%d" % k, "name": as_str(it.get("name"), "items[].name", 120), "procedure": proc,
                      "amount_myr": as_int(it.get("amount_myr"), "items[].amount_myr", 1, 1_000_000), "raised_myr": 0})
    return items


def create_campaign(user: dict, body: dict) -> dict:
    body = body or {}
    species = body.get("species")
    if species not in ("cat", "dog"):
        raise ApiError(400, "invalid_field", "species must be 'cat' or 'dog'")
    name = as_str(body.get("name"), "name", 80)
    location = as_str(body.get("location"), "location", 120)
    description = as_str(body.get("description"), "description", 4000)
    clinic = clinic_record(str(body.get("clinicId") or ""))
    if clinic is None:
        raise ApiError(400, "invalid_field", "unknown clinicId")
    items = _validate_items(body.get("items"))
    photo_ids = body.get("photoIds")
    if not isinstance(photo_ids, list) or not photo_ids or len(photo_ids) > 8 or len(set(photo_ids)) != len(photo_ids):
        raise ApiError(400, "invalid_field", "photoIds must have 1 to 8 distinct ids")
    if body.get("cover") not in photo_ids:
        raise ApiError(400, "invalid_field", "cover must be one of photoIds")
    photo_items = []
    for pid in photo_ids:
        p = photos.get_photo(pid) if isinstance(pid, str) else None
        if p is None or p.get("owner") != user["sub"]:
            raise ApiError(404, "photo_not_found", "photo %r is not yours or does not exist" % pid)
        if p.get("status") != "analyzed":
            raise ApiError(409, "photo_not_analyzed", "call /photos/analyze for %s first" % pid)
        if p.get("published"):
            raise ApiError(409, "photo_already_used", "photo %s belongs to campaign %s" % (pid, p.get("campaignId")))
        photo_items.append(p)

    age = auth.account_age_days(user)
    if age < trust_rules.NEW_ACCOUNT_DAYS:
        lim = trust_rules.NEW_ACCOUNT_LIMITS
        if active_campaigns(user["sub"]) >= lim["max_active_campaigns"]:
            raise ApiError(422, "new_account_limit", "new accounts can run %d active campaign" % lim["max_active_campaigns"], limits=lim)
        if sum(i["amount_myr"] for i in items) > lim["max_goal_myr"]:
            raise ApiError(422, "new_account_limit", "new accounts are capped at RM %d" % lim["max_goal_myr"], limits=lim)

    c = {
        "id": new_id("pt", 8), "name": name, "species": species, "location": location, "rescuerAlias": user["alias"], "accountAgeDays": age,
        "createdAt": now_iso(), "description": description, "descriptionSource": "user",
        "photos": [photos.campaign_photo_view(p) for p in photo_items], "cover": body["cover"], "items": items, "clinicId": clinic["id"], "status": "open",
        "scenarioId": None, "demoVariant": None, "demo": False,
    }
    c["trust"] = signals.evaluate(c, clinic)
    write_campaign(c, user["sub"], items)
    if c["trust"]["status"] != "blocked":
        photos.mark_published(photo_ids, c["id"])
        dupindex.invalidate_live()
    return c


def reevaluate_trust(c: dict, clinic: Optional[dict]) -> dict:
    """Recomputes `trust` for a stored campaign (same rules as creation) and persists it; returns the new trust."""
    trust = signals.evaluate(c, clinic)
    t = table()
    meta = t.update("CAMPAIGN#" + c["id"], "META", {"trust": trust})
    owner = meta.get("owner")
    if owner:
        t.update("USER#" + owner, "CAMPAIGN#%s#%s" % (c["createdAt"], c["id"]), {"trustStatus": trust["status"]})
    return trust


# ----------------------------------------------------------------------------------------------- admin
def campaign_summary(c: dict) -> dict:
    cover = next((p for p in c.get("photos") or [] if p.get("photoId") == c.get("cover")), None)
    return {"id": c["id"], "name": c["name"], "species": c["species"], "location": c.get("location"), "rescuerAlias": c.get("rescuerAlias"),
            "accountAgeDays": c.get("accountAgeDays"), "createdAt": c["createdAt"], "status": c["status"], "clinicId": c.get("clinicId"),
            "cover": c.get("cover"), "coverUrl": cover["url"] if cover else None, "demo": bool(c.get("demo")),
            "goal_myr": sum(int(i["amount_myr"]) for i in c["items"]), "raised_myr": sum(int(i["raised_myr"]) for i in c["items"])}


def admin_alerts(user: dict) -> List[dict]:
    """Every appeal whose trust is `review` or `blocked` (blocked user appeals too, which the public routes never show)."""
    return [dict(campaign_summary(c), trust=c["trust"]) for c in all_campaigns() if c["trust"]["status"] in ("review", "blocked")]


def admin_reset(user: dict) -> dict:
    if not DEMO_MODE:
        raise ApiError(403, "demo_only", "/admin/reset works only when DEMO_MODE=true")
    import demo

    n = demo.reseed(upload_photos=False)
    dupindex.invalidate_live()
    return {"ok": True, **n}
