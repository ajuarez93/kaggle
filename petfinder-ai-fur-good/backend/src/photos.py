"""POST /photos/upload-url and POST /photos/analyze."""
from typing import Optional

import signals
from common import ALLOWED_IMAGE_TYPES, MAX_UPLOAD_BYTES, ApiError, as_int, media_url, now_iso, new_id
from store import bucket, table


def upload_url(user: dict, body: dict) -> dict:
    content_type = (body or {}).get("contentType")
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise ApiError(400, "unsupported_type", "contentType must be image/jpeg, image/png or image/webp")
    size = as_int((body or {}).get("bytes"), "bytes", 1, MAX_UPLOAD_BYTES)
    photo_id = new_id("ph", 16)
    key = "uploads/%s/%s.%s" % (user["sub"], photo_id, ALLOWED_IMAGE_TYPES[content_type])
    table().put({
        "PK": "PHOTO#" + photo_id, "SK": "META", "entity": "PHOTO", "photoId": photo_id, "owner": user["sub"], "key": key,
        "contentType": content_type, "declaredBytes": size, "status": "pending", "published": False, "createdAt": now_iso(),
    })
    return {"photoId": photo_id, "uploadUrl": bucket().presign_put(key, content_type, 300), "key": key}


def _owned_photo(user: dict, photo_id: str) -> dict:
    if not isinstance(photo_id, str) or not photo_id:
        raise ApiError(400, "invalid_field", "photoId is required")
    item = table().get("PHOTO#" + photo_id, "META")
    if item is None:
        raise ApiError(404, "photo_not_found")
    if item.get("owner") != user["sub"]:
        raise ApiError(403, "forbidden", "photo belongs to another account")
    return item


def analyze(user: dict, body: dict) -> dict:
    item = _owned_photo(user, (body or {}).get("photoId"))
    b = bucket()
    head = b.head(item["key"])
    if head is None:
        raise ApiError(409, "not_uploaded", "upload the file to uploadUrl first")
    if head["size"] > MAX_UPLOAD_BYTES:
        b.delete(item["key"])
        table().update(item["PK"], item["SK"], {"status": "rejected"})
        raise ApiError(413, "too_large", "images are limited to 8 MB")
    try:
        a = signals.analyze_image(b.get(item["key"]), photo_id=item["photoId"])
    except (OSError, ValueError) as e:  # not an image PIL can decode
        raise ApiError(422, "not_an_image", str(e)[:120])
    fields = {
        "status": "analyzed", "analyzedAt": now_iso(), "bytes": head["size"], "width": a["width"], "height": a["height"],
        "coach": a["coach"], "p_cat": a["p_cat"], "species": a["species"], "duplicate": a["duplicate"],
        "vectors": a["vectors"], "hashes": a["hashes"], "analysisMs": a["ms"],
    }
    item = table().update(item["PK"], item["SK"], fields)
    return analysis_view(item)


def analysis_view(item: dict) -> dict:
    """PhotoAnalysis per API.md."""
    return {
        "photoId": item["photoId"], "url": media_url(item["key"]), "width": item.get("width"), "height": item.get("height"),
        "coach": item.get("coach"), "p_cat": item.get("p_cat"), "species": item.get("species"), "duplicate": item.get("duplicate"),
    }


def campaign_photo_view(item: dict) -> dict:
    """Campaign.photos[] entry: `matched` is the ref of the matched photo (null when the v4 rule did not fire)."""
    dup = item.get("duplicate") or {}
    src = dup.get("source") or {}
    return {
        "photoId": item["photoId"], "url": media_url(item["key"]), "width": item.get("width"), "height": item.get("height"),
        "coach": item.get("coach"), "p_cat": item.get("p_cat"),
        "hamming": dup.get("hamming") if dup else item.get("hamming"),
        "matched": (src.get("ref") if dup.get("matched") else None) if dup else item.get("matched"),
        "cosine": dup.get("cosine"), "fused": dup.get("fused"),
        "matchedCampaignId": src.get("campaignId") if dup.get("matched") else item.get("matchedCampaignId"),
    }


def mark_published(photo_ids: list, campaign_id: str) -> None:
    ts = now_iso()
    t = table()
    for pid in photo_ids:
        t.update("PHOTO#" + pid, "META", {"published": True, "campaignId": campaign_id, "publishedAt": ts, "GSI1PK": "PHOTOS", "GSI1SK": ts + "#" + pid})


def get_photo(photo_id: str) -> Optional[dict]:
    return table().get("PHOTO#" + photo_id, "META")
