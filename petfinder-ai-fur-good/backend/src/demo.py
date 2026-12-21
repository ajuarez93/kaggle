"""Demo seed: the 12 demo campaigns, their photos and ledger from artifacts/demo_seed.json (generated copy of
app/src/data/demoCampaigns.json). Used by scripts/seed_demo.py and POST /admin/reset.

The demo photos are competition-dataset photos, so they are already in the dataset index: recomputing their duplicate
signal against it would flag every demo appeal as reused. The seed therefore stores the fixture signals
(`analysisSource: 'fixture'`), no vectors (so they do not enter the live index) and serves the files from
`uploads/demo/<file>`; the trust status itself is recomputed server-side with the same rules as any other appeal.
"""
import os
from typing import Optional

import campaigns
import signals
import trust_rules
from common import media_url, now_iso
from store import bucket, table

DEMO_OWNER_PREFIX = "demo:"
PHOTO_PREFIX = "uploads/demo/"
SEED = campaigns.SEED


def demo_photo_id(file_name: str, campaign_id: str) -> str:
    """One PHOTO item per (campaign, file): pt-0011 reuses a photo of pt-0003 on purpose, so the file alone is not unique."""
    return "demo-%s-%s" % (campaign_id, os.path.splitext(file_name)[0])


def _photo_item(p: dict, campaign_id: str, created_at: str) -> dict:
    pid = demo_photo_id(p["file"], campaign_id)
    key = PHOTO_PREFIX + p["file"]
    matched = p.get("matched") if (p.get("hamming") is not None and p["hamming"] <= trust_rules.PHASH_MAX_HAMMING) else None
    return {
        "PK": "PHOTO#" + pid, "SK": "META", "entity": "PHOTO", "photoId": pid, "owner": DEMO_OWNER_PREFIX + campaign_id, "key": key,
        "contentType": "image/jpeg", "status": "analyzed", "analysisSource": "fixture", "width": p["width"], "height": p["height"],
        "coach": p.get("coach"), "p_cat": p.get("p_cat"), "species": None if p.get("p_cat") is None else ("cat" if p["p_cat"] >= 0.5 else "dog"),
        "duplicate": {"matched": matched is not None, "fused": None, "cosine": None, "hamming": p.get("hamming"),
                      "source": {"kind": "campaign", "ref": matched, "campaignId": p.get("matchedCampaignId")} if matched else None},
        "vectors": {}, "hashes": {}, "published": True, "campaignId": campaign_id, "publishedAt": created_at, "createdAt": created_at,
        "GSI1PK": "PHOTOS", "GSI1SK": created_at + "#" + pid, "demo": True,
    }


def clear() -> dict:
    """Removes every campaign, ledger entry, clinic row (claims included), payout, demo photo and demo user pointer (admin reset)."""
    t = table()
    n = 0
    for prefix in ("CAMPAIGN#", "LEDGER", "SESSION#", "CLINIC#", "PAYOUT#", "USER#" + DEMO_OWNER_PREFIX):
        for r in t.scan_prefix(prefix):
            t.delete(r["PK"], r["SK"])
            n += 1
    for r in t.scan_prefix("PHOTO#demo-"):
        t.delete(r["PK"], r["SK"])
        n += 1
    return {"deleted": n}


def reseed(upload_photos: bool = False, photos_dir: Optional[str] = None, clear_first: bool = True) -> dict:
    stats = clear() if clear_first else {"deleted": 0}
    t, b = table(), bucket()
    n_photos = n_uploaded = 0
    # clinics: one CLINIC# META per seed clinic, verified flag from the fixture, no claims, nothing paid out yet
    seeded_at = now_iso()
    for cl in SEED["clinics"]:
        t.put(campaigns.clinic_meta_item(cl, verified_at=seeded_at if cl["verified"] else None))
    for c0 in SEED["campaigns"]:
        owner = DEMO_OWNER_PREFIX + c0["id"]
        photo_items = [_photo_item(p, c0["id"], c0["createdAt"]) for p in c0["photos"]]
        for item in photo_items:
            t.put(item)
            n_photos += 1
            if upload_photos and photos_dir:
                src = os.path.join(photos_dir, os.path.basename(item["key"]))
                if os.path.exists(src) and not b.exists(item["key"]):
                    with open(src, "rb") as f:
                        b.put(item["key"], f.read(), "image/jpeg")
                    n_uploaded += 1
        c = {
            "id": c0["id"], "name": c0["name"], "species": c0["species"], "location": c0["location"], "rescuerAlias": c0["rescuerAlias"],
            "accountAgeDays": c0["accountAgeDays"], "createdAt": c0["createdAt"], "description": c0["description"],
            "descriptionSource": c0.get("descriptionSource", "handwritten"), "cover": demo_photo_id(c0["cover"], c0["id"]), "clinicId": c0["clinicId"],
            "status": c0["status"], "scenarioId": c0.get("scenarioId"), "demoVariant": c0.get("demoVariant"), "demo": True,
            "photos": [_campaign_photo(pi) for pi in photo_items],
            "items": [dict(it) for it in c0["items"]],
        }
        c["trust"] = signals.evaluate(c, campaigns.clinic_record(c["clinicId"]))
        campaigns.write_campaign(c, owner, c["items"])
    for e in SEED["ledger"]:
        row = dict(e, simulated=True, held=bool(e.get("clinicId")) and not campaigns.clinic_verified(e["clinicId"]))
        row["method"] = {"FPX": "fpx", "DuitNow": "duitnow", "e-wallet": "ewallet", "sponsor": "sponsor"}.get(row["method"], str(row["method"]).lower())
        t.put(dict(row, PK="LEDGER", SK="ENTRY#%s#%s" % (e["date"], e["id"]), entity="LEDGER"))
    return {**stats, "clinics": len(SEED["clinics"]), "campaigns": len(SEED["campaigns"]), "photos": n_photos, "uploaded": n_uploaded, "ledger": len(SEED["ledger"]), "seedVersion": SEED["generated"], "at": now_iso()}


def _campaign_photo(item: dict) -> dict:
    dup = item["duplicate"]
    return {"photoId": item["photoId"], "url": media_url(item["key"]), "width": item["width"], "height": item["height"], "coach": item["coach"],
            "p_cat": item["p_cat"], "hamming": dup["hamming"], "matched": (dup["source"] or {}).get("ref"), "cosine": None, "fused": None,
            "matchedCampaignId": (dup["source"] or {}).get("campaignId")}
