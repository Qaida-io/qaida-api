# Qaida API — examples

**English** · [Русский](README.md) · [Қазақша](README.kk.md)

Qaida is an HTTP API for Kazakhstan addresses. It takes a free-form address in Russian or Kazakh — with typos, abbreviations and noise — and returns the hierarchy "region → city → street → building" with KATO, RKO and RKA codes, postal codes and coordinates from the state address register. Suggestions as you type, lookup by postal code or RKA, and buildings near a point are included.

This repository holds ready-to-run examples, an [OpenAPI 3.1 description](openapi/qaida-public-v1.yaml) and a Postman collection. Full documentation: <https://qaida.io/docs>.

## What is inside

| Path | What |
| --- | --- |
| `openapi/qaida-public-v1.yaml`, `.json` | OpenAPI 3.1 description of the public endpoints (the same content in two formats) |
| `postman/` | Postman collection and environment |
| `examples/curl`, `python`, `javascript`, `php` | One short script per endpoint: parse, suggest, lookup, nearby, batch |

## Quick start (no key)

Without `QAIDA_API_KEY` the examples call the open demo (`/demo/*`): no key, limited per IP, shortened response. The demo is for getting acquainted only — do not build it into your product (Terms of Use, clause 3.5).

```bash
git clone https://github.com/qaida-io/qaida-api && cd qaida-api/examples
./curl/parse.sh
python3 python/parse.py          # Python 3.8+, standard library only
node javascript/parse.mjs        # Node.js 18+
php php/parse.php                # PHP 8+ with the curl extension
```

Or by hand:

```bash
curl -G https://api.qaida.io/demo/parse --data-urlencode "q=астана кабанбай батыра 11/5" -d top_k=1
```

## With an API key

Register at <https://qaida.io> and take the key in your account. Pass it in the `X-Api-Key` header on every request except `/demo/*`. The key is secret: call the API from your server, not from a browser page.

```bash
export QAIDA_API_KEY=...         # then the same scripts call /parse, /suggest, ... instead of /demo/*
./curl/parse.sh
```

`POST /parse/batch` (up to 100 addresses per request) needs a separate right, enabled on request to qaida@tenzor-ai.com; it has no demo variant.

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /parse` | Standardize one address |
| `GET /parse/region`, `/parse/city` | The same inside a region or a city given in `scope` (required) |
| `GET /parse/extended` | A street without a city is searched across the whole country |
| `POST /parse/batch` | Up to 100 addresses at once |
| `GET /suggest`, `/suggest/compact` | Suggestions while the user types; `compact` has shorter captions |
| `GET /suggest/region`, `/suggest/city`, `/suggest/extended`, `/suggest/compact/extended` | Suggestions inside a region or city, or across the country |
| `GET /lookup` | Address by new or old postal code, or by RKA |
| `GET /nearby` | Buildings near a point |
| `GET /demo/parse`, `/demo/suggest`, `/demo/parse/extended`, `/demo/suggest/extended`, `/demo/lookup`, `/demo/nearby` | Open demo, no key |

## Reading the response

- `point` is `[lon, lat]` — longitude first, as in GeoJSON. No coordinate: `[null, null]`.
- An address is confirmed down to the building if `match.level == "house"` and `match.type != "partial"`. An empty `results` is a normal `200`: the address was not found.
- Find a level in `hierarchy` by the node's `kind`, not by its position.
- If the city is known up front, pass it in `scope` instead of gluing it to the address string. `scope_conflict: true` means the string names a city outside `scope`.
- Some fields are closed by additional access (clause 3.6 of the Terms): their value arrives as the string `"*****"`. Handle it in place of `cadastre_number`, `land_cadastre_number`, `floors`, `flats_count`, `non_residential_count`, `market` and the apartment `rca`.

## Limits and errors

Rate limits are per account, not per IP. Retry only `429` (header `Retry-After`) and `503`; other codes will repeat. Use a timeout of about 5 seconds. Errors are `{"detail": ...}`: a string, or a list of `{type, loc, msg}` for invalid parameters (`422`). The examples show a retry loop in the small client of each language.

## For AI assistants and code generators

Use [`openapi/qaida-public-v1.yaml`](openapi/qaida-public-v1.yaml) as the source of truth for endpoints, parameters and response shapes; a machine-readable summary is also at <https://api.qaida.io/llms.txt>. Import the description into Postman (File → Import) or any OpenAPI 3.1 generator.

## License and terms

The code and files in this repository are under the [MIT License](LICENSE). Using the API is governed by the [Terms of Use](https://qaida.io/terms). Questions: qaida@tenzor-ai.com.
