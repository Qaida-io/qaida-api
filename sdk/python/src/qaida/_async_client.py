"""Асинхронный клиент Qaida API: те же методы, что у Qaida, через await."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable, Sequence
from types import TracebackType
from typing import Any

import httpx

from . import _base
from ._errors import InvalidRequestError, PermissionDeniedError, QaidaError, retry_after_seconds
from ._many import ManyRun, is_address_error
from ._models import BatchResponse, BatchResult, LookupResponse, NearbyResponse, ParseResponse, SuggestResponse
from ._ratelimit import RateLimit, rate_limit_from_headers
from ._routes import (
    ExcludeArg,
    IncludeArg,
    RequestSpec,
    build_batch,
    build_lookup,
    build_nearby,
    build_parse,
    build_suggest,
)
from ._types import ScopeLevel


class AsyncQaida:
    """Asynchronous client for the Qaida Kazakhstan address API; the same methods as ``Qaida``, awaited.

    ``api_key`` defaults to ``QAIDA_API_KEY``, ``base_url`` to ``QAIDA_API_BASE`` or ``https://api.qaida.io``.
    ``timeout`` is 10 seconds; with your own ``http_client`` its own timeout applies unless you pass one.
    429 and 503 answers are retried up to ``max_retries`` times after the pause the API asks for, unless that pause
    is longer than ``max_retry_wait`` seconds (the daily quota is over).
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: _base.Timeout | _base.NotGiven = _base.NOT_GIVEN,
        max_retries: int = 2,
        max_retry_wait: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        from . import __version__

        self._settings = _base.resolve_settings(api_key, base_url, timeout, max_retries, max_retry_wait)
        self._headers = _base.request_headers(self._settings, __version__)
        self._own_http = http_client is None
        self._http = (
            http_client if http_client is not None else httpx.AsyncClient(timeout=_base.own_client_timeout(timeout))
        )
        self._sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
        self.rate_limit: RateLimit | None = None
        """The limit reported by the last answer that had one."""
        self._batch_allowed: bool | None = None  # None — еще не знаем, есть ли у аккаунта право на пакеты

    def __repr__(self) -> str:
        return f"AsyncQaida(base_url={self._settings.base_url!r})"

    async def __aenter__(self) -> AsyncQaida:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the HTTP connections (only those this client opened itself)."""
        if self._own_http:
            await self._http.aclose()

    # --- транспорт ---

    async def _send(self, spec: RequestSpec) -> httpx.Response:
        settings = self._settings
        attempt = 0
        while True:
            started = time.monotonic()
            try:
                response = await self._http.request(
                    spec.method,
                    settings.base_url + spec.path,
                    params=spec.params or None,
                    json=spec.json,
                    headers=self._headers,
                    timeout=settings.timeout,
                )
            except httpx.TransportError as exc:
                delay = _base.delay_after_error(settings, spec.method, attempt, exc)
                if delay is None:
                    raise _base.connection_error(settings, exc) from exc
                _base.log_retry(spec.method, spec.path, type(exc).__name__, attempt, settings, delay)
            else:
                _base.log_response(spec.method, spec.path, response, time.monotonic() - started)
                self.rate_limit = rate_limit_from_headers(response.headers) or self.rate_limit
                if response.status_code < 400:
                    return response
                retry_after = retry_after_seconds(response.headers)
                delay = _base.delay_after_status(settings, spec.method, attempt, response.status_code, retry_after)
                if delay is None:
                    return response
                _base.log_retry(spec.method, spec.path, str(response.status_code), attempt, settings, delay)
            await self._sleep(delay)
            attempt += 1

    async def _call(self, spec: RequestSpec, model: Any) -> Any:
        return _base.to_model(await self._send(spec), model)

    # --- ручки ---

    async def parse(
        self,
        q: str,
        *,
        top_k: int | None = None,
        scope: str | None = None,
        scope_level: ScopeLevel | None = None,
        nationwide: bool = False,
        extended: bool | None = None,
        units: bool | None = None,
        include: IncludeArg = None,
        exclude: ExcludeArg = None,
    ) -> ParseResponse:
        """Standardize a free-form Kazakhstan address (Russian or Kazakh, typos and abbreviations are fine).

        ``scope`` limits the search to one region or city (name, 9-digit KATO or ``scope.uid`` of a previous answer);
        ``scope_level="region"`` / ``"city"`` says which of the two the name means (``scope`` is required);
        ``nationwide=True`` searches a street without a locality across the whole country (``/parse/extended``).
        ``include``: ``prices``, ``building_info``, ``apartment``, ``building_polygon``, ``region_polygon``,
        ``city_polygon``; ``exclude``: fields not needed in the answer.
        """
        spec = build_parse(
            q,
            top_k=top_k,
            scope=scope,
            scope_level=scope_level,
            nationwide=nationwide,
            extended=extended,
            units=units,
            include=include,
            exclude=exclude,
        )
        result: ParseResponse = await self._call(spec, ParseResponse)
        return result

    async def suggest(
        self,
        q: str,
        *,
        limit: int | None = None,
        scope: str | None = None,
        scope_level: ScopeLevel | None = None,
        nationwide: bool = False,
        compact: bool = False,
        extended: bool | None = None,
        units: bool | None = None,
    ) -> SuggestResponse:
        """Suggestions while the user types. ``compact=True`` gives a short label without the country and region."""
        spec = build_suggest(
            q,
            limit=limit,
            scope=scope,
            scope_level=scope_level,
            nationwide=nationwide,
            compact=compact,
            extended=extended,
            units=units,
        )
        result: SuggestResponse = await self._call(spec, SuggestResponse)
        return result

    async def lookup(self, code: str, *, include: IncludeArg = None, exclude: ExcludeArg = None) -> LookupResponse:
        """Address by new postcode (``Z05T9X8``), RCA (15 digits) or old postcode (4–6 digits), or the buildings of a
        residential complex by its name (``"ЖК Хан Тенгри"``): then ``matched_by == "complex"`` and ``complex`` is set.

        Raises ``NotFoundError`` when nothing has this code or name.
        """
        result: LookupResponse = await self._call(build_lookup(code, include=include, exclude=exclude), LookupResponse)
        return result

    async def nearby(
        self,
        lat: float,
        lon: float,
        *,
        limit: int | None = None,
        radius_m: float | None = None,
        include: IncludeArg = None,
        exclude: ExcludeArg = None,
    ) -> NearbyResponse:
        """Buildings around a point, the nearest first."""
        spec = build_nearby(lat, lon, limit=limit, radius_m=radius_m, include=include, exclude=exclude)
        result: NearbyResponse = await self._call(spec, NearbyResponse)
        return result

    async def parse_batch(
        self,
        addresses: Sequence[str],
        *,
        top_k: int | None = None,
        scope: str | None = None,
        include: IncludeArg = None,
        exclude: ExcludeArg = None,
        units: bool | None = None,
    ) -> BatchResponse:
        """Parse 1 to 100 addresses in one request (needs the batch right on the account).

        Each address is parsed like ``parse(..., extended=False)``. For longer lists use ``parse_many``.
        """
        spec = build_batch(addresses, top_k=top_k, scope=scope, include=include, exclude=exclude, units=units)
        result: BatchResponse = await self._call(spec, BatchResponse)
        return result

    async def parse_many(
        self,
        addresses: Iterable[str],
        *,
        chunk_size: int = 100,
        top_k: int | None = None,
        scope: str | None = None,
        include: IncludeArg = None,
        exclude: ExcludeArg = None,
        units: bool | None = None,
    ) -> BatchResult:
        """Parse any number of addresses: in batches of ``chunk_size`` through ``/parse/batch``.

        Returns one item per address, in order. An address that is empty or longer than 200 characters gets an
        ``InvalidRequestError`` without a request. Without the batch right (403) the addresses go one by one through
        ``parse(..., extended=False)``, so the answers are the same as in a batch. When the run cannot go on (bad key,
        the quota is over, the API is unreachable), the result has ``complete=False`` and ``error``; parsed items are
        kept and the rest carry that error.
        """
        run = ManyRun(addresses, chunk_size)
        for chunk in run.chunks():
            if self._batch_allowed is not False:
                try:
                    batch = [run.addresses[index] for index in chunk]
                    response = await self.parse_batch(
                        batch, top_k=top_k, scope=scope, include=include, exclude=exclude, units=units
                    )
                except PermissionDeniedError as exc:
                    if self._batch_allowed:  # право было и пропало — дальше не угадываем
                        run.stop(exc)
                        break
                    self._batch_allowed = False
                except QaidaError as exc:
                    run.stop(exc)
                    break
                else:
                    self._batch_allowed = True
                    run.add_batch(chunk, response)
                    continue
            for index in chunk:
                try:
                    single = await self.parse(
                        run.addresses[index],
                        top_k=1 if top_k is None else top_k,  # у /parse/batch по умолчанию один кандидат
                        scope=scope,
                        extended=False,
                        units=units,
                        include=include,
                        exclude=exclude,
                    )
                except InvalidRequestError as exc:
                    if not is_address_error(exc):  # плохой scope или include: дальше все адреса упадут так же
                        run.stop(exc)
                        break
                    run.fail(index, exc)
                except QaidaError as exc:
                    run.stop(exc)
                    break
                else:
                    run.add_single(index, single)
            if run.error is not None:
                break
        return run.result()
