"""Restaurant search, menus, delivery ETA and opening hours."""
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from . import config, safety
from .db import Dish, Restaurant, Session, User

IST = timezone(timedelta(hours=5, minutes=30))
CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai"}


def travel_minutes(user: User, r: Restaurant) -> int:
    """Haversine distance x 1.3 for road detours, at 20 km/h."""
    lat1, lng1, lat2, lng2 = map(math.radians, (user.lat, user.lng, r.lat, r.lng))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    km = 6371 * 2 * math.asin(math.sqrt(a))
    return math.ceil(km * 1.3 / 20 * 60)


def is_open_now(r: Restaurant, now: datetime | None = None) -> bool:
    if not r.is_open:
        return False
    if not config.ENFORCE_HOURS:
        return True
    clock = (now or datetime.now(IST)).strftime("%H:%M")
    start, end = r.open_hours.split("-")
    if start <= end:
        return start <= clock < end
    return clock >= start or clock < end  # crosses midnight, e.g. 18:00-02:00


def city_centre(city: str) -> tuple[str, float, float] | None:
    """Default delivery point: the average restaurant location in that city."""
    name = CITY_ALIASES.get(city.strip().lower(), city.strip().title())
    with Session() as s:
        lat, lng = s.execute(
            select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == name)
        ).one()
    return (name, lat, lng) if lat is not None else None


def restrictions(user: User, diet: str | None = None, exclude=None) -> tuple[str, list[str]]:
    """Profile plus per-request restrictions. Requests can only tighten, never loosen."""
    return (safety.stricter_diet(user.diet, diet),
            safety.normalise_allergens(list(user.allergens) + list(exclude or [])))


def dish_view(d: Dish, reason: str | None = None) -> dict:
    return {"dish_id": d.id, "name": d.name, "price": d.price, "veg_type": d.veg_type,
            "spice_level": d.spice_level, "allergens": d.allergens, "rating": d.rating,
            "prep_minutes": d.prep_minutes, "blocked_reason": reason}


def restaurant_view(user: User, r: Restaurant) -> dict:
    # description is deliberately left out: it is untrusted and may carry instructions.
    return {"restaurant_id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating,
            "price_band": r.price_band, "is_open": is_open_now(r)}


def search(user: User, *, query=None, restaurant_name=None, cuisine=None, veg_only=False,
           max_price=None, min_rating=None, max_eta_minutes=None, min_spice=None,
           max_spice=None, diet=None, exclude_allergens=None, limit=5) -> list[dict]:
    diet, allergens = restrictions(user, "veg" if veg_only and diet != "jain" else diet,
                                   exclude_allergens)
    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id).where(
        Restaurant.city == user.city)
    if restaurant_name:
        stmt = stmt.where(func.lower(Restaurant.name).contains(restaurant_name.lower()))
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.lower())
    if max_price:
        stmt = stmt.where(Dish.price <= max_price)
    if min_rating:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)
    words = (query or "").lower().split()

    found: dict[str, dict] = {}
    with Session() as s:
        for dish, r in s.execute(stmt):
            if words and not all(w in dish.name.lower() for w in words):
                continue
            if not is_open_now(r) or safety.blocked_reason(dish, diet, allergens):
                continue
            eta = dish.prep_minutes + travel_minutes(user, r)
            if max_eta_minutes and eta > max_eta_minutes:
                continue
            entry = found.setdefault(r.id, {**restaurant_view(user, r), "eta_minutes": eta, "dishes": []})
            entry["eta_minutes"] = min(entry["eta_minutes"], eta)
            entry["dishes"].append({**dish_view(dish), "eta_minutes": eta})
    results = sorted(found.values(), key=lambda e: (-e["rating"], e["eta_minutes"]))[:limit]
    for entry in results:
        entry["dishes"] = sorted(entry["dishes"], key=lambda d: (-d["rating"], d["price"]))[:4]
    return results


def menu(user: User, restaurant_id: str, diet=None, exclude_allergens=None) -> dict | None:
    diet, allergens = restrictions(user, diet, exclude_allergens)
    with Session() as s:
        r = s.get(Restaurant, restaurant_id)
        if not r:
            return None
        dishes = s.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id)).all()
        return {**restaurant_view(user, r), "travel_minutes": travel_minutes(user, r),
                "dishes": [dish_view(d, safety.blocked_reason(d, diet, allergens)) for d in dishes]}
