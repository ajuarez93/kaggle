"""Shared helpers: errors, ids, time, environment."""
import datetime as _dt
import hashlib
import math
import os
import uuid

DEMO_MODE = os.environ.get("DEMO_MODE", "false").lower() == "true"
MEDIA_BASE = os.environ.get("MEDIA_BASE", "/media").rstrip("/")
SITE_URL = os.environ.get("SITE_URL", "http://localhost:5178").rstrip("/")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
METHODS = ("card", "fpx", "duitnow", "ewallet")


class ApiError(Exception):
    def __init__(self, status: int, error: str, detail: str = None, **extra):
        super().__init__(error)
        self.status, self.error, self.detail, self.extra = status, error, detail, extra

    def body(self) -> dict:
        b = {"error": self.error}
        if self.detail:
            b["detail"] = self.detail
        b.update(self.extra)
        return b


def now_iso() -> str:
    t = _dt.datetime.now(_dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (t.microsecond // 1000)


def parse_iso(s: str) -> _dt.datetime:
    return _dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=_dt.timezone.utc)


def new_id(prefix: str, n: int = 8) -> str:
    return "%s-%s" % (prefix, uuid.uuid4().hex[:n])


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def js_round(x) -> int:
    """JavaScript Math.round (half up), to keep the tip and match maths identical to the mock."""
    return int(math.floor(float(x) + 0.5))


def media_url(key: str) -> str:
    return "%s/%s" % (MEDIA_BASE, key)


def as_int(v, name: str, lo: int = None, hi: int = None) -> int:
    try:
        if isinstance(v, bool) or v is None or (isinstance(v, float) and not v.is_integer()):
            raise ValueError
        n = int(v)
    except (TypeError, ValueError):
        raise ApiError(400, "invalid_field", "%s must be an integer" % name)
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise ApiError(400, "invalid_field", "%s out of range" % name)
    return n


def as_str(v, name: str, max_len: int, required: bool = True) -> str:
    if v is None or v == "":
        if required:
            raise ApiError(400, "invalid_field", "%s is required" % name)
        return ""
    if not isinstance(v, str):
        raise ApiError(400, "invalid_field", "%s must be a string" % name)
    if len(v) > max_len:
        raise ApiError(400, "invalid_field", "%s is longer than %d characters" % (name, max_len))
    return v.strip()
