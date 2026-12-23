"""The agent loop with a scripted LLM, so these run without an API key."""
import asyncio
import json

from app import agent, auth, orders


def fake_llm(*turns):
    """Each turn is (text, [(tool, args)])."""
    queue = list(turns)

    async def complete(messages, tools):
        assert "place_order" not in [t["function"]["name"] for t in tools]
        text, calls = queue.pop(0)
        if text:
            yield "text", text
        yield "message", {"content": text, "usage": {}, "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(calls)]}
    return complete


def say(token, message, llm=None):
    async def go():
        return [e async for e in agent.run(auth.user_for_token(token), token, message, llm or fake_llm())]
    return asyncio.run(go())


def test_preview_then_yes_places_order(new_token):
    token = new_token(budget=5000)
    events = say(token, "masala dosa", fake_llm(("", [("add_to_cart", {"dish_id": "D0001"})]), ("Added.", [])))
    assert "Reply **yes**" in events[-1]["reply"]
    assert orders.history(auth.user_for_token(token)) == []
    events = say(token, "yes")
    assert "Placed!" in events[-1]["reply"]
    assert len(orders.history(auth.user_for_token(token))) == 1


def test_yes_without_preview_does_nothing(new_token):
    token = new_token()
    say(token, "yes", fake_llm(("What would you like?", [])))
    assert orders.history(auth.user_for_token(token)) == []


def test_high_value_asks_twice(new_token):
    token = new_token(budget=9000)
    say(token, "lots of dosa", fake_llm(("", [("add_to_cart", {"dish_id": "D0001", "quantity": 10})]), ("", [])))
    assert "once more" in say(token, "yes")[-1]["reply"]
    assert orders.history(auth.user_for_token(token)) == []
    assert "Placed!" in say(token, "yes")[-1]["reply"]


def test_typed_allergy_overrides_llm(new_token):
    token = new_token()
    events = say(token, "no tree nuts please",
                 fake_llm(("", [("add_to_cart", {"dish_id": "D0003"})]), ("Sorry.", [])))
    result = next(e for e in events if e["type"] == "tool_result")["result"]
    assert result["error"]["code"] == "unsafe_dish"


def test_make_it_two_with_empty_cart_asks(new_token):
    events = say(new_token(), "make it two")
    assert events[-1]["reply"].endswith("?") and events[-1]["tool_calls"] == 0


def test_provider_limit_is_reported(new_token):
    class Limited(Exception):
        status_code = 429

    async def llm(messages, tools):
        raise Limited("Error code: 429")
        yield

    events = say(new_token(), "masala dosa", llm)
    assert "usage limit" in events[-1]["reply"] and "429" in events[-1]["error"]
