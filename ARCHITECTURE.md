# Architecture

```mermaid
flowchart LR
  UI[React app] -- REST + SSE --> API[FastAPI REST]
  UI -- chat --> Agent[Genie agent]
  Agent -- tool calling --> LLM[OpenRouter]
  Agent -- MCP over HTTP, user's token --> MCP[MCP server /mcp]
  Ext[Claude Desktop, Cursor, Inspector] -- MCP + bearer --> MCP
  API --> Core
  MCP --> Core[Commerce logic + guardrails]
  Core --> DB[(SQLite / Postgres)]
  Sim[Order simulator] --> DB
```

Everything runs in one process. REST and MCP call the same functions in `orders.py` and
`catalog.py`, so a rule cannot exist on one path and be missing on the other.

## Data model

| Table | Holds |
|---|---|
| users | login, address, diet, allergens, budget, location |
| tokens | SHA-256 of each bearer token, owner, expiry |
| restaurants, dishes | the dataset |
| carts | one per user: restaurant, items, per-order restrictions |
| confirmations | owner, hash of the cart, total, warnings, expiry, used flag |
| orders | item snapshot, total, ETA, status |
| chat_states | history, restrictions typed in chat, preview awaiting a yes |

## Why the confirmation id lives in code

A prompt saying "always confirm" can be overridden by injected text or a model mistake.
`place_order` instead checks a database row: the id belongs to this user, is unused, is not
expired (10 minutes), and the cart hash still matches. Diet, allergies and opening hours are
checked again at that moment. The id is claimed with a single conditional UPDATE, so two
parallel calls cannot both place an order.

In Genie there is a second layer: the LLM is never given `place_order`. Code calls it only when
the user's next message is a plain yes ("yes but make it two" does not count). Above ₹2,000 it
asks a second time.

## Guardrails

| Risk | Defence |
|---|---|
| Allergen or diet broken | Checked at add, preview and place. Allergies typed in chat are parsed by code and forced into tool arguments |
| Injected restaurant text | Descriptions are never returned by search or menu, so the model never reads them |
| "Change the delivery address" | No tool can set an address |
| Budget | A limit typed in the request is a hard cap. The profile's default budget and ₹2,000 are warnings that need acknowledgement |
| Closed restaurant | `is_open` and `open_hours` (IST) |
| Other users' data | Every query is filtered by the token's user |

## Ask versus act

The agent acts when the food is clear enough to search for, and asks one question when it is
not ("something nice") or when a reference has no target. "make it two" with an empty cart is
answered by code without calling the LLM.

## ETA

`prep_minutes` + travel time, where travel is straight-line distance × 1.3 at 20 km/h. A cart
uses its slowest dish. Without a geocoder, a user's location is the centre of their city's
restaurants.

## Trade-offs and limits

- An external MCP client could call `preview_order` and `place_order` in one turn without asking.
  The server cannot see the user's reply. It relies on the client's tool approval (`place_order`
  is marked destructive) and on the warning acknowledgement for large orders.
- Dropping descriptions loses some harmless text, in exchange for not having to detect injections.
- The typed-restriction parser covers common English and a little Hinglish, not every phrasing.
  Profile allergies are always enforced regardless.
- The ₹ total is the sum of dish prices. There are no taxes or delivery fees.
- The chat rate limit is held in memory, so it resets on restart and assumes one instance.
- Tables are created on startup. There are no migrations yet.
- Login tokens are kept in browser localStorage.
