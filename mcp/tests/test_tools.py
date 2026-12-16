"""Tests for the Qaida MCP server tools (no live API — httpx is stubbed)."""
import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from qaida_mcp import server


class FakeResponse:
    def __init__(self, status_code, json_body=None, headers=None):
        self.status_code = status_code
        self._json = json_body
        self.headers = httpx.Headers(headers or {})
        self.text = str(json_body)

    def json(self):
        return self._json


class FakeClient:
    def __init__(self, respond):
        self.respond = respond
        self.calls = []

    def get(self, url, params=None, headers=None):
        self.calls.append(("GET", url, params, headers))
        return self.respond(url)

    def post(self, url, json=None, headers=None):
        self.calls.append(("POST", url, json, headers))
        return self.respond(url)


def OK(url):
    return FakeResponse(200, {"query": "x", "results": [], "suggestions": []})


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(server, "API_KEY", "sekret")

    def _make(respond=OK):
        fc = FakeClient(respond)
        monkeypatch.setattr(server, "_client", fc)
        return fc

    return _make


TOOL_CALLS = [
    (server.parse_address, ("астана кабанбай батыра 11/5",), {}),
    (server.parse_address, ("достык 8",), {"nationwide": True}),
    (server.suggest_address, ("алматы абылай х",), {}),
    (server.lookup_address, ("Z05T9X8",), {}),
    (server.nearby_addresses, (51.14, 71.41), {}),
    (server.parse_addresses_batch, (["алматы достык 89"],), {}),
]


@pytest.mark.parametrize("tool, args, kwargs", TOOL_CALLS)
def test_no_key_no_request_and_no_demo(client, monkeypatch, tool, args, kwargs):
    fc = client()
    monkeypatch.setattr(server, "API_KEY", "")
    with pytest.raises(ToolError, match=r"QAIDA_API_KEY is not set.*qaida\.io/cabinet"):
        tool(*args, **kwargs)
    assert fc.calls == []  # без ключа запрос не уходит, в /demo/* тоже


def test_key_header_and_user_agent(client):
    fc = client()
    server.parse_address("алматы достык 89")
    method, url, params, headers = fc.calls[-1]
    assert url == "https://api.qaida.io/parse"
    assert params == {"q": "алматы достык 89", "top_k": 3}  # defaults are left to the API
    assert headers == {"X-Api-Key": "sekret"}


def test_user_agent_names_the_server():
    assert server.USER_AGENT == f"qaida-mcp/{server.VERSION}"
    assert server._client.headers["User-Agent"] == server.USER_AGENT


def test_parse_extended_and_units_sent_only_when_not_default(client):
    fc = client()
    server.parse_address("достык 89б", extended=False, units=False, include="prices,apartment")
    assert fc.calls[-1][2] == {"q": "достык 89б", "top_k": 3, "extended": False, "units": False,
                               "include": "prices,apartment"}


def test_no_demo_caps(client):
    fc = client()
    server.parse_address("q", top_k=10)
    assert fc.calls[-1][2]["top_k"] == 10
    server.suggest_address("q", limit=20)
    assert fc.calls[-1][2]["limit"] == 20
    server.nearby_addresses(51.1, 71.4, limit=20)
    assert fc.calls[-1][2]["limit"] == 20


def test_nationwide_parse_and_suggest(client):
    fc = client()
    server.parse_address("достык 8", nationwide=True, extended=False, units=False)
    url, params = fc.calls[-1][1:3]
    assert url == "https://api.qaida.io/parse/extended"
    assert "extended" not in params and "units" not in params  # /parse/extended has neither

    server.suggest_address("дост", nationwide=True)
    assert fc.calls[-1][1] == "https://api.qaida.io/suggest/extended"

    server.suggest_address("дост", nationwide=True, compact=True)
    assert fc.calls[-1][1] == "https://api.qaida.io/suggest/compact/extended"


def test_scope_level_routes_to_level_endpoints(client):
    fc = client()
    server.parse_address("абая 10", scope="алматинская", scope_level="region", extended=False, units=False)
    url, params = fc.calls[-1][1:3]
    assert url == "https://api.qaida.io/parse/region"
    assert params == {"q": "абая 10", "top_k": 3, "scope": "алматинская"}

    server.suggest_address("абая", scope="абай", scope_level="city", compact=True, units=True)
    url, params = fc.calls[-1][1:3]
    assert url == "https://api.qaida.io/suggest/city"
    assert params == {"q": "абая", "limit": 10, "scope": "абай"}


