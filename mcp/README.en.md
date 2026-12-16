# qaida-mcp

[Русский](https://github.com/Qaida-io/qaida-api/blob/main/mcp/README.md)

An MCP server that gives AI agents (Claude Code, Claude Desktop, Cursor, Gemini CLI and other MCP clients) access to
the [Qaida](https://qaida.io) Kazakhstan address API over the Model Context Protocol (stdio).

The server is a thin bridge over the HTTP API `https://api.qaida.io`: it keeps no reference data in memory and does
not parse addresses itself, it only calls the API and returns JSON to the agent. API contract — the
[OpenAPI description](https://api.qaida.io/openapi.json), documentation — <https://qaida.io/docs>, examples in curl,
Python, JavaScript and PHP — in [this repository](https://github.com/Qaida-io/qaida-api/blob/main/README.en.md).

## Tools

| Tool | API endpoints | What it does |
|---|---|---|
| `parse_address` | `/parse`, `/parse/extended`, `/parse/region`, `/parse/city` | Standardizes an address from a free-form string |
| `suggest_address` | `/suggest`, `/suggest/compact`, `/suggest/extended`, `/suggest/compact/extended`, `/suggest/region`, `/suggest/city` | Suggestions for partial input |
| `lookup_address` | `/lookup` | Address by new or old postcode or by RCA; buildings of a residential complex by its name |
| `nearby_addresses` | `/nearby` | Buildings near a point |
| `parse_addresses_batch` | `POST /parse/batch` | Up to 100 addresses in one request (needs a key with batch access) |

The tool parameters choose the endpoint:

- `nationwide=true` — a street without a named locality is always searched across the whole country (`/parse/extended`, `/suggest/extended`);
- `scope_level="region"` or `"city"` together with `scope` — search inside a region or a city when the name is ambiguous
  (`/parse/region`, `/parse/city`, `/suggest/region`, `/suggest/city`);
- `compact=true` for suggestions — a short caption for an input field (`/suggest/compact`).

The other parameters mirror the API: `top_k`, `limit`, `scope`, `extended`, `units`, `include`
(`prices`, `building_info`, `apartment`), `exclude`. Each tool is described in its docstring, so the agent sees the
parameters and the response shape right in the call. The tool descriptions are in Russian, like the API texts.

## Quick start

You need [uv](https://docs.astral.sh/uv/). `uvx` installs the server from [PyPI](https://pypi.org/project/qaida-mcp/), no need to
clone the repository.

```bash
export QAIDA_API_KEY="your-key-from-the-cabinet"
uvx qaida-mcp      # serves stdio
```

## Key and request usage

You need a personal key from the [cabinet](https://qaida.io/cabinet). The server sends it in the `X-Api-Key` header
to `api.qaida.io` only. Without a key the tools do not work: no request is sent, and the agent gets an error that
points to the cabinet. The server never uses the open `/demo/*` endpoints.

- **Usage.** Every successful call counts toward the account's daily quota or package, exactly like a request from
  your own code: parse, lookup and nearby count toward the parse quota, suggestions toward the suggest quota, a batch
  counts per address. Days follow Almaty time. The usage chart is in the cabinet.
- **Remaining quota.** When the API reports a limit (the `RateLimit` and `RateLimit-Policy` headers), the tool result
  gets a `_rate_limit` field:

  ```json
  {"policy": "parse-day", "remaining": 187, "reset_s": 3600, "quota": 200, "window_s": 86400}
  ```

  `remaining` — requests left, `reset_s` — seconds until the counter resets, `quota` and `window_s` — the quota and
  its window. A key with no daily quota and no package gets no such field. When the quota runs out, the tool returns
  a 429 error with the time to retry.
- **Signature.** Requests carry `User-Agent: qaida-mcp/<version>`, so the API log tells them apart from other
  requests made with the same key.

Environment variables:

- `QAIDA_API_KEY` — personal key (required);
- `QAIDA_API_BASE` — base URL, default `https://api.qaida.io`.

## Connecting a client

### Claude Code

```bash
claude mcp add qaida --env QAIDA_API_KEY="$QAIDA_API_KEY" -- uvx qaida-mcp
```

### Claude Desktop, Cursor, Gemini CLI and other stdio clients

```json
{
  "mcpServers": {
    "qaida": {
      "command": "uvx",
      "args": ["qaida-mcp"],
      "env": { "QAIDA_API_KEY": "your-key-from-the-cabinet" }
    }
  }
}
```

Claude Desktop reads this block from `claude_desktop_config.json`.

### Remote mode (Streamable HTTP)

The same server with the same tools can run as an HTTP service, so clients connect by URL with nothing installed on
the user's machine:

```bash
QAIDA_MCP_ALLOWED_HOSTS=mcp.example.com uvx qaida-mcp --http --host 127.0.0.1 --port 8000
```

- The endpoint is `/mcp` (Streamable HTTP, stateless: every request is a complete exchange answered with JSON);
  liveness is `GET /healthz`.
- Every client sends its own key, as `Authorization: Bearer <key>` or `X-Api-Key: <key>`. `QAIDA_API_KEY` is never
  used in this mode. Without a key the tools return an error that links to the cabinet; the server never calls the
  demo.
- `QAIDA_MCP_ALLOWED_HOSTS` lists the host names the server answers to behind a reverse proxy (comma separated);
  without it only localhost is accepted. `QAIDA_MCP_ALLOWED_ORIGINS` lists browser origins for CORS, empty by
  default.
- API requests carry `User-Agent: qaida-mcp/<version> (remote)`.

Connecting Claude Code, for example:

```bash
claude mcp add --transport http qaida https://mcp.qaida.io/mcp --header "Authorization: Bearer $QAIDA_API_KEY"
```

## Example calls

```
parse_address(q="астана кабанбай батыра 11/5")
parse_address(q="достык 8", nationwide=true)                              # house 8 on Dostyk streets in different cities
parse_address(q="абая 10", scope="алматинская", scope_level="region")     # inside the region only
parse_address(q="астана туран 46а кв 12", include="apartment")            # with the apartment from the register
suggest_address(q="алматы абылай х", limit=5)
suggest_address(q="алматы достык 89", compact=true)                       # short caption
lookup_address(q="Z05T9X8")
lookup_address(q="ЖК Хан Тенгри")                                       # buildings of the complex, the complex in complex
nearby_addresses(lat=51.14006, lon=71.4133, limit=5)
parse_addresses_batch(addresses=["алматы достык 89", "астана ташенова 5"], scope="алматы")
```

`point` in a response is a `[lon, lat]` pair (GeoJSON order: longitude first). An address is confirmed down to the
building when `match.level` is `"house"` and `match.type` is not `"partial"`.

API errors (422 with an explanation, 401, 403, 404, 429 with the time to retry) and network failures reach the agent
as text, not as a crash.

## Development

```bash
cd mcp
uv sync
uv run pytest -q
```

The tests never call the production API. Some replace the HTTP client; others start the server over stdio and over HTTP and
call every tool through the local API stub [`tools/stub_api.py`](https://github.com/Qaida-io/qaida-api/blob/main/tools/stub_api.py). The stub answers 422 to any
parameter that is not in the API description, so CI catches any drift between the tools and the description.
