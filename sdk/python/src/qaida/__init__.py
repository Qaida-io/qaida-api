"""Python client for the Qaida Kazakhstan address API (https://qaida.io/docs)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from ._async_client import AsyncQaida
from ._client import Qaida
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
from ._models import (
    Address,
    AdminUnit,
    Apartment,
    BatchItem,
    BatchResponse,
    BatchResult,
    Building,
    Complex,
    Correction,
    GeoObject,
    LookupResponse,
    Market,
    Match,
    NearbyAddress,
    NearbyResponse,
    Node,
    ParseResponse,
    Scope,
    Suggestion,
    SuggestResponse,
)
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
    "Address",
    "AdminUnit",
    "Apartment",
    "AsyncQaida",
    "AuthenticationError",
    "BatchItem",
    "BatchResponse",
    "BatchResult",
    "Building",
    "Complex",
    "Correction",
    "GeoObject",
    "InternalServerError",
    "InvalidRequestError",
    "LookupResponse",
    "Market",
    "Masked",
    "Match",
    "NearbyAddress",
    "NearbyResponse",
    "Node",
    "NotFoundError",
    "ParseResponse",
    "PermissionDeniedError",
    "Qaida",
    "QaidaError",
    "RateLimit",
    "RateLimitError",
    "Scope",
    "ServiceUnavailableError",
    "SuggestResponse",
    "Suggestion",
    "__version__",
]
