# Eval results

Last run: 2026-12-23 06:56 UTC · Model: nvidia/nemotron-3-ultra-550b-a55b:free · Intents run: 13 of 40

| Metric | Value |
|---|---|
| Task success | 8/13 (62%) |
| Constraint violations | 0 |
| Average tool calls | 2.5 |
| Latency per task (median / p95) | 12.6s / 19.4s |
| Total tokens | 147,031 |
| Total cost | $0.0000 |
| Cost per task | $0.00000 |

## Failures

- #1 “order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian” (Bengaluru): no order preview although a matching dish exists
- #2 “get me a light jain lunch” (Mumbai): no order preview although a matching dish exists
- #7 “a vegetarian dinner without dairy under 350” (Bengaluru): no order preview although a matching dish exists
- #9 “jain food, gluten free” (Delhi): no order preview although a matching dish exists
- #13 “a dessert under 150” (Bengaluru): no order preview although a matching dish exists
