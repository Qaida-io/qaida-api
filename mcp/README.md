# qaida-mcp

<!-- mcp-name: io.github.Qaida-io/qaida-mcp -->

[English](https://github.com/Qaida-io/qaida-api/blob/main/mcp/README.en.md)

MCP-сервер, который дает ИИ-агентам (Claude Code, Claude Desktop, Cursor, Gemini CLI и другим клиентам MCP)
доступ к API адресов Казахстана [Qaida](https://qaida.io) по Model Context Protocol (stdio).

Сервер — тонкий мост над HTTP-API `https://api.qaida.io`: справочников в памяти не держит и адреса сам не
разбирает, только вызывает API и отдает агенту JSON. Контракт API — [описание OpenAPI](https://api.qaida.io/openapi.json),
документация — <https://qaida.io/docs>, примеры на curl, Python, JavaScript и PHP — в [этом репозитории](https://github.com/Qaida-io/qaida-api/blob/main/README.md).

## Инструменты

| Инструмент | Ручки API | Что делает |
|---|---|---|
| `parse_address` | `/parse`, `/parse/extended`, `/parse/region`, `/parse/city` | Стандартизация адреса из свободной строки |
| `suggest_address` | `/suggest`, `/suggest/compact`, `/suggest/extended`, `/suggest/compact/extended`, `/suggest/region`, `/suggest/city` | Подсказки по частичному вводу |
| `lookup_address` | `/lookup` | Адрес по новому или старому почтовому индексу или РКА; здания ЖК по его названию |
| `nearby_addresses` | `/nearby` | Здания рядом с точкой |
| `parse_addresses_batch` | `POST /parse/batch` | До 100 адресов одним запросом (нужны ключ и право на пакеты) |

Ручку выбирают параметры инструмента:

- `nationwide=true` — улица без населенного пункта всегда ищется по всей стране (`/parse/extended`, `/suggest/extended`);
- `scope_level="region"` или `"city"` вместе со `scope` — поиск внутри области или города, когда название двусмысленно
  (`/parse/region`, `/parse/city`, `/suggest/region`, `/suggest/city`);
- `compact=true` у подсказок — короткая подпись для строки ввода (`/suggest/compact`).

Остальные параметры повторяют API: `top_k`, `limit`, `scope`, `extended`, `units`, `include`
(`prices`, `building_info`, `apartment`), `exclude`. Каждый инструмент описан в своей docstring — агент видит
параметры и формат ответа прямо в вызове.

## Быстрый старт

Нужен [uv](https://docs.astral.sh/uv/). `uvx` ставит сервер из [PyPI](https://pypi.org/project/qaida-mcp/), клонировать репозиторий не нужно.

```bash
export QAIDA_API_KEY="ключ-из-кабинета"
uvx qaida-mcp      # слушает stdio
```

## Ключ и расход запросов

Нужен персональный ключ из [кабинета](https://qaida.io/cabinet). Сервер передает его заголовком `X-Api-Key` только
на `api.qaida.io`. Без ключа инструменты не работают: запрос не отправляется, агент получает ошибку со ссылкой на
кабинет. Открытое демо `/demo/*` сервер не использует.

- **Расход.** Каждый успешный вызов засчитывается в суточную норму аккаунта или в пакет, так же, как запрос из
  своего кода: разбор, поиск по коду и по координате — в норму разбора, подсказки — в норму подсказок, пакетный
  разбор — по числу адресов. Сутки — по времени Алматы. График расхода — в кабинете.
- **Остаток.** Если API сообщает лимит (заголовки `RateLimit` и `RateLimit-Policy`), к ответу инструмента
  добавляется поле `_rate_limit`:

  ```json
  {"policy": "parse-day", "remaining": 187, "reset_s": 3600, "quota": 200, "window_s": 86400}
  ```

  `remaining` — сколько запросов осталось, `reset_s` — через сколько секунд счетчик обновится, `quota` и
  `window_s` — норма и ее окно. У ключа без суточной нормы и без пакета поля нет. Норма кончилась — ошибка 429
  со временем до повтора.
- **Подпись.** Запросы уходят с `User-Agent: qaida-mcp/<версия>`, поэтому в журнале API их видно отдельно от
  остальных запросов того же ключа.

Переменные окружения:

- `QAIDA_API_KEY` — персональный ключ (обязателен);
- `QAIDA_API_BASE` — базовый URL, по умолчанию `https://api.qaida.io`.

## Подключение к клиенту

### Claude Code

```bash
claude mcp add qaida --env QAIDA_API_KEY="$QAIDA_API_KEY" -- uvx qaida-mcp
```

### Claude Desktop, Cursor, Gemini CLI и другие клиенты stdio

```json
{
  "mcpServers": {
    "qaida": {
      "command": "uvx",
      "args": ["qaida-mcp"],
      "env": { "QAIDA_API_KEY": "ключ-из-кабинета" }
    }
  }
}
```

Claude Desktop читает этот блок из `claude_desktop_config.json`.

### Удаленный режим (Streamable HTTP)

Тот же сервер с теми же инструментами можно запустить как HTTP-сервис и подключать клиенты по адресу, без `uvx` на
машине пользователя:

```bash
QAIDA_MCP_ALLOWED_HOSTS=mcp.example.com uvx qaida-mcp --http --host 127.0.0.1 --port 8000
```

- Конечная точка — `/mcp` (Streamable HTTP, без сессий: каждый запрос — законченный обмен с ответом JSON),
  проверка живости — `GET /healthz`.
- Ключ присылает каждый клиент сам, заголовком `Authorization: Bearer <ключ>` или `X-Api-Key: <ключ>`. Ключ из
  `QAIDA_API_KEY` в этом режиме не используется никогда. Без ключа инструменты возвращают ошибку со ссылкой на
  кабинет, демо сервер не вызывает.
- `QAIDA_MCP_ALLOWED_HOSTS` — имена хоста, на которые сервер отвечает за обратным прокси (через запятую); без них
  принимается только localhost. `QAIDA_MCP_ALLOWED_ORIGINS` — origin браузерных клиентов для CORS, по умолчанию
  пусто.
- Запросы к API уходят с `User-Agent: qaida-mcp/<версия> (remote)`.

Пример подключения в Claude Code:

```bash
claude mcp add --transport http qaida https://mcp.qaida.io/mcp --header "Authorization: Bearer $QAIDA_API_KEY"
```

## Примеры вызовов

```
parse_address(q="астана кабанбай батыра 11/5")
parse_address(q="достык 8", nationwide=true)                              # дома 8 на улицах Достык разных городов
parse_address(q="абая 10", scope="алматинская", scope_level="region")     # только внутри области
parse_address(q="астана туран 46а кв 12", include="apartment")            # с квартирой из регистра
suggest_address(q="алматы абылай х", limit=5)
suggest_address(q="алматы достык 89", compact=true)                       # короткая подпись
lookup_address(q="Z05T9X8")
lookup_address(q="ЖК Хан Тенгри")                                       # здания ЖК, в complex — сам комплекс
nearby_addresses(lat=51.14006, lon=71.4133, limit=5)
parse_addresses_batch(addresses=["алматы достык 89", "астана ташенова 5"], scope="алматы")
```

`point` в ответе — пара `[lon, lat]` (порядок GeoJSON: сначала долгота). Адрес подтвержден до здания, если
`match.level` равен `"house"`, а `match.type` не `"partial"`.

Ошибки API (422 с объяснением, 401, 403, 404, 429 со временем до повтора) и недоступность сети инструмент
возвращает агенту текстом, а не падением.

## Разработка

```bash
cd mcp
uv sync
uv run pytest -q
```

К боевому API тесты не обращаются. Одни подменяют HTTP-клиент, другие запускают сервер по stdio и по HTTP и вызывают
каждый инструмент через локальную заглушку API [`tools/stub_api.py`](https://github.com/Qaida-io/qaida-api/blob/main/tools/stub_api.py). Заглушка отвечает 422 на любой
параметр, которого нет в описании API, поэтому расхождение инструментов с описанием ловится в CI.
