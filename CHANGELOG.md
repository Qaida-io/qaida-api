# История изменений

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/). Версия описания OpenAPI указана в `info.version`.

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

- `.github/workflows/check.yml` на каждый push, pull request и раз в сутки: линтер Redocly, `tools/check_repo.py` (YAML равен JSON, Postman, примеры и рецепты используют только пути и параметры описания, нет ключей и буквы «е с точками»), запуск демо-примеров на curl, Python, Node.js и PHP, оба рецепта.
