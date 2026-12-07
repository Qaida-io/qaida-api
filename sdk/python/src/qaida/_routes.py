"""Какую ручку звать и с какими параметрами; без сети. Таблица ROUTES сверяется тестом с описанием API."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from ._types import Exclude, Include, ScopeLevel

_PARSE = frozenset({"q", "top_k", "scope", "include", "exclude"})
_SUGGEST_LEVEL = frozenset({"q", "scope", "limit"})

ROUTES: dict[str, frozenset[str]] = {
    "/parse": _PARSE | {"extended", "units"},
    "/parse/region": _PARSE,
    "/parse/city": _PARSE,
    "/parse/extended": _PARSE,
    "/parse/batch": frozenset({"addresses", "top_k", "scope", "include", "exclude", "units"}),
    "/suggest": _SUGGEST_LEVEL | {"extended", "units"},
    "/suggest/compact": _SUGGEST_LEVEL | {"extended", "units"},
    "/suggest/region": _SUGGEST_LEVEL,
    "/suggest/city": _SUGGEST_LEVEL,
    "/suggest/extended": _SUGGEST_LEVEL,
    "/suggest/compact/extended": _SUGGEST_LEVEL,
    "/lookup": frozenset({"q", "include", "exclude"}),
    "/nearby": frozenset({"lat", "lon", "limit", "radius_m", "include", "exclude"}),
}

MAX_BATCH = 100

IncludeArg = Sequence[Include] | str | None
ExcludeArg = Sequence[Exclude] | str | None


@dataclass(frozen=True, slots=True)
class RequestSpec:
    method: str
    path: str
    params: dict[str, str] = field(default_factory=dict)
    json: dict[str, Any] | None = None


def _names(value: Sequence[str] | str) -> list[str]:
    """['prices', 'building_info'] or 'prices,building_info' → ['prices', 'building_info']."""
    items = value.split(",") if isinstance(value, str) else list(value)
    return [item.strip() for item in items if item.strip()]


def _encode(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple, set, frozenset)):
        return ",".join(_names(list(value)))
    return str(value)


def _checked(path: str, given: dict[str, Any]) -> dict[str, Any]:
    """Drop unset values; a value the endpoint does not take is an error, not something to drop silently."""
    unsupported = sorted(name for name, value in given.items() if value is not None and name not in ROUTES[path])
    if unsupported:
        raise ValueError(f"{', '.join(unsupported)} is not accepted by {path}")
    return {name: value for name, value in given.items() if value is not None}


def _level(scope: str | None, scope_level: ScopeLevel, nationwide: bool) -> str:
    if scope_level not in ("region", "city"):
        raise ValueError(f"scope_level must be 'region' or 'city', not {scope_level!r}")
    if not scope:
        raise ValueError("scope_level needs scope: the region or city to search in")
    if nationwide:
        raise ValueError("scope_level and nationwide do not combine")
    return scope_level


def build_parse(
    q: str,
    *,
    top_k: int | None = None,
    scope: str | None = None,
    scope_level: ScopeLevel | None = None,
    nationwide: bool = False,
    extended: bool | None = None,
    units: bool | None = None,
    include: IncludeArg = None,
    exclude: ExcludeArg = None,
) -> RequestSpec:
    if scope_level is not None:
        path = f"/parse/{_level(scope, scope_level, nationwide)}"
    else:
        path = "/parse/extended" if nationwide else "/parse"
    given = {"q": q, "top_k": top_k, "scope": scope, "extended": extended, "units": units}
    params = _checked(path, given | {"include": include, "exclude": exclude})
    return RequestSpec("GET", path, {name: _encode(value) for name, value in params.items()})


def build_suggest(
    q: str,
    *,
    limit: int | None = None,
    scope: str | None = None,
    scope_level: ScopeLevel | None = None,
    nationwide: bool = False,
    compact: bool = False,
    extended: bool | None = None,
    units: bool | None = None,
) -> RequestSpec:
    if scope_level is not None:
        level = _level(scope, scope_level, nationwide)
        if compact:
            raise ValueError("compact and scope_level do not combine: the API has no compact level endpoint")
        path = f"/suggest/{level}"
    else:
        path = "/suggest" + ("/compact" if compact else "") + ("/extended" if nationwide else "")
    params = _checked(path, {"q": q, "limit": limit, "scope": scope, "extended": extended, "units": units})
    return RequestSpec("GET", path, {name: _encode(value) for name, value in params.items()})


def build_lookup(code: str, *, include: IncludeArg = None, exclude: ExcludeArg = None) -> RequestSpec:
    params = _checked("/lookup", {"q": code, "include": include, "exclude": exclude})
    return RequestSpec("GET", "/lookup", {name: _encode(value) for name, value in params.items()})


def build_nearby(
    lat: float,
    lon: float,
    *,
    limit: int | None = None,
    radius_m: float | None = None,
    include: IncludeArg = None,
    exclude: ExcludeArg = None,
) -> RequestSpec:
    given = {"lat": lat, "lon": lon, "limit": limit, "radius_m": radius_m, "include": include, "exclude": exclude}
    params = _checked("/nearby", given)
    return RequestSpec("GET", "/nearby", {name: _encode(value) for name, value in params.items()})


def build_batch(
    addresses: Sequence[str],
    *,
    top_k: int | None = None,
    scope: str | None = None,
    include: IncludeArg = None,
    exclude: ExcludeArg = None,
    units: bool | None = None,
) -> RequestSpec:
    if isinstance(addresses, str):
        raise TypeError("addresses must be a list of strings, not one string")
    addresses = list(addresses)
    if not 1 <= len(addresses) <= MAX_BATCH:
        raise ValueError(f"parse_batch takes 1 to {MAX_BATCH} addresses, got {len(addresses)}; use parse_many")
    body = _checked("/parse/batch", {"addresses": addresses, "top_k": top_k, "scope": scope, "units": units})
    for name, value in (("include", include), ("exclude", exclude)):
        if value is not None:
            body[name] = _names(value)
    return RequestSpec("POST", "/parse/batch", {}, body)
