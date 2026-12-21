"""S5: clinic claim/verify, escrow release, /clinic/me totals, payouts with receipts, sponsor stats, admin alerts (offline)."""
import hashlib
import json

CLINIC_KEYS = {"id", "name", "city", "state", "verified", "verifiedAt", "registration", "fictional"}
APPEAL_KEYS = {"id", "name", "species", "cover", "coverUrl", "createdAt", "status", "trust", "goal_myr", "raised_myr", "paidOut_myr", "held_myr", "available_myr"}
PAYOUT_KEYS = {"id", "campaignId", "clinicId", "amount_myr", "lines", "date", "receiptHash", "simulated"}


def _campaign(api, cid):
    return api("GET", "/campaigns/" + cid, route="GET /campaigns/{id}", params={"id": cid})[1]


def _payout(api, pid):
    return api("GET", "/payouts/" + pid, route="GET /payouts/{id}", params={"id": pid})


def _claim(api, sub, registration):
    return api("POST", "/clinic/claim", body={"registration": registration}, sub=sub)


def test_claim_success_unknown_and_access(api, seeded):
    assert api("POST", "/clinic/claim", body={"registration": "VC/101/2026"})[0] == 401
    assert _claim(api, "vet-1", "VC/999/2026")[1]["error"] == "registration_unknown"
    assert _claim(api, "vet-1", "")[1]["error"] == "invalid_field"
    # clinic routes before claiming -> 403 clinic_not_claimed (DemoMode: no group needed)
    assert api("GET", "/clinic/me", sub="vet-1")[1]["error"] == "clinic_not_claimed"
    s, r = _claim(api, "vet-1", " vc/101/2026 ")  # whitespace and case are normalised
    assert s == 200 and r["verified"] is True and CLINIC_KEYS == set(r["clinic"]) and r["clinic"]["id"] == "VC-101"
    assert "cognitoSubs" not in r["clinic"] and r["clinic"]["verifiedAt"]
    # DemoMode: a second account claims the same clinic; a claim of another clinic moves the pointer
    assert _claim(api, "vet-2", "VC/101/2026")[0] == 200
    assert _claim(api, "vet-2", "VC/109/2026")[1]["clinic"]["id"] == "VC-109"
    assert api("GET", "/clinic/me", sub="vet-2")[1]["clinic"]["id"] == "VC-109"
    subs = seeded.table().get("CLINIC#VC-101", "META")["cognitoSubs"]
    assert subs == ["vet-1"], "vet-2 was unlinked from VC-101 when it claimed VC-109"
    # public clinics list reflects the stored rows
    clinics = {c["id"]: c for c in api("GET", "/clinics")[1]}
    assert clinics["VC-101"]["verified"] is True and clinics["VC-109"]["verified"] is False and clinics["VC-109"]["verifiedAt"] is None


def test_claim_once_outside_demo_mode(api, seeded, monkeypatch):
    import clinics

    monkeypatch.setattr(clinics, "DEMO_MODE", False)
    assert _claim(api, "vet-1", "VC/109/2026")[0] == 200
    assert _claim(api, "vet-1", "VC/109/2026")[0] == 200, "the same account may repeat its claim"
    assert _claim(api, "vet-2", "VC/109/2026")[1]["error"] == "clinic_already_claimed"
    assert _claim(api, "vet-1", "VC/110/2026")[1]["error"] == "already_linked"
    # outside DemoMode the clinic group is required on the panel routes
    assert api("GET", "/clinic/me", sub="vet-1")[1] == {"error": "forbidden", "detail": "clinic group required"}
    s, me = api("GET", "/clinic/me", sub="vet-1", groups=["clinic"])
    assert s == 200 and me["clinic"]["id"] == "VC-109" and me["registryHint"] is None


