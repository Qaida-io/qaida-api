"""Сквозная проверка удаленного режима: MCP-клиент по Streamable HTTP → qaida-mcp --http → локальная заглушка API.

Сервер запускается отдельным процессом, как на хостинге, с ключом QAIDA_API_KEY в окружении: тесты проверяют, что
этот ключ в удаленном режиме не уходит в API никогда, а каждый вызов несет ключ того, кто вызвал. К боевому API ни
одного запроса, в том числе к /demo/*.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import httpx2
import pytest
from conftest import CALLS, TOOLS, free_port, summary
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from qaida_mcp import server as qaida

SERVER_ENV_KEY = "e" * 48  # ключ в окружении сервера: в удаленном режиме не должен уйти в API ни разу


def key(who):
    """Ключ правильного формата (48 знаков 0-9a-f), по которому видно, чей он."""
    return (who.encode().hex() * 48)[:48]
ALLOWED_HOST = "mcp.example.test"
ALLOWED_ORIGIN = "https://inspector.example.test"


@pytest.fixture(scope="module")
def remote(stub):
    port = free_port()
    env = dict(os.environ, QAIDA_API_BASE=stub, QAIDA_API_KEY=SERVER_ENV_KEY,
               QAIDA_MCP_ALLOWED_HOSTS=ALLOWED_HOST, QAIDA_MCP_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    process = subprocess.Popen([sys.executable, "-m", "qaida_mcp.server", "--http", "--port", str(port)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while True:
        try:
            urllib.request.urlopen(f"{base}/healthz", timeout=2).close()
            break
        except OSError:
            if process.poll() is not None or time.monotonic() > deadline:
                process.kill()
                raise RuntimeError(process.stderr.read().decode())
            time.sleep(0.1)
    yield base
    process.terminate()
    process.wait(timeout=10)


async def _session(base, headers, calls):
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with streamable_http_client(f"{base}/mcp", http_client=http) as (read, write, *_):
            async with ClientSession(read, write) as client:
                await client.initialize()
                listed = (await client.list_tools()).tools
                results = [await client.call_tool(name, args) for name, args in calls]
                return listed, results


def _run(base, headers, calls=CALLS):
    return asyncio.run(_session(base, headers, calls))


def _errors(results, calls=CALLS):
    return [(name, result.content[0].text) for (name, _), result in zip(calls, results) if result.is_error]


def _delta(before, after, field):
    return {name: count - before[field].get(name, 0) for name, count in after[field].items()
            if count != before[field].get(name, 0)}


def test_same_tools_as_stdio(remote):
    listed, _ = _run(remote, {}, [])
    assert {tool.name for tool in listed} == TOOLS
    local = {tool.name: tool for tool in asyncio.run(qaida.mcp.list_tools())}
    for tool in listed:
        assert tool.description == local[tool.name].description
        assert tool.input_schema == local[tool.name].input_schema
        # Без readOnlyHint ChatGPT спрашивает подтверждение на каждый вызов.
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False


@pytest.mark.parametrize("headers", [{"Authorization": f"Bearer {key('alice')}"}, {"X-Api-Key": key("alice")}],
                         ids=["bearer", "x-api-key"])
def test_every_tool_with_callers_key(stub, remote, headers):
    before = summary(stub)
    _, results = _run(remote, headers)
    assert _errors(results) == []
    after = summary(stub)
    assert _delta(before, after, "keys") == {key("alice"): len(CALLS)}
    assert _delta(before, after, "agents") == {f"qaida-mcp/{qaida.VERSION} (remote)": len(CALLS)}
    assert SERVER_ENV_KEY not in after["keys"]


def test_without_key_no_request_and_no_server_key(stub, remote):
    before = summary(stub)["requests"]
    _, results = _run(remote, {})
    assert len(_errors(results)) == len(CALLS)
    assert all("No Qaida API key" in text and "qaida.io/cabinet" in text for _, text in _errors(results))
    after = summary(stub)
    assert after["requests"] == before  # ни запроса: ни с ключом сервера, ни в /demo/*
    assert SERVER_ENV_KEY not in after["keys"]


def test_concurrent_callers_keep_their_own_keys(stub, remote):
    calls = CALLS[:4]

    async def both():
        return await asyncio.gather(*(_session(remote, {"Authorization": f"Bearer {key(who)}"}, calls)
                                      for who in ("bob", "carol", "dave")))

    before = summary(stub)
    for _, results in asyncio.run(both()):
        assert _errors(results, calls) == []
    assert _delta(before, summary(stub), "keys") == {key(who): len(calls) for who in ("bob", "carol", "dave")}


def _post(base, headers):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode()
    request = urllib.request.Request(f"{base}/mcp", data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **headers})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers)


def test_malformed_key_sends_nothing(stub, remote):
    before = summary(stub)["requests"]
    _, results = _run(remote, {"Authorization": "Bearer not-a-qaida-key"}, CALLS[:1])
    assert "malformed" in _errors(results, CALLS[:1])[0][1]
    assert summary(stub)["requests"] == before


def test_foreign_host_and_origin_are_refused(remote):
    assert _post(remote, {"Host": "evil.example"})[0] == 421
    assert _post(remote, {"Host": ALLOWED_HOST, "Origin": "https://evil.example"})[0] == 403
    status, headers = _post(remote, {"Host": ALLOWED_HOST, "Origin": ALLOWED_ORIGIN})
    assert status != 403
    assert headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_no_idle_streams(remote, method):
    request = urllib.request.Request(f"{remote}/mcp", method=method, headers={"Accept": "text/event-stream"})
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=5)
    assert error.value.code == 405
    assert error.value.headers["Allow"] == "POST"


def test_healthz_spends_nothing(stub, remote):
    before = summary(stub)["requests"]
    with urllib.request.urlopen(f"{remote}/healthz", timeout=5) as response:
        assert json.load(response) == {"status": "ok", "version": qaida.VERSION}
    assert summary(stub)["requests"] == before
