"""Router and every route's shape per API.md (offline, in-memory store)."""
import json

import pytest

CAMPAIGN_KEYS = {"id", "name", "species", "location", "rescuerAlias", "accountAgeDays", "createdAt", "description", "descriptionSource",
                 "photos", "cover", "items", "clinicId", "status", "trust"}
PHOTO_KEYS = {"photoId", "url", "width", "height", "coach", "p_cat", "hamming", "matched"}
ITEM_KEYS = {"id", "name", "procedure", "amount_myr", "raised_myr", "paid_out_myr"}
LEDGER_KEYS = {"id", "campaignId", "itemId", "kind", "amount_myr", "date", "clinicId", "receiptHash", "method", "simulated", "held", "releasedAt"}
RULES = {"reused_photo", "species_mismatch", "text_anomalous", "cost_out_of_range", "clinic_unverified", "new_account"}


def test_unknown_route_and_bad_json(api):
    assert api("GET", "/nope")[0] == 404
    status, body = api("POST", "/donations", raw="{not json")
    assert status == 400 and body["error"] == "invalid_json"


def test_public_seeds(api):
    s, clinics = api("GET", "/clinics")
    assert s == 200 and len(clinics) == 12 and {"id", "name", "city", "state", "verified", "registration", "fictional"} <= set(clinics[0])
    s, sp = api("GET", "/sponsor")
    assert s == 200 and {"id", "name", "matchRate", "capPerCampaignMyr", "note", "fictional", "matchedTotal_myr", "appealsMatched", "matches"} <= set(sp)
    assert sp["matches"] == [] and sp["matchedTotal_myr"] == 0, "nothing seeded yet"
    s, procs = api("GET", "/procedures")
    assert s == 200 and len(procs) == 30 and {"key", "label", "species", "low", "high", "unit"} == set(procs[0])


def test_campaign_list_and_detail(api, seeded):
    s, lst = api("GET", "/campaigns")
    assert s == 200 and len(lst) == 12, "DEMO_MODE lists the blocked demo examples too"
    assert [c["createdAt"] for c in lst] == sorted([c["createdAt"] for c in lst], reverse=True)
    c = lst[0]
    assert CAMPAIGN_KEYS <= set(c)
    assert PHOTO_KEYS <= set(c["photos"][0]) and c["photos"][0]["url"].startswith("https://d123.cloudfront.net/media/uploads/demo/")
    assert ITEM_KEYS == set(c["items"][0])
    assert set(c["trust"]) >= {"status", "rules", "signals"} and set(c["trust"]["rules"]) == RULES
    assert {"fired", "detail"} == set(c["trust"]["rules"]["reused_photo"])
    by_id = {x["id"]: x for x in lst}
    assert by_id["pt-0011"]["trust"]["status"] == "blocked" and by_id["pt-0011"]["trust"]["rules"]["reused_photo"]["fired"]
    assert by_id["pt-0012"]["trust"]["status"] == "blocked" and by_id["pt-0012"]["trust"]["rules"]["species_mismatch"]["fired"]
    assert by_id["pt-0009"]["trust"]["status"] == "review" and by_id["pt-0009"]["trust"]["rules"]["cost_out_of_range"]["fired"]
    assert by_id["pt-0010"]["trust"]["status"] == "review" and by_id["pt-0010"]["trust"]["rules"]["clinic_unverified"]["fired"]
    assert by_id["pt-0002"]["trust"]["status"] == "verified"
    s, one = api("GET", "/campaigns/pt-0001", route="GET /campaigns/{id}", params={"id": "pt-0001"})
    assert s == 200 and one["id"] == "pt-0001" and one["items"][0]["raised_myr"] == 15
    assert api("GET", "/campaigns/none", route="GET /campaigns/{id}", params={"id": "none"})[0] == 404


def test_ledger_shape(api, seeded):
    s, lg = api("GET", "/ledger")
    assert s == 200 and len(lg) == 37 and LEDGER_KEYS == set(lg[0])
    assert [e["date"] for e in lg] == sorted([e["date"] for e in lg], reverse=True)
    assert all(e["simulated"] for e in lg) and all(e["method"] in ("fpx", "duitnow", "ewallet", "card", "sponsor") for e in lg)


def test_me_requires_auth_and_patch_in_demo(api):
    assert api("GET", "/me")[0] == 401
    s, me = api("GET", "/me", sub="user-1")
    assert s == 200 and me["alias"].startswith("rescuer-") and len(me["alias"]) == 14 and me["accountAgeDays"] == 0 and me["activeCampaigns"] == 0
    s, me2 = api("PATCH", "/me", body={"accountAgeDays": 45}, sub="user-1")
    assert s == 200 and me2["accountAgeDays"] == 45 and me2["alias"] == me["alias"]
    assert api("PATCH", "/me", body={"accountAgeDays": "x"}, sub="user-1")[0] == 400


def test_upload_url_shape_and_limits(api):
    assert api("POST", "/photos/upload-url", body={"contentType": "image/jpeg", "bytes": 1000})[0] == 401
    s, b = api("POST", "/photos/upload-url", body={"contentType": "image/jpeg", "bytes": 1000}, sub="u1")
    assert s == 201 and {"photoId", "uploadUrl", "key"} == set(b) and b["key"] == "uploads/u1/%s.jpg" % b["photoId"]
    assert api("POST", "/photos/upload-url", body={"contentType": "image/gif", "bytes": 10}, sub="u1")[1]["error"] == "unsupported_type"
    assert api("POST", "/photos/upload-url", body={"contentType": "image/png", "bytes": 9 * 1024 * 1024}, sub="u1")[0] == 400
    # analyze before upload -> 409; another user's photo -> 403
    assert api("POST", "/photos/analyze", body={"photoId": b["photoId"]}, sub="u1")[1]["error"] == "not_uploaded"
    assert api("POST", "/photos/analyze", body={"photoId": b["photoId"]}, sub="u2")[0] == 403


def test_create_campaign_validation(api, seeded):
    body = {"name": "X", "species": "dog", "location": "KL", "description": "d", "items": [{"name": "a", "procedure": None, "amount_myr": 10}],
            "clinicId": "VC-100", "photoIds": ["missing"], "cover": "missing"}
    assert api("POST", "/campaigns", body=body)[0] == 401
    assert api("POST", "/campaigns", body=body, sub="u1")[1]["error"] == "photo_not_found"
    assert api("POST", "/campaigns", body=dict(body, species="bird"), sub="u1")[1]["error"] == "invalid_field"
    assert api("POST", "/campaigns", body=dict(body, clinicId="VC-999"), sub="u1")[1]["error"] == "invalid_field"
    assert api("POST", "/campaigns", body=dict(body, items=[]), sub="u1")[1]["error"] == "invalid_field"


def test_admin_reset(api, seeded):
    assert api("POST", "/admin/reset", sub="u1")[0] == 403
    s, b = api("POST", "/admin/reset", sub="admin-1", groups=["admin"])
    assert s == 200 and b["campaigns"] == 12 and b["clinics"] == 12 and b["deleted"] > 0
    assert len(api("GET", "/campaigns")[1]) == 12


def test_donation_session_404_and_webhook_unconfigured(api, seeded):
    assert api("GET", "/donations/x", route="GET /donations/{sessionId}", params={"sessionId": "x"})[0] == 404
    assert api("POST", "/stripe/webhook", raw="{}", headers={"stripe-signature": "t=1,v1=abc"})[0] == 503
