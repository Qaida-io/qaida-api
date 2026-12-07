"""Python client for the Qaida Kazakhstan address API (https://qaida.io/docs)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from ._errors import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    InternalServerError,
    InvalidRequestError,
    NotFoundError,
    PermissionDeniedError,
    QaidaError,
    RateLimitError,
    ServiceUnavailableError,
)
from ._masked import MASKED, Masked
from ._ratelimit import RateLimit

try:
    __version__ = version("qaida")
except PackageNotFoundError:  # запуск из исходников без установки
    __version__ = "0"

__all__ = [
    "MASKED",
    "APIConnectionError",
    "APIStatusError",
    "APITimeoutError",
    "AuthenticationError",
    "InternalServerError",
    "InvalidRequestError",
    "Masked",
    "NotFoundError",
    "PermissionDeniedError",
    "QaidaError",
    "RateLimit",
    "RateLimitError",
    "ServiceUnavailableError",
    "__version__",
]
