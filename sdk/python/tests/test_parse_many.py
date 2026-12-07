"""parse_many: пачки, порядок, поштучный режим без права на пакеты, остановка на норме. Без сети."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fakes import Api, error, ok

import qaida


def result_for(address: str) -> dict[str, Any]:
    return {"full_path_rus": address, "point": [71.4, 51.1], "hierarchy": []}


def echo_batch(request: httpx.Request) -> httpx.Response:
    """Пакетный ответ: на каждый адрес один результат с full_path_rus = адресу."""
    addresses = json.loads(request.content)["addresses"]
    items = [{"address": a, "results": [result_for(a)], "scope_conflict": None} for a in addresses]
    return ok({"count": len(items), "items": items, "scope": None})


def echo_parse(request: httpx.Request) -> httpx.Response:
    q = request.url.params["q"]
    return ok({"query": q, "results": [result_for(q)], "scope": None, "scope_conflict": None, "search": None})


def sent(api: Api) -> list[list[str]]:
    return [json.loads(r.content)["addresses"] for r in api.requests if r.url.path == "/parse/batch"]


def test_chunks_keep_order() -> None:
    addresses = [f"адрес {i}" for i in range(250)]
    api = Api(echo_batch, echo_batch, echo_batch)
    result = api.client().parse_many(addresses)
    assert isinstance(result, qaida.BatchResult)
    assert result.complete is True and result.error is None
    assert [len(chunk) for chunk in sent(api)] == [100, 100, 50]
    assert [item.address for item in result] == addresses
    assert [item.best.full_path_ru for item in result if item.best] == addresses


def test_invalid_addresses_marked_without_request() -> None:
    api = Api(echo_batch)
    result = api.client().parse_many(["", "х" * 201, "алматы абая 1", "   "])
    assert sent(api) == [["алматы абая 1"]]
    empty, too_long, good, blank = result
    assert isinstance(empty.error, qaida.InvalidRequestError)
    assert isinstance(too_long.error, qaida.InvalidRequestError)
    assert isinstance(blank.error, qaida.InvalidRequestError)
    assert good.error is None and good.best is not None
    assert result.complete is True


def test_403_switches_to_single_parse() -> None:
    api = Api(error(403, "Batch access is not enabled"), echo_parse, echo_parse, echo_parse)
    client = api.client()
    result = client.parse_many(["а 1", "б 2"], top_k=1, scope="алматы", units=False, include=["prices"])
    assert result.complete is True
    assert [item.best.full_path_ru for item in result if item.best] == ["а 1", "б 2"]
    single = api.requests[1]
    assert single.url.path == "/parse"
    assert dict(single.url.params) == {
        "q": "а 1",
        "top_k": "1",
        "scope": "алматы",
        "extended": "false",
        "units": "false",
        "include": "prices",
    }
    client.parse_many(["в 3"])  # режим запомнен: сразу поштучно
    assert [r.url.path for r in api.requests] == ["/parse/batch", "/parse", "/parse", "/parse"]


Q_PROBLEM = [{"type": "string_too_long", "loc": ["query", "q"], "msg": "String should have at most 200 characters"}]


def test_single_mode_422_is_item_error() -> None:
    api = Api(error(403), echo_parse, error(422, Q_PROBLEM), echo_parse)
    result = api.client().parse_many(["а 1", "б 2", "в 3"])
    assert result.complete is True
    assert result.items[0].error is None and result.items[2].error is None
    assert isinstance(result.items[1].error, qaida.InvalidRequestError)


def test_quota_stop_keeps_done_items() -> None:
    addresses = [f"адрес {i}" for i in range(150)]
    api = Api(echo_batch, error(429, "Rate limit exceeded", **{"Retry-After": "3600"}))
    result = api.client().parse_many(addresses)
    assert result.complete is False
    assert isinstance(result.error, qaida.RateLimitError)
    assert all(item.error is None and item.best is not None for item in result.items[:100])
    assert all(item.error is result.error and item.best is None for item in result.items[100:])
    assert result.raw["items"][120]["error"] == str(result.error)


def test_401_stops_run() -> None:
    api = Api(error(401, "Invalid or missing API key"))
    result = api.client().parse_many(["а 1", "б 2"])
    assert result.complete is False
    assert isinstance(result.error, qaida.AuthenticationError)
    assert all(item.error is result.error for item in result)


def test_generator_and_empty_input() -> None:
    api = Api(echo_batch)
    client = api.client()
    result = client.parse_many(a for a in ["а 1", "б 2"])
    assert [item.address for item in result] == ["а 1", "б 2"]
    empty = client.parse_many([])
    assert empty.items == [] and empty.complete is True and len(api.requests) == 1


@pytest.mark.parametrize("size", [0, 101])
def test_chunk_size_out_of_range(size: int) -> None:
    with pytest.raises(ValueError, match="chunk_size"):
        Api().client().parse_many(["а 1"], chunk_size=size)


def test_scope_and_meta_from_responses() -> None:
    scope = {"uid": 1, "kato": 750000000, "name_ru": "Алматы", "name_kz": "Алматы", "matched_by": "name"}

    def batch(request: httpx.Request) -> httpx.Response:
        response = echo_batch(request)
        body = response.json() | {"scope": scope}
        return ok(body, **{"X-Request-Id": "req-7", "RateLimit": "parse-day;a=3;w=60"})

    reply: Callable[[httpx.Request], httpx.Response] = batch
    result = Api(reply).client().parse_many(["а 1"], scope="алматы")
    assert result.scope is not None and result.scope.kato == 750000000
    assert result.request_id == "req-7"
    assert result.rate_limit is not None and result.rate_limit.remaining == 3


def test_single_mode_defaults_to_one_candidate() -> None:
    api = Api(error(403), echo_parse)
    api.client().parse_many(["а 1"])
    assert api.requests[1].url.params["top_k"] == "1"  # как у /parse/batch, где по умолчанию один кандидат


def test_single_mode_request_level_422_stops_run() -> None:
    scope_problem = [{"type": "value_error", "loc": ["query", "scope"], "msg": "unknown scope"}]
    api = Api(error(403), error(422, scope_problem))
    result = api.client().parse_many(["а 1", "б 2", "в 3"], scope="нигде")
    assert result.complete is False and isinstance(result.error, qaida.InvalidRequestError)
    assert all(item.error is result.error for item in result)
    assert len(api.requests) == 2


def test_string_instead_of_list_is_rejected() -> None:
    client = Api().client()
    with pytest.raises(TypeError, match="list"):
        client.parse_many("алматы абая 1")
    with pytest.raises(TypeError, match="list"):
        client.parse_batch("алматы абая 1")


def test_batch_result_pickles() -> None:
    import pickle

    api = Api(echo_batch, error(429, "Rate limit exceeded", **{"Retry-After": "3600"}))
    result = api.client().parse_many([f"адрес {i}" for i in range(101)])
    copy = pickle.loads(pickle.dumps(result))
    assert copy.complete is False and isinstance(copy.error, qaida.RateLimitError)
    assert copy.error.retry_after == 3600.0 and copy.items[0].best is not None
