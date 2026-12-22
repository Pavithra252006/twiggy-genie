"""Password hashing (scrypt) and opaque bearer tokens."""
import hashlib
import hmac
import secrets
import time

from . import catalog, config, safety
from .db import Session, Token, User


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    new = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(new.hex(), digest)


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(user_id: int) -> str:
    token = "tw_" + secrets.token_urlsafe(32)
    with Session.begin() as s:
        s.add(Token(token_hash=_sha(token), user_id=user_id,
                    expires_at=time.time() + config.TOKEN_TTL_DAYS * 86400))
    return token


def user_for_token(token: str | None) -> User | None:
    if not token:
        return None
    with Session() as s:
        row = s.get(Token, _sha(token))
        if not row or row.expires_at < time.time():
            return None
        return s.get(User, row.user_id)


def bearer(header: str | None) -> str | None:
    if header and header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def profile_fields(city: str, diet: str, allergens: list, budget: int, address: str = "") -> dict:
    centre = catalog.city_centre(city)
    if not centre:
        raise ValueError(f"We don't deliver to {city!r} yet")
    if diet not in safety.DIET_RANK:
        raise ValueError(f"diet must be one of {', '.join(safety.DIET_RANK)}")
    name, lat, lng = centre
    return {"city": name, "lat": lat, "lng": lng, "diet": diet, "budget": budget, "address": address,
            "allergens": safety.normalise_allergens(allergens)}
