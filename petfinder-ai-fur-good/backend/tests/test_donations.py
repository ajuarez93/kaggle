"""Sponsor match and tip maths identical to app/src/api/index.js, escrow `held`, simulated fallback, Stripe path."""
import json

import pytest


def _campaign(api, cid):
    return api("GET", "/campaigns/" + cid, route="GET /campaigns/{id}", params={"id": cid})[1]


def mock_donate(campaign, ledger, allocations, tip, sponsor_match, sponsor):
    """Literal transcription of the mock's donate() for the amounts (ids/hashes aside)."""
    import math

    entries = []
    matched = sum(e["amount_myr"] for e in ledger if e["campaignId"] == campaign["id"] and e["kind"] == "sponsor_match")
    room = max(0, sponsor["capPerCampaignMyr"] - matched) if sponsor_match else 0
    items = {i["id"]: dict(i) for i in campaign["items"]}
    for a in allocations:
        item = items.get(a["itemId"])
        amount = max(0, math.floor(a["amount_myr"] + 0.5))
        if not item or not amount:
            continue
        entries.append(("donation", item["id"], amount))
        item["raised_myr"] += amount
        if room > 0:
            m = min(room, math.floor(amount * sponsor["matchRate"] + 0.5), max(0, item["amount_myr"] - item["raised_myr"]))
            if m > 0:
                entries.append(("sponsor_match", item["id"], m))
                item["raised_myr"] += m
                room -= m
    if tip > 0:
        entries.append(("tip", None, math.floor(tip + 0.5)))
    return entries, {k: v["raised_myr"] for k, v in items.items()}


def test_simulated_donation_matches_mock_math(api, seeded):
    sponsor = api("GET", "/sponsor")[1]
    c = _campaign(api, "pt-0002")  # verified appeal -> sponsor match applies
    assert c["trust"]["status"] == "verified"
    ledger = api("GET", "/ledger")[1]
    allocations = [{"itemId": c["items"][0]["id"], "amount_myr": 33}, {"itemId": c["items"][-1]["id"], "amount_myr": 7}]
    expected, expected_raised = mock_donate(c, ledger, allocations, 5, True, sponsor)
    s, r = api("POST", "/donations", body={"campaignId": c["id"], "allocations": allocations, "tipMyr": 5, "method": "fpx", "sponsorMatch": True})
    assert s == 200 and {"receiptHash", "entries"} <= set(r) and "checkoutUrl" not in r
    got = [(e["kind"], e["itemId"], e["amount_myr"]) for e in r["entries"]]
    assert got == expected
    assert all(e["simulated"] is True for e in r["entries"])
    assert all(e["held"] is False for e in r["entries"]), "verified clinic -> nothing held"
    tip = [e for e in r["entries"] if e["kind"] == "tip"][0]
    assert tip["clinicId"] is None and tip["receiptHash"] == r["receiptHash"] and tip["method"] == "fpx"
    assert [e for e in r["entries"] if e["kind"] == "sponsor_match"][0]["method"] == "sponsor"
    after = _campaign(api, c["id"])
    assert {i["id"]: i["raised_myr"] for i in after["items"]} == expected_raised
    assert len(api("GET", "/ledger")[1]) == len(ledger) + len(expected)


def test_sponsor_cap_and_no_match_when_not_verified(api, seeded):
    sponsor = api("GET", "/sponsor")[1]
    c = _campaign(api, "pt-0004")  # verified, big items
    big = [{"itemId": c["items"][0]["id"], "amount_myr": 5000}]
    r = api("POST", "/donations", body={"campaignId": c["id"], "allocations": big, "tipMyr": 0, "method": "card", "sponsorMatch": True})[1]
    matches = [e for e in r["entries"] if e["kind"] == "sponsor_match"]
    cap = sponsor["capPerCampaignMyr"]
    assert sum(e["amount_myr"] for e in matches) <= cap
    r2 = api("POST", "/donations", body={"campaignId": c["id"], "allocations": big, "tipMyr": 0, "method": "card", "sponsorMatch": True})[1]
    assert sum(e["amount_myr"] for e in r2["entries"] if e["kind"] == "sponsor_match") == 0, "cap per campaign reached"
    rv = _campaign(api, "pt-0009")  # review (inflated cost): no match even if asked
    r3 = api("POST", "/donations", body={"campaignId": rv["id"], "allocations": [{"itemId": rv["items"][0]["id"], "amount_myr": 20}], "tipMyr": 0, "method": "duitnow", "sponsorMatch": True})[1]
    assert [e["kind"] for e in r3["entries"]] == ["donation"]


