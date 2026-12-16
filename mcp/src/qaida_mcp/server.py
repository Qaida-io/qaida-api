"""Qaida MCP server — bridge to the Qaida address API for AI agents.

Exposes the Qaida Kazakhstan address-standardization API as MCP tools.
The public contract is https://api.qaida.io/openapi.json.

- Every tool needs a personal key and calls the keyed API: ``/parse``,
  ``/suggest``, ``/lookup``, ``/nearby``, ``/parse/batch`` and their variants ``/extended``,
  ``/compact`` and the level endpoints ``/region``, ``/city``. The public ``/demo/*`` is never
  used: without a key a tool answers with an error that says where to get one.
- Two transports, one set of tools. stdio (default, ``uvx qaida-mcp``): the key comes from ``QAIDA_API_KEY``.
  Streamable HTTP (``qaida-mcp --http``, remote mode): the key comes from each HTTP request, header
  ``Authorization: Bearer <key>`` or ``X-Api-Key``; the environment key is never used for remote callers.
- Requests carry ``User-Agent: qaida-mcp/<version>`` (remote mode adds `` (remote)``), so the API logs can tell them
  apart.
- When the API reports a limit (``RateLimit`` / ``RateLimit-Policy`` headers), the remaining
  daily quota or package is added to the result as ``_rate_limit``.

Environment:
- ``QAIDA_API_KEY``  — personal key from the cabinet at https://qaida.io/cabinet (stdio mode, required).
- ``QAIDA_API_BASE`` — base URL, default ``https://api.qaida.io``.
- ``QAIDA_MCP_ALLOWED_HOSTS``   — remote mode: public host names the server answers to, comma separated
  (``mcp.qaida.io``). Without it only localhost is accepted.
- ``QAIDA_MCP_ALLOWED_ORIGINS`` — remote mode: browser origins allowed to call the server (CORS), comma separated.
  Empty by default: ChatGPT, claude.ai and the API-level clients connect from their servers and send no Origin.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import logging
import os
import re
from contextvars import ContextVar
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Literal

import httpx
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

BASE = os.environ.get("QAIDA_API_BASE", "https://api.qaida.io").rstrip("/")
API_KEY = os.environ.get("QAIDA_API_KEY", "").strip()
CABINET = "https://qaida.io/cabinet"

try:
    VERSION = version("qaida-mcp")
except PackageNotFoundError:
    VERSION = "0"
USER_AGENT = f"qaida-mcp/{VERSION}"
REMOTE_USER_AGENT = f"{USER_AGENT} (remote)"
HTTP_PATH = "/mcp"
# Формат ключа из описания API: 48 знаков 0-9a-f. В удаленном режиме все вызовы идут в API с одного IP, а неверные
# ключи API ограничивает по IP (`ip-burst`): чужая опечатка не должна тратить общий запас, поэтому ключ не того
# формата отклоняется до запроса.
KEY_FORMAT = re.compile(r"[0-9a-f]{48}")
# Пакет из 100 адресов по 200 символов — меньше 150 КБ даже с \uXXXX; больше серверу не нужно.
MAX_BODY_BYTES = 512 * 1024

logger = logging.getLogger("qaida_mcp")

# Ключ текущего HTTP-запроса. None — вызов пришел не по HTTP (stdio), тогда ключ берется из QAIDA_API_KEY.
# Пустая строка — удаленный вызов без ключа.
_remote_key: ContextVar[str | None] = ContextVar("qaida_remote_key", default=None)

Level = Literal["region", "city"]

# Инструменты только читают реестр: ChatGPT без readOnlyHint считает инструмент записывающим и спрашивает
# подтверждение на каждый вызов. Расход нормы аккаунта изменением среды здесь не считается.
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

mcp = MCPServer(
    "qaida",
    description="Стандартизация адресов Казахстана: разбор, подсказки, поиск по коду, названию ЖК и по координате.",
    instructions=(
        "Инструменты Qaida работают только с персональным ключом API. Если ключа нет, инструмент вернет "
        f"ошибку: попросите пользователя взять ключ в кабинете {CABINET} и добавить его в настройки MCP-клиента "
        "(переменная QAIDA_API_KEY при запуске через uvx или заголовок Authorization: Bearer при подключении по "
        "адресу сервера). Каждый успешный вызов тратит суточную норму или пакет аккаунта (пакетный разбор — по числу "
        "адресов). Если в ответе есть поле _rate_limit, в нем остаток: remaining — сколько запросов осталось, "
        "reset_s — через сколько секунд счетчик обновится, quota и window_s — норма и ее окно в секундах. "
        "Когда remaining близок к нулю, предупредите пользователя и не тратьте запросы на повторы; ошибка 429 "
        "значит, что норма исчерпана до reset_s."
    ),
    website_url="https://qaida.io/docs",
    version=VERSION,
)



class _NoCookies(http.cookiejar.CookiePolicy):
    """Accept and send no cookies at all.

    One HTTP client serves every remote caller, and Cloudflare in front of the API sets cookies (`__cf_bm`,
    `_cfuvid`): a shared jar would carry a cookie from one user's response into another user's request.
    """

    netscape = True
    rfc2965 = False
    hide_cookie2 = True

    def set_ok(self, cookie: Any, request: Any) -> bool:
        return False

    def return_ok(self, cookie: Any, request: Any) -> bool:
        return False

    def domain_return_ok(self, domain: str, request: Any) -> bool:
        return False

    def path_return_ok(self, path: str, request: Any) -> bool:
        return False


# Без переходов по редиректам: X-Api-Key — не Authorization, httpx не снимает его при переходе на чужой адрес,
# и ключ ушел бы туда, куда указывает Location. API на ручки инструментов редиректов не отдает.
_client = httpx.Client(timeout=30.0, follow_redirects=False, headers={"User-Agent": USER_AGENT},
                       cookies=http.cookiejar.CookieJar(policy=_NoCookies()))


def _key_from_headers(headers: Any) -> str:
    """`Authorization: Bearer <key>` or `X-Api-Key: <key>`; empty string when neither is sent."""
    scheme, _, token = (headers.get("authorization") or "").strip().partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return (headers.get("x-api-key") or "").strip()


async def _remote_key_middleware(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    """In remote mode take the caller's key from the HTTP request that carried this MCP message.

    The SDK hands the Starlette request to the context; stdio has none, and then nothing changes. The key lives in a
    context variable for the duration of the message only, so concurrent callers never see each other's key.
    """
    headers = getattr(ctx.request, "headers", None)
    if headers is None:
        return await call_next(ctx)
    token = _remote_key.set(_key_from_headers(headers))
    try:
        return await call_next(ctx)
    finally:
        _remote_key.reset(token)


mcp.middleware.append(_remote_key_middleware)


def _key_hint() -> str:
    if _remote_key.get() is None:
        return "QAIDA_API_KEY"
    return "the key in the connector settings (header Authorization: Bearer <key>)"


def _require_key() -> dict[str, str]:
    """Headers with the key; without a key the tool fails before any request is sent."""
    remote = _remote_key.get()
    if remote is not None:
        # Удаленный режим: только ключ вызывающего. Ключ из окружения сервера здесь не используется никогда.
        if not remote:
            raise ToolError(
                f"No Qaida API key in the request. Get a personal key in the cabinet at {CABINET} and add it to "
                "the connector settings as the header Authorization: Bearer <key> (or X-Api-Key: <key>)."
            )
        if not KEY_FORMAT.fullmatch(remote):
            raise ToolError(
                "The Qaida API key in the request is malformed: a key is 48 characters 0-9 and a-f. Copy it again "
                f"from the cabinet at {CABINET} into the connector settings."
            )
        return {"X-Api-Key": remote, "User-Agent": REMOTE_USER_AGENT}
    if not API_KEY:
        raise ToolError(
            f"QAIDA_API_KEY is not set. Get a personal key in the cabinet at {CABINET} and add it to the "
            "MCP client configuration as the QAIDA_API_KEY environment variable."
        )
    return {"X-Api-Key": API_KEY}


def _params(**values: Any) -> dict[str, Any]:
    """Drop parameters left unset so the API applies its own defaults."""
    return {name: value for name, value in values.items() if value is not None}


def _level_path(kind: str, scope: str | None, scope_level: Level, nationwide: bool) -> str:
    if not scope:
        raise ToolError("scope_level needs scope: the region or city to search in.")
    if nationwide:
        raise ToolError("nationwide and scope_level do not combine.")
    return f"{kind}/{scope_level}"


def _structured_items(value: str | None) -> dict[str, dict[str, str]]:
    """'parse-day;a=187;w=3600' → {'parse-day': {'a': '187', 'w': '3600'}} (RFC 9651 list of items)."""
    items: dict[str, dict[str, str]] = {}
    for item in (value or "").split(","):
        name, *params = [part.strip() for part in item.split(";")]
        if not name:
            continue
        pairs = (param.split("=", 1) for param in params if "=" in param)
        items[name.strip('"')] = {key.strip(): raw.strip().strip('"') for key, raw in pairs}
    return items


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _rate_limit(headers: Any) -> dict[str, Any] | None:
    """Remaining quota from `RateLimit` / `RateLimit-Policy` (draft-ietf-httpapi-ratelimit-headers-12).

    The API sends the narrowest limit that applied: `RateLimit: <name>;a=<available>;w=<seconds>` and
    `RateLimit-Policy: <name>;q=<quota>;w=<window>`. No headers (no daily limit or package) → None.
    """
    states = _structured_items(headers.get("RateLimit"))
    if not states:
        return None
    policies = _structured_items(headers.get("RateLimit-Policy"))
    name, state = next(iter(states.items()))
    policy = policies.get(name, {})
    return {
        "policy": name,
        "remaining": _int(state.get("a")),
        "reset_s": _int(state.get("w")),
        "quota": _int(policy.get("q")),
        "window_s": _int(policy.get("w")),
    }


def _raise_for_error(response: httpx.Response) -> None:
    if response.status_code < 300:
        return
    if response.status_code < 400:
        raise ToolError(f"Qaida API {response.status_code}: unexpected redirect, not followed (the key is never sent "
                        "to another address)")
    # Отдаем агенту собственное объяснение API (`detail`), например почему не подошел scope.
    try:
        body = response.json()
        detail = body.get("detail") if isinstance(body, dict) else None
    except ValueError:
        detail = None
    message = f"Qaida API {response.status_code}"
    if detail:
        message += f": {detail}"
    if response.status_code == 401:
        message += f"; check {_key_hint()} (the key is issued in the cabinet at {CABINET})"
    if response.status_code == 429:
        retry = response.headers.get("Retry-After")
        if retry:
            message += f" (retry after {retry} s)"
        limit = _rate_limit(response.headers)
        if limit:
            message += f"; limit {limit['policy']}: {limit['remaining']} of {limit['quota']} left"
    raise ToolError(message)


def _send(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    # Только ToolError доходит до модели текстом; прочие исключения SDK прячет за «Error executing tool».
    headers = _require_key()
    try:
        response = getattr(_client, method)(f"{BASE}/{path}", headers=headers, **kwargs)
    except httpx.TransportError as exc:
        raise ToolError(f"Qaida API is unreachable ({BASE}): {exc}") from exc
    _raise_for_error(response)
    result = response.json()
    limit = _rate_limit(response.headers)
    if limit and isinstance(result, dict):
        result["_rate_limit"] = limit
    return result


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    return _send("get", path, params=params)


def _post(path: str, body: dict[str, Any]) -> dict[str, Any]:
    return _send("post", path, json=body)


@mcp.tool(title="Разбор адреса", annotations=READ_ONLY)
def parse_address(
    q: str,
    top_k: int = 3,
    scope: str | None = None,
    scope_level: Level | None = None,
    nationwide: bool = False,
    extended: bool = True,
    units: bool = True,
    include: str | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Стандартизовать адрес Казахстана из свободной строки.

    Принимает адрес на русском или казахском, с опечатками и сокращениями, и
    возвращает адрес из реестра: иерархию «область → город → район → улица → дом»,
    коды КАТО, РКО и РКА, кадастровый номер, новый и старый почтовый индекс и
    координату. До `top_k` кандидатов, лучший первым. `point` — пара [lon, lat].
    Адрес подтвержден до здания, если `match.level` равен "house", а `match.type`
    не "partial".

    q           — адрес, до 200 символов («астана кабанбай батыра 11/5»).
    top_k       — сколько кандидатов вернуть, 1–10.
    scope       — искать только внутри одной административной единицы: название
                  («алматы»), код КАТО из 9 цифр или UID из прошлого ответа. Если
                  адреса в единице нет, `results` пуст.
    scope_level — "region" или "city": `scope` ищется только среди областей и
                  городов республиканского значения или только среди городов.
                  Нужен, когда название двусмысленно («Алматы» — город и,
                  по-казахски, область; «Абай» — область и город). `scope`
                  обязателен.
    nationwide  — true: улица без населенного пункта всегда ищется по всей стране
                  («достык 8» → дома 8 на улицах Достык разных городов). Не
                  сочетается со `scope_level`.
    extended    — true (по умолчанию): если обычный разбор не дал подтвержденного
                  адреса, улица ищется по всей стране, ответ помечается блоком
                  `search`. false — только внутри пункта, названного в строке.
    units       — true (по умолчанию): квартира или офис из строки сверяются с
                  Адресным регистром; false — без сверки.
    include     — через запятую: prices (цены за м²), building_info (год
                  постройки, этажность, жилой комплекс, число помещений),
                  apartment (квартира из строки).
    exclude     — через запятую поля, которые не нужны: hierarchy, full_path_rus,
                  full_path_kaz, cato, rco, rca, postcode, oldPostcode,
                  cadastre_number, land_cadastre_number, match.
    """
    if scope_level:
        path = _level_path("parse", scope, scope_level, nationwide)
    else:
        path = "parse/extended" if nationwide else "parse"
    plain = path == "parse"
    params = _params(
        q=q,
        top_k=top_k,
        scope=scope or None,
        extended=False if (plain and not extended) else None,
        units=False if (plain and not units) else None,
        include=include or None,
        exclude=exclude or None,
    )
    return _get(path, params)


