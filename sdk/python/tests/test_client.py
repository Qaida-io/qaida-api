"""Синхронный клиент на httpx.MockTransport: заголовки, модели, повторы, ошибки, журнал. Без сети."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest

import qaida
from qaida import Qaida

Example = Callable[[str], dict[str, Any]]
Reply = httpx.Response | Exception


class Api:
    """Поддельный API: отдает ответы по очереди и запоминает запросы."""

    def __init__(self, *replies: Reply) -> None:
        self.replies: Iterator[Reply] = iter(replies)
        self.requests: list[httpx.Request] = []
        self.slept: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def client(self, **kwargs: Any) -> Qaida:
        transport = httpx.MockTransport(self)
        client = Qaida("test-key", base_url="https://api.test", http_client=httpx.Client(transport=transport), **kwargs)
        client._sleep = self.slept.append
        return client


def ok(body: dict[str, Any], **headers: str) -> httpx.Response:
    return httpx.Response(200, json=body, headers=headers)


def error(status: int, detail: Any = "boom", **headers: str) -> httpx.Response:
    return httpx.Response(status, json={"detail": detail}, headers=headers)


EMPTY = {"query": "абая 1", "results": [], "scope": None, "scope_conflict": None, "search": None}


def test_sends_key_user_agent_and_params() -> None:
    api = Api(ok(EMPTY))
    api.client().parse("абая 1", top_k=1, include=["prices"])
    request = api.requests[0]
    assert request.headers["X-Api-Key"] == "test-key"
    assert request.headers["User-Agent"] == f"qaida-python/{qaida.__version__}"
    assert request.url.path == "/parse"
    assert dict(request.url.params) == {"q": "абая 1", "top_k": "1", "include": "prices"}


def test_parse_returns_model_with_meta(example: Example) -> None:
    headers = {"X-Request-Id": "req-1", "RateLimit": "parse-day;a=9;w=60", "RateLimit-Policy": "parse-day;q=10;w=86400"}
    api = Api(ok(example("/parse"), **headers))
    client = api.client()
    r = client.parse("астана кабанбай батыра 11/5")
    assert isinstance(r, qaida.ParseResponse)
    assert r.best is not None and r.best.rca == 202100297954282
    assert r.request_id == "req-1"
    assert r.rate_limit == qaida.RateLimit(policy="parse-day", remaining=9, reset_s=60, quota=10, window_s=86400)
    assert client.rate_limit == r.rate_limit


def test_each_method_hits_its_path(example: Example) -> None:
    batch = {"count": 1, "items": [{"address": "a", "results": [], "scope_conflict": None}], "scope": None}
    api = Api(ok(example("/suggest")), ok(example("/lookup")), ok(example("/nearby")), ok(batch))
    client = api.client()
    assert isinstance(client.suggest("алматы абылай х", compact=True, nationwide=True), qaida.SuggestResponse)
    assert isinstance(client.lookup("Z05T9X8"), qaida.LookupResponse)
    assert isinstance(client.nearby(51.14, 71.41), qaida.NearbyResponse)
    assert isinstance(client.parse_batch(["a"], units=False), qaida.BatchResponse)
    assert [r.url.path for r in api.requests] == ["/suggest/compact/extended", "/lookup", "/nearby", "/parse/batch"]
    assert json.loads(api.requests[3].content) == {"addresses": ["a"], "units": False}


def test_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QAIDA_API_KEY", raising=False)
    with pytest.raises(qaida.QaidaError, match=r"https://qaida\.io/cabinet"):
        Qaida()


def test_key_and_base_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QAIDA_API_KEY", "env-key")
    monkeypatch.setenv("QAIDA_API_BASE", "https://stub.test/")
    api = Api(ok(EMPTY))
    Qaida(http_client=httpx.Client(transport=httpx.MockTransport(api))).parse("абая 1")
    assert str(api.requests[0].url).startswith("https://stub.test/parse?")
    assert api.requests[0].headers["X-Api-Key"] == "env-key"


def test_repr_hides_key() -> None:
    client = Api().client()
    assert "test-key" not in repr(client)
    assert repr(client) == "Qaida(base_url='https://api.test')"


def test_429_short_retry_after_is_retried() -> None:
    api = Api(error(429, **{"Retry-After": "1"}), ok(EMPTY))
    assert api.client().parse("абая 1").query == "абая 1"
    assert len(api.requests) == 2 and api.slept == [1.0]


def test_429_long_retry_after_raises_at_once() -> None:
    headers = {"Retry-After": "3600", "RateLimit": "parse-day;a=0;w=3600", "X-Request-Id": "req-2"}
    api = Api(error(429, "Rate limit exceeded", **headers))
    with pytest.raises(qaida.RateLimitError) as info:
        api.client().parse("абая 1")
    assert info.value.retry_after == 3600.0
    assert info.value.request_id == "req-2"
    assert info.value.rate_limit is not None and info.value.rate_limit.remaining == 0
    assert len(api.requests) == 1 and api.slept == []


def test_503_retried_until_success() -> None:
    api = Api(error(503, **{"Retry-After": "1"}), error(503, **{"Retry-After": "1"}), ok(EMPTY))
    api.client(max_retries=2).parse("абая 1")
    assert len(api.requests) == 3 and api.slept == [1.0, 1.0]


def test_503_gives_up_after_max_retries() -> None:
    api = Api(*[error(503, **{"Retry-After": "1"})] * 3)
    with pytest.raises(qaida.ServiceUnavailableError):
        api.client(max_retries=2).parse("абая 1")
    assert len(api.requests) == 3


def test_no_retry_when_max_retries_zero() -> None:
    api = Api(error(503, **{"Retry-After": "1"}))
    with pytest.raises(qaida.ServiceUnavailableError):
        api.client(max_retries=0).parse("абая 1")
    assert len(api.requests) == 1


def test_503_without_retry_after_uses_backoff() -> None:
    api = Api(error(503), ok(EMPTY))
    api.client().parse("абая 1")
    assert len(api.slept) == 1 and 0 < api.slept[0] <= 8.0


def test_422_not_retried() -> None:
    api = Api(error(422, [{"type": "missing", "loc": ["query", "q"], "msg": "Field required"}]))
    with pytest.raises(qaida.InvalidRequestError) as info:
        api.client().parse("абая 1")
    assert info.value.errors[0]["msg"] == "Field required"
    assert len(api.requests) == 1


def test_batch_post_not_retried_on_read_timeout() -> None:
    api = Api(httpx.ReadTimeout("timed out"))
    with pytest.raises(qaida.APITimeoutError):
        api.client().parse_batch(["a"])
    assert len(api.requests) == 1


def test_batch_post_retried_on_connect_error() -> None:
    batch = {"count": 1, "items": [{"address": "a", "results": [], "scope_conflict": None}], "scope": None}
    api = Api(httpx.ConnectError("refused"), ok(batch))
    assert len(api.client().parse_batch(["a"])) == 1
    assert len(api.requests) == 2


def test_get_retried_on_read_timeout() -> None:
    api = Api(httpx.ReadTimeout("timed out"), ok(EMPTY))
    api.client().parse("абая 1")
    assert len(api.requests) == 2


def test_connection_error_wrapped() -> None:
    api = Api(*[httpx.ConnectError("refused")] * 3)
    with pytest.raises(qaida.APIConnectionError) as info:
        api.client().parse("абая 1")
    assert not isinstance(info.value, qaida.APITimeoutError)
    assert "https://api.test" in str(info.value)
    assert len(api.requests) == 3


def test_non_json_success_body() -> None:
    api = Api(httpx.Response(200, text="<html>portal</html>"))
    with pytest.raises(qaida.QaidaError, match="not JSON"):
        api.client().parse("абая 1")


def test_log_has_no_query_or_key(caplog: pytest.LogCaptureFixture) -> None:
    api = Api(error(429, **{"Retry-After": "1"}), ok(EMPTY, **{"X-Request-Id": "req-3"}))
    with caplog.at_level(logging.DEBUG, logger="qaida"):
        api.client().parse("секретный адрес 7")
    text = caplog.text
    assert "GET /parse" in text and "200" in text and "req-3" in text and "retry" in text
    assert "секретный" not in text and "%D1%81" not in text and "test-key" not in text


def test_context_manager_closes_own_client_only() -> None:
    with Qaida("test-key") as own:
        pass
    assert own._http.is_closed
    external = httpx.Client()
    with Qaida("test-key", http_client=external):
        pass
    assert not external.is_closed
    external.close()
