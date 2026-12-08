# Выкат удаленного qaida-mcp на VPS за Caddy: черновик

Черновик для варианта, который выбрал владелец 08.12.2026 (см. [`../REMOTE.md`](../REMOTE.md)): контейнер рядом с API
на том же VPS, Caddy впереди, адрес `https://mcp.qaida.io/mcp`, ключ пользователя в заголовке. Ничего из этого не применялось: на сервер
никто не заходил, DNS не создан. Образ на сервере не собирался; шаги установки из `uv.lock` проверены локально
(`uv sync --locked --no-dev --no-editable`, запуск, `/healthz`, 405 на GET).

Файлы:

- [`Dockerfile`](Dockerfile) — образ из папки `mcp/`, зависимости строго по `uv.lock`, пользователь `nobody`, без ключа
  в окружении;
- [`compose.yml`](compose.yml) — сервис: порт только на `127.0.0.1:8765`, файловая система только для чтения, 256 МБ
  памяти, ротация журнала;
- [`Caddyfile`](Caddyfile) — блок `mcp.qaida.io`: TLS, тело до 512 КБ, наружу только `/mcp` и `/healthz`, заголовок
  `X-Api-Key` вырезается из журнала.

## Что нужно до выката

1. ~~«Да» владельца на хостинг и домен~~ — получено 08.12.2026: тот же VPS, `mcp.qaida.io`.
2. ~~Согласованные тексты для агентов~~ — одобрены 08.12.2026 (раздел «Что увидят агенты» в `REMOTE.md`).
3. Ветка влита в `main`. Выпуск 0.4.0 в PyPI для выката не обязателен: образ собирается из исходников по тегу или
   коммиту. Но версия в образе должна быть той, что уйдет в PyPI, иначе в журнале API подпись `qaida-mcp/<версия>`
   будет врать. Поэтому порядок: поднять версию → тег `mcp-v0.4.0` → собрать образ с этого тега.

## Запись DNS

Зона `qaida.io` обслуживается Cloudflare, и `api.qaida.io` уже идет через его прокси (по публичному DNS на 08.12.2026:
NS `*.ns.cloudflare.com`, адреса `104.21.x.x` и `172.67.x.x`, ответы с `server: cloudflare`). Для MCP нужна такая же
запись:

| Тип | Имя | Значение | Прокси | TTL |
|---|---|---|---|---|
| `A` | `mcp` | IPv4 VPS — тот же, на который указывает запись `api` | включен (оранжевое облако) | Auto |

`AAAA` не нужна: Cloudflare сам отдает клиентам IPv4 и IPv6, а коннекторы Claude ходят только по IPv4 — запись `A`
закрывает это.

**Проксировать через Cloudflare — да, как `api.qaida.io`.** Почему:

- **Не раскрыть адрес сервера.** Сейчас IP VPS спрятан за Cloudflare. Серая запись (только DNS) для `mcp` показала
  бы этот IP всем, и его можно было бы атаковать в обход Cloudflare, в том числе API.
- **Та же схема TLS, что у API.** Cloudflare принимает TLS от клиентов, Caddy — от Cloudflare. Блок `mcp.qaida.io`
  в Caddyfile должен получать сертификат так же, как блок `api.qaida.io` (если там Origin Certificate Cloudflare на
  `*.qaida.io` — та же строка `tls`; если ACME — Caddy получит сам). Режим SSL/TLS зоны — тот, что уже работает для
  API (ожидается Full strict).
- **Если доступ к 443 на VPS открыт только с адресов Cloudflare,** серая запись просто не заработает.
- **Ограничения прокси не мешают.** Таймаут ответа у Cloudflare — 100 секунд, вызов инструмента — до 30. Ответы
  JSON, а не поток SSE, буферизация не мешает. Тело запроса до 512 КБ — в пределах лимитов любого плана.

**Что проверить в Cloudflare до запуска** (защита от ботов может принять серверы Anthropic за ботов):

- **Bot Fight Mode / Super Bot Fight Mode, Browser Integrity Check, «I'm Under Attack».** Если что-то из этого включено
  на зону, запросы claude.ai к `mcp.qaida.io` могут получить проверку JavaScript (403/503 вместо ответа MCP).
  Browser Integrity Check и правила WAF снимаются правилом-исключением на хост `mcp.qaida.io`. Bot Fight Mode на
  бесплатном плане исключением не снимается — если он включен, проверить шаг 7 ниже до объявления адреса.
- **Кеш.** `POST` Cloudflare не кеширует, `/healthz` — короткий JSON; правило «Bypass cache» для хоста `mcp`
  на всякий случай.
- **Журналы Cloudflare** заголовки запросов по умолчанию не хранят; Logpush, если включен, не должен выгружать
  `Authorization` и `X-Api-Key`.

Проверка после создания: `dig +short mcp.qaida.io A` — адреса Cloudflare, как у `api.qaida.io`, а не IP VPS.

## Шаги

1. **DNS** — запись из раздела выше.
2. **Образ.** На VPS, в клоне репозитория:

   ```bash
   git fetch --tags && git checkout mcp-v0.4.0
   docker build -f mcp/deploy/Dockerfile -t qaida-mcp:0.4.0 mcp
   ```

