# Qaida API — examples

**English** · [Русский](README.md) · [Қазақша](README.kk.md)

[![check](https://github.com/qaida-io/qaida-api/actions/workflows/check.yml/badge.svg)](https://github.com/qaida-io/qaida-api/actions/workflows/check.yml) [![Run in Postman](https://run.pstmn.io/button.svg)](https://god.gw.postman.com/run-collection/25682684-bc559e24-9773-46d3-ad70-b9265360052b?action=collection%2Ffork&source=rip_markdown&collection-url=entityId%3D25682684-bc559e24-9773-46d3-ad70-b9265360052b%26entityType%3Dcollection%26workspaceId%3D44037302-6248-4102-96f4-655789955ced)

Qaida is an HTTP API for Kazakhstan addresses. It takes a free-form address in Russian or Kazakh — with typos, abbreviations and noise — and returns the hierarchy "region → city → street → building" with KATO, RKO and RKA codes, postal codes and coordinates from the state address register. Suggestions as you type, lookup by postal code or RKA, and buildings near a point are included.

This repository holds ready-to-run examples, two [recipes](#recipes), an [OpenAPI 3.1 description](openapi/qaida-public-v1.yaml) and a [Postman collection](https://www.postman.com/qaida-io/qaida-api). Full documentation: <https://qaida.io/docs>.

## What is inside

| Path | What |
| --- | --- |
| `openapi/qaida-public-v1.yaml`, `.json` | OpenAPI 3.1 description of the public endpoints (the same content in two formats) |
| `postman/` | Postman collection with saved responses, and an environment |
| `examples/curl`, `python`, `javascript`, `php` | One short script per endpoint: parse, suggest, lookup, nearby, batch; the names are the same in all four languages |
| `recipes/` | Two complete recipes: cleaning a CSV of addresses, and an autocomplete form |
| `tools/` | Repository checks (`check_repo.py`) and the Postman collection builder (`build_postman.py`) |
| `mcp/` | MCP server for AI agents (Claude, Cursor and others): parse, suggest, lookup and nearby as tools; needs a key |
| `sdk/python/` | Python library `qaida` (`pip install qaida`): every keyed endpoint except `/report`, address fields right on the result, retries and batches of any size; [README](sdk/python/README.en.md) |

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

`POST /parse/batch` (up to 100 addresses per request) needs a separate right, enabled on request to qaida@tenzor-ai.com; it has no demo variant. The scripts marked "key" in the table below have none either: without `QAIDA_API_KEY` they print "Задайте QAIDA_API_KEY" (set QAIDA_API_KEY) and call nothing.

## Endpoints

The script named in the third column lives in each of the folders `examples/curl`, `python`, `javascript` and `php` (with the extension of that language).

| Endpoint | What it does | Script |
| --- | --- | --- |
| `GET /parse` | Standardize one address | `parse` |
| `GET /parse` with `include` | Extra data: prices, year and floors, the apartment | `parse_include` (key) |
| `GET /parse/region` | The same inside a region given in `scope` (required) | — |
| `GET /parse/city` | The same inside a city given in `scope` (required) | `parse_city` (key) |
| `GET /parse/extended` | A street without a city is searched across the whole country; the response has a `search` block | `parse_extended` |
| `POST /parse/batch` | Up to 100 addresses at once | `batch` (key) |
| `GET /suggest` | Suggestions while the user types | `suggest` |
| `GET /suggest` with `units=true` | The apartments of a building among the suggestions | `suggest_units` (key) |
| `GET /suggest/compact` | The same suggestions with a short caption | `suggest_compact` (key) |
| `GET /suggest/region` | Suggestions inside a region given in `scope` | — |
| `GET /suggest/city` | Suggestions inside a city given in `scope` | `suggest_city` (key) |
| `GET /suggest/extended` | Suggestions across the country; the response has a `search` block | `suggest_extended` |
| `GET /suggest/compact/extended` | The same with a short caption | `suggest_compact_extended` (key) |
| `GET /lookup` | Address by new or old postal code, or by RKA; buildings of a residential complex by its name | `lookup` |
| `GET /nearby` | Buildings near a point | `nearby` |
| `GET /report` | A property report by RKA or address: number and years of sale deals, number of registrations and median deal prices per m² | `report` |
| `GET /demo/parse`, `/demo/suggest`, `/demo/parse/extended`, `/demo/suggest/extended`, `/demo/lookup`, `/demo/nearby`, `/demo/report` | Open demo, no key | the same scripts without `QAIDA_API_KEY` |

## Reading the response

- `point` is `[lon, lat]` — longitude first, as in GeoJSON. No coordinate: `[null, null]`.
- An address is confirmed down to the building if `match.level == "house"` and `match.type != "partial"`. An empty `results` is a normal `200`: the address was not found.
- Find a level in `hierarchy` by the node's `kind`, not by its position.
- If the city is known up front, pass it in `scope` instead of gluing it to the address string. `scope_conflict: true` means the string names a city outside `scope`.
- Some fields are closed by additional access (clause 3.6 of the Terms): their value arrives as the string `"*****"`. Handle it in place of `cadastre_number`, `land_cadastre_number`, `floors`, `flats_count`, `non_residential_count`, `market` and the apartment `rca`.

## Limits and errors

Rate limits are per account, not per IP. Retry only `429` (header `Retry-After`) and `503`; other codes will repeat. Use a timeout of about 5 seconds. Errors are `{"detail": ...}`: a string, or a list of `{type, loc, msg}` for invalid parameters (`422`). The examples show a retry loop in the small client of each language.

## Recipes

Small complete programs on top of the API: standard library only, nothing to install. Without a key both recipes run on the open demo.

| Recipe | What it does |
| --- | --- |
| [`recipes/csv-clean`](recipes/csv-clean) | Python: reads a CSV with an address column and appends the standard address, KATO, RKA, postal code, coordinate and match grade. With a key it sends batches of 100 through `/parse/batch`, or one by one through `/parse` if the key has no batch right; it retries `429` and `503` by `Retry-After`. Without a key it takes the first 5 rows |
| [`recipes/autocomplete-form`](recipes/autocomplete-form) | Node.js: an input with suggestions. A server on the built-in `http` proxies `/suggest` and `/parse`; the key is read from the environment and never reaches the browser |

```bash
python3 recipes/csv-clean/clean.py recipes/csv-clean/input.csv out.csv
node recipes/autocomplete-form/server.mjs      # http://127.0.0.1:3000
```

## Client in other languages

The OpenAPI description can generate a client. Below is the command for [OpenAPI Generator](https://openapi-generator.tech) in Docker; the generator is chosen with `-g`:

| Language | `-g` value |
| --- | --- |
| TypeScript | `typescript-fetch` |
| Java | `java` |
| C# | `csharp` |
| Go | `go` |

```bash
docker run --rm -v "$PWD:/local" openapitools/openapi-generator-cli generate \
  -i /local/openapi/qaida-public-v1.yaml -g typescript-fetch -o /local/out/typescript
```

The client passes the API key in the `X-Api-Key` header (the `ApiKeyAuth` security scheme of the description). Generated code is not stored in this repository. Support for OpenAPI 3.1 in generators is sometimes incomplete: check the result, and when in doubt rely on the description.

## For AI assistants and code generators

Use [`openapi/qaida-public-v1.yaml`](openapi/qaida-public-v1.yaml) as the source of truth for endpoints, parameters and response shapes; a machine-readable summary is also at <https://api.qaida.io/llms.txt>. Import the description into Postman (File → Import) or any OpenAPI 3.1 generator.

For agents that support MCP (Claude, Cursor and others) there is a ready server in [`mcp/`](mcp/README.en.md): parse, suggest, lookup and nearby as tools. It installs with a single `uvx` command, works with an API key and tells the agent how much of the daily quota is left.

## License and terms

The code and files in this repository are under the [MIT License](LICENSE). Using the API is governed by the [Terms of Use](https://qaida.io/terms). Questions: qaida@tenzor-ai.com. A mistake in an example or a wrong answer for an address can be filed as an issue from the template; report vulnerabilities as described in [SECURITY.md](SECURITY.md). Changes are in [CHANGELOG.md](CHANGELOG.md).
