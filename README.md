# Twiggy Genie

Order food from any MCP-capable assistant, or from Twiggy's own chat.
One FastAPI service provides the Commerce API, the MCP server (`/mcp`) and the React app.

## Run it locally

Needs Python 3.11+ and Node 20+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cp .env.example .env               # add your OPENROUTER_API_KEY
cd frontend && npm install && npm run build && cd ..
uvicorn app.main:app --app-dir backend --port 8000
```

Open http://127.0.0.1:8000. The database is created and seeded on first start.

## Test login

`demo@twiggy.test` / `genie-demo-123` (Bengaluru, veg, peanut allergy). Or create your own account.

## Get an MCP token

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned `token` as the bearer token for `http://127.0.0.1:8000/mcp`.

**MCP Inspector:** run `npx @modelcontextprotocol/inspector`, choose *Streamable HTTP*, enter the
URL, and add the header `Authorization: Bearer <token>`.

**Cursor** (`.cursor/mcp.json`):

```json
{ "mcpServers": { "twiggy": {
  "url": "http://127.0.0.1:8000/mcp",
  "headers": { "Authorization": "Bearer <token>" } } } }
```

**Claude Desktop** (through the `mcp-remote` bridge):

```json
{ "mcpServers": { "twiggy": {
  "command": "npx",
  "args": ["mcp-remote", "https://YOUR-APP/mcp", "--header", "Authorization:${TWIGGY_AUTH}"],
  "env": { "TWIGGY_AUTH": "Bearer <token>" } } } }
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`,
`place_order`, `track_order`, `cancel_order`.

## Tests and evals

```bash
cd backend && python -m pytest        # no API key needed
# with the server running and a key set:
python evals/run_evals.py             # writes evals/RESULTS.md
```

Without a local setup: on GitHub open *Actions > Evals > Run workflow* and enter the live URL.

Set `ENFORCE_HOURS=0` on the server if you run evals late at night, and say so next to the results.

## Deploy (Render + Neon)

1. Create a Postgres database on Neon and copy its connection string.
2. On Render, choose *New > Blueprint* and pick this repo.
3. Enter `OPENROUTER_API_KEY` and `DATABASE_URL`.

A free Render service sleeps when idle, so the first request after a pause is slow.

## Feature status

| Feature | Status |
|---|---|
| M1 Auth and profile | Done |
| M2 Commerce API and order simulator | Done |
| M3 MCP server | Done, tested with the official Python MCP client and the Inspector CLI. Not yet tried in Cursor or Claude Desktop |
| M4 Genie agent | Done, tested with a scripted LLM. Not yet run against a real model |
| M5 Guardrails | Done, covered by tests |
| M6 Evals | Script ready. **Results not yet generated** |
| G1 Streaming and tool trace | Done |
| G2 Past-order memory | Last 3 orders are given to the agent. Not yet tested with a real model |
| G3 Live tracking (SSE) | Done |
| Voice (browser speech API) | Written. Microphone and speech output not yet tested |
| Hinglish | Prompted, and "haan" confirms. Not yet tested with a real model |
| Deployment | Files ready. Not yet deployed |

## Eval results

Not generated yet. After running the script, paste `evals/RESULTS.md` here.

## AI usage log

| Date | Tool | What it did |
|---|---|---|
| 22 Dec 2026 | Claude (Sonnet 5.6) | Wrote the first version of the backend, frontend, tests, eval script and docs from the problem statement. I chose the stack. |

Runtime LLM: the model in `OPENROUTER_MODEL`, used only by the Genie chat.