def test_verify_releases_held_entries_and_reevaluates_trust(api, seeded):
    _claim(api, "vet-9", "VC/109/2026")  # unverified seed clinic (pt-0010)
    c = _campaign(api, "pt-0010")
    assert c["trust"]["status"] == "review" and c["trust"]["rules"]["clinic_unverified"]["fired"]
    r = api("POST", "/donations", body={"campaignId": "pt-0010", "allocations": [{"itemId": "it-1", "amount_myr": 40}], "tipMyr": 3, "method": "fpx", "sponsorMatch": True})[1]
    assert [e["kind"] for e in r["entries"]] == ["donation", "tip"] and r["entries"][0]["held"] is True
    me = api("GET", "/clinic/me", sub="vet-9")[1]
    appeal = {a["id"]: a for a in me["appeals"]}["pt-0010"]
    assert APPEAL_KEYS == set(appeal) and appeal["raised_myr"] == 40 and appeal["held_myr"] == 40 and appeal["available_myr"] == 0 and appeal["paidOut_myr"] == 0
    assert me["registryHint"] == "VC/120/2026"
    # payout refused while unverified
    assert api("POST", "/clinic/payouts", body={"campaignId": "pt-0010"}, sub="vet-9")[1]["error"] == "clinic_unverified"
    # the clinic's own number is not in the registry
    s, bad = api("POST", "/clinic/verify", body={"registration": "VC/109/2026"}, sub="vet-9")
    assert s == 422 and bad["error"] == "registration_not_in_registry" and bad["hint"] == "VC/120/2026"
    s, ok = api("POST", "/clinic/verify", body={"registration": "VC/120/2026"}, sub="vet-9")
    assert s == 200 and ok["released"] == 1 and ok["reevaluated"] == 1
    assert ok["clinic"]["verified"] is True and ok["clinic"]["registration"] == "VC/120/2026" and ok["clinic"]["verifiedAt"]
    held = [e for e in api("GET", "/ledger")[1] if e["clinicId"] == "VC-109"]
    assert held and all(e["held"] is False and e["releasedAt"] for e in held)
    tip = [e for e in api("GET", "/ledger")[1] if e["kind"] == "tip" and e["campaignId"] == "pt-0010"][0]
    assert tip["releasedAt"] is None, "tips were never held"
    c2 = _campaign(api, "pt-0010")
    assert c2["trust"]["status"] == "verified" and not c2["trust"]["rules"]["clinic_unverified"]["fired"] and c2["trust"]["payoutBlocked"] is False
    # new donations are no longer held
    r2 = api("POST", "/donations", body={"campaignId": "pt-0010", "allocations": [{"itemId": "it-2", "amount_myr": 10}], "tipMyr": 0, "method": "duitnow", "sponsorMatch": False})[1]
    assert r2["entries"][0]["held"] is False
    assert {c["id"]: c for c in api("GET", "/clinics")[1]}["VC-109"]["verified"] is True
    # verify is idempotent
    again = api("POST", "/clinic/verify", body={"registration": "VC/120/2026"}, sub="vet-9")[1]
    assert again["released"] == 0 and again["clinic"]["verifiedAt"] == ok["clinic"]["verifiedAt"]


