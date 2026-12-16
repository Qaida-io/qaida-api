# qaida — Python-клиент Qaida API

[English](https://github.com/Qaida-io/qaida-api/blob/main/sdk/python/README.en.md) · **Русский**

Библиотека для [Qaida API](https://qaida.io/docs) — стандартизации адресов Казахстана. Принимает адрес в свободной форме на русском или казахском — с опечатками, сокращениями и лишними словами — и возвращает адрес из Адресного регистра: иерархию «область → город → улица → здание», коды КАТО, РКО и РКА, кадастровый номер, почтовые индексы и координаты.

## Установка

```bash
pip install qaida
```

Python 3.10 и новее, единственная зависимость — `httpx`.

## Ключ

Ключ выдается в кабинете на <https://qaida.io/cabinet>. Передайте его в переменной окружения `QAIDA_API_KEY` или аргументом `Qaida(api_key=...)`. Ключ секретный: вызывайте API со своего сервера, а не со страницы в браузере.

## Разбор адреса

```python
from qaida import Qaida

client = Qaida()                    # ключ из QAIDA_API_KEY

r = client.parse("астана кабанбай батыра 11/5")
best = r.best                       # лучший кандидат; None, если адрес не найден
best.confirmed                      # True: адрес подтвержден до здания
best.lat, best.lon                  # 51.14006, 71.4133
best.city.name_ru                   # 'Астана'
best.street.name_ru                 # 'Қабанбай Батыр'
best.house.number                   # '11/5'
best.rca                            # 202100297954282
best.postcode, best.old_postcode    # 'Z05T9X8', '010000'
best.cato, best.rco                 # 710000000, 4000000237184
best.full_path_ru                   # 'Республика Казахстан, город республиканского значения Астана, ...'
```

Уровни адреса ищутся по виду узла, а не по позиции в иерархии: `country`, `region`, `district`, `city`, `rural_district` (сельский округ), `locality` (село, поселок), `street`, `area` (микрорайон, жилой массив), `house`, `apartment`. Если уровня нет, возвращается `None`. У каждого уровня есть `name_ru` и `name_kz`, у результата — `full_path_ru` и `full_path_kz`.

Поля здания доступны прямо на результате:

- всегда: `rca`, `cadastre_number`, `land_cadastre_number`, `postcode`, `old_postcode`, `cato`, `rco`;
- с `include=["building_info"]`: `year_built`, `floors`, `flats_count`, `non_residential_count`, `complex_name`;
- с `include=["prices"]`: `sale_m2`, `rent_m2`.

```python
r = client.parse("алматы достык 89б", include=["building_info", "prices"], exclude=["rco"])
```

### Полный ответ

```python
r.raw               # ответ API как dict, без изменений
r.to_json()         # тот же ответ одной строкой JSON
print(r.pretty())   # с отступами, кириллица как есть; print(r) печатает так же
r.to_geojson()      # FeatureCollection: точки и контуры зданий для карты
```

### Где искать

- `scope="алматы"` — искать только внутри города или области: название, код КАТО или `scope.uid` из прошлого ответа.
- `scope_level="city"` или `"region"` — какой из двух вариантов имеется в виду, если название двусмысленно («Алматы» — город, а по-казахски еще и область). Нужен `scope`.
- `nationwide=True` — улица без населенного пункта ищется по всей стране.

## Подсказки, поиск по коду, здания рядом

```python
for s in client.suggest("алматы абылай х", limit=5):
    print(s.kind, s.text_ru)

client.suggest("дост", compact=True)               # короткая подпись без страны и области
client.lookup("Z05T9X8")                           # по новому индексу, РКА или старому индексу
client.lookup("ЖК Хан Тенгри")                     # по названию ЖК: до 5 зданий, в complex — сам комплекс
client.nearby(lat=51.14006, lon=71.4133, limit=5)  # ближние первыми, у каждого distance_m
```

Ответ по названию ЖК — `matched_by == "complex"`; в `complex` название, город, область и число объявлений о продаже и аренде, `house_count` — сколько зданий комплекса привязано к реестру. У ответа по коду `complex` — `None`. Если ни код, ни ЖК не нашлись, `lookup` бросает `NotFoundError`.

## Много адресов

```python
result = client.parse_many(addresses, scope="алматы")
for item in result:
    if item.error:
        print(item.address, "— ошибка:", item.error)
    elif item.best:
        print(item.address, "—", item.best.full_path_ru)
if not result.complete:
    print("Остановились:", result.error)
```

`parse_many` режет список на пачки по 100 адресов для `/parse/batch` и сохраняет порядок; по умолчанию на адрес приходит один кандидат. Для пакетов нужно отдельное право, оно включается по запросу на qaida@tenzor-ai.com. Без него библиотека разбирает адреса по одному, ответы при этом те же. Пакетный разбор не ищет улицу по всей стране, как `parse(..., extended=False)`, поэтому известный город передавайте в `scope`. Если норма кончилась или ошибка в самом запросе (например, неизвестный `scope`), `complete` равен `False`: разобранное сохраняется, а у остальных адресов в `error` указана причина.

## Ошибки и повторы

| Исключение | Когда |
| --- | --- |
| `AuthenticationError` | 401: нет ключа, ключ неверный или отозван |
| `PermissionDeniedError` | 403: у аккаунта нет права, например на пакеты |
| `NotFoundError` | 404: `lookup` не нашел ни кода, ни ЖК |
| `InvalidRequestError` | 422: параметр вне диапазона или не распознан; подробности в `errors` |
| `RateLimitError` | 429: лимит исчерпан; `retry_after` — через сколько секунд повторить |
| `ServiceUnavailableError` | 503: сервис перегружен |
| `APIConnectionError`, `APITimeoutError` | API недоступен по сети |

Все исключения наследуют `QaidaError`. У ошибок ответа есть `status_code`, `detail`, `request_id` (назовите его, если пишете в поддержку) и `rate_limit`.

Ответы 429 и 503 библиотека повторяет сама, по умолчанию до двух раз, после паузы из `Retry-After`. Если API просит ждать дольше `max_retry_wait` (30 секунд), значит, кончилась суточная норма, и `RateLimitError` приходит сразу. Пакетный запрос после обрыва связи не повторяется, чтобы норма не списалась дважды.

```python
client = Qaida(timeout=5, max_retries=3, max_retry_wait=10)
```

## Остаток нормы

```python
r = client.parse("астана кабанбай батыра 11/5")
r.rate_limit        # RateLimit(policy='parse-day', remaining=187, reset_s=3600, quota=200, window_s=86400)
client.rate_limit   # последний известный остаток
```

Если у аккаунта нет суточной нормы или пакета, здесь `None`.

## Закрытые поля

Часть полей открывается по дополнительному доступу (п. 3.6 [Условий использования](https://qaida.io/terms)). Без доступа их значение — `qaida.MASKED`. В условии `if` оно ложно, но это не `None`, поэтому «нет данных» не спутать с «нет доступа». В `raw` такое поле остается строкой `"*****"`.

```python
from qaida import MASKED

if best.floors is MASKED:
    ...
```

## Асинхронный клиент

```python
import asyncio
from qaida import AsyncQaida

async def main():
    async with AsyncQaida() as client:
        r = await client.parse("астана кабанбай батыра 11/5")
        print(r.best.full_path_ru)

asyncio.run(main())
```

У `AsyncQaida` те же методы и аргументы, что у `Qaida`.

## Настройки

`Qaida(api_key=None, *, base_url=None, timeout=10.0, max_retries=2, max_retry_wait=30.0, http_client=None)`

- `base_url` по умолчанию берется из `QAIDA_API_BASE`, иначе `https://api.qaida.io`.
- `timeout` — 10 секунд на запрос. Со своим `http_client` действует его таймаут, пока `timeout` не задан явно.
- `http_client` — свой `httpx.Client`, например с прокси; библиотека его не закрывает.
- Журнал пишется в логгер `qaida` стандартного `logging`: метод, путь, код ответа, время и `request_id`. Ключ и адреса в журнал не попадают.

Открытое демо `/demo/*` библиотека не использует: встраивать демо в продукт нельзя (п. 3.5 Условий).

## Лицензия

MIT. Пользование API регулируют [Условия использования](https://qaida.io/terms). Исходный код и примеры на других языках — в [Qaida-io/qaida-api](https://github.com/Qaida-io/qaida-api).
