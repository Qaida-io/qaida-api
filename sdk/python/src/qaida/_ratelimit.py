"""Остаток нормы из заголовков RateLimit / RateLimit-Policy (draft-ietf-httpapi-ratelimit-headers-12)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RateLimit:
    """The narrowest limit that applied to the request.

    ``remaining`` requests are left; the counter resets in ``reset_s`` seconds; ``quota`` per ``window_s`` seconds.
    """

    policy: str
    remaining: int | None
    reset_s: int | None
    quota: int | None
    window_s: int | None


def _items(value: str | None) -> dict[str, dict[str, str]]:
    """'parse-day;a=187;w=3600' → {'parse-day': {'a': '187', 'w': '3600'}} (RFC 9651 list of items)."""
    items: dict[str, dict[str, str]] = {}
    for item in (value or "").split(","):
        name, *params = [part.strip() for part in item.split(";")]
        if not name:
            continue
        pairs = (param.split("=", 1) for param in params if "=" in param)
        items[name.strip('"')] = {key.strip(): raw.strip().strip('"') for key, raw in pairs}
    return items


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def rate_limit_from_headers(headers: Mapping[str, str]) -> RateLimit | None:
    """No ``RateLimit`` header (no daily limit or package on the account) → None."""
    states = _items(headers.get("RateLimit"))
    if not states:
        return None
    policies = _items(headers.get("RateLimit-Policy"))
    name, state = next(iter(states.items()))
    policy = policies.get(name, {})
    return RateLimit(
        policy=name,
        remaining=_int(state.get("a")),
        reset_s=_int(state.get("w")),
        quota=_int(policy.get("q")),
        window_s=_int(policy.get("w")),
    )
