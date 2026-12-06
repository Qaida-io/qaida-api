"""Сквозная проверка: MCP-клиент по stdio → qaida-mcp → локальная заглушка API (tools/stub_api.py).

Заглушка отвечает 422 на любой параметр, которого нет в описании API, и 401 на ручку без ключа, поэтому тест ловит
расхождение инструментов с описанием. К боевому API ни одного запроса.
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

STUB = Path(__file__).resolve().parents[2] / "tools" / "stub_api.py"

CALLS = [
    ("parse_address", {"q": "астана кабанбай батыра 11/5"}),
    ("parse_address", {"q": "достык 89б", "extended": False, "units": False,
                       "include": "prices,apartment", "exclude": "rca"}),
    ("parse_address", {"q": "достык 8", "nationwide": True, "top_k": 10}),
    ("parse_address", {"q": "абая 10", "scope": "алматинская", "scope_level": "region"}),
    ("parse_address", {"q": "абая 10", "scope": "абай", "scope_level": "city", "include": "building_info"}),
    ("suggest_address", {"q": "алматы абылай х", "limit": 20}),
    ("suggest_address", {"q": "алматы достык 89 кв", "compact": True, "units": True, "extended": False}),
    ("suggest_address", {"q": "дост", "nationwide": True, "compact": True}),
    ("suggest_address", {"q": "абая", "scope": "алматинская", "scope_level": "region"}),
    ("lookup_address", {"q": "Z05T9X8", "exclude": "rca"}),
    ("nearby_addresses", {"lat": 51.14006, "lon": 71.4133, "limit": 20, "include": "building_info"}),
    ("parse_addresses_batch", {"addresses": ["алматы достык 89", "астана ташенова 5"],
                               "include": "prices,building_info", "exclude": "rca"}),
]


def _summary(base):
    with urllib.request.urlopen(f"{base}/_stub/summary", timeout=5) as response:
        return json.load(response)


@pytest.fixture(scope="module")
def stub():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([sys.executable, str(STUB), "--port", str(port)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
    yield base
    process.terminate()
    process.wait(timeout=10)


def _run(base, key):
    async def session():
        env = dict(os.environ, QAIDA_API_BASE=base, QAIDA_API_KEY=key)
        server = StdioServerParameters(command=sys.executable, args=["-m", "qaida_mcp.server"], env=env)
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = {tool.name for tool in (await client.list_tools()).tools}
                results = [await client.call_tool(name, args) for name, args in CALLS]
                return tools, results

    return asyncio.run(session())


def test_every_tool_with_key_matches_the_spec(stub):
    before = _summary(stub)["requests"]
    tools, results = _run(stub, "stub-key")
    assert tools == {"parse_address", "suggest_address", "lookup_address", "nearby_addresses", "parse_addresses_batch"}
    errors = [(name, result.content[0].text) for (name, _), result in zip(CALLS, results) if result.is_error]
    assert errors == []
    summary = _summary(stub)
    assert summary["requests"] - before == len(CALLS)
    assert set(summary["status"]) == {"200"}


def test_without_key_no_request_is_sent(stub):
    before = _summary(stub)["requests"]
    _, results = _run(stub, "")
    assert all(result.is_error for result in results)
    assert all("QAIDA_API_KEY is not set" in result.content[0].text for result in results)
    assert _summary(stub)["requests"] == before