@mcp.tool(title="Подсказки адреса", annotations=READ_ONLY)
def suggest_address(
    q: str,
    limit: int = 10,
    scope: str | None = None,
    scope_level: Level | None = None,
    nationwide: bool = False,
    compact: bool = False,
    extended: bool = True,
    units: bool = False,
) -> dict[str, Any]:
    """Подсказки по частичному вводу адреса: населенные пункты, улицы и дома.

    В подсказках нет кодов реестра, индексов и иерархии: выбранный вариант
    передайте в parse_address.

    q           — набранная часть адреса («алматы абылай х»).
    limit       — сколько подсказок, 1–20.
    scope       — ограничить одной административной единицей, как у parse_address.
    scope_level — "region" или "city", как у parse_address; `scope` обязателен.
    nationwide  — true: улица без населенного пункта всегда ищется по всей стране
                  («дост» → улицы разных городов). Не сочетается со `scope_level`.
    compact     — true: короткая подпись без «Республика Казахстан» («город Алматы,
                  проспект Достык, дом 89»), удобна для строки ввода. Вместе со
                  `scope_level` приходит полная подпись.
    extended    — true (по умолчанию): если обычных подсказок нет или первая из
                  них не улица и не дом, в список встают улицы и дома по стране.
    units       — true: на вводе с квартирой подсказываются квартиры дома из
                  Адресного регистра.
    """
    if scope_level:
        path = _level_path("suggest", scope, scope_level, nationwide)
    elif nationwide:
        path = "suggest/compact/extended" if compact else "suggest/extended"
    else:
        path = "suggest/compact" if compact else "suggest"
    plain = path in ("suggest", "suggest/compact")
    params = _params(
        q=q,
        limit=limit,
        scope=scope or None,
        extended=False if (plain and not extended) else None,
        units=True if (plain and units) else None,
    )
    return _get(path, params)


