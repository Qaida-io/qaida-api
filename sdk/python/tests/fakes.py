"""Поддельный API для тестов на httpx.MockTransport: ответы по очереди, запросы и паузы запоминаются."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import httpx

from qaida import AsyncQaida, Qaida

Example = Callable[[str], dict[str, Any]]
Reply = httpx.Response | Exception | Callable[[httpx.Request], httpx.Response]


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
        if callable(reply):
            return reply(request)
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


class AsyncApi(Api):
    """То же для AsyncQaida."""

    def async_client(self, **kwargs: Any) -> AsyncQaida:
        transport = httpx.MockTransport(self)
        http = httpx.AsyncClient(transport=transport)
        client = AsyncQaida("test-key", base_url="https://api.test", http_client=http, **kwargs)

        async def sleep(delay: float) -> None:
            self.slept.append(delay)

        client._sleep = sleep
        return client
