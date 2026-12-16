# История изменений qaida (Python)

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/), версии — [SemVer](https://semver.org/lang/ru/).

## Не выпущено

- `lookup` по названию жилого комплекса (`client.lookup("ЖК Хан Тенгри")`, API с 17.12.2026): `LookupResponse.complex` — новый объект `Complex` (`name`, `city`, `region`, `adverts`), у ответа по коду — `None`; `matched_by` бывает `complex`. `NotFoundError` — ни кода, ни ЖК.

## 0.1.0 — 07.12.2026

Первая версия.

- `Qaida` и `AsyncQaida`: `parse`, `suggest`, `lookup`, `nearby`, `parse_batch` — все 13 ручек API с ключом; ручка выбирается по `scope_level`, `nationwide` и `compact`.
- Ответы — неизменяемые объекты: уровни адреса по виду узла, поля здания прямо на результате (`rca`, `cadastre_number`, `postcode`, `cato`, `rco` и другие), `lat` и `lon` вместо пары `[lon, lat]`, `confirmed`.
- Полный ответ: `raw`, `to_json()`, `pretty()`; `to_geojson()` для карты.
- `parse_many`: любое число адресов пачками по 100, порядок сохраняется; без права на пакеты — по одному с теми же ответами; при исчерпанной норме разобранное сохраняется.
- Ошибки по видам (`AuthenticationError`, `RateLimitError` и другие) с `request_id`; повтор 429 и 503 по `Retry-After`; остаток нормы из заголовков `RateLimit`.
- Закрытые по дополнительному доступу поля — `MASKED`, а не `None`.
- Ключ не попадает ни в журнал, ни в `repr` клиента; адреса в журнал не попадают. Открытое демо `/demo/*` не используется.
