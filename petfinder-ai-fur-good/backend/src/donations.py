"""Donations, sponsor match, ledger and Stripe Checkout (test mode, MYR).

Without Stripe keys (SSM parameters absent) every method is simulated and flagged `simulated: true`, exactly like the
front-end mock, so the demo never breaks. With keys, `method: 'card'` goes through Checkout; the ledger is written when
`checkout.session.completed` arrives (or when GET /donations/{sessionId} finds the session paid).
"""
import json
import os
import threading
import uuid
from typing import List, Optional, Tuple

import campaigns
from common import ApiError, METHODS, SITE_URL, as_int, js_round, now_iso, new_id, sha256
from store import table

STRIPE_SECRET_PARAM = os.environ.get("STRIPE_SECRET_PARAM", "")
STRIPE_WEBHOOK_PARAM = os.environ.get("STRIPE_WEBHOOK_PARAM", "")
LEDGER_LIMIT = 500
TIP_LABEL = "Tip to PetFinder.my"
# Origins the browser may ask Stripe to return to (`returnOrigin`); anything else falls back to SITE_URL.
RETURN_ORIGINS = {SITE_URL, "http://localhost:5178", "http://localhost:5179"}

_keys: Optional[Tuple[Optional[str], Optional[str]]] = None
_keys_lock = threading.Lock()


