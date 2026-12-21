"""Cognito identity. The HTTP API JWT authorizer validates the token; the Lambda reads the claims it forwards.

`USER#<sub> / META` is created on the first authenticated call (`createdAt`); the alias is `rescuer-` + the first six
hex characters of sha256(sub), so no e-mail or name is ever stored next to a campaign or a ledger entry.
"""
import datetime as _dt
from typing import Optional

from common import ApiError, DEMO_MODE, now_iso, parse_iso, sha256
from store import table


def claims(event: dict) -> Optional[dict]:
    try:
        c = event["requestContext"]["authorizer"]["jwt"]["claims"]
    except (KeyError, TypeError):
        return None
    return c if c and c.get("sub") else None


def groups(c: dict) -> list:
    g = c.get("cognito:groups") or []
    if isinstance(g, str):  # the authorizer forwards the list as "[admin other]"
        g = [x for x in g.strip("[]").replace(",", " ").split() if x]
    return list(g)


def alias_for(sub: str) -> str:
    return "rescuer-" + sha256(sub)[:6]


def require_user(event: dict) -> dict:
    """Returns the USER item (created if missing) with the claims attached under `claims`."""
    c = claims(event)
    if not c:
        raise ApiError(401, "unauthorized", "a Cognito ID token is required")
    sub = c["sub"]
    t = table()
    item = t.get("USER#" + sub, "META")
    if item is None:
        item = {"PK": "USER#" + sub, "SK": "META", "entity": "USER", "sub": sub, "alias": alias_for(sub), "createdAt": now_iso()}
        t.put(item)
    item["claims"] = c
    return item


def has_group(user: dict, group: str) -> bool:
    return group in groups(user.get("claims") or {})


def require_group(event: dict, group: str) -> dict:
    """USER item of a caller who belongs to the Cognito group (`cognito:groups` claim of the ID token)."""
    user = require_user(event)
    if not has_group(user, group):
        raise ApiError(403, "forbidden", "%s group required" % group)
    return user


def require_admin(event: dict) -> dict:
    return require_group(event, "admin")


def account_age_days(user: dict) -> int:
    if DEMO_MODE and user.get("accountAgeOverrideDays") is not None:
        return int(user["accountAgeOverrideDays"])
    created = parse_iso(user["createdAt"])
    return max(0, (_dt.datetime.now(_dt.timezone.utc) - created).days)
