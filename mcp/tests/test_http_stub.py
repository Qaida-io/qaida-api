"""Сквозная проверка удаленного режима: MCP-клиент по Streamable HTTP → qaida-mcp --http → локальная заглушка API.

Сервер запускается отдельным процессом, как на хостинге, с ключом QAIDA_API_KEY в окружении: тесты проверяют, что
этот ключ в удаленном режиме не уходит в API никогда, а каждый вызов несет ключ того, кто вызвал. К боевому API ни
одного запроса, в том числе к /demo/*.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import threading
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


SERVER_LOG = []  # строки stderr сервера: журнал, который на хостинге уходит в docker logs


@pytest.fixture(scope="module")
def remote(stub):
    port = free_port()
    env = dict(os.environ, QAIDA_API_BASE=stub, QAIDA_API_KEY=SERVER_ENV_KEY,
               QAIDA_MCP_ALLOWED_HOSTS=ALLOWED_HOST, QAIDA_MCP_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    process = subprocess.Popen([sys.executable, "-m", "qaida_mcp.server", "--http", "--port", str(port)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    # stderr читается все время: непрочитанный канал заполнился бы, и сервер встал бы на записи в журнал.
    reader = threading.Thread(target=lambda: SERVER_LOG.extend(process.stderr), daemon=True)
    reader.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while True:
        try:
            urllib.request.urlopen(f"{base}/healthz", timeout=2).close()
            break
        except OSError:
            if process.poll() is not None or time.monotonic() > deadline:
                process.kill()
                reader.join(timeout=5)
                raise RuntimeError("".join(SERVER_LOG))
            time.sleep(0.1)
    yield base
    process.terminate()
    process.wait(timeout=10)
    reader.join(timeout=5)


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


def _answers(results):
    """Ответы заглушки: в каждом поле _stub_key — ключ, с которым запрос пришел в API."""
    return [json.loads(result.content[0].text) for result in results]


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
    assert {answer["_stub_key"] for answer in _answers(results)} == {key("alice")}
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
    calls = CALLS[:4] * 3
    callers = ("bob", "carol", "dave", "erin", "frank")

    async def everyone():
        return await asyncio.gather(*(_session(remote, {"Authorization": f"Bearer {key(who)}"}, calls)
                                      for who in callers))

    before = summary(stub)
    for who, (_, results) in zip(callers, asyncio.run(everyone())):
        assert _errors(results, calls) == []
        # Не только число запросов на ключ: каждый ответ, который получил вызывающий, сделан по его ключу.
        assert [answer["_stub_key"] for answer in _answers(results)] == [key(who)] * len(calls)
    after = summary(stub)
    assert _delta(before, after, "keys") == {key(who): len(calls) for who in callers}
    # Заглушка ставит cookie на каждый ответ, как Cloudflare; ни одна не вернулась в API ни от кого.
    assert after["cookies"] == before["cookies"]


@pytest.mark.parametrize("status, expected", [
    ("401", r"Qaida API 401: Invalid or missing API key; check the key in the connector settings"),
    ("429", r"Qaida API 429: Rate limit exceeded \(retry after 17 s\); limit parse-day: 0 of 200 left"),
    ("502", r"Qaida API 502$"),
])
def test_api_errors_reach_the_agent_as_text(stub, remote, status, expected):
    _, results = _run(remote, {"X-Api-Key": key("grace")}, [("lookup_address", {"q": f"stub-status-{status}"})])
    assert results[0].is_error
    assert re.search(expected, results[0].content[0].text)


def test_redirect_is_not_followed(stub, remote):
    before = summary(stub)
    _, results = _run(remote, {"X-Api-Key": key("heidi")}, [("lookup_address", {"q": "stub-redirect"})])
    assert "307: unexpected redirect, not followed" in _errors(results, [("lookup_address", {})])[0][1]
    assert summary(stub)["caught"] == before["caught"]  # до чужого адреса ключ не дошел


def test_server_log_has_no_keys_and_no_addresses(remote):
    _run(remote, {"Authorization": f"Bearer {key('ivan')}"})
    _run(remote, {"X-Api-Key": key("judy")}, CALLS[:2])
    _run(remote, {"Authorization": "Bearer not-a-qaida-key"}, CALLS[:1])
    time.sleep(0.3)  # журнал читается в отдельном потоке
    log = "".join(SERVER_LOG)
    assert "QAIDA_API_KEY is set but dropped" in log  # чтение журнала работает
    for secret in (key("ivan"), key("judy"), SERVER_ENV_KEY, "not-a-qaida-key"):
        assert secret not in log
    # httpx на INFO писал бы адрес запроса: q= с адресом пользователя и lat/lon.
    for trace in ("Z05T9X8", "q=", "lat=", "HTTP Request", "Terminating session"):
        assert trace not in log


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
