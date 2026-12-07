"""Общее для синхронного и асинхронного клиента: настройки, заголовки, решение о повторе, разбор ответа."""

from __future__ import annotations

import logging
import os
import random
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import httpx

from ._errors import CABINET, APIConnectionError, APIStatusError, APITimeoutError, QaidaError, error_from_response
from ._ratelimit import RateLimit, rate_limit_from_headers

DEFAULT_BASE_URL = "https://api.qaida.io"
MAX_BACKOFF = 8.0

logger = logging.getLogger("qaida")
logger.addHandler(logging.NullHandler())  # библиотека не печатает сама: журнал настраивает приложение


class _Model(Protocol):
    @classmethod
    def from_raw(
        cls, raw: dict[str, Any], *, request_id: str | None = ..., rate_limit: RateLimit | None = ...
    ) -> Any: ...


M = TypeVar("M", bound=_Model)


DEFAULT_TIMEOUT = 10.0


class NotGiven:
    """Default of ``timeout``: 10 seconds, or the own timeout of an ``http_client`` you pass."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "NOT_GIVEN"

    def __bool__(self) -> bool:
        return False


NOT_GIVEN = NotGiven()
Timeout = float | httpx.Timeout | None


@dataclass(frozen=True, slots=True)
class Settings:
    api_key: str
    base_url: str
    timeout: Any  # на каждый запрос: заданный таймаут или httpx.USE_CLIENT_DEFAULT
    max_retries: int
    max_retry_wait: float


def resolve_settings(
    api_key: str | None,
    base_url: str | None,
    timeout: Timeout | NotGiven,
    max_retries: int,
    max_retry_wait: float,
) -> Settings:
    key = (api_key if api_key is not None else os.environ.get("QAIDA_API_KEY", "")).strip()
    if not key:
        raise QaidaError(
            f"No API key: pass api_key=... or set QAIDA_API_KEY. Get a personal key in the cabinet at {CABINET}"
        )
    if max_retries < 0:
        raise ValueError("max_retries must be 0 or more")
    base = (base_url or os.environ.get("QAIDA_API_BASE") or DEFAULT_BASE_URL).rstrip("/")
    per_request = httpx.USE_CLIENT_DEFAULT if isinstance(timeout, NotGiven) else timeout
    return Settings(key, base, per_request, max_retries, max_retry_wait)


def own_client_timeout(timeout: Timeout | NotGiven) -> Timeout:
    """Timeout for an HTTP client the library opens itself."""
    return DEFAULT_TIMEOUT if isinstance(timeout, NotGiven) else timeout


def request_headers(settings: Settings, version: str) -> dict[str, str]:
    return {"X-Api-Key": settings.api_key, "User-Agent": f"qaida-python/{version}", "Accept": "application/json"}


def backoff(attempt: int) -> float:
    """0.5 · 2ⁿ seconds with jitter, at most 8."""
    return float(min(MAX_BACKOFF, 0.5 * 2**attempt) * random.uniform(0.5, 1.0))


def delay_after_status(
    settings: Settings, method: str, attempt: int, status: int, retry_after: float | None
) -> float | None:
    """Pause before the next attempt after an error status, or None for no retry."""
    if attempt >= settings.max_retries:
        return None
    if status in (429, 503):  # запрос не обработан: повтор безопасен и для POST
        if retry_after is None:
            return backoff(attempt)
        return retry_after if retry_after <= settings.max_retry_wait else None
    if status in (502, 504) and method == "GET":
        return backoff(attempt)
    return None


def delay_after_error(settings: Settings, method: str, attempt: int, exc: httpx.TransportError) -> float | None:
    """Pause before the next attempt after a network error, or None for no retry.

    A POST is retried only when the request surely did not reach the server, so the quota is not spent twice.
    """
    if attempt >= settings.max_retries:
        return None
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return backoff(attempt)
    if method == "GET" and isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)):
        return backoff(attempt)
    return None


def connection_error(settings: Settings, exc: httpx.TransportError) -> APIConnectionError:
    cls = APITimeoutError if isinstance(exc, httpx.TimeoutException) else APIConnectionError
    return cls(f"Qaida API is unreachable ({settings.base_url}): {type(exc).__name__}: {exc}")


def to_model(response: httpx.Response, model: type[M]) -> Any:
    """The model for a successful answer; an APIStatusError for an error status."""
    if response.status_code >= 400:
        raise error_from_response(response.status_code, response.headers, response.content)
    request_id = response.headers.get("X-Request-Id")
    try:
        body = response.json()
    except ValueError:
        raise APIStatusError(
            response.status_code, "the answer is not JSON", request_id=request_id, headers=response.headers
        ) from None
    return model.from_raw(body, request_id=request_id, rate_limit=rate_limit_from_headers(response.headers))


def log_response(method: str, path: str, response: httpx.Response, elapsed: float) -> None:
    # Только метод, путь, код и время: ни ключа, ни адреса, ни строки запроса.
    logger.debug(
        "%s %s -> %s in %.0f ms (request_id=%s)",
        method,
        path,
        response.status_code,
        elapsed * 1000,
        response.headers.get("X-Request-Id"),
    )


def log_retry(method: str, path: str, reason: str, attempt: int, settings: Settings, delay: float) -> None:
    logger.warning("%s %s -> %s, retry %d/%d in %.1f s", method, path, reason, attempt + 1, settings.max_retries, delay)
