"""Сквозная проверка на локальной заглушке API (tools/stub_api.py): каждая ручка, каждый параметр.

Заглушка отвечает 422 на параметр, которого нет в описании, и 401 без ключа, поэтому тест ловит расхождение
библиотеки с описанием. К боевому API ни одного запроса.
"""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import qaida

STUB = Path(__file__).resolve().parents[3] / "tools" / "stub_api.py"


def _summary(base: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{base}/_stub/summary", timeout=5) as response:
        return json.load(response)  # type: ignore[no-any-return]


def _start(*args: str) -> Iterator[str]:
    if not STUB.exists():
        pytest.skip("tools/stub_api.py is not next to the package (sdist tested alone)")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, str(STUB), "--port", str(port), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10
    while True:
        try:
            _summary(base)
            break
        except OSError:
            if time.monotonic() > deadline:
                process.kill()
                raise
            time.sleep(0.1)
    try:
        yield base
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture(scope="module")
def stub() -> Iterator[str]:
    yield from _start()


@pytest.fixture(scope="module")
def stub_no_batch() -> Iterator[str]:
    yield from _start("--forbid-batch")


@pytest.fixture(scope="module")
def stub_throttled() -> Iterator[str]:
    yield from _start("--throttle-first", "1")


def calls(client: qaida.Qaida) -> list[Any]:
    """Каждый вариант пути и каждый параметр хотя бы раз."""
    return [
        client.parse("астана кабанбай батыра 11/5"),
        client.parse(
            "достык 89б", top_k=2, extended=False, units=False, include=["prices", "apartment"], exclude=["rca"]
        ),
        client.parse("достык 8", nationwide=True, top_k=10, scope="алматы"),
        client.parse("абая 10", scope="алматинская", scope_level="region", include="building_info"),
        client.parse("абая 10", scope="абай", scope_level="city", exclude="rco"),
        client.suggest("алматы абылай х", limit=20, extended=True, units=True, scope="алматы"),
        client.suggest("алматы достык 89 кв", compact=True, units=True, extended=False),
        client.suggest("дост", nationwide=True),
        client.suggest("дост", nationwide=True, compact=True, scope="алматы"),
        client.suggest("абая", scope="алматинская", scope_level="region", limit=3),
        client.suggest("абая", scope="алматы", scope_level="city"),
        client.lookup("Z05T9X8", include=["building_info"], exclude=["rca"]),
        client.nearby(51.14006, 71.4133, limit=20, radius_m=300, include=["building_info"], exclude=["match"]),
        client.parse_batch(["алматы достык 89", "астана ташенова 5"], top_k=1, scope="алматы", units=False),
        client.parse_batch(["алматы достык 89"], include=["prices", "building_info"], exclude=["rca"]),
    ]


def test_every_method_matches_the_spec(stub: str) -> None:
    before = _summary(stub)
    with qaida.Qaida("stub-key", base_url=stub) as client:
        results = calls(client)
        many = client.parse_many([f"алматы абая {n}" for n in range(1, 151)], chunk_size=100)
    assert all(len(r) >= 0 for r in results)
    assert results[0].best is not None and results[0].best.house is not None
    assert many.complete is True and len(many) == 150
    summary = _summary(stub)
    assert summary["failures"] == before["failures"] == []
    assert summary["requests"] - before["requests"] == len(results) + 2
    assert set(summary["status"]) == {"200"}


def test_async_client_on_stub(stub: str) -> None:
    async def main() -> qaida.ParseResponse:
        async with qaida.AsyncQaida("stub-key", base_url=stub) as client:
            await client.suggest("алматы абылай х", compact=True)
            await client.lookup("Z05T9X8")
            result: qaida.ParseResponse = await client.parse("астана кабанбай батыра 11/5")
            return result

    assert asyncio.run(main()).best is not None
    assert _summary(stub)["failures"] == []


def test_parse_many_without_batch_right(stub_no_batch: str) -> None:
    with qaida.Qaida("stub-key", base_url=stub_no_batch) as client:
        result = client.parse_many(["алматы достык 89", "астана ташенова 5"], scope="алматы", include=["prices"])
    assert result.complete is True and len(result) == 2
    assert all(item.error is None for item in result)
    summary = _summary(stub_no_batch)
    assert summary["failures"] == [] and summary["status"] == {"403": 1, "200": 2}


def test_retry_after_429(stub_throttled: str) -> None:
    with qaida.Qaida("stub-key", base_url=stub_throttled) as client:
        assert client.parse("астана кабанбай батыра 11/5").best is not None
    summary = _summary(stub_throttled)
    assert summary["status"] == {"429": 1, "200": 1} and summary["failures"] == []
