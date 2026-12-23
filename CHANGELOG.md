# История изменений

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/). Версия описания OpenAPI указана в `info.version`.

## Не выпущено

### Описание API

- Новые ручки `/report` и `/demo/report`: паспорт объекта недвижимости по РКА или адресу — число и годы сделок купли-продажи, число регистраций, медианы цены сделок за м², сведения о доме; остальное — по дополнительному доступу, строкой `"*****"` (схемы `ReportResponse` и `DemoReportResponse`). У ручки два примера ответа: без дополнительного доступа и с ним, данные вымышленные. API отдает это с 23.12.2026.
- `/lookup` и `/demo/lookup` ищут и по названию жилого комплекса (`ЖК Хан Тенгри`): `matched_by` — `complex`, блок `complex` (схема `ComplexInfo`), до 5 зданий; у ответа по коду поля `complex` нет. Слова без кода и без ЖК — `404` вместо `422`. У демо — суточные лимиты на IP поверх часовых: 150 разборов и 1000 подсказок. API отдает это с 17.12.2026.
- Заголовки ответа `X-Request-Id`, `RateLimit-Policy` и `RateLimit` в `components.headers`; каждый ответ каждой ручки ссылается на все три. В описании — абзац об именах политик в разделе «Лимиты» и раздел «Номер запроса». API отдает эти заголовки с 07.12.2026.

### MCP-сервер

- `lookup_address` ищет и по названию жилого комплекса: в описании инструмента — как читать `matched_by: complex` и блок `complex`; заголовок «Адрес по коду или названию ЖК»; описание в реестре MCP (`server.json`) упоминает ЖК. Новый выпуск — отдельно.
- Папка `mcp/`: MCP-сервер для ИИ-агентов — разбор, подсказки, поиск по коду и по координате как инструменты. Работает только с ключом API (открытое демо не использует), подписывает запросы `qaida-mcp/<версия>` и отдает агенту остаток суточной нормы из заголовков `RateLimit` полем `_rate_limit`. Ставится через `uvx` прямо из репозитория; в CI каждый инструмент вызывается по stdio на локальной заглушке.
- Выпуск по тегу `mcp-vX.Y.Z` (`.github/workflows/publish-mcp.yml`): тесты, пакет `qaida-mcp` в PyPI по Trusted Publishing и запись `io.github.Qaida-io/qaida-mcp` в реестре MCP (`mcp/server.json`) по OIDC GitHub Actions, без токенов в секретах.
- `qaida-mcp` в PyPI (0.3.0, 0.3.1) и в реестре MCP; README ставит сервер командой `uvx qaida-mcp`.

### Python-библиотека

- `LookupResponse.complex` — объект `Complex` (`name`, `city`, `region`, `adverts`) у ответа по названию ЖК, `None` у ответа по коду; сверка с описанием — схема `ComplexInfo`. Новый выпуск — отдельно.
- Папка `sdk/python/`: библиотека `qaida` для Python 3.10+ — синхронный и асинхронный клиент ко всем ручкам с ключом, поля адреса прямо на результате, полный ответ и `pretty()`, `parse_many` для списков любой длины, ошибки по видам и повторы 429 и 503. Тесты в CI на Python 3.10 и 3.14 на `httpx.MockTransport` и локальной заглушке; таблица ручек библиотеки сверяется с описанием OpenAPI.
- Выпуск по тегу `python-vX.Y.Z` (`.github/workflows/publish-python.yml`): тесты и пакет `qaida` в PyPI по Trusted Publishing.

### Примеры и Postman

- Скрипт `report` на curl, Python, JavaScript и PHP: без ключа ходит в `/demo/report`.
- В коллекции Postman — папка «Недвижимость» (`GET /report`) и `GET /demo/report`.

### Проверки

- Ежедневная проверка сверяет `openapi/qaida-public-v1.json` с опубликованными https://qaida.io/openapi.json и https://api.qaida.io/openapi.json и падает, если копии разошлись.

### Postman

- Описание коллекции ссылается на https://qaida.io/openapi.json и этот репозиторий вместо пути внутри репозитория.

## 1.0.0 — 05.12.2026

Первая версия.

### Описание API

- `openapi/qaida-public-v1.json` и `.yaml`: OpenAPI 3.1, 19 путей — `/parse*`, `/suggest*`, `/lookup`, `/nearby` и открытое демо `/demo/*`.

### Примеры

- `examples/`: тринадцать скриптов на curl, Python, JavaScript и PHP — разбор (`/parse`, `/parse/extended`, `/parse/city`, `/parse` с `include`), пакет (`/parse/batch`), подсказки (`/suggest`, `/suggest/extended`, `/suggest/compact`, `/suggest/compact/extended`, `/suggest/city`, подсказки квартир `units=true`), `/lookup`, `/nearby`. Без `QAIDA_API_KEY` скрипты ходят в демо; для ручек без демо-варианта печатают, что нужен ключ.
- `postman/`: коллекция с сохраненными ответами и окружение. Собирается `tools/build_postman.py` из примеров описания.

### Рецепты

- `recipes/csv-clean/`: чистка CSV с адресами (пачки `/parse/batch` либо одиночный `/parse`, повтор по `Retry-After`).
- `recipes/autocomplete-form/`: форма с автодополнением и прокси на Node.js, ключ остается на сервере.

### Проверки

- `.github/workflows/check.yml`: линтер Redocly и `tools/check_repo.py` (YAML равен JSON, Postman, примеры и рецепты используют только пути и параметры описания, нет ключей и буквы «е с точками»); все примеры на curl, Python, Node.js и PHP и оба рецепта идут на локальной заглушке `tools/stub_api.py` на каждый push и pull request, к боевому API при этом ни одного запроса. Живое демо проверяется раз в сутки и вручную (`tools/run_examples.sh live`): пауза между запросами не меньше 2,2 с, бюджет 100 запросов, при ответе 429 один повтор после `Retry-After`.
