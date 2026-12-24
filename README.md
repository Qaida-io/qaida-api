# Qaida API — примеры

[English](README.en.md) · **Русский** · [Қазақша](README.kk.md)

[![check](https://github.com/qaida-io/qaida-api/actions/workflows/check.yml/badge.svg)](https://github.com/qaida-io/qaida-api/actions/workflows/check.yml) [![Run in Postman](https://run.pstmn.io/button.svg)](https://god.gw.postman.com/run-collection/25682684-bc559e24-9773-46d3-ad70-b9265360052b?action=collection%2Ffork&source=rip_markdown&collection-url=entityId%3D25682684-bc559e24-9773-46d3-ad70-b9265360052b%26entityType%3Dcollection%26workspaceId%3D44037302-6248-4102-96f4-655789955ced)

Qaida — HTTP-API адресов Казахстана. Принимает адрес в свободной форме на русском или казахском — с опечатками, сокращениями и лишними словами — и возвращает иерархию «область → город → улица → здание» с кодами КАТО, РКО и РКА, почтовыми индексами и координатами из государственного адресного регистра. Есть подсказки по мере ввода, поиск по индексу или РКА и здания рядом с точкой.

В репозитории — готовые примеры, два [рецепта](#рецепты), [описание OpenAPI 3.1](openapi/qaida-public-v1.yaml) и [коллекция Postman](https://www.postman.com/qaida-io/qaida-api). Полная документация: <https://qaida.io/docs>.

## Что внутри

| Путь | Что |
| --- | --- |
| `openapi/qaida-public-v1.yaml`, `.json` | Описание OpenAPI 3.1 публичных ручек (одно и то же в двух форматах) |
| `postman/` | Коллекция Postman с сохраненными ответами и окружение |
| `examples/curl`, `python`, `javascript`, `php` | По короткому скрипту на ручку: разбор, подсказки, поиск по коду, рядом, пакет; названия одинаковые в четырех языках |
| `recipes/` | Два законченных рецепта: чистка CSV с адресами и форма с автодополнением |
| `tools/` | Проверки репозитория (`check_repo.py`) и сборка коллекции Postman (`build_postman.py`) |
| `mcp/` | MCP-сервер для ИИ-агентов (Claude, Cursor и другие): разбор, подсказки, поиск по коду и по координате как инструменты; нужен ключ |
| `sdk/python/` | Python-библиотека `qaida` (`pip install qaida`): все ручки с ключом, кроме `/report`, поля адреса прямо на результате, повторы и пакеты любого размера; [README](sdk/python/README.md) |

## Быстрый старт

Нужен ключ API. Бесплатный выдается в кабинете после регистрации на <https://qaida.io>; там же, на главной странице, API можно попробовать без ключа. Ключ передается в заголовке `X-Api-Key` в каждом запросе. Он секретный: вызывайте API со своего сервера, а не со страницы в браузере.

```bash
git clone https://github.com/qaida-io/qaida-api && cd qaida-api/examples
export QAIDA_API_KEY=...
./curl/parse.sh
python3 python/parse.py          # Python 3.8+, только стандартная библиотека
node javascript/parse.mjs        # Node.js 18+
php php/parse.php                # PHP 8+ с расширением curl
```

Или руками:

```bash
curl -G https://api.qaida.io/parse -H "X-Api-Key: $QAIDA_API_KEY" --data-urlencode "q=астана кабанбай батыра 11/5" -d top_k=1
```

Без `QAIDA_API_KEY` скрипты печатают подсказку, где взять ключ, и ничего не вызывают. Открытое демо (`/demo/*`) обслуживает только страницы qaida.io: на запрос из кода оно отвечает `403`.

Для `POST /parse/batch` (до 100 адресов в запросе) нужно отдельное право, оно включается по запросу на qaida@tenzor-ai.com.

## Ручки

Скрипт с названием из третьего столбца лежит в каждой из папок `examples/curl`, `python`, `javascript`, `php` (расширение свое у каждого языка).

| Ручка | Что делает | Скрипт |
| --- | --- | --- |
| `GET /parse` | Стандартизовать один адрес | `parse` |
| `GET /parse` с `include` | Дополнительные данные: цены, год и этажность, квартира | `parse_include` |
| `GET /parse/region` | То же внутри области из `scope` (обязателен) | — |
| `GET /parse/city` | То же внутри города из `scope` (обязателен) | `parse_city` |
| `GET /parse/extended` | Улица без города ищется по всей стране, в ответе блок `search` | `parse_extended` |
| `POST /parse/batch` | До 100 адресов за раз | `batch` |
| `GET /suggest` | Подсказки по мере ввода | `suggest` |
| `GET /suggest` с `units=true` | Среди подсказок квартиры дома | `suggest_units` |
| `GET /suggest/compact` | Те же подсказки с короткой подписью | `suggest_compact` |
| `GET /suggest/region` | Подсказки внутри области из `scope` | — |
| `GET /suggest/city` | Подсказки внутри города из `scope` | `suggest_city` |
| `GET /suggest/extended` | Подсказки по всей стране, в ответе блок `search` | `suggest_extended` |
| `GET /suggest/compact/extended` | То же с короткой подписью | `suggest_compact_extended` |
| `GET /lookup` | Адрес по новому или старому индексу, по РКА; здания ЖК по его названию | `lookup` |
| `GET /nearby` | Здания рядом с точкой | `nearby` |
| `GET /report` | Паспорт объекта недвижимости по РКА или адресу: число и годы сделок купли-продажи, число регистраций и медианы цены сделок за м² | `report` |

## Как читать ответ

- `point` — `[lon, lat]`: долгота первой, как в GeoJSON. Нет координаты — `[null, null]`.
- Адрес подтвержден до здания, если `match.level == "house"` и `match.type != "partial"`. Пустой `results` — нормальный `200`: адрес не найден.
- Нужный уровень в `hierarchy` ищите по `kind` узла, а не по позиции.
- Если город известен заранее, передайте его в `scope`, а не склеивайте со строкой адреса. `scope_conflict: true` — в строке назван город вне `scope`.
- Часть полей закрыта по дополнительному доступу (п. 3.6 Условий): их значение приходит строкой `"*****"`. Учитывайте это для `cadastre_number`, `land_cadastre_number`, `floors`, `flats_count`, `non_residential_count`, `market` и РКА квартиры.

## Лимиты и ошибки

Лимит частоты — на учетную запись, а не на IP. Повторять имеет смысл только `429` (заголовок `Retry-After`) и `503`; остальные коды при повторе вернутся теми же. Ставьте таймаут около 5 секунд. Ошибка — `{"detail": ...}`: строка либо, для неверных параметров (`422`), список `{type, loc, msg}`. Цикл повтора показан в маленьком клиенте на каждом языке.

## Рецепты

Небольшие законченные программы поверх API: только стандартная библиотека, ничего устанавливать не нужно. Обоим нужен ключ в `QAIDA_API_KEY`.

| Рецепт | Что делает |
| --- | --- |
| [`recipes/csv-clean`](recipes/csv-clean) | Python: читает CSV со столбцом адресов и дописывает стандартный адрес, КАТО, РКА, индекс, координату и оценку совпадения. Идет пачками по 100 через `/parse/batch`, без права на пакеты — по одному через `/parse`; `429` и `503` повторяет по `Retry-After` |
| [`recipes/autocomplete-form`](recipes/autocomplete-form) | Node.js: поле ввода с подсказками. Сервер на встроенном `http` проксирует `/suggest` и `/parse`; ключ читается из окружения и в браузер не попадает |

```bash
python3 recipes/csv-clean/clean.py recipes/csv-clean/input.csv out.csv
node recipes/autocomplete-form/server.mjs      # http://127.0.0.1:3000
```

## Клиент на других языках

Описание OpenAPI подходит для генерации клиента. Ниже — команда для [OpenAPI Generator](https://openapi-generator.tech) в Docker; генератор выбирается ключом `-g`:

| Язык | Значение `-g` |
| --- | --- |
| TypeScript | `typescript-fetch` |
| Java | `java` |
| C# | `csharp` |
| Go | `go` |

```bash
docker run --rm -v "$PWD:/local" openapitools/openapi-generator-cli generate \
  -i /local/openapi/qaida-public-v1.yaml -g typescript-fetch -o /local/out/typescript
```

Ключ API клиент передает в заголовке `X-Api-Key` (схема безопасности `ApiKeyAuth` в описании). Сгенерированный код в этом репозитории не хранится. Поддержка OpenAPI 3.1 у генераторов бывает неполной: проверьте результат, а при сомнениях сверяйтесь с описанием.

## Для ассистентов с ИИ и генераторов кода

Источник истины по ручкам, параметрам и форме ответов — [`openapi/qaida-public-v1.yaml`](openapi/qaida-public-v1.yaml); краткая сводка для машин есть и по адресу <https://api.qaida.io/llms.txt>. Описание можно импортировать в Postman (File → Import) или в любой генератор для OpenAPI 3.1.

Агентам с поддержкой MCP (Claude, Cursor и другие) — готовый сервер в [`mcp/`](mcp/README.md): разбор, подсказки, поиск по коду и по координате как инструменты. Ставится одной командой `uvx`, работает с ключом API и сообщает агенту остаток суточной нормы.

## Лицензия и условия

Код и файлы этого репозитория — под [лицензией MIT](LICENSE). Пользование API регулируют [Условия использования](https://qaida.io/terms). Вопросы: qaida@tenzor-ai.com. Ошибку в примере или неверный ответ для адреса можно завести как issue по шаблону; об уязвимостях пишите по [SECURITY.md](SECURITY.md). Изменения — в [CHANGELOG.md](CHANGELOG.md).
