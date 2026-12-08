"""Сквозная проверка: MCP-клиент по stdio → qaida-mcp → локальная заглушка API (tools/stub_api.py).

Заглушка отвечает 422 на любой параметр, которого нет в описании API, и 401 на ручку без ключа, поэтому тест ловит
расхождение инструментов с описанием. К боевому API ни одного запроса.
"""
import asyncio
import os
import sys

from conftest import CALLS, TOOLS, summary
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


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
    before = summary(stub)["requests"]
    tools, results = _run(stub, "stub-key")
    assert tools == TOOLS
    errors = [(name, result.content[0].text) for (name, _), result in zip(CALLS, results) if result.is_error]
    assert errors == []
    after = summary(stub)
    assert after["requests"] - before == len(CALLS)
    assert set(after["status"]) == {"200"}


def test_without_key_no_request_is_sent(stub):
    before = summary(stub)["requests"]
    _, results = _run(stub, "")
    assert all(result.is_error for result in results)
    assert all("QAIDA_API_KEY is not set" in result.content[0].text for result in results)
    assert summary(stub)["requests"] == before