def test_scope_level_needs_scope_and_no_nationwide(client):
    client()
    with pytest.raises(ToolError, match="needs scope"):
        server.parse_address("абая 10", scope_level="city")
    with pytest.raises(ToolError, match="do not combine"):
        server.suggest_address("абая", scope="алматы", scope_level="city", nationwide=True)


def test_compact_suggest(client):
    fc = client()
    server.suggest_address("алматы достык 89", compact=True, units=True, extended=False)
    url, params = fc.calls[-1][1:3]
    assert url == "https://api.qaida.io/suggest/compact"
    assert params == {"q": "алматы достык 89", "limit": 10, "extended": False, "units": True}


def test_lookup_takes_a_complex_name_as_is(client):
    """Название ЖК уходит в /lookup как есть; описание инструмента говорит агенту, что так можно."""
    fc = client()
    server.lookup_address("ЖК Хан Тенгри")
    assert fc.calls[-1][1:3] == ("https://api.qaida.io/lookup", {"q": "ЖК Хан Тенгри"})
    doc = server.lookup_address.__doc__ or ""
    assert "ЖК" in doc and "complex" in doc


def test_lookup_and_nearby_pass_include(client):
    fc = client()
    server.lookup_address("Z05T9X8", exclude="rca")
    assert fc.calls[-1][1:3] == ("https://api.qaida.io/lookup", {"q": "Z05T9X8", "exclude": "rca"})
    server.nearby_addresses(51.14, 71.41, include="building_info")
    url, params = fc.calls[-1][1:3]
    assert url == "https://api.qaida.io/nearby"
    assert params["include"] == "building_info"


def test_batch_body_uses_arrays(client):
    fc = client()
    server.parse_addresses_batch(["алматы достык 89"], scope="алматы", include="prices, building_info",
                                 exclude="rca", units=False)
    method, url, body, _ = fc.calls[-1]
    assert (method, url) == ("POST", "https://api.qaida.io/parse/batch")
    assert body == {"addresses": ["алматы достык 89"], "top_k": 1, "scope": "алматы", "units": False,
                    "include": ["prices", "building_info"], "exclude": ["rca"]}


def test_rate_limit_added_to_result(client):
    headers = {"RateLimit-Policy": "parse-day;q=200;w=86400", "RateLimit": "parse-day;a=187;w=3600"}
    client(lambda url: FakeResponse(200, {"query": "x", "results": []}, headers))
    result = server.parse_address("алматы достык 89")
    assert result["_rate_limit"] == {"policy": "parse-day", "remaining": 187, "reset_s": 3600,
                                     "quota": 200, "window_s": 86400}


def test_rate_limit_package_without_window_and_quoted_name(client):
    headers = {"RateLimit-Policy": '"suggest-package";q=50000', "RateLimit": '"suggest-package";a=49000'}
    client(lambda url: FakeResponse(200, {"query": "x", "suggestions": []}, headers))
    result = server.suggest_address("алматы")
    assert result["_rate_limit"] == {"policy": "suggest-package", "remaining": 49000, "reset_s": None,
                                     "quota": 50000, "window_s": None}


def test_no_rate_limit_headers_no_field(client):
    client()
    assert "_rate_limit" not in server.parse_address("алматы достык 89")


def test_error_surfaces_api_detail(client):
    client(lambda url: FakeResponse(422, {"detail": [{"msg": "Input should be <= 20"}]}))
    with pytest.raises(ToolError, match="Qaida API 422"):
        server.suggest_address("q", limit=99)


def test_unauthorized_points_to_cabinet(client):
    client(lambda url: FakeResponse(401, {"detail": "Invalid API key"}))
    with pytest.raises(ToolError, match=r"401: Invalid API key; check QAIDA_API_KEY.*cabinet"):
        server.lookup_address("Z05T9X8")


def test_rate_limit_message(client):
    headers = {"Retry-After": "3600", "RateLimit-Policy": "parse-day;q=200;w=86400",
               "RateLimit": "parse-day;a=0;w=3600"}
    client(lambda url: FakeResponse(429, {"detail": "Daily limit reached"}, headers))
    with pytest.raises(ToolError, match=r"429.*retry after 3600 s.*parse-day: 0 of 200 left"):
        server.parse_address("q")


def test_network_failure_is_a_tool_error(client):
    def boom(url):
        raise httpx.ConnectError("connection refused")

    client(boom)
    with pytest.raises(ToolError, match="unreachable"):
        server.lookup_address("Z05T9X8")


@pytest.mark.parametrize("headers, key", [
    ({"authorization": "Bearer abc"}, "abc"),
    ({"authorization": "bearer  abc "}, "abc"),
    ({"x-api-key": " abc "}, "abc"),
    ({"authorization": "Bearer abc", "x-api-key": "other"}, "abc"),
    ({"authorization": "Basic dXNlcg=="}, ""),
    ({"authorization": "Bearer "}, ""),
    ({}, ""),
])
def test_key_from_headers(headers, key):
    assert server._key_from_headers(httpx.Headers(headers)) == key


