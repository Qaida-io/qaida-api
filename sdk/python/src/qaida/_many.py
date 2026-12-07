"""parse_many без сети: проверка адресов, разбивка на пачки, сборка итога. Общее для обоих клиентов."""

from __future__ import annotations

from collections.abc import Iterable

from ._errors import InvalidRequestError, QaidaError
from ._models import BatchItem, BatchResponse, BatchResult, ParseResponse, Scope
from ._ratelimit import RateLimit
from ._routes import MAX_BATCH

MAX_ADDRESS = 200


def is_address_error(error: InvalidRequestError) -> bool:
    """A 422 about the address itself (every problem is in ``q``), not about the request."""
    return bool(error.errors) and all(list(item.get("loc") or [])[-1:] == ["q"] for item in error.errors)


class ManyRun:
    """One ``parse_many`` run: an item slot per input address, filled by batches or by single ``/parse`` calls."""

    def __init__(self, addresses: Iterable[str], chunk_size: int) -> None:
        if isinstance(addresses, str):
            raise TypeError("addresses must be a list of strings, not one string")
        if not 1 <= chunk_size <= MAX_BATCH:
            raise ValueError(f"chunk_size must be 1 to {MAX_BATCH}, got {chunk_size}")
        self.addresses = list(addresses)
        self.chunk_size = chunk_size
        self.items: list[BatchItem | None] = [None] * len(self.addresses)
        self.error: QaidaError | None = None
        self.scope: Scope | None = None
        self.request_id: str | None = None
        self.rate_limit: RateLimit | None = None
        for index, address in enumerate(self.addresses):
            if not isinstance(address, str) or not address.strip() or len(address) > MAX_ADDRESS:
                # Иначе 422 на одном адресе уронил бы всю пачку.
                problem = InvalidRequestError(422, f"an address must be 1 to {MAX_ADDRESS} characters")
                self.items[index] = BatchItem.failed(str(address), problem)

    def chunks(self) -> list[list[int]]:
        pending = [index for index, item in enumerate(self.items) if item is None]
        return [pending[start : start + self.chunk_size] for start in range(0, len(pending), self.chunk_size)]

    def _meta(self, scope: Scope | None, request_id: str | None, rate_limit: RateLimit | None) -> None:
        self.scope = self.scope or scope
        self.request_id = request_id or self.request_id
        self.rate_limit = rate_limit or self.rate_limit

    def add_batch(self, chunk: list[int], response: BatchResponse) -> None:
        self._meta(response.scope, response.request_id, response.rate_limit)
        for position, index in enumerate(chunk):
            if position < len(response.items):
                self.items[index] = response.items[position]
            else:
                missing = QaidaError("the batch answer has no item for this address")
                self.items[index] = BatchItem.failed(self.addresses[index], missing)

    def add_single(self, index: int, response: ParseResponse) -> None:
        self._meta(response.scope, response.request_id, response.rate_limit)
        address = self.addresses[index]
        raw = {
            "address": address,
            "results": response.raw.get("results", []),
            "scope_conflict": response.scope_conflict,
        }
        self.items[index] = BatchItem(address, list(response.results), response.scope_conflict, raw=raw)

    def fail(self, index: int, error: QaidaError) -> None:
        self.items[index] = BatchItem.failed(self.addresses[index], error)

    def stop(self, error: QaidaError) -> None:
        """The run cannot go on: every address not parsed yet gets this error."""
        self.error = error
        for index, item in enumerate(self.items):
            if item is None:
                self.fail(index, error)

    def result(self) -> BatchResult:
        items = [item for item in self.items if item is not None]
        return BatchResult(
            items=items,
            complete=self.error is None,
            error=self.error,
            scope=self.scope,
            request_id=self.request_id,
            rate_limit=self.rate_limit,
        )