def stripe_keys(force: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """(secret key, webhook secret) or (None, None). Direct env vars win (local runs); otherwise SSM, cached per container."""
    global _keys
    with _keys_lock:
        if _keys is not None and not force:
            return _keys
        if os.environ.get("STRIPE_SECRET_KEY"):
            _keys = (os.environ["STRIPE_SECRET_KEY"], os.environ.get("STRIPE_WEBHOOK_SECRET") or None)
            return _keys
        secret = webhook = None
        if STRIPE_SECRET_PARAM:
            try:
                import boto3

                ssm = boto3.client("ssm")
                secret = ssm.get_parameter(Name=STRIPE_SECRET_PARAM, WithDecryption=True)["Parameter"]["Value"] or None
                if STRIPE_WEBHOOK_PARAM:
                    webhook = ssm.get_parameter(Name=STRIPE_WEBHOOK_PARAM, WithDecryption=True)["Parameter"]["Value"] or None
            except Exception as e:  # ParameterNotFound, AccessDenied, no network: fall back to simulated
                print(json.dumps({"level": "warn", "msg": "stripe keys unavailable, payments simulated", "error": type(e).__name__}))
                secret = webhook = None
        _keys = (secret, webhook)
        return _keys


def stripe_enabled() -> bool:
    return stripe_keys()[0] is not None


# ----------------------------------------------------------------------------------------------- ledger maths (same as the mock)
def matched_so_far(campaign_id: str) -> int:
    return sum(int(e["amount_myr"]) for e in table().query("LEDGER") if e.get("campaignId") == campaign_id and e.get("kind") == "sponsor_match")


def build_entries(campaign: dict, allocations: List[dict], tip_myr: int, method: str, sponsor_match: bool, sponsor: dict,
                  matched_before: int, receipt_hash: str, simulated: bool, held: bool, date: str) -> Tuple[List[dict], dict]:
    """Returns (ledger entries, {itemId: raised increment}). Pure function, identical to api/index.js donate()."""
    items = {it["id"]: dict(it) for it in campaign["items"]}
    entries, inc = [], {}
    eligible = sponsor_match and campaign.get("trust", {}).get("status") == "verified"
    room = max(0, int(sponsor["capPerCampaignMyr"]) - int(matched_before)) if eligible else 0
    for a in allocations:
        item = items.get(a.get("itemId"))
        amount = max(0, js_round(a.get("amount_myr", 0)))
        if not item or not amount:
            continue
        entries.append({"id": new_id("lg", 8), "campaignId": campaign["id"], "itemId": item["id"], "kind": "donation", "amount_myr": amount, "date": date,
                        "clinicId": campaign["clinicId"], "receiptHash": receipt_hash, "method": method, "simulated": simulated, "held": held})
        item["raised_myr"] += amount
        inc[item["id"]] = inc.get(item["id"], 0) + amount
        if room > 0:
            m = min(room, js_round(amount * float(sponsor["matchRate"])), max(0, int(item["amount_myr"]) - int(item["raised_myr"])))
            if m > 0:
                entries.append({"id": new_id("lg", 8), "campaignId": campaign["id"], "itemId": item["id"], "kind": "sponsor_match", "amount_myr": m, "date": date,
                                "clinicId": campaign["clinicId"], "receiptHash": sha256(receipt_hash + ":match:" + item["id"]), "method": "sponsor",
                                "simulated": simulated, "held": held})
                item["raised_myr"] += m
                inc[item["id"]] += m
                room -= m
    if tip_myr > 0:
        entries.append({"id": new_id("lg", 8), "campaignId": campaign["id"], "itemId": None, "kind": "tip", "amount_myr": js_round(tip_myr), "date": date,
                        "clinicId": None, "receiptHash": receipt_hash, "method": method, "simulated": simulated, "held": False})
    return entries, inc


def commit(campaign: dict, entries: List[dict], inc: dict) -> None:
    t = table()
    for e in entries:
        t.put(dict(e, PK="LEDGER", SK="ENTRY#%s#%s" % (e["date"], e["id"]), entity="LEDGER"))
    if inc:
        for r in campaigns.item_rows(campaign["id"]):
            if r["itemId"] in inc:
                t.update(r["PK"], r["SK"], {"raised_myr": int(r.get("raised_myr", 0)) + inc[r["itemId"]]})


def ledger() -> List[dict]:
    rows = table().query("LEDGER", newest_first=True, limit=LEDGER_LIMIT)
    return [entry_view(r) for r in rows]


LEDGER_VIEW_KEYS = ("id", "campaignId", "itemId", "kind", "amount_myr", "date", "clinicId", "receiptHash", "method", "simulated", "held", "releasedAt")


def entry_view(r: dict) -> dict:
    return {k: r.get(k) for k in LEDGER_VIEW_KEYS}


# ----------------------------------------------------------------------------------------------- POST /donations
def return_base(origin) -> str:
    """The front origin for the Stripe success/cancel URLs: `returnOrigin` when it is on the allowed list, else SITE_URL."""
    o = str(origin or "").strip().rstrip("/")
    return o if o in RETURN_ORIGINS else SITE_URL


def _validate(body: dict) -> Tuple[dict, List[dict], int, str, bool]:
    body = body or {}
    campaign = campaigns.get_campaign(str(body.get("campaignId") or ""))
    if campaign["status"] != "open" or campaign["trust"]["status"] == "blocked":
        raise ApiError(409, "campaign_closed", "this appeal does not accept donations")
    raw = body.get("allocations")
    if not isinstance(raw, list) or not raw or len(raw) > 20:
        raise ApiError(400, "invalid_field", "allocations must have 1 to 20 entries")
    item_ids = {it["id"] for it in campaign["items"]}
    allocations = []
    for a in raw:
        if not isinstance(a, dict) or a.get("itemId") not in item_ids:
            raise ApiError(400, "invalid_field", "allocations[].itemId must be an item of the appeal")
        allocations.append({"itemId": a["itemId"], "amount_myr": as_int(a.get("amount_myr"), "allocations[].amount_myr", 0, 1_000_000)})
    if sum(a["amount_myr"] for a in allocations) <= 0:
        raise ApiError(400, "invalid_field", "donate at least RM 1")
    tip = as_int(body.get("tipMyr", 0) or 0, "tipMyr", 0, 100_000)
    method = body.get("method")
    if method not in METHODS:
        raise ApiError(400, "invalid_field", "method must be one of %s" % ", ".join(METHODS))
    return campaign, allocations, tip, method, bool(body.get("sponsorMatch"))


def donate(body: dict) -> dict:
    campaign, allocations, tip, method, sponsor_match = _validate(body)
    if method == "card" and stripe_enabled():
        return _checkout(campaign, allocations, tip, sponsor_match, return_base((body or {}).get("returnOrigin")))
    return _simulated(campaign, allocations, tip, method, sponsor_match)


def _simulated(campaign: dict, allocations: List[dict], tip: int, method: str, sponsor_match: bool) -> dict:
    receipt = sha256("simulated:" + uuid.uuid4().hex)
    held = not campaigns.clinic_verified(campaign["clinicId"])
    entries, inc = build_entries(campaign, allocations, tip, method, sponsor_match, campaigns.SPONSOR, matched_so_far(campaign["id"]),
                                 receipt, simulated=True, held=held, date=now_iso())
    commit(campaign, entries, inc)
    return {"receiptHash": receipt, "entries": entries, "simulated": True}


def _checkout(campaign: dict, allocations: List[dict], tip: int, sponsor_match: bool, site_url: str = SITE_URL) -> dict:
    import stripe

    stripe.api_key = stripe_keys()[0]
    names = {it["id"]: it["name"] for it in campaign["items"]}
    line_items = [{"quantity": 1, "price_data": {"currency": "myr", "unit_amount": a["amount_myr"] * 100,
                   "product_data": {"name": "%s - %s" % (campaign["name"], names[a["itemId"]])}}} for a in allocations if a["amount_myr"] > 0]
    if tip > 0:
        line_items.append({"quantity": 1, "price_data": {"currency": "myr", "unit_amount": tip * 100, "product_data": {"name": TIP_LABEL}}})
    session = stripe.checkout.Session.create(
        mode="payment", currency="myr", line_items=line_items,  # payment methods come from the Dashboard defaults (API 2026-09-30+)
        success_url="%s/appeal/%s?session={CHECKOUT_SESSION_ID}" % (site_url, campaign["id"]),
        cancel_url="%s/appeal/%s" % (site_url, campaign["id"]),
        metadata={"campaignId": campaign["id"], "allocations": json.dumps(allocations), "sponsorMatch": "true" if sponsor_match else "false", "tipMyr": str(tip)},
    )
    table().put({"PK": "SESSION#" + session.id, "SK": "META", "entity": "SESSION", "sessionId": session.id, "status": "pending", "campaignId": campaign["id"],
                 "allocations": allocations, "tipMyr": tip, "sponsorMatch": sponsor_match, "method": "card", "createdAt": now_iso(), "receiptHash": None, "entries": []})
    return {"checkoutUrl": session.url, "sessionId": session.id}


# ----------------------------------------------------------------------------------------------- session status + webhook
def finalize(session_id: str, payment_intent: str) -> dict:
    """Idempotent: writes the ledger for a paid Checkout session once."""
    t = table()
    s = t.get("SESSION#" + session_id, "META")
    if s is None:
        raise ApiError(404, "session_not_found")
    if s["status"] == "paid":
        return s
    campaign = campaigns.get_campaign(s["campaignId"], include_hidden=True)
    receipt = sha256(payment_intent)
    held = not campaigns.clinic_verified(campaign["clinicId"])
    entries, inc = build_entries(campaign, s["allocations"], int(s.get("tipMyr") or 0), "card", bool(s.get("sponsorMatch")), campaigns.SPONSOR,
                                 matched_so_far(campaign["id"]), receipt, simulated=False, held=held, date=now_iso())
    commit(campaign, entries, inc)
    return t.update(s["PK"], s["SK"], {"status": "paid", "receiptHash": receipt, "entries": entries, "paidAt": now_iso(), "paymentIntent": payment_intent})


def get_session(session_id: str) -> dict:
    s = table().get("SESSION#" + session_id, "META")
    if s is None:
        raise ApiError(404, "session_not_found")
    if s["status"] == "pending" and stripe_enabled():
        import stripe

        stripe.api_key = stripe_keys()[0]
        try:
            cs = stripe.checkout.Session.retrieve(session_id)
            if cs.payment_status == "paid":
                s = finalize(session_id, cs.payment_intent)
            elif cs.status == "expired":
                s = table().update(s["PK"], s["SK"], {"status": "expired"})
        except Exception as e:  # keep answering `pending` when Stripe is unreachable
            print(json.dumps({"level": "warn", "msg": "stripe retrieve failed", "error": type(e).__name__}))
    return {"status": s["status"], "receiptHash": s.get("receiptHash"), "entries": s.get("entries") or []}


def webhook(raw_body: bytes, signature: Optional[str]) -> dict:
    secret, whsec = stripe_keys()
    if not secret or not whsec:
        raise ApiError(503, "stripe_not_configured")
    import stripe

    try:
        event = stripe.Webhook.construct_event(raw_body, signature or "", whsec)
    except Exception:
        raise ApiError(400, "bad_signature")
    # construct_event verified the signature; the raw JSON is the event (StripeObject has no public dict export in v17)
    return handle_stripe_event(json.loads(raw_body.decode("utf-8") if isinstance(raw_body, bytes) else raw_body))


def handle_stripe_event(event: dict) -> dict:
    kind = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed" and obj.get("payment_status", "paid") == "paid":
        finalize(obj["id"], obj.get("payment_intent") or obj["id"])
    elif kind == "checkout.session.expired":
        s = table().get("SESSION#" + obj["id"], "META")
        if s and s["status"] == "pending":
            table().update(s["PK"], s["SK"], {"status": "expired"})
    return {"received": True}
