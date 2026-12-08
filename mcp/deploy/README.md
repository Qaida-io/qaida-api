# Выкат удаленного qaida-mcp на VPS за Caddy

Пакет для варианта, который выбрал владелец 08.12.2026 (см. [`../REMOTE.md`](../REMOTE.md)): контейнер рядом с API
на том же VPS, Caddy впереди, адрес `https://mcp.qaida.io/mcp`, ключ пользователя в заголовке. Caddyfile и compose
приведены к тому, как устроен прод (Caddy в контейнере `qaida-caddy` с `network_mode: host`, admin off, auto_https off,
без журнала; API на ядре 0). Из этой ветки на сервер ничего не применялось. Образ на сервере не собирался; шаги
установки из `uv.lock` проверены локально (`uv sync --locked --no-dev --no-editable`, запуск, `/healthz`, 405 на GET).

Файлы:

- [`Dockerfile`](Dockerfile) — образ из папки `mcp/`, зависимости строго по `uv.lock`, пользователь `nobody`, без ключа
  в окружении;
- [`compose.yml`](compose.yml) — отдельный проект compose `qaida-mcp`, версия образа в самом файле: порт только на
  `127.0.0.1:8765`, файловая система только для чтения, ядро 1, 256 МБ памяти, предел процессов, ротация журнала;
- [`Caddyfile`](Caddyfile) — блок `https://mcp.qaida.io` под Caddy на проде (`network_mode: host`, admin off,
  auto_https off): `bind 0.0.0.0`, сертификат Origin CA из `/tls`, тело до 512 КБ, наружу только `/mcp` и
  `/healthz`. Журнала у блока нет, как и у `api.qaida.io`.

## Что нужно до выката

1. ~~«Да» владельца на хостинг и домен~~ — получено 08.12.2026: тот же VPS, `mcp.qaida.io`.
2. ~~Согласованные тексты для агентов~~ — одобрены 08.12.2026 (раздел «Что увидят агенты» в `REMOTE.md`).
3. Ветка влита в `main` (версия 0.4.0 поднята в ней). Выпуск в PyPI для выката не обязателен: образ собирается из
   исходников. Но версия в образе должна быть той, что уйдет в PyPI, иначе в журнале API подпись
   `qaida-mcp/<версия>` будет врать. Поэтому порядок: слияние → тег `mcp-v0.4.0` → собрать образ с этого тега.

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
- **Та же схема TLS, что у API.** Cloudflare принимает TLS от клиентов, Caddy — от Cloudflare. Сертификат Origin CA
  на `mcp.qaida.io` уже выпущен и лежит на сервере в `/opt/qaida/ingress/tls` (в контейнере Caddy — `/tls/mcp.pem`,
  `/tls/mcp.key`). Сертификат Origin CA принимает только Cloudflare, поэтому серая запись дала бы клиентам ошибку
  TLS. Режим SSL/TLS зоны — тот, что уже работает для API.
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

3. **Сервис** — отдельный проект compose, API он не трогает. Файл положить, например, в `/opt/qaida/mcp/`:

   ```bash
   install -D -m 644 mcp/deploy/compose.yml /opt/qaida/mcp/compose.yml
   docker compose -p qaida-mcp -f /opt/qaida/mcp/compose.yml up -d
   docker compose -p qaida-mcp -f /opt/qaida/mcp/compose.yml ps     # STATUS: healthy
   curl -s http://127.0.0.1:8765/healthz
   ```

   Перед этим сверить ядра с README сервера: в `compose.yml` стоит `cpuset: "1"` (ядро 0 — у API, 1 — у Caddy).