3. **Сервис.** Блок из `compose.yml` — в compose-файл сервера (или отдельным файлом рядом):

   ```bash
   QAIDA_MCP_VERSION=0.4.0 docker compose up -d qaida-mcp
   docker compose ps qaida-mcp          # STATUS: healthy
   curl -s http://127.0.0.1:8765/healthz
   ```

   Если Caddy работает в контейнере, а не на хосте, вместо проброса порта — общая сеть docker и
   `reverse_proxy qaida-mcp:8000` в Caddyfile.
4. **Caddy.** Блок из `Caddyfile` — в конфигурацию Caddy, затем:

   ```bash
   caddy validate --config /etc/caddy/Caddyfile
   caddy reload --config /etc/caddy/Caddyfile
   ```

   Сертификат — так же, как у блока `api.qaida.io` (см. «Запись DNS»).

## Проверка на публичном адресе

Пока проверка не пройдена, адрес нигде не публикуется: блока `remotes` в `server.json` нет, в README и каталогах — только
`uvx`. Ключ для проверки — свой тестовый ключ из кабинета; в командах ниже он в переменной `QAIDA_API_KEY`.

1. **Живость и версия.**

   ```bash
   curl -s https://mcp.qaida.io/healthz
   # {"status":"ok","version":"0.4.0"}
   ```

2. **Список инструментов без ключа** (в API не ходит):

   ```bash
   curl -s https://mcp.qaida.io/mcp \
     -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
     -H 'MCP-Protocol-Version: 2025-11-25' \
     -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
   ```

   Ждем 5 инструментов: `parse_address`, `suggest_address`, `lookup_address`, `nearby_addresses`,
   `parse_addresses_batch`, у каждого `"readOnlyHint":true`.
3. **Вызов без ключа** — та же команда с телом
   `{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"lookup_address","arguments":{"q":"Z05T9X8"}}}`.
   Ждем `"isError":true` и текст «No Qaida API key in the request ... https://qaida.io/cabinet». В журнале API
   запроса нет.
4. **Вызов с ключом** — то же тело и заголовок `-H "Authorization: Bearer $QAIDA_API_KEY"`. Ждем адрес по индексу
   Z05T9X8 и поле `_rate_limit`, если у ключа есть суточная норма.
5. **Лишнее закрыто.** `curl -s -o /dev/null -w '%{http_code}\n' https://mcp.qaida.io/mcp` — 405;
   `https://mcp.qaida.io/` — 404.
6. **Claude Code.**

   ```bash
   claude mcp add --transport http qaida-remote https://mcp.qaida.io/mcp --header "Authorization: Bearer $QAIDA_API_KEY"
   ```

   В сессии попросить разобрать адрес («разбери адрес астана кабанбай батыра 11/5») и убедиться, что вызван
   `parse_address`. Потом `claude mcp remove qaida-remote`.
7. **claude.ai.** Настройки → Connectors → добавить пользовательский коннектор (custom connector): адрес
   `https://mcp.qaida.io/mcp`, аутентификация — API key, заголовок `Authorization` с префиксом `Bearer`, значение —
   ключ. Названия пунктов меню могут отличаться; на тарифе Free доступен один пользовательский коннектор. Заголовки
   коннектора потом не редактируются: чтобы сменить ключ, коннектор удаляют и добавляют заново. В новом чате
   включить коннектор и попросить разобрать адрес; посмотреть, как Claude показывает вызов (заголовок «Разбор
   адреса», спрашивает ли разрешение). Отдельно проверить коннектор с неверным ключом: ответ про 401 и настройки коннектора.
8. **Журнал API.** Запросы шагов 4, 6 и 7 — с `User-Agent: qaida-mcp/0.4.0 (remote)` и списаны с тестового ключа; в
   графике расхода кабинета они видны.
9. **Ключ нигде не записан.**

   ```bash
   grep -c "$QAIDA_API_KEY" /var/log/caddy/mcp.qaida.io.log      # 0
   docker compose logs qaida-mcp | grep -c "$QAIDA_API_KEY"     # 0
   ```

10. **ChatGPT** — не проверяем: без OAuth он не может передать ключ (решение владельца — позже).

После проверки: добавить `remotes` в `server.json`, адрес — в README, при желании — `/healthz` в мониторинг доступности.

## Откат

API не меняется, поэтому откат касается только MCP.

- **Выключить удаленный режим целиком:**

  ```bash
  docker compose stop qaida-mcp && docker compose rm -f qaida-mcp
  # убрать блок mcp.qaida.io из Caddyfile
  caddy reload --config /etc/caddy/Caddyfile
  ```

  Подключенные коннекторы начнут получать ошибку соединения. Запись DNS можно оставить: без блока в Caddy
  Cloudflare вернет ошибку источника. stdio (`uvx qaida-mcp`) это
  не затрагивает.
- **Вернуть прошлую версию:** образы держать с тегом версии и не удалять предыдущий;
  `QAIDA_MCP_VERSION=<прошлая> docker compose up -d qaida-mcp`.
- **Если адрес уже в `server.json`:** откатить `remotes` и выпустить патч-версию, иначе реестр будет показывать
  нерабочий адрес.