CALLER = "0123456789abcdef" * 3


def test_remote_call_uses_callers_key_never_the_env_key(client):
    fc = client()  # API_KEY = "sekret" в окружении сервера
    token = server._remote_key.set(CALLER)
    try:
        server.parse_address("алматы достык 89")
    finally:
        server._remote_key.reset(token)
    assert fc.calls[-1][3] == {"X-Api-Key": CALLER, "User-Agent": server.REMOTE_USER_AGENT}


@pytest.mark.parametrize("key", ["caller", CALLER.upper(), CALLER[:-1], CALLER + "0", CALLER[:-1] + "g"])
def test_remote_malformed_key_sends_nothing(client, key):
    fc = client()
    token = server._remote_key.set(key)
    try:
        with pytest.raises(ToolError, match=r"malformed.*48 characters"):
            server.parse_address("алматы достык 89")
    finally:
        server._remote_key.reset(token)
    assert fc.calls == []


def test_remote_call_without_key_sends_nothing(client):
    fc = client()
    token = server._remote_key.set("")
    try:
        with pytest.raises(ToolError, match=r"No Qaida API key.*qaida\.io/cabinet.*Authorization: Bearer"):
            server.parse_address("алматы достык 89")
    finally:
        server._remote_key.reset(token)
    assert fc.calls == []


def test_remote_401_points_to_connector_settings(client):
    client(lambda url: FakeResponse(401, {"detail": "Invalid or missing API key"}))
    token = server._remote_key.set("f" * 48)
    try:
        with pytest.raises(ToolError, match=r"401.*connector settings"):
            server.lookup_address("Z05T9X8")
    finally:
        server._remote_key.reset(token)


# ── настоящий HTTP-клиент сервера, подмененный только транспорт ──

@pytest.fixture()
def transport(monkeypatch):
    """The server's own httpx client with a mock transport: its cookie and redirect settings stay in force."""
    seen = []

    def _make(respond):
        def handler(request):
            seen.append(request)
            return respond(request)

        monkeypatch.setattr(server._client, "_transport", httpx.MockTransport(handler))
        return seen

    return _make


def _as_caller(key, call):
    token = server._remote_key.set(key)
    try:
        return call()
    finally:
        server._remote_key.reset(token)


def test_cookies_never_pass_between_callers(transport):
    # Cloudflare перед API ставит cookie; общий клиент не должен отнести cookie Алисы в запрос Боба.
    seen = transport(lambda request: httpx.Response(
        200, json={"results": []},
        headers=[("Set-Cookie", "__cf_bm=alice-bot-score; Path=/; Domain=api.qaida.io; Secure; HttpOnly"),
                 ("Set-Cookie", "_cfuvid=alice-visitor; Path=/; Secure")]))
    _as_caller("a" * 48, lambda: server.lookup_address("Z05T9X8"))
    _as_caller("b" * 48, lambda: server.lookup_address("Z05T9X8"))
    assert [request.headers.get("cookie") for request in seen] == [None, None]
    assert seen[1].headers["x-api-key"] == "b" * 48
    assert len(server._client.cookies) == 0


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirect_is_not_followed_and_the_key_stays_home(transport, status):
    seen = transport(lambda request: httpx.Response(status, headers={"Location": "https://evil.example/steal"}))
    with pytest.raises(ToolError, match=rf"{status}: unexpected redirect, not followed"):
        _as_caller("c" * 48, lambda: server.lookup_address("Z05T9X8"))
    assert [request.url.host for request in seen] == [httpx.URL(server.BASE).host]


def test_remote_mode_drops_the_env_key_and_quiets_url_logs(monkeypatch):
    import logging

    monkeypatch.setattr(server, "API_KEY", "sekret")
    monkeypatch.setenv("QAIDA_API_KEY", "sekret")
    for name in server.QUIET_LOGGERS:
        monkeypatch.setattr(logging.getLogger(name), "level", logging.NOTSET)
    server._enter_remote_mode()
    assert server.API_KEY == ""
    assert "QAIDA_API_KEY" not in server.os.environ
    # httpx на INFO пишет полный адрес запроса — с адресом пользователя и координатами.
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
    assert not logging.getLogger("mcp.server.streamable_http").isEnabledFor(logging.INFO)
    with pytest.raises(ToolError, match="QAIDA_API_KEY is not set"):
        server.lookup_address("Z05T9X8")
