"""Выбор ручки и сборка параметров запроса: без сети."""

from __future__ import annotations

import pytest

from qaida._routes import (
    RequestSpec,
    build_batch,
    build_lookup,
    build_nearby,
    build_parse,
    build_suggest,
)


@pytest.mark.parametrize(
    ("kwargs", "path"),
    [
        ({}, "/parse"),
        ({"scope": "алматы", "scope_level": "region"}, "/parse/region"),
        ({"scope": "алматы", "scope_level": "city"}, "/parse/city"),
        ({"nationwide": True}, "/parse/extended"),
    ],
)
def test_parse_path(kwargs: dict[str, object], path: str) -> None:
    assert build_parse("абая 10", **kwargs).path == path  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("kwargs", "path"),
    [
        ({}, "/suggest"),
        ({"compact": True}, "/suggest/compact"),
        ({"nationwide": True}, "/suggest/extended"),
        ({"compact": True, "nationwide": True}, "/suggest/compact/extended"),
        ({"scope": "алматы", "scope_level": "region"}, "/suggest/region"),
        ({"scope": "алматы", "scope_level": "city"}, "/suggest/city"),
    ],
)
def test_suggest_path(kwargs: dict[str, object], path: str) -> None:
    assert build_suggest("абая", **kwargs).path == path  # type: ignore[arg-type]


def test_none_is_not_sent_and_values_are_encoded() -> None:
    spec = build_parse("абая 10", top_k=2, extended=False, units=True, include=["prices", "building_info"])
    assert spec == RequestSpec(
        method="GET",
        path="/parse",
        params={"q": "абая 10", "top_k": "2", "extended": "false", "units": "true", "include": "prices,building_info"},
        json=None,
    )


def test_include_string_is_accepted() -> None:
    assert build_lookup("Z05T9X8", exclude="rca,rco").params == {"q": "Z05T9X8", "exclude": "rca,rco"}


def test_nearby_params() -> None:
    spec = build_nearby(51.14, 71.41, limit=20, radius_m=250.0, include=["building_info"])
    assert spec.path == "/nearby"
    assert spec.params == {
        "lat": "51.14",
        "lon": "71.41",
        "limit": "20",
        "radius_m": "250.0",
        "include": "building_info",
    }


def test_batch_body() -> None:
    spec = build_batch(["алматы достык 89", "астана ташенова 5"], include="prices,building_info", units=False)
    assert spec.method == "POST" and spec.path == "/parse/batch" and spec.params == {}
    assert spec.json == {
        "addresses": ["алматы достык 89", "астана ташенова 5"],
        "include": ["prices", "building_info"],
        "units": False,
    }


@pytest.mark.parametrize(
    ("builder", "kwargs", "message"),
    [
        (build_parse, {"scope_level": "city"}, "scope_level needs scope"),
        (build_parse, {"scope": "абай", "scope_level": "city", "nationwide": True}, "do not combine"),
        (build_parse, {"scope_level": "district", "scope": "абай"}, "scope_level"),
        (build_parse, {"nationwide": True, "extended": False}, "extended"),
        (build_parse, {"scope": "абай", "scope_level": "region", "units": True}, "units"),
        (build_suggest, {"scope": "абай", "scope_level": "city", "compact": True}, "do not combine"),
        (build_suggest, {"scope": "абай", "scope_level": "city", "units": False}, "units"),
        (build_suggest, {"nationwide": True, "extended": True}, "extended"),
    ],
)
def test_bad_combinations_raise_before_request(builder: object, kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        builder("абая", **kwargs)  # type: ignore[operator]


@pytest.mark.parametrize("count", [0, 101])
def test_batch_size_is_checked(count: int) -> None:
    with pytest.raises(ValueError, match="1 to 100"):
        build_batch(["абая 1"] * count)
