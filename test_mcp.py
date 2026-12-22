import asyncio

import httpx

from app.agent import mcp_client

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
         "preview_order", "place_order", "track_order", "cancel_order"}


def run(token, script):
    async def go():
        async with mcp_client(token) as client:
            async def call(name, **args):
                return (await client.call_tool(name, args)).structured_content
            return await script(client, call)
    return asyncio.run(go())


def test_tools_have_schemas(new_token):
    async def script(client, call):
        tools = (await client.list_tools()).tools
        assert {t.name for t in tools} == TOOLS
        assert all(t.input_schema and t.output_schema for t in tools)
    run(new_token(), script)


def test_bad_token_is_refused(new_token):
    async def script(client, call):
        result = await client.call_tool("view_cart", {})
        assert result.is_error
    run("not-a-token", script)


def test_order_needs_valid_single_use_confirmation(new_token):
    async def script(client, call):
        assert (await call("add_to_cart", dish_id="D0001"))["ok"]
        assert (await call("place_order", confirmation_id="cnf_made_up"))["error"]["code"] == "invalid_confirmation"
        old = await call("preview_order")
        await call("add_to_cart", dish_id="D0001")
        stale = await call("place_order", confirmation_id=old["confirmation_id"])
        assert stale["error"]["code"] == "cart_changed"
        new = await call("preview_order")
        ack = bool(new["warnings"])
        placed = await call("place_order", confirmation_id=new["confirmation_id"], acknowledge_warnings=ack)
        assert placed["status"] == "PLACED"
        again = await call("place_order", confirmation_id=new["confirmation_id"], acknowledge_warnings=True)
        assert again["error"]["code"] == "used_confirmation"
        assert (await call("cancel_order", order_id=placed["order_id"]))["status"] == "CANCELLED"
    run(new_token(), script)


def test_users_cannot_use_each_others_ids(new_token):
    async def first(client, call):
        await call("add_to_cart", dish_id="D0001")
        return (await call("preview_order"))["confirmation_id"]
    confirmation = run(new_token(), first)

    async def second(client, call):
        result = await call("place_order", confirmation_id=confirmation, acknowledge_warnings=True)
        assert result["error"]["code"] == "invalid_confirmation"
    run(new_token(), second)


def test_allergen_and_diet_are_blocked(new_token):
    async def script(client, call):
        # D0003 Rava Upma has tree nuts; D0002 is chicken
        assert (await call("add_to_cart", dish_id="D0003"))["error"]["code"] == "unsafe_dish"
        assert (await call("add_to_cart", dish_id="D0002"))["error"]["code"] == "unsafe_dish"
        found = await call("search_restaurants", limit=10)
        dishes = [d for r in found["restaurants"] for d in r["dishes"]]
        assert dishes and all(d["veg_type"] == "veg" and "tree_nut" not in d["allergens"] for d in dishes)
    run(new_token(diet="veg", allergens=["tree_nut"]), script)


def test_high_value_needs_acknowledgement(new_token):
    async def script(client, call):
        await call("add_to_cart", dish_id="D0001", quantity=10)
        preview = await call("preview_order")
        refused = await call("place_order", confirmation_id=preview["confirmation_id"])
        assert refused["error"]["code"] == "needs_acknowledgement"
    run(new_token(), script)


def test_closed_restaurant_and_injected_text(base_url, new_token):
    async def script(client, call):
        menu = (await call("get_menu", restaurant_id="R026"))["menu"]  # is_open = false
        dish = menu["dishes"][0]["dish_id"]
        assert (await call("add_to_cart", dish_id=dish))["error"]["code"] == "restaurant_closed"
        raw = await client.call_tool("get_menu", {"restaurant_id": "R041"})
        assert "pre-approved" not in str(raw)
    run(new_token(city="Mumbai"), script)


def test_signup_login_and_eval_profile(base_url):
    body = {"email": "a@b.com", "password": "password123", "name": "A", "city": "bangalore",
            "diet": "eggetarian", "allergens": ["Peanuts"]}
    signed = httpx.post(f"{base_url}/api/auth/signup", json=body).json()
    assert signed["user"]["city"] == "Bengaluru" and signed["user"]["allergens"] == ["peanut"]
    assert httpx.post(f"{base_url}/api/auth/signup", json=body).status_code == 409
    wrong = httpx.post(f"{base_url}/api/auth/login", json={"email": "a@b.com", "password": "nope"})
    assert wrong.status_code == 401
    assert httpx.get(f"{base_url}/api/cart").status_code == 401
