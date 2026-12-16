# qaida — Python client for the Qaida API

**English** · [Русский](https://github.com/Qaida-io/qaida-api/blob/main/sdk/python/README.md)

A library for the [Qaida API](https://qaida.io/docs), which standardizes Kazakhstan addresses. It takes a free-form address in Russian or Kazakh (typos, abbreviations and extra words are fine). It returns the address from the national Address Register: the region → city → street → building hierarchy, KATO, RCO and RCA codes, the cadastre number, postcodes and coordinates.

## Install

```bash
pip install qaida
```

Python 3.10 or newer; the only dependency is `httpx`.

## API key

Get a key in the cabinet at <https://qaida.io/cabinet>. Pass it in the `QAIDA_API_KEY` environment variable or as `Qaida(api_key=...)`. The key is secret: call the API from your server, not from a browser page.

## Parse an address

```python
from qaida import Qaida

client = Qaida()                    # key from QAIDA_API_KEY

r = client.parse("астана кабанбай батыра 11/5")
best = r.best                       # the best candidate; None when the address is not found
best.confirmed                      # True: confirmed down to the building
best.lat, best.lon                  # 51.14006, 71.4133
best.city.name_ru                   # 'Астана'
best.street.name_ru                 # 'Қабанбай Батыр'
best.house.number                   # '11/5'
best.rca                            # 202100297954282
best.postcode, best.old_postcode    # 'Z05T9X8', '010000'
best.cato, best.rco                 # 710000000, 4000000237184
best.full_path_ru                   # 'Республика Казахстан, город республиканского значения Астана, ...'
```

Address levels are found by node kind, not by position in the hierarchy: `country`, `region`, `district`, `city`, `rural_district`, `locality` (village, settlement), `street`, `area` (microdistrict, housing estate), `house`, `apartment`. A missing level is `None`. Each level has `name_ru` and `name_kz`; the result has `full_path_ru` and `full_path_kz`.

Building fields are right on the result:

- always: `rca`, `cadastre_number`, `land_cadastre_number`, `postcode`, `old_postcode`, `cato`, `rco`;
- with `include=["building_info"]`: `year_built`, `floors`, `flats_count`, `non_residential_count`, `complex_name`;
- with `include=["prices"]`: `sale_m2`, `rent_m2`.

```python
r = client.parse("алматы достык 89б", include=["building_info", "prices"], exclude=["rco"])
```

### The full answer

```python
r.raw               # the API answer as a dict, unchanged
r.to_json()         # the same answer as one JSON line
print(r.pretty())   # indented, Cyrillic as is; print(r) prints the same
r.to_geojson()      # FeatureCollection: points and building outlines for a map
```

### Where to search

- `scope="алматы"`: search only inside one city or region, given by name, KATO code or `scope.uid` from a previous answer.
- `scope_level="city"` or `"region"`: which of the two is meant when the name is ambiguous ("Алматы" is a city and, in Kazakh, also a region). Requires `scope`.
- `nationwide=True`: a street without a locality is searched across the whole country.

## Suggestions, lookup by code, buildings nearby

```python
for s in client.suggest("алматы абылай х", limit=5):
    print(s.kind, s.text_ru)

client.suggest("дост", compact=True)               # a short label without the country and region
client.lookup("Z05T9X8")                           # by new postcode, RCA or old postcode
client.lookup("ЖК Хан Тенгри")                     # by residential complex name: up to 5 buildings, the complex in complex
client.nearby(lat=51.14006, lon=71.4133, limit=5)  # the nearest first, each with distance_m
```

An answer by complex name has `matched_by == "complex"`; `complex` holds the name, city, region and number of sale and rental listings, `house_count` is how many buildings of the complex are linked to the register. For an answer by code `complex` is `None`. When neither a code nor a complex matches, `lookup` raises `NotFoundError`.

## Many addresses

```python
result = client.parse_many(addresses, scope="алматы")
for item in result:
    if item.error:
        print(item.address, "- error:", item.error)
    elif item.best:
        print(item.address, "-", item.best.full_path_ru)
if not result.complete:
    print("Stopped:", result.error)
```

`parse_many` cuts the list into batches of 100 for `/parse/batch` and keeps the order; by default each address gets one candidate. Batches need a separate right, enabled on request at qaida@tenzor-ai.com. Without it the library parses the addresses one by one and gives the same answers. Batch parsing does not search a street across the country, like `parse(..., extended=False)`, so pass a known city in `scope`. When the quota runs out or the request itself is wrong (an unknown `scope`, for example), `complete` is `False`: what was parsed is kept, and the remaining addresses carry the reason in `error`.

## Errors and retries

| Exception | When |
| --- | --- |
| `AuthenticationError` | 401: no key, or the key is wrong or revoked |
| `PermissionDeniedError` | 403: the account lacks a right, such as batches |
| `NotFoundError` | 404: `lookup` found neither a code nor a complex |
| `InvalidRequestError` | 422: a parameter is out of range or not recognised; details in `errors` |
| `RateLimitError` | 429: the limit is exhausted; `retry_after` says in how many seconds to retry |
| `ServiceUnavailableError` | 503: the service is overloaded |
| `APIConnectionError`, `APITimeoutError` | the API cannot be reached |

Every exception inherits from `QaidaError`. Error answers carry `status_code`, `detail`, `request_id` (quote it when you write to support) and `rate_limit`.

The library retries 429 and 503 answers itself, by default up to two times, after the pause given in `Retry-After`. If the API asks to wait longer than `max_retry_wait` (30 seconds), the daily quota is over and `RateLimitError` is raised at once. A batch request is not retried after a broken connection, so the quota is not charged twice.

```python
client = Qaida(timeout=5, max_retries=3, max_retry_wait=10)
```

## Remaining quota

```python
r = client.parse("астана кабанбай батыра 11/5")
r.rate_limit        # RateLimit(policy='parse-day', remaining=187, reset_s=3600, quota=200, window_s=86400)
client.rate_limit   # the last known value
```

It is `None` when the account has no daily quota or package.

## Closed fields

Some fields need additional access (clause 3.6 of the [Terms of Use](https://qaida.io/terms)). Without it their value is `qaida.MASKED`. It is falsy in an `if`, but it is not `None`, so "no data" is not confused with "no access". In `raw` such a field stays the string `"*****"`.

```python
from qaida import MASKED

if best.floors is MASKED:
    ...
```

## Async client

```python
import asyncio
from qaida import AsyncQaida

async def main():
    async with AsyncQaida() as client:
        r = await client.parse("астана кабанбай батыра 11/5")
        print(r.best.full_path_ru)

asyncio.run(main())
```

`AsyncQaida` has the same methods and arguments as `Qaida`.

## Settings

`Qaida(api_key=None, *, base_url=None, timeout=10.0, max_retries=2, max_retry_wait=30.0, http_client=None)`

- `base_url` defaults to `QAIDA_API_BASE`, then `https://api.qaida.io`.
- `timeout` is 10 seconds per request. With your own `http_client` its timeout applies unless you pass `timeout`.
- `http_client` is your own `httpx.Client`, for example with a proxy; the library does not close it.
- The log goes to the `qaida` logger of the standard `logging` module: method, path, status, time and `request_id`. The key and addresses never reach the log.

The library does not use the open demo `/demo/*`: the demo must not be built into a product (clause 3.5 of the Terms).

## License

MIT. Use of the API is governed by the [Terms of Use](https://qaida.io/terms). Source code and examples in other languages: [Qaida-io/qaida-api](https://github.com/Qaida-io/qaida-api).