@mcp.tool(title="Адрес по коду или названию ЖК", annotations=READ_ONLY)
def lookup_address(
    q: str,
    include: str | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Адрес по коду из реестра (новый или старый почтовый индекс, РКА) или здания ЖК по его названию.

    Вид кода определяется по самой строке: новый индекс A00A0A0 («Z05T9X8») —
    здание; РКА из 15 цифр — здание; старый индекс из 4–6 цифр («050010») —
    населенный пункт. Строка с буквами, не похожая на код, ищется как название
    жилого комплекса («ЖК Хан Тенгри», «Бастау Актобе» — город выбирает среди тезок):
    тогда matched_by = complex, в блоке complex — название, город, область и число
    объявлений о продаже и аренде, в results — до 5 зданий комплекса, house_count —
    все его здания в реестре. Ни кода, ни ЖК — ошибка 404; цифры и знаки, не похожие
    на код, — 422.

    include, exclude — как у parse_address.
    """
    return _get("lookup", _params(q=q, include=include or None, exclude=exclude or None))


@mcp.tool(title="Здания рядом с точкой", annotations=READ_ONLY)
def nearby_addresses(
    lat: float,
    lon: float,
    limit: int = 5,
    radius_m: float = 500.0,
    include: str | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Здания рядом с точкой, ближние первыми (обратное геокодирование).

    У каждого результата есть `distance_m` — расстояние от точки в метрах — и
    `shared_point` — сколько зданий записано в реестре в той же точке (1 — ответ
    про это здание; сотня — реестр знает лишь квартал).

    lat, lon         — широта и долгота в градусах. Точка вне Казахстана дает
                       пустой список.
    limit            — сколько зданий, 1–20.
    radius_m         — радиус в метрах; принимается до 50 000, но поиск идет не
                       дальше 1 000 м.
    include, exclude — как у parse_address.
    """
    params = _params(lat=lat, lon=lon, limit=limit, radius_m=radius_m,
                     include=include or None, exclude=exclude or None)
    return _get("nearby", params)


def _as_list(value: str | None) -> list[str] | None:
    """Comma string → list: the batch body takes include/exclude as JSON arrays."""
    if not value:
        return None
    return [part.strip() for part in value.split(",") if part.strip()]


@mcp.tool(title="Пакетный разбор адресов", annotations=READ_ONLY)
def parse_addresses_batch(
    addresses: list[str],
    top_k: int = 1,
    scope: str | None = None,
    units: bool = True,
    include: str | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Стандартизовать до 100 адресов одним запросом.

    Нужно отдельно выданное право на пакетную обработку (без права — ошибка 403).
    В норму засчитывается по числу адресов. Каждая строка читается как
    parse_address с extended=false: поиск по стране не включается, поэтому строка
    без города может дать другой ответ или пустой `results`. Если город известен,
    передайте его в `scope`.

    addresses                    — список адресов, до 100 строк по 200 символов.
    top_k                        — сколько кандидатов на строку, 1–10 (по умолчанию 1).
    scope, units, include, exclude — как у parse_address.
    """
    body = _params(
        addresses=addresses,
        top_k=top_k,
        scope=scope or None,
        units=None if units else False,
        include=_as_list(include),
        exclude=_as_list(exclude),
    )
    return _post("parse/batch", body)


@mcp.custom_route("/healthz", methods=["GET"], include_in_schema=False)
async def _healthz(request: Request) -> Response:
    """Liveness for the proxy and monitoring; does not touch the API and spends no quota."""
    return JSONResponse({"status": "ok", "version": VERSION})


def _env_list(name: str) -> list[str]:
    return [part.strip() for part in os.environ.get(name, "").split(",") if part.strip()]


class _PostOnly:
    """GET and DELETE on /mcp → 405, as the transport spec allows a server without a server-to-client stream.

    Without it the SDK keeps a GET stream open forever, though a stateless server never sends anything on it: every
    client that opens one holds a connection and a task until it disconnects.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == HTTP_PATH and scope["method"] in ("GET", "DELETE"):
            response = Response("Method Not Allowed: this server answers POST only", status_code=405,
                                headers={"Allow": "POST"})
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def http_app(host: str = "127.0.0.1") -> Starlette:
    """The remote-mode ASGI app: Streamable HTTP at /mcp plus /healthz.

    Stateless: every POST is a complete MCP exchange answered with JSON, no Mcp-Session-Id and no server-side
    session store, so any number of processes can serve behind one proxy. Tools never call back to the client,
    so nothing needs a session.
    """
    hosts = _env_list("QAIDA_MCP_ALLOWED_HOSTS")
    origins = _env_list("QAIDA_MCP_ALLOWED_ORIGINS")
    # Защита от DNS rebinding включена всегда, даже при --host 0.0.0.0: чужой Host — 421, чужой Origin — 403
    # (спецификация MCP требует проверять Origin). Запрос без Origin (так ходят серверы ChatGPT и claude.ai) проходит.
    local = ["127.0.0.1", "localhost", "[::1]"]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts + [f"{name}:*" for name in hosts + local],
        allowed_origins=origins + [f"http://{name}:*" for name in local],
    )
    app = mcp.streamable_http_app(
        streamable_http_path=HTTP_PATH,
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_BODY_BYTES,
        transport_security=security,
        host=host,
    )
    app.add_middleware(_PostOnly)
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["POST", "OPTIONS"],  # GET и DELETE на /mcp — 405 (_PostOnly)
            allow_headers=["Authorization", "X-Api-Key", "Content-Type", "Mcp-Protocol-Version", "Mcp-Session-Id",
                           "Mcp-Method", "Mcp-Name"],
            expose_headers=["Mcp-Session-Id", "Mcp-Protocol-Version", "WWW-Authenticate"],
            max_age=600,
        )
    return app


