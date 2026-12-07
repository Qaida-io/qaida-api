"""AsyncQaida на httpx.MockTransport: те же сценарии, что у синхронного клиента, по одному на группу."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from fakes import EMPTY, AsyncApi, Example, error, ok
from test_parse_many import echo_batch, echo_parse

import qaida


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_async_parse_and_meta(example: Example) -> None:
    api = AsyncApi(ok(example("/parse"), **{"X-Request-Id": "req-1", "RateLimit": "parse-day;a=9;w=60"}))

    async def main() -> qaida.ParseResponse:
        async with api.async_client() as client:
            result: qaida.ParseResponse = await client.parse("астана кабанбай батыра 11/5", include=["prices"])
            assert client.rate_limit is not None and client.rate_limit.remaining == 9
            return result

    r = run(main())
    assert r.best is not None and r.best.rca == 202100297954282 and r.request_id == "req-1"
    assert api.requests[0].headers["X-Api-Key"] == "test-key"
    assert dict(api.requests[0].url.params) == {"q": "астана кабанбай батыра 11/5", "include": "prices"}


def test_async_methods_paths(example: Example) -> None:
    batch = {"count": 1, "items": [{"address": "a", "results": [], "scope_conflict": None}], "scope": None}
    api = AsyncApi(ok(example("/suggest")), ok(example("/lookup")), ok(example("/nearby")), ok(batch))

    async def main() -> None:
        client = api.async_client()
        assert isinstance(await client.suggest("абая", scope="алматы", scope_level="city"), qaida.SuggestResponse)
        assert isinstance(await client.lookup("Z05T9X8"), qaida.LookupResponse)
        assert isinstance(await client.nearby(51.14, 71.41, radius_m=100), qaida.NearbyResponse)
        assert isinstance(await client.parse_batch(["a"]), qaida.BatchResponse)
        await client.aclose()

    run(main())
    assert [r.url.path for r in api.requests] == ["/suggest/city", "/lookup", "/nearby", "/parse/batch"]


def test_async_429_short_retry() -> None:
    api = AsyncApi(error(429, **{"Retry-After": "1"}), ok(EMPTY))
    run(api.async_client().parse("абая 1"))
    assert len(api.requests) == 2 and api.slept == [1.0]


def test_async_429_long_raises() -> None:
    api = AsyncApi(error(429, **{"Retry-After": "3600"}))
    with pytest.raises(qaida.RateLimitError):
        run(api.async_client().parse("абая 1"))
    assert len(api.requests) == 1 and api.slept == []


def test_async_connection_error_wrapped() -> None:
    import httpx

    api = AsyncApi(*[httpx.ConnectError("refused")] * 3)
    with pytest.raises(qaida.APIConnectionError):
        run(api.async_client().parse("абая 1"))
    assert len(api.requests) == 3


def test_async_parse_many_chunks() -> None:
    addresses = [f"адрес {i}" for i in range(150)]
    api = AsyncApi(echo_batch, echo_batch)
    result = run(api.async_client().parse_many(addresses))
    assert result.complete is True and [item.address for item in result] == addresses
    assert [len(json.loads(r.content)["addresses"]) for r in api.requests] == [100, 50]


def test_async_parse_many_403_single() -> None:
    api = AsyncApi(error(403), echo_parse, error(422, [{"type": "x", "loc": ["query", "q"], "msg": "bad"}]))
    result = run(api.async_client().parse_many(["а 1", "б 2"], scope="алматы"))
    assert result.complete is True
    assert result.items[0].best is not None and isinstance(result.items[1].error, qaida.InvalidRequestError)
    assert api.requests[1].url.params["extended"] == "false"


def test_async_parse_many_quota_stop() -> None:
    api = AsyncApi(echo_batch, error(429, **{"Retry-After": "3600"}))
    result = run(api.async_client().parse_many([f"адрес {i}" for i in range(101)]))
    assert result.complete is False and isinstance(result.error, qaida.RateLimitError)
    assert result.items[-1].error is result.error


def test_async_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QAIDA_API_KEY", raising=False)
    with pytest.raises(qaida.QaidaError):
        qaida.AsyncQaida()


def test_async_repr_and_own_client_closed() -> None:
    async def main() -> qaida.AsyncQaida:
        async with qaida.AsyncQaida("test-key") as client:
            assert repr(client) == "AsyncQaida(base_url='https://api.qaida.io')"
        return client

    client = run(main())
    assert client._http.is_closed


def test_async_matches_sync_signatures() -> None:
    """Страж от расхождения: у AsyncQaida те же методы и аргументы, что у Qaida."""
    import inspect

    names = ["parse", "suggest", "lookup", "nearby", "parse_batch", "parse_many", "__init__"]
    for name in names:
        sync = inspect.signature(getattr(qaida.Qaida, name)).parameters
        async_ = inspect.signature(getattr(qaida.AsyncQaida, name)).parameters
        assert list(sync) == list(async_), name
        assert [p.default for p in sync.values()] == [p.default for p in async_.values()], name


def test_async_single_mode_request_level_422_stops_run() -> None:
    api = AsyncApi(error(403), error(422, [{"type": "x", "loc": ["query", "include"], "msg": "bad"}]))
    result = run(api.async_client().parse_many(["а 1", "б 2"], include=["prises"]))  # type: ignore[list-item]
    assert result.complete is False and len(api.requests) == 2
    assert api.requests[1].url.params["top_k"] == "1"
