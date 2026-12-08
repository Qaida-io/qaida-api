# Выкат удаленного qaida-mcp на VPS за Caddy: черновик

Черновик для рекомендованного варианта из [`../REMOTE.md`](../REMOTE.md): контейнер рядом с API на том же VPS, Caddy
впереди, адрес `https://mcp.qaida.io/mcp`, ключ пользователя в заголовке. Ничего из этого не применялось: на сервер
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

1. «Да» владельца на хостинг (вариант A) и домен `mcp.qaida.io`.
2. Согласованные тексты для агентов (раздел «Что увидят агенты» в `REMOTE.md`).
3. Ветка влита в `main`. Выпуск 0.4.0 в PyPI для выката не обязателен: образ собирается из исходников по тегу или
   коммиту. Но версия в образе должна быть той, что уйдет в PyPI, иначе в журнале API подпись `qaida-mcp/<версия>`
   будет врать. Поэтому порядок: поднять версию → тег `mcp-v0.4.0` → собрать образ с этого тега.

## Шаги

1. **DNS.** Запись `A` `mcp.qaida.io` → IPv4 VPS. Коннекторы Claude ходят только по IPv4; `AAAA` не обязательна.
   Проверка: `dig +short mcp.qaida.io A`.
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

   Сертификат Caddy получит сам при первом запросе (нужны открытые 80 и 443).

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

  Подключенные коннекторы начнут получать ошибку соединения. Запись DNS можно оставить. stdio (`uvx qaida-mcp`) это
  не затрагивает.
- **Вернуть прошлую версию:** образы держать с тегом версии и не удалять предыдущий;
  `QAIDA_MCP_VERSION=<прошлая> docker compose up -d qaida-mcp`.
- **Если адрес уже в `server.json`:** откатить `remotes` и выпустить патч-версию, иначе реестр будет показывать
  нерабочий адрес.
