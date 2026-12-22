"""Cart, preview/confirm, orders and the status simulator."""
import asyncio
import hashlib
import json
import secrets
import time

from sqlalchemy import select, update

from . import catalog, config, safety
from .db import Cart, Confirmation, Dish, Order, Restaurant, Session, User

FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = ("PLACED", "ACCEPTED")
MAX_QUANTITY = 50


class OrderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _cart(s, user: User) -> Cart:
    cart = s.get(Cart, user.id)
    if not cart:
        cart = Cart(user_id=user.id, items={}, extra_allergens=[])
        s.add(cart)
    return cart


def _restrict(cart: Cart, user: User, diet=None, exclude_allergens=None):
    """Remember per-order restrictions on the cart so later steps re-check them."""
    if diet:
        cart.diet_override = safety.stricter_diet(cart.diet_override, diet)
    if exclude_allergens:
        cart.extra_allergens = safety.normalise_allergens(cart.extra_allergens + list(exclude_allergens))
    return catalog.restrictions(user, cart.diet_override, cart.extra_allergens)


def _lines(s, cart: Cart) -> list[dict]:
    lines = []
    for dish_id, qty in sorted(cart.items.items()):
        d = s.get(Dish, dish_id)
        lines.append({"dish_id": d.id, "name": d.name, "quantity": qty, "price": d.price,
                      "line_total": d.price * qty, "prep_minutes": d.prep_minutes})
    return lines


def _view(s, user: User, cart: Cart) -> dict:
    lines = _lines(s, cart)
    r = s.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    eta = max(l["prep_minutes"] for l in lines) + catalog.travel_minutes(user, r) if lines else None
    return {"restaurant_id": cart.restaurant_id, "restaurant_name": r.name if r else None,
            "items": lines, "total": sum(l["line_total"] for l in lines), "eta_minutes": eta}


def _hash(cart: Cart) -> str:
    """Changes whenever the cart changes, which voids older confirmations."""
    raw = json.dumps([cart.restaurant_id, sorted(cart.items.items())])
    return hashlib.sha256(raw.encode()).hexdigest()


def add_to_cart(user: User, dish_id: str, quantity: int = 1, mode: str = "add",
                replace_cart: bool = False, diet=None, exclude_allergens=None) -> dict:
    """mode='add' adds to the current quantity; mode='set' replaces it (0 removes)."""
    with Session.begin() as s:
        cart = _cart(s, user)
        diet, allergens = _restrict(cart, user, diet, exclude_allergens)
        dish = s.get(Dish, dish_id)
        if not dish:
            raise OrderError("unknown_dish", f"No dish with id {dish_id}")
        current = cart.items.get(dish_id, 0)
        new_qty = current + quantity if mode == "add" else quantity
        if not 0 <= new_qty <= MAX_QUANTITY:
            raise OrderError("bad_quantity", f"Quantity must be between 0 and {MAX_QUANTITY}")
        items = dict(cart.items)
        if new_qty == 0:
            items.pop(dish_id, None)
        else:
            reason = safety.blocked_reason(dish, diet, allergens)
            if reason:
                raise OrderError("unsafe_dish", f"{dish.name} is blocked: {reason}")
            r = s.get(Restaurant, dish.restaurant_id)
            if r.city != user.city:
                raise OrderError("wrong_city", f"{r.name} does not deliver to {user.city}")
            if not catalog.is_open_now(r):
                raise OrderError("restaurant_closed", f"{r.name} is closed right now")
            if items and cart.restaurant_id != r.id:
                if not replace_cart:
                    raise OrderError("different_restaurant",
                                     "Cart has another restaurant. Ask the user, then retry with replace_cart=true.")
                items = {}
            cart.restaurant_id = r.id
            items[dish_id] = new_qty
        cart.items = items
        if not items:
            cart.restaurant_id = None
        return _view(s, user, cart)


def view_cart(user: User) -> dict:
    with Session.begin() as s:
        return _view(s, user, _cart(s, user))


def clear_cart(user: User) -> None:
    with Session.begin() as s:
        cart = _cart(s, user)
        cart.items, cart.restaurant_id, cart.extra_allergens, cart.diet_override = {}, None, [], None


def _check(s, user: User, cart: Cart) -> None:
    """Run before preview AND again before placing: profile or hours may have changed."""
    if not cart.items:
        raise OrderError("empty_cart", "The cart is empty")
    diet, allergens = catalog.restrictions(user, cart.diet_override, cart.extra_allergens)
    for dish_id in cart.items:
        dish = s.get(Dish, dish_id)
        reason = safety.blocked_reason(dish, diet, allergens)
        if reason:
            raise OrderError("unsafe_dish", f"{dish.name} is blocked: {reason}")
    r = s.get(Restaurant, cart.restaurant_id)
    if r.city != user.city:
        raise OrderError("wrong_city", f"{r.name} does not deliver to {user.city}")
    if not catalog.is_open_now(r):
        raise OrderError("restaurant_closed", f"{r.name} is closed right now")


