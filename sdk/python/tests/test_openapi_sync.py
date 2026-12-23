"""Таблица ручек библиотеки совпадает с описанием API: новая ручка, параметр или значение не потеряются."""

from __future__ import annotations

import inspect
from typing import Any, get_args

from qaida._routes import ROUTES, build_batch, build_lookup, build_nearby, build_parse, build_suggest
from qaida._types import Exclude, Include, ScopeLevel

# Ручки описания, которых в библиотеке пока нет.
NOT_IN_LIBRARY = {"/report"}


def _operations(spec: dict[str, Any]) -> dict[str, set[str]]:
    operations: dict[str, set[str]] = {}
    for path, item in spec["paths"].items():
        if path.startswith("/demo"):
            continue
        if "get" in item:
            operations[path] = {p["name"] for p in item["get"].get("parameters", [])}
        else:
            body = item["post"]["requestBody"]["content"]["application/json"]["schema"]
            name = body["$ref"].split("/")[-1]
            operations[path] = set(spec["components"]["schemas"][name]["properties"])
    return operations


def test_paths_and_parameters_match_openapi(spec: dict[str, Any]) -> None:
    operations = _operations(spec)
    assert set(ROUTES) == set(operations) - NOT_IN_LIBRARY
    for path in ROUTES:
        names = operations[path]
        assert ROUTES[path] == names, path


def test_include_exclude_values_match_openapi(spec: dict[str, Any]) -> None:
    parameters = {p["name"]: p for p in spec["paths"]["/parse"]["get"]["parameters"]}
    assert set(get_args(Include)) == set(parameters["include"]["schema"]["items"]["enum"])
    assert set(get_args(Exclude)) == set(parameters["exclude"]["schema"]["items"]["enum"])
    assert {f"/parse/{level}" for level in get_args(ScopeLevel)} <= set(spec["paths"])


def test_builders_accept_every_parameter(spec: dict[str, Any]) -> None:
    operations = _operations(spec)

    def accepted(builder: Any) -> set[str]:
        return set(inspect.signature(builder).parameters)

    for path, names in operations.items():
        if path.startswith("/parse/batch"):
            assert names <= accepted(build_batch)
        elif path.startswith("/parse"):
            assert names <= accepted(build_parse), path
        elif path.startswith("/suggest"):
            assert names <= accepted(build_suggest), path
        elif path == "/lookup":
            assert names - {"q"} <= accepted(build_lookup) and "code" in accepted(build_lookup)
        elif path == "/nearby":
            assert names <= accepted(build_nearby)


def test_complex_matches_openapi(spec: dict[str, Any]) -> None:
    """Поля Complex — свойства ComplexInfo, а LookupResponse описания знает поле complex."""
    import dataclasses

    from qaida import Complex

    schemas = spec["components"]["schemas"]
    assert "complex" in schemas["LookupResponse"]["properties"]
    assert {f.name for f in dataclasses.fields(Complex)} - {"raw"} == set(schemas["ComplexInfo"]["properties"])
