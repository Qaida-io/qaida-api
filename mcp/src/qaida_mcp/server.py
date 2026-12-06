"""Qaida MCP server — bridge to the Qaida address API for AI agents.

Exposes the Qaida Kazakhstan address-standardization API as MCP tools.
The public contract is https://api.qaida.io/openapi.json.

- Every tool needs a personal key in ``QAIDA_API_KEY`` and calls the keyed API: ``/parse``,
  ``/suggest``, ``/lookup``, ``/nearby``, ``/parse/batch`` and their variants ``/extended``,
  ``/compact`` and the level endpoints ``/region``, ``/city``. The public ``/demo/*`` is never
  used: without a key a tool answers with an error that says where to get one.
- Requests carry ``User-Agent: qaida-mcp/<version>``, so the API logs can tell them apart.
- When the API reports a limit (``RateLimit`` / ``RateLimit-Policy`` headers), the remaining
  daily quota or package is added to the result as ``_rate_limit``.

Environment:
- ``QAIDA_API_KEY``  — personal key from the cabinet at https://qaida.io/cabinet (required).
- ``QAIDA_API_BASE`` — base URL, default ``https://api.qaida.io``.
"""
from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

BASE = os.environ.get("QAIDA_API_BASE", "https://api.qaida.io").rstrip("/")
API_KEY = os.environ.get("QAIDA_API_KEY", "").strip()
CABINET = "https://qaida.io/cabinet"

try:
    VERSION = version("qaida-mcp")
except PackageNotFoundError:
    VERSION = "0"
USER_AGENT = f"qaida-mcp/{VERSION}"

Level = Literal["region", "city"]

mcp = MCPServer(
    "qaida",
    description="Стандартизация адресов Казахстана: разбор, подсказки, поиск по коду и по координате.",
    instructions=(
        "Инструменты Qaida работают только с персональным ключом QAIDA_API_KEY. Если ключа нет, инструмент "
        f"вернет ошибку: попросите пользователя взять ключ в кабинете {CABINET} и добавить его в настройки "
        "MCP-клиента. Каждый успешный вызов тратит суточную норму или пакет аккаунта (пакетный разбор — по числу "
        "адресов). Если в ответе есть поле _rate_limit, в нем остаток: remaining — сколько запросов осталось, "
        "reset_s — через сколько секунд счетчик обновится, quota и window_s — норма и ее окно в секундах. "
        "Когда remaining близок к нулю, предупредите пользователя и не тратьте запросы на повторы; ошибка 429 "
        "значит, что норма исчерпана до reset_s."
    ),
    website_url="https://qaida.io/docs",
    version=VERSION,
)

_client = httpx.Client(timeout=30.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def _require_key() -> dict[str, str]:
    """Headers with the key; without a key the tool fails before any request is sent."""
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
    if response.status_code < 400:
        return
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
        message += f"; check QAIDA_API_KEY (the key is issued in the cabinet at {CABINET})"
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


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
def lookup_address(
    q: str,
    include: str | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Адрес по коду из реестра: новому или старому почтовому индексу или РКА.

    Вид кода определяется по самой строке: новый индекс A00A0A0 («Z05T9X8») —
    здание; РКА из 15 цифр — здание; старый индекс из 4–6 цифр («050010») —
    населенный пункт. Кода нет в реестре — ошибка 404, строка не похожа на код — 422.

    include, exclude — как у parse_address.
    """
    return _get("lookup", _params(q=q, include=include or None, exclude=exclude or None))


@mcp.tool()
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


@mcp.tool()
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


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
