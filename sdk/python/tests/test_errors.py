"""Закрытые поля, заголовки лимита и ошибки API: без сети."""

from __future__ import annotations

import httpx
import pytest

import qaida
from qaida._errors import error_from_response, retry_after_seconds
from qaida._masked import MASKED, unmask
from qaida._ratelimit import RateLimit, rate_limit_from_headers


def test_masked_falsy_and_repr() -> None:
    assert not MASKED
    assert repr(MASKED) == "MASKED"
    assert str(MASKED) == "*****"
    assert unmask("*****") is MASKED
    assert unmask(5) == 5
    assert unmask(None) is None
    assert qaida.MASKED is MASKED


def test_rate_limit_parsed() -> None:
    headers = httpx.Headers({"RateLimit": '"parse-day";a=187;w=3600', "RateLimit-Policy": '"parse-day";q=200;w=86400'})
    assert rate_limit_from_headers(headers) == RateLimit(
        policy="parse-day", remaining=187, reset_s=3600, quota=200, window_s=86400
    )


def test_rate_limit_absent_is_none() -> None:
    assert rate_limit_from_headers(httpx.Headers({})) is None


@pytest.mark.parametrize(
    ("status", "cls"),
    [
        (401, qaida.AuthenticationError),
        (403, qaida.PermissionDeniedError),
        (404, qaida.NotFoundError),
        (422, qaida.InvalidRequestError),
        (429, qaida.RateLimitError),
        (503, qaida.ServiceUnavailableError),
        (500, qaida.InternalServerError),
        (502, qaida.InternalServerError),
        (418, qaida.APIStatusError),
    ],
)
def test_error_class_by_status(status: int, cls: type[qaida.APIStatusError]) -> None:
    error = error_from_response(status, httpx.Headers({}), b'{"detail": "boom"}')
    assert type(error) is cls
    assert isinstance(error, qaida.APIStatusError)
    assert isinstance(error, qaida.QaidaError)
    assert error.status_code == status
    assert error.detail == "boom"


def test_error_422_list_detail() -> None:
    body = b'{"detail": [{"type": "missing", "loc": ["query", "q"], "msg": "Field required"}]}'
    error = error_from_response(422, httpx.Headers({}), body)
    assert error.errors == [{"type": "missing", "loc": ["query", "q"], "msg": "Field required"}]
    assert "query.q: Field required" in str(error)


def test_error_non_json_body() -> None:
    error = error_from_response(502, httpx.Headers({}), b"<html>" + b"x" * 500)
    assert type(error) is qaida.InternalServerError
    assert error.detail is not None
    assert error.detail.startswith("<html>")
    assert len(error.detail) <= 200


def test_message_has_request_id() -> None:
    error = error_from_response(422, httpx.Headers({"X-Request-Id": "req-1"}), b'{"detail": "bad scope"}')
    assert error.request_id == "req-1"
    assert str(error) == "Qaida API 422: bad scope (request_id=req-1)"


def test_401_message_points_to_cabinet() -> None:
    error = error_from_response(401, httpx.Headers({}), b'{"detail": "Invalid or missing API key"}')
    assert "https://qaida.io/cabinet" in str(error)


def test_rate_limit_error_carries_retry_after_and_limit() -> None:
    headers = httpx.Headers(
        {"Retry-After": "120", "RateLimit": "parse-day;a=0;w=120", "RateLimit-Policy": "parse-day;q=200;w=86400"}
    )
    error = error_from_response(429, headers, b'{"detail": "Rate limit exceeded"}')
    assert isinstance(error, qaida.RateLimitError)
    assert error.retry_after == 120.0
    assert error.rate_limit is not None and error.rate_limit.remaining == 0


def test_retry_after_seconds() -> None:
    assert retry_after_seconds(httpx.Headers({"Retry-After": "3"})) == 3.0
    assert retry_after_seconds(httpx.Headers({})) is None


def test_retry_after_http_date_is_none() -> None:
    assert retry_after_seconds(httpx.Headers({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"})) is None


def test_error_headers_case_insensitive() -> None:
    error = error_from_response(429, httpx.Headers({"Retry-After": "120"}), b'{"detail": "x"}')
    assert error.headers.get("Retry-After") == "120"


def test_error_pickles() -> None:
    import pickle

    headers = httpx.Headers({"Retry-After": "7", "X-Request-Id": "req-5", "RateLimit": "parse-day;a=0;w=7"})
    error = error_from_response(429, headers, b'{"detail": "Rate limit exceeded"}')
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is qaida.RateLimitError and str(copy) == str(error)
    assert copy.retry_after == 7.0 and copy.request_id == "req-5" and copy.rate_limit == error.rate_limit
    assert copy.headers.get("retry-after") == "7"


def test_422_errors_keep_only_loc_msg_type() -> None:
    body = b'{"detail": [{"type": "string_too_long", "loc": ["query", "q"], "msg": "too long", "input": "secret"}]}'
    error = error_from_response(422, httpx.Headers({}), body)
    assert error.errors == [{"type": "string_too_long", "loc": ["query", "q"], "msg": "too long"}]