# Журналы, которые в удаленном режиме пишут лишнее: httpx на INFO — полный адрес запроса к API с адресом
# пользователя (q=) и координатами; SDK на INFO — «Terminating session: None» на каждый запрос без сессии.
QUIET_LOGGERS = ("httpx", "httpcore", "mcp.server.streamable_http")


def _enter_remote_mode() -> None:
    """Logging and key setup for --http: the environment key is dropped, not only ignored."""
    global API_KEY
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    if API_KEY:
        logger.warning("QAIDA_API_KEY is set but dropped in remote mode: every caller sends their own key")
    API_KEY = ""
    os.environ.pop("QAIDA_API_KEY", None)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="qaida-mcp", description="Qaida MCP server (stdio by default).")
    parser.add_argument("--http", action="store_true",
                        help="remote mode: Streamable HTTP at /mcp, the key comes from each request")
    parser.add_argument("--host", default="127.0.0.1", help="remote mode: address to listen on (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="remote mode: port (default 8000)")
    args = parser.parse_args(argv)
    if not args.http:
        mcp.run()
        return

    import uvicorn

    _enter_remote_mode()
    # access_log=False: адрес запроса не несет ключа, но клиенты, которые кладут ключ в URL, не должны попасть в лог.
    uvicorn.run(http_app(args.host), host=args.host, port=args.port, access_log=False, proxy_headers=True,
                forwarded_allow_ips="127.0.0.1")


if __name__ == "__main__":
    main()