def test_escrow_held_when_clinic_unverified(api, seeded):
    c = _campaign(api, "pt-0010")  # clinic VC-109 unverified
    r = api("POST", "/donations", body={"campaignId": c["id"], "allocations": [{"itemId": c["items"][0]["id"], "amount_myr": 10}], "tipMyr": 2, "method": "ewallet", "sponsorMatch": False})[1]
    kinds = {e["kind"]: e for e in r["entries"]}
    assert kinds["donation"]["held"] is True and kinds["tip"]["held"] is False
    seeded_entries = [e for e in api("GET", "/ledger")[1] if e["campaignId"] == "pt-0010" and e["kind"] != "tip"]
    assert all(e["held"] for e in seeded_entries)


def test_donation_validation(api, seeded):
    c = _campaign(api, "pt-0001")
    base = {"campaignId": c["id"], "allocations": [{"itemId": c["items"][0]["id"], "amount_myr": 5}], "tipMyr": 0, "method": "fpx", "sponsorMatch": False}
    assert api("POST", "/donations", body=dict(base, campaignId="nope"))[0] == 404
    assert api("POST", "/donations", body=dict(base, method="cash"))[1]["error"] == "invalid_field"
    assert api("POST", "/donations", body=dict(base, allocations=[{"itemId": "it-99", "amount_myr": 5}]))[0] == 400
    assert api("POST", "/donations", body=dict(base, allocations=[{"itemId": c["items"][0]["id"], "amount_myr": 0}]))[0] == 400
    assert api("POST", "/donations", body=dict(base, campaignId="pt-0011"))[1]["error"] == "campaign_closed", "blocked appeals refuse donations"


def test_stripe_checkout_path_and_webhook(api, seeded, monkeypatch):
    pytest.importorskip("stripe")
    import donations

    monkeypatch.setattr(donations, "stripe_keys", lambda force=False: ("sk_test_x", "whsec_x"))
    created = {}

    class FakeSession:
        id, url, payment_status, status, payment_intent = "cs_test_1", "https://checkout.stripe.com/c/pay/cs_test_1", "unpaid", "open", None

        @classmethod
        def create(cls, **kw):
            created.update(kw)
            return cls()

        @classmethod
        def retrieve(cls, sid):
            return cls()

    import stripe

    monkeypatch.setattr(stripe.checkout, "Session", FakeSession)
    c = _campaign(api, "pt-0002")
    alloc = [{"itemId": c["items"][0]["id"], "amount_myr": 40}]
    s, r = api("POST", "/donations", body={"campaignId": c["id"], "allocations": alloc, "tipMyr": 3, "method": "card", "sponsorMatch": True})
    assert s == 200 and r == {"checkoutUrl": FakeSession.url, "sessionId": "cs_test_1"}
    assert created["success_url"] == "https://d123.cloudfront.net/appeal/%s?session={CHECKOUT_SESSION_ID}" % c["id"]
    assert created["cancel_url"] == "https://d123.cloudfront.net/appeal/%s" % c["id"]
    assert [li["price_data"]["unit_amount"] for li in created["line_items"]] == [4000, 300] and created["line_items"][0]["price_data"]["currency"] == "myr"
    assert created["currency"] == "myr" and created["line_items"][1]["price_data"]["product_data"]["name"] == "Tip to PetFinder.my"
    assert json.loads(created["metadata"]["allocations"]) == alloc and created["metadata"]["sponsorMatch"] == "true"
    s, st = api("GET", "/donations/cs_test_1", route="GET /donations/{sessionId}", params={"sessionId": "cs_test_1"})
    assert s == 200 and st == {"status": "pending", "receiptHash": None, "entries": []}
    # fpx stays simulated even with Stripe configured (only card goes through Checkout)
    r2 = api("POST", "/donations", body={"campaignId": c["id"], "allocations": alloc, "tipMyr": 0, "method": "fpx", "sponsorMatch": False})[1]
    assert "receiptHash" in r2 and r2["entries"][0]["simulated"] is True
    # webhook: bad signature -> 400; valid event -> ledger written once (idempotent)
    assert api("POST", "/stripe/webhook", raw="{}", headers={"stripe-signature": "bad"})[0] == 400
    event = {"type": "checkout.session.completed", "data": {"object": {"id": "cs_test_1", "payment_status": "paid", "payment_intent": "pi_123"}}}
    monkeypatch.setattr(stripe.Webhook, "construct_event", staticmethod(lambda payload, sig, secret: event))
    before = len(api("GET", "/ledger")[1])
    assert api("POST", "/stripe/webhook", raw=json.dumps(event), headers={"stripe-signature": "ok"})[0] == 200
    assert api("POST", "/stripe/webhook", raw=json.dumps(event), headers={"stripe-signature": "ok"})[0] == 200
    st = api("GET", "/donations/cs_test_1", route="GET /donations/{sessionId}", params={"sessionId": "cs_test_1"})[1]
    import hashlib

    assert st["status"] == "paid" and st["receiptHash"] == hashlib.sha256(b"pi_123").hexdigest()
    kinds = [e["kind"] for e in st["entries"]]
    assert kinds == ["donation", "sponsor_match", "tip"] and all(e["simulated"] is False for e in st["entries"])
    assert len(api("GET", "/ledger")[1]) == before + 3


