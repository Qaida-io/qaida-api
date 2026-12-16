"""Ошибки библиотеки: сеть отдельно, ответы API — по коду."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import httpx

from ._ratelimit import RateLimit, rate_limit_from_headers

CABINET = "https://qaida.io/cabinet"


class QaidaError(Exception):
    """Base class for every error raised by this library."""


class APIConnectionError(QaidaError):
    """The API could not be reached (DNS, connection refused, TLS, broken connection)."""


class APITimeoutError(APIConnectionError):
    """The request timed out."""


class APIStatusError(QaidaError):
    """The API answered with an error status (4xx or 5xx)."""

    def __init__(
        self,
        status_code: int,
        detail: str | None,
        *,
        errors: list[dict[str, Any]] | None = None,
        request_id: str | None = None,
        rate_limit: RateLimit | None = None,
        retry_after: float | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.errors = errors or []
        self.request_id = request_id
        self.rate_limit = rate_limit
        self.retry_after = retry_after
        self.headers = httpx.Headers(headers or {})
        super().__init__(self._message())

    def __reduce__(self) -> tuple[Any, ...]:
        # Ошибка переживает pickle (ProcessPoolExecutor, сохраненный BatchResult) вместе с полями.
        state = {
            "errors": self.errors,
            "request_id": self.request_id,
            "rate_limit": self.rate_limit,
            "retry_after": self.retry_after,
            "headers": dict(self.headers.multi_items()),
        }
        return _restore, (type(self), self.status_code, self.detail, state)

    def _message(self) -> str:
        message = f"Qaida API {self.status_code}"
        if self.detail:
            message += f": {self.detail}"
        if self.request_id:
            message += f" (request_id={self.request_id})"
        return message


class AuthenticationError(APIStatusError):
    """401: no key, malformed key or revoked key."""

    def _message(self) -> str:
        return super()._message() + f"; check the API key (it is issued in the cabinet at {CABINET})"


class PermissionDeniedError(APIStatusError):
    """403: the account has no right for this endpoint (batch processing is enabled on request)."""


class NotFoundError(APIStatusError):
    """404: nothing matches the code or the residential complex name given to ``lookup``."""


class InvalidRequestError(APIStatusError):
    """422: a parameter is out of range, missing or not recognised (see ``errors``)."""


class RateLimitError(APIStatusError):
    """429: the limit is exhausted; ``retry_after`` says when to try again."""


class ServiceUnavailableError(APIStatusError):
    """503: the service is overloaded; retry after ``retry_after`` seconds."""


class InternalServerError(APIStatusError):
    """Other 5xx answers."""


_BY_STATUS: dict[int, type[APIStatusError]] = {
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    422: InvalidRequestError,
    429: RateLimitError,
    503: ServiceUnavailableError,
}


def retry_after_seconds(headers: Mapping[str, str]) -> float | None:
    """Whole seconds from ``Retry-After``; the HTTP-date form and garbage give None."""
    value = (headers.get("Retry-After") or "").strip()
    return float(value) if value.isdigit() else None


def _detail(body: bytes) -> tuple[str | None, list[dict[str, Any]]]:
    try:
        payload = json.loads(body)
    except ValueError:
        text = body.decode("utf-8", "replace").strip()
        return (text[:200] or None), []
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, list):
        # Только loc, msg и type: поле input у pydantic может нести сам адрес.
        errors = [
            {key: item[key] for key in ("type", "loc", "msg") if key in item}
            for item in detail
            if isinstance(item, dict)
        ]
        text = "; ".join(
            ".".join(str(part) for part in item.get("loc", [])) + ": " + str(item.get("msg", "")) for item in errors
        )
        return (text or None), errors
    return (str(detail) if detail is not None else None), []


def _restore(cls: type[APIStatusError], status: int, detail: str | None, state: dict[str, Any]) -> APIStatusError:
    return cls(status, detail, **state)


def error_from_response(status: int, headers: Mapping[str, str], body: bytes) -> APIStatusError:
    """The exception for an error answer; never fails on a body that is not JSON."""
    cls = _BY_STATUS.get(status) or (InternalServerError if status >= 500 else APIStatusError)
    detail, errors = _detail(body)
    return cls(
        status,
        detail,
        errors=errors,
        request_id=headers.get("X-Request-Id"),
        rate_limit=rate_limit_from_headers(headers),
        retry_after=retry_after_seconds(headers),
        headers=headers,
    )