4. **Caddy.** Caddyfile на сервере правится на месте: в нем блок API и маршруты карт, заменять его файлом из
   репозитория нельзя. Файл смонтирован в `qaida-caddy` одиночным bind, поэтому новый текст пишется в тот же inode:
   `sed -i` и редакторы, которые сохраняют через новый файл, меняют inode, и контейнер продолжит видеть старый файл.

   ```bash
   # где лежит Caddyfile на хосте
   docker inspect -f '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}' qaida-caddy
   CADDYFILE=/opt/qaida/ingress/Caddyfile            # путь из вывода выше
   cp -p "$CADDYFILE" "$CADDYFILE.bak-$(date +%Y%m%d%H%M)"
   cp -p "$CADDYFILE" /tmp/Caddyfile.new
   cat mcp/deploy/Caddyfile >> /tmp/Caddyfile.new    # блок https://mcp.qaida.io в конец
   cp /tmp/Caddyfile.new "$CADDYFILE"                 # cp поверх: тот же inode
   docker exec qaida-caddy caddy validate --config /etc/caddy/Caddyfile
   docker exec qaida-caddy kill -USR1 1               # перечитать конфигурацию
   ```

   Перечитывать именно `docker exec qaida-caddy kill -USR1 1`: `docker kill -s USR1` помечает контейнер
   остановленным вручную, и после перезагрузки сервера он не поднимется; `caddy reload` не работает, admin выключен.
   Если `validate` ругается — вернуть копию `.bak-…` тем же `cp` и ничего не перечитывать.

   Проверка с самого сервера, в обход Cloudflare (`-k`: сертификат Origin CA проверяет только Cloudflare):

   ```bash
   curl -sk --resolve mcp.qaida.io:443:127.0.0.1 https://mcp.qaida.io/healthz     # {"status":"ok",...}
   curl -sk --resolve api.qaida.io:443:127.0.0.1 -o /dev/null -w '%{http_code}\n' https://api.qaida.io/openapi.json   # API жив: 200
   ```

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
9. **В журнале контейнера нет ключа и адресов** (журнала у Caddy нет).

   ```bash
   docker compose -p qaida-mcp -f /opt/qaida/mcp/compose.yml logs | grep -c -e "$QAIDA_API_KEY" -e 'q=' -e Z05T9X8   # 0
   ```

10. **ChatGPT** — не проверяем: без OAuth он не может передать ключ (решение владельца — позже).

После проверки: добавить `remotes` в `server.json`, адрес — в README, при желании — `/healthz` в мониторинг доступности.

## Откат

API не меняется, поэтому откат касается только MCP.

- **Выключить удаленный режим целиком:**

  ```bash
  docker compose -p qaida-mcp -f /opt/qaida/mcp/compose.yml down
  # блок https://mcp.qaida.io убрать из Caddyfile на месте (копия → правка копии → cp поверх, как в шаге 4)
  docker exec qaida-caddy caddy validate --config /etc/caddy/Caddyfile
  docker exec qaida-caddy kill -USR1 1
  ```

  Подключенные коннекторы начнут получать ошибку соединения. Запись DNS можно оставить: без блока в Caddy
  Cloudflare вернет ошибку источника. stdio (`uvx qaida-mcp`) это
  не затрагивает.
- **Вернуть прошлую версию:** образы держать с тегом версии и не удалять предыдущий; в `compose.yml` вернуть строку
  `image: qaida-mcp:<прошлая>` и `docker compose -p qaida-mcp -f /opt/qaida/mcp/compose.yml up -d`.
- **Если адрес уже в `server.json`:** откатить `remotes` и выпустить патч-версию, иначе реестр будет показывать
  нерабочий адрес.

## Записи выката

- **08.12.2026, 0.4.0 — первый выкат** (решение владельца «Да, запускай»). Тег `mcp-v0.4.0` (main `6d37c56b`), PyPI и
  реестр MCP — 0.4.0. На VPS: исходники `/opt/qaida-mcp/src-0.4.0`, образ `qaida-mcp:0.4.0`, сервис
  `docker compose -p qaida-mcp -f /opt/qaida-mcp/compose.yml`. Сертификат Cloudflare Origin CA на `mcp.qaida.io`
  (до 2041) — `/opt/qaida/ingress/tls/mcp.pem` и `mcp.key` (ключ создан на сервере). Блок `mcp.qaida.io` дописан в
  `/opt/qaida/deploy/Caddyfile`, копия до правки — `Caddyfile.bak-20261208-mcp`; `validate` и `kill -USR1 1` прошли,
  api.qaida.io после перечитывания отвечает 200. DNS: `A mcp` → тот же IPv4, что `api`, через прокси. Режим SSL зоны —
  Full; Bot Fight Mode выключен.
  Проверено снаружи: `/healthz` 0.4.0, GET `/mcp` 405, `/` 404, 5 инструментов; без ключа и с неверным ключом —
  одобренные ошибки без запроса в API; с тестовым ключом `deploy-smoke-plain` `/lookup` и `/parse` дали 200, в журнале
  API — `qaida-mcp/0.4.0 (remote)`; ключа нет ни в журнале MCP, ни в журнале Caddy.
  Не проверено: коннектор claude.ai (шаг 7) — делает владелец со своим ключом; блок `remotes` в `server.json` и адрес в
  README — после этой проверки.