def preview_order(user: User, max_total: int | None = None, max_eta_minutes: int | None = None,
                  diet=None, exclude_allergens=None) -> dict:
    with Session.begin() as s:
        cart = _cart(s, user)
        _restrict(cart, user, diet, exclude_allergens)
        _check(s, user, cart)
        view = _view(s, user, cart)
        if max_total and view["total"] > max_total:
            raise OrderError("over_limit", f"Total ₹{view['total']} is above the ₹{max_total} limit for this request")
        if max_eta_minutes and view["eta_minutes"] > max_eta_minutes:
            raise OrderError("too_slow", f"ETA {view['eta_minutes']} min is above {max_eta_minutes} min")
        warnings = []
        if view["total"] > config.HIGH_VALUE_LIMIT:
            warnings.append(f"High value order: ₹{view['total']} is above ₹{config.HIGH_VALUE_LIMIT}. Ask the user again.")
        if view["total"] > user.budget:
            warnings.append(f"Total ₹{view['total']} is above the default budget of ₹{user.budget}.")
        conf = Confirmation(id="cnf_" + secrets.token_urlsafe(18), user_id=user.id, cart_hash=_hash(cart),
                            total=view["total"], warnings=warnings,
                            expires_at=time.time() + config.CONFIRMATION_TTL_SECONDS)
        s.add(conf)
        return {**view, "confirmation_id": conf.id, "warnings": warnings,
                "expires_in_seconds": config.CONFIRMATION_TTL_SECONDS,
                "deliver_to": user.address or f"{user.city} (city centre)"}


def place_order(user: User, confirmation_id: str, acknowledge_warnings: bool = False) -> dict:
    with Session.begin() as s:
        conf = s.get(Confirmation, confirmation_id)
        if not conf or conf.user_id != user.id:
            raise OrderError("invalid_confirmation", "Unknown confirmation id. Call preview_order first.")
        if conf.used:
            raise OrderError("used_confirmation", "That confirmation id was already used")
        if time.time() > conf.expires_at:
            raise OrderError("expired_confirmation", "Confirmation expired. Call preview_order again.")
        cart = _cart(s, user)
        if _hash(cart) != conf.cart_hash:
            raise OrderError("cart_changed", "Cart changed after preview. Call preview_order again.")
        _check(s, user, cart)
        if conf.warnings and not acknowledge_warnings:
            raise OrderError("needs_acknowledgement",
                             " ".join(conf.warnings) + " After the user agrees, retry with acknowledge_warnings=true.")
        # Claim the id in one statement so two parallel calls cannot both succeed.
        claimed = s.execute(update(Confirmation).where(
            Confirmation.id == conf.id, Confirmation.used.is_(False)).values(used=True))
        if claimed.rowcount != 1:
            raise OrderError("used_confirmation", "That confirmation id was already used")
        view = _view(s, user, cart)
        order = Order(id="ord_" + secrets.token_hex(6), user_id=user.id, restaurant_id=cart.restaurant_id,
                      items=view["items"], total=view["total"], eta_minutes=view["eta_minutes"],
                      status="PLACED", placed_at=time.time())
        s.add(order)
        cart.items, cart.restaurant_id, cart.extra_allergens, cart.diet_override = {}, None, [], None
        s.flush()
        return order_view(s, order)


def order_view(s, o: Order) -> dict:
    return {"order_id": o.id, "status": o.status, "restaurant_name": s.get(Restaurant, o.restaurant_id).name,
            "items": o.items, "total": o.total, "eta_minutes": o.eta_minutes, "placed_at": o.placed_at}


def advance(order: Order, now: float) -> None:
    """One simulator step: status follows the time passed since placing."""
    if order.status not in FLOW[:-1]:
        return
    step = min(int((now - order.placed_at) // config.SIM_STEP_SECONDS), len(FLOW) - 1)
    order.status = FLOW[max(step, FLOW.index(order.status))]


def tick(now: float | None = None) -> None:
    with Session.begin() as s:
        for order in s.scalars(select(Order).where(Order.status.in_(FLOW[:-1]))):
            advance(order, now or time.time())


async def run_simulator() -> None:
    while True:
        try:
            tick()
        except Exception as exc:  # a DB hiccup must not stop the simulator
            print("simulator error:", exc)
        await asyncio.sleep(2)


def _find(s, user: User, order_id: str | None) -> Order:
    stmt = select(Order).where(Order.user_id == user.id)
    stmt = stmt.where(Order.id == order_id) if order_id else stmt.order_by(Order.placed_at.desc())
    order = s.scalars(stmt.limit(1)).first()
    if not order:
        raise OrderError("no_order", "No such order")
    return order


def track_order(user: User, order_id: str | None = None) -> dict:
    with Session.begin() as s:
        order = _find(s, user, order_id)
        advance(order, time.time())
        return order_view(s, order)


def cancel_order(user: User, order_id: str) -> dict:
    with Session.begin() as s:
        order = _find(s, user, order_id)
        advance(order, time.time())
        if order.status not in CANCELLABLE:
            raise OrderError("cannot_cancel", f"Order is {order.status}; only {' or '.join(CANCELLABLE)} can be cancelled")
        order.status = "CANCELLED"
        return order_view(s, order)


def history(user: User, limit: int = 10) -> list[dict]:
    with Session() as s:
        stmt = select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit)
        return [order_view(s, o) for o in s.scalars(stmt)]
