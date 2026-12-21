"""Lambda entry point: routes API Gateway HTTP API (payload v2) events to the modules."""
import base64
import json
import time
import traceback

import auth
import campaigns
import clinics
import donations
import photos
from common import ApiError

JSON_HEADERS = {"content-type": "application/json; charset=utf-8", "cache-control": "no-store"}


def _body(event: dict) -> dict:
    raw = event.get("body")
    if not raw:
        return {}
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ApiError(400, "invalid_json")
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "body must be a JSON object")
    return data


def _raw_body(event: dict) -> bytes:
    raw = event.get("body") or ""
    return base64.b64decode(raw) if event.get("isBase64Encoded") else raw.encode("utf-8")


def _header(event: dict, name: str):
    return {k.lower(): v for k, v in (event.get("headers") or {}).items()}.get(name.lower())


def _path(event: dict) -> dict:
    return event.get("pathParameters") or {}


ROUTES = {
    "GET /clinics": lambda e: campaigns.clinics(),
    "GET /sponsor": lambda e: campaigns.sponsor(),
    "GET /procedures": lambda e: campaigns.procedures(),
    "GET /campaigns": lambda e: campaigns.list_campaigns(),
    "GET /campaigns/{id}": lambda e: campaigns.get_campaign(_path(e).get("id", "")),
    "GET /ledger": lambda e: donations.ledger(),
    "GET /me": lambda e: campaigns.me(auth.require_user(e)),
    "PATCH /me": lambda e: campaigns.patch_me(auth.require_user(e), _body(e)),
    "POST /photos/upload-url": lambda e: photos.upload_url(auth.require_user(e), _body(e)),
    "POST /photos/analyze": lambda e: photos.analyze(auth.require_user(e), _body(e)),
    "POST /campaigns": lambda e: campaigns.create_campaign(auth.require_user(e), _body(e)),
    "POST /donations": lambda e: donations.donate(_body(e)),
    "GET /donations/{sessionId}": lambda e: donations.get_session(_path(e).get("sessionId", "")),
    "POST /stripe/webhook": lambda e: donations.webhook(_raw_body(e), _header(e, "stripe-signature")),
    "POST /admin/reset": lambda e: campaigns.admin_reset(auth.require_admin(e)),
    "GET /admin/alerts": lambda e: campaigns.admin_alerts(auth.require_admin(e)),
    "POST /clinic/claim": lambda e: clinics.claim(auth.require_user(e), _body(e)),
    "POST /clinic/verify": lambda e: clinics.verify(*clinics.require_clinic(e), _body(e)),
    "GET /clinic/me": lambda e: clinics.me(*clinics.require_clinic(e)),
    "POST /clinic/payouts": lambda e: clinics.create_payout(*clinics.require_clinic(e), _body(e)),
    "GET /payouts/{id}": lambda e: clinics.get_payout(_path(e).get("id", "")),
    "GET /health": lambda e: {"ok": True},
}
CREATED = ("POST /campaigns", "POST /photos/upload-url", "POST /clinic/payouts")


def route_key(event: dict) -> str:
    rk = event.get("routeKey")
    if rk and rk != "$default":
        return rk
    http = (event.get("requestContext") or {}).get("http") or {}
    return "%s %s" % (http.get("method", "GET"), event.get("rawPath", "/"))


def respond(status: int, body, headers=None) -> dict:
    return {"statusCode": status, "headers": dict(JSON_HEADERS, **(headers or {})), "body": json.dumps(body, default=str)}


def handler(event, context=None):
    t0 = time.time()
    rk = route_key(event)
    try:
        fn = ROUTES.get(rk)
        if fn is None:
            raise ApiError(404, "route_not_found", rk)
        result = fn(event)
        status = 201 if rk in CREATED else 200
        out = respond(status, result)
    except ApiError as e:
        out = respond(e.status, e.body())
    except Exception as e:  # never leak a stack trace to the client
        print(json.dumps({"level": "error", "route": rk, "error": type(e).__name__, "trace": traceback.format_exc()[-2000:]}))
        out = respond(500, {"error": "internal_error"})
    print(json.dumps({"level": "info", "route": rk, "status": out["statusCode"], "ms": int((time.time() - t0) * 1000)}))
    return out
