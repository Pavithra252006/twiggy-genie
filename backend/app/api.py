"""REST API: the Commerce API plus auth, chat (SSE) and live order updates (SSE)."""
import asyncio
import json
import secrets
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import agent, auth, catalog, orders
from .db import Session, User

router = APIRouter(prefix="/api")


def current_user(authorization: str | None = Header(None)) -> User:
    user = auth.user_for_token(auth.bearer(authorization))
    if not user:
        raise HTTPException(401, "Please log in")
    return user


def order_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except orders.OrderError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})


class Profile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = []
    city: str
    budget: int = Field(500, ge=0, le=100000)
    address: str = Field("", max_length=300)


class Signup(Profile):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=80)


class Login(BaseModel):
    email: str
    password: str


def _fields(p: Profile) -> dict:
    try:
        return auth.profile_fields(p.city, p.diet, p.allergens, p.budget, p.address)
    except ValueError as e:
        raise HTTPException(422, str(e))


def _create_user(**fields) -> User:
    try:
        with Session.begin() as s:
            user = User(**fields)
            s.add(user)
    except IntegrityError:
        raise HTTPException(409, "That email is already registered")
    return user


def _public(u: User) -> dict:
    return {k: getattr(u, k) for k in ("name", "email", "diet", "allergens", "city", "budget", "address")}


@router.post("/eval/token")
def eval_token(profile: Profile):
    user = _create_user(email=f"eval-{secrets.token_hex(8)}@twiggy.test", name="Eval User",
                        password_hash=auth.hash_password(secrets.token_urlsafe(16)), **_fields(profile))
    return {"token": auth.issue_token(user.id)}


@router.post("/auth/signup")
def signup(body: Signup):
    user = _create_user(email=body.email.lower(), name=body.name,
                        password_hash=auth.hash_password(body.password), **_fields(body))
    return {"token": auth.issue_token(user.id), "user": _public(user)}


@router.post("/auth/login")
def login(body: Login):
    with Session() as s:
        user = s.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not auth.check_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": auth.issue_token(user.id), "user": _public(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _public(user)


@router.put("/me")
def update_me(body: Profile, user: User = Depends(current_user)):
    fields = _fields(body)
    with Session.begin() as s:
        row = s.get(User, user.id)
        for key, value in fields.items():
            setattr(row, key, value)
    orders.clear_cart(row)  # old cart may break the new diet or allergies
    return _public(row)


@router.get("/restaurants")
def restaurants(user: User = Depends(current_user), query: str | None = None, cuisine: str | None = None,
                veg_only: bool = False, max_price: int | None = None, min_rating: float | None = None,
                max_eta_minutes: int | None = None, limit: int = 20):
    return catalog.search(user, query=query, cuisine=cuisine, veg_only=veg_only, max_price=max_price,
                          min_rating=min_rating, max_eta_minutes=max_eta_minutes, limit=max(1, min(limit, 50)))


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user: User = Depends(current_user)):
    found = catalog.menu(user, restaurant_id)
    if not found:
        raise HTTPException(404, "No such restaurant")
    return found


class CartItem(BaseModel):
    dish_id: str
    quantity: int = 1
    mode: str = Field("add", pattern="^(add|set)$")
    replace_cart: bool = False


@router.get("/cart")
def cart(user: User = Depends(current_user)):
    return orders.view_cart(user)


@router.post("/cart/items")
def cart_item(body: CartItem, user: User = Depends(current_user)):
    return order_call(orders.add_to_cart, user, **body.model_dump())


@router.post("/orders/preview")
def preview(user: User = Depends(current_user)):
    return order_call(orders.preview_order, user)


class Place(BaseModel):
    confirmation_id: str
    acknowledge_warnings: bool = False


@router.post("/orders")
def place(body: Place, user: User = Depends(current_user)):
    return order_call(orders.place_order, user, body.confirmation_id, body.acknowledge_warnings)


@router.get("/orders")
def my_orders(user: User = Depends(current_user)):
    return orders.history(user)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, user: User = Depends(current_user)):
    return order_call(orders.cancel_order, user, order_id)


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@router.get("/orders/events")
async def order_events(user: User = Depends(current_user)):
    """Pushes a message each time one of the user's orders changes status."""
    async def stream():
        seen = {o["order_id"]: o["status"] for o in orders.history(user)}
        while True:
            await asyncio.sleep(2)
            for o in orders.history(user):
                if seen.get(o["order_id"]) != o["status"]:
                    seen[o["order_id"]] = o["status"]
                    yield sse(o)
            yield ": keep-alive\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream")


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


_recent_chats: dict[int, deque] = defaultdict(deque)


def rate_limit(user: User, limit: int = 30, window: int = 600) -> None:
    """Each message costs money, so cap messages per user."""
    times = _recent_chats[user.id]
    while times and times[0] < time.time() - window:
        times.popleft()
    if len(times) >= limit:
        raise HTTPException(429, "Too many messages. Please wait a few minutes.")
    times.append(time.time())


@router.post("/chat")
async def chat(body: Chat, authorization: str | None = Header(None), user: User = Depends(current_user)):
    rate_limit(user)

    async def stream():
        async for event in agent.run(user, auth.bearer(authorization), body.message):
            yield sse(event)
    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/chat")
def chat_history(user: User = Depends(current_user)):
    return agent.load_state(user.id).messages


@router.delete("/chat")
def chat_reset(user: User = Depends(current_user)):
    agent.reset_chat(user)
    return {"ok": True}
