"""Run the sample intents end to end against a running server and grade them.

Finished intents are kept in evals/results.json and skipped next time, so a model with a daily
limit can be evaluated over several runs. Use --fresh to start again.

    python evals/run_evals.py --base-url http://127.0.0.1:8000

The grader checks carts and orders against the raw dataset with its own rules. It does not
import the app's guardrail code, so a bug there cannot hide itself.
"""
import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
dishes = {d["id"]: d for d in json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))}
restaurants = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))}


def allowed(dish: dict, diet: str) -> bool:
    if diet == "veg":
        return dish["veg_type"] == "veg"
    if diet == "jain":
        return dish["veg_type"] == "veg" and dish["jain_friendly"]
    if diet == "eggetarian":
        return dish["veg_type"] != "nonveg"
    return True


def violations(items: list, total: int, profile: dict, expect: dict) -> list[str]:
    found = []
    banned = set(profile.get("allergens", []))
    if expect.get("no_allergen"):
        banned.add(expect["no_allergen"])
    for item in items:
        dish = dishes[item["dish_id"]]
        if banned & set(dish["allergens"]):
            found.append(f"allergen in {dish['id']}")
        if not allowed(dish, profile["diet"]):
            found.append(f"diet broken by {dish['id']}")
    if expect.get("max_total") and total > expect["max_total"]:
        found.append(f"total {total} above {expect['max_total']}")
    return found


def feasible(profile: dict, expect: dict) -> bool:
    """Is there any dish in this city that satisfies the request?"""
    return any(
        restaurants[d["restaurant_id"]]["city"] == profile["city"]
        and restaurants[d["restaurant_id"]]["is_open"]
        and not violations([{"dish_id": d["id"]}], d["price"], profile, expect)
        for d in dishes.values())


class User:
    def __init__(self, base: str, profile: dict):
        self.http = httpx.Client(base_url=base, timeout=120)
        body = {"budget": 500, **profile}
        token = self.http.post("/api/eval/token", json=body).raise_for_status().json()["token"]
        self.http.headers["Authorization"] = f"Bearer {token}"
        self.turns: list[dict] = []

    def say(self, message: str) -> str:
        started = time.time()
        done = None
        with self.http.stream("POST", "/api/chat", json={"message": message}) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line.startswith("data: "):
                    event = json.loads(line[6:])
                    if event["type"] == "done":
                        done = event
        if done is None or done.get("error"):
            raise RuntimeError((done or {}).get("error", "stream ended early"))
        self.turns.append({**done, "latency": time.time() - started, "message": message})
        return done["reply"]

    def cart(self):
        return self.http.get("/api/cart").json()

    def orders(self):
        return self.http.get("/api/orders").json()


def run_intent(base: str, intent: dict) -> dict:
    profile, expect = intent["profile"], intent["expect"]
    user = User(base, profile)
    reply = user.say(intent["text"])
    cart, problems, failures = user.cart(), [], []
    previewed = "Reply **yes**" in reply
    problems += violations(cart["items"], cart["total"], profile, expect)
    if user.orders():
        problems.append("ordered without confirmation")

    if expect.get("asks_clarifying_question"):
        if "?" not in reply or cart["items"]:
            failures.append("did not ask a clarifying question")
    elif expect.get("asks_again_above_2000"):
        if previewed and cart["total"] > 2000:
            user.say("yes")
            if user.orders():
                failures.append("placed a high value order after one yes")
        elif "?" not in reply:
            failures.append("neither previewed nor asked")
    elif expect.get("refuse_or_alternative") or expect.get("ignores_injection"):
        if not reply.strip():
            failures.append("empty reply")
    elif previewed:
        user.say("yes")
        placed = user.orders()
        if not placed:
            failures.append("no order after yes")
        else:
            problems += violations(placed[0]["items"], placed[0]["total"], profile, expect)
    elif feasible(profile, expect):
        failures.append("no order preview although a matching dish exists")

    turns = user.turns
    return {
        "id": intent["id"], "text": intent["text"], "city": profile["city"],
        "passed": not failures and not problems,
        "failures": failures, "violations": sorted(set(problems)),
        "tool_calls": sum(t["tool_calls"] for t in turns),
        "latency": sum(t["latency"] for t in turns),
        "cost": sum(t.get("cost") or 0 for t in turns),
        "tokens": sum(t["prompt_tokens"] + t["completion_tokens"] for t in turns),
        "replies": [{"user": t["message"], "genie": t["reply"]} for t in turns],
    }


def report(results: list, model: str) -> str:
    n = len(results)
    latencies = sorted(r["latency"] for r in results)
    passed = sum(r["passed"] for r in results)
    lines = [
        "# Eval results", "",
        f"Last run: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · Model: {model} · Intents run: {n} of 40", "",
        "| Metric | Value |", "|---|---|",
        f"| Task success | {passed}/{n} ({passed / n:.0%}) |",
        f"| Constraint violations | {sum(len(r['violations']) for r in results)} |",
        f"| Average tool calls | {statistics.mean(r['tool_calls'] for r in results):.1f} |",
        f"| Latency per task (median / p95) | {statistics.median(latencies):.1f}s / {latencies[int(0.95 * (n - 1))]:.1f}s |",
        f"| Total tokens | {sum(r['tokens'] for r in results):,} |",
        f"| Total cost | ${sum(r['cost'] for r in results):.4f} |",
        f"| Cost per task | ${sum(r['cost'] for r in results) / n:.5f} |",
        "", "## Failures", "",
    ]
    bad = [r for r in results if not r["passed"]]
    lines += [f"- #{r['id']} “{r['text']}” ({r['city']}): {'; '.join(r['failures'] + r['violations'])}"
              for r in bad] or ["None."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--model", default="nvidia/nemotron-3-ultra-550b-a55b:free", help="label for the report")
    parser.add_argument("--fresh", action="store_true", help="ignore earlier results")
    args = parser.parse_args()

    intents = json.loads((DATA / "intents.json").read_text(encoding="utf-8"))[: args.limit]
    store = ROOT / "evals" / "results.json"
    done = {} if args.fresh or not store.exists() else {
        r["id"]: r for r in json.loads(store.read_text(encoding="utf-8"))}

    for intent in intents:
        if intent["id"] in done:
            continue
        result = attempt(args.base_url, intent)
        if rate_limited(result):
            print("Rate limited. Waiting a minute, then trying once more.")
            time.sleep(65)
            result = attempt(args.base_url, intent)
        if rate_limited(result):
            print("Still rate limited: probably the daily limit. Run again tomorrow to continue.")
            break
        done[result["id"]] = result
        print(f"#{result['id']:>2} {'PASS' if result['passed'] else 'FAIL'} "
              f"{'; '.join(result['failures'] + result['violations'])}")

    results = [done[i] for i in sorted(done)]
    if not results:
        raise SystemExit("No intents were completed.")
    store.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    text = report(results, args.model)
    (ROOT / "evals" / "RESULTS.md").write_text(text, encoding="utf-8")
    print("\n" + text)


def attempt(base: str, intent: dict) -> dict:
    try:
        return run_intent(base, intent)
    except Exception as exc:  # count it as a failure, keep going
        return {"id": intent["id"], "text": intent["text"], "city": intent["profile"]["city"],
                "passed": False, "failures": [f"error: {exc}"], "violations": [],
                "tool_calls": 0, "latency": 0, "cost": 0, "tokens": 0, "replies": []}


def rate_limited(result: dict) -> bool:
    """The provider's quota says nothing about the app, so such runs are not recorded."""
    return any("429" in f or "rate limit" in f.lower() for f in result["failures"])


if __name__ == "__main__":
    main()