def test_build_entries_is_pure_and_rounds_like_js(fresh):
    import donations

    campaign = {"id": "c", "clinicId": "VC-100", "trust": {"status": "verified"}, "items": [{"id": "it-1", "name": "a", "amount_myr": 100, "raised_myr": 90}]}
    sponsor = {"matchRate": 0.5, "capPerCampaignMyr": 1000}
    entries, inc = donations.build_entries(campaign, [{"itemId": "it-1", "amount_myr": 5}], 2.5, "fpx", True, sponsor, 0, "h", True, False, "2026-01-01T00:00:00.000Z")
    assert [(e["kind"], e["amount_myr"]) for e in entries] == [("donation", 5), ("sponsor_match", 3), ("tip", 3)]  # JS Math.round(2.5)=3, match limited to the RM 5 left
    assert inc == {"it-1": 8}


def test_stripe_return_origin_allowlist(api, seeded, monkeypatch):
    """`returnOrigin` drives the Stripe return URLs only when it is the site origin or a local dev origin; anything else falls back to SITE_URL."""
    import donations

    monkeypatch.setattr(donations, "stripe_keys", lambda force=False: ("sk_test_x", "whsec_x"))
    created = {}

    class FakeSession:
        id, url = "cs_test_2", "https://checkout.stripe.com/c/pay/cs_test_2"

        @classmethod
        def create(cls, **kw):
            created.clear()
            created.update(kw)
            return cls()

    import stripe

    monkeypatch.setattr(stripe.checkout, "Session", FakeSession)
    c = _campaign(api, "pt-0002")
    base = {"campaignId": c["id"], "allocations": [{"itemId": c["items"][0]["id"], "amount_myr": 10}], "tipMyr": 0, "method": "card", "sponsorMatch": False}
    # allowed local origin (trailing slash tolerated) -> used as-is
    assert api("POST", "/donations", body=dict(base, returnOrigin="http://localhost:5179/"))[0] == 200
    assert created["success_url"] == "http://localhost:5179/appeal/%s?session={CHECKOUT_SESSION_ID}" % c["id"]
    assert created["cancel_url"] == "http://localhost:5179/appeal/%s" % c["id"]
    # the site origin itself is allowed too
    api("POST", "/donations", body=dict(base, returnOrigin="https://d123.cloudfront.net"))
    assert created["cancel_url"] == "https://d123.cloudfront.net/appeal/%s" % c["id"]
    # unknown origin (or a non-string) -> ignored, SITE_URL wins
    for bad in ("https://evil.example", "http://localhost:5180", 42, ""):
        api("POST", "/donations", body=dict(base, returnOrigin=bad))
        assert created["success_url"] == "https://d123.cloudfront.net/appeal/%s?session={CHECKOUT_SESSION_ID}" % c["id"], bad
        assert created["cancel_url"] == "https://d123.cloudfront.net/appeal/%s" % c["id"], bad
    # absent -> SITE_URL
    api("POST", "/donations", body=base)
    assert created["cancel_url"] == "https://d123.cloudfront.net/appeal/%s" % c["id"]