def test_payout_amount_idempotency_and_public_receipt(api, seeded):
    _claim(api, "vet-3", "VC/100/2026")  # verified seed clinic: pt-0003 (verified) and pt-0012 (blocked)
    me = api("GET", "/clinic/me", sub="vet-3")[1]
    assert {a["id"] for a in me["appeals"]} == {"pt-0003", "pt-0012"} and me["payouts"] == []
    c = _campaign(api, "pt-0003")
    expected_lines = [{"itemId": i["id"], "name": i["name"], "amount_myr": i["raised_myr"]} for i in c["items"] if i["raised_myr"] > 0]
    expected_total = sum(line["amount_myr"] for line in expected_lines)
    assert expected_total > 0
    s, p = api("POST", "/clinic/payouts", body={"campaignId": "pt-0003"}, sub="vet-3")
    assert s == 201 and PAYOUT_KEYS == set(p) and p["amount_myr"] == expected_total and p["lines"] == expected_lines
    assert p["clinicId"] == "VC-100" and p["simulated"] is True and p["id"].startswith("po-")
    assert p["receiptHash"] == hashlib.sha256((p["id"] + ":" + json.dumps(p["lines"], sort_keys=True, separators=(",", ":"))).encode()).hexdigest()
    # items carry paid_out_myr, the ledger has one public payout entry whose id is the payout id
    after = _campaign(api, "pt-0003")
    assert {i["id"]: i["paid_out_myr"] for i in after["items"]} == {i["id"]: i["raised_myr"] for i in c["items"]}
    entry = [e for e in api("GET", "/ledger")[1] if e["kind"] == "payout"]
    assert len(entry) == 1 and entry[0]["id"] == p["id"] and entry[0]["itemId"] is None and entry[0]["method"] == "payout"
    assert entry[0]["amount_myr"] == expected_total and entry[0]["receiptHash"] == p["receiptHash"] and entry[0]["clinicId"] == "VC-100"
    # second payout -> nothing left
    assert api("POST", "/clinic/payouts", body={"campaignId": "pt-0003"}, sub="vet-3")[1]["error"] == "nothing_to_pay_out"
    # a new donation makes exactly that amount payable
    api("POST", "/donations", body={"campaignId": "pt-0003", "allocations": [{"itemId": "it-1", "amount_myr": 12}], "tipMyr": 5, "method": "ewallet", "sponsorMatch": False})
    s, p2 = api("POST", "/clinic/payouts", body={"campaignId": "pt-0003"}, sub="vet-3")
    assert s == 201 and p2["amount_myr"] == 12 and p2["lines"] == [{"itemId": "it-1", "name": c["items"][0]["name"], "amount_myr": 12}], "tips are never paid out"
    me2 = api("GET", "/clinic/me", sub="vet-3")[1]
    assert [x["id"] for x in me2["payouts"]] == [p2["id"], p["id"]]
    appeal = {a["id"]: a for a in me2["appeals"]}["pt-0003"]
    assert appeal["paidOut_myr"] == expected_total + 12 and appeal["available_myr"] == 0
    # errors: blocked appeal, another clinic's appeal, unknown appeal
    assert api("POST", "/clinic/payouts", body={"campaignId": "pt-0012"}, sub="vet-3")[1]["error"] == "campaign_blocked"
    assert api("POST", "/clinic/payouts", body={"campaignId": "pt-0001"}, sub="vet-3")[0] == 403
    assert api("POST", "/clinic/payouts", body={"campaignId": "nope"}, sub="vet-3")[0] == 404
    # public receipt, no auth, no identities
    s, pub = _payout(api, p["id"])
    assert s == 200 and pub == p
    assert _payout(api, "po-missing")[0] == 404


def test_sponsor_stats(api, seeded):
    lg = api("GET", "/ledger")[1]
    matched = {}
    for e in lg:
        if e["kind"] == "sponsor_match":
            matched[e["campaignId"]] = matched.get(e["campaignId"], 0) + e["amount_myr"]
    sp = api("GET", "/sponsor")[1]
    assert sp["matchedTotal_myr"] == sum(matched.values()) > 0 and sp["appealsMatched"] == len(matched) == 7
    assert {m["campaignId"]: m["matched_myr"] for m in sp["matches"]} == matched
    assert all(m["cap_myr"] == sp["capPerCampaignMyr"] and m["name"] for m in sp["matches"])
    assert [m["matched_myr"] for m in sp["matches"]] == sorted((m["matched_myr"] for m in sp["matches"]), reverse=True)
    api("POST", "/donations", body={"campaignId": "pt-0002", "allocations": [{"itemId": "it-1", "amount_myr": 20}], "tipMyr": 0, "method": "fpx", "sponsorMatch": True})
    sp2 = api("GET", "/sponsor")[1]
    assert sp2["matchedTotal_myr"] == sp["matchedTotal_myr"] + 10 and sp2["appealsMatched"] == 7


def test_admin_alerts_requires_group_and_includes_blocked(api, seeded):
    assert api("GET", "/admin/alerts")[0] == 401
    assert api("GET", "/admin/alerts", sub="u1")[0] == 403
    assert api("GET", "/admin/alerts", sub="u1", groups=["clinic"])[0] == 403
    s, alerts = api("GET", "/admin/alerts", sub="adm", groups=["admin"])
    assert s == 200 and {a["id"]: a["trust"]["status"] for a in alerts} == {"pt-0009": "review", "pt-0010": "review", "pt-0011": "blocked", "pt-0012": "blocked"}
    assert {"id", "name", "species", "location", "rescuerAlias", "createdAt", "status", "clinicId", "cover", "coverUrl", "goal_myr", "raised_myr", "demo", "trust"} <= set(alerts[0])
    assert all(a["trust"]["reasons"] for a in alerts) and alerts[0]["coverUrl"].startswith("https://d123.cloudfront.net/media/")
    assert [a["createdAt"] for a in alerts] == sorted((a["createdAt"] for a in alerts), reverse=True)
