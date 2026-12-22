"""Database tables. SQLite locally, Postgres in production (same code)."""
import time

from sqlalchemy import JSON, Float, ForeignKey, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    name: Mapped[str]
    diet: Mapped[str]
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    budget: Mapped[int] = mapped_column(default=500)
    address: Mapped[str] = mapped_column(default="")
    city: Mapped[str]
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)


class Token(Base):
    __tablename__ = "tokens"
    token_hash: Mapped[str] = mapped_column(primary_key=True)  # raw token is never stored
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[float]


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str]  # untrusted text: never sent to the LLM
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list] = mapped_column(JSON)
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]


class Cart(Base):
    __tablename__ = "carts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    items: Mapped[dict] = mapped_column(JSON, default=dict)  # {dish_id: quantity}
    # Restrictions stated for this order only, on top of the profile.
    extra_allergens: Mapped[list] = mapped_column(JSON, default=list)
    diet_override: Mapped[str | None]


class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    cart_hash: Mapped[str]
    total: Mapped[int]
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    expires_at: Mapped[float]
    used: Mapped[bool] = mapped_column(default=False)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    items: Mapped[list] = mapped_column(JSON)  # snapshot: name and price at order time
    total: Mapped[int]
    eta_minutes: Mapped[int]
    status: Mapped[str] = mapped_column(index=True)
    placed_at: Mapped[float] = mapped_column(default=time.time)


class ChatState(Base):
    __tablename__ = "chat_states"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    messages: Mapped[list] = mapped_column(JSON, default=list)
    constraints: Mapped[dict] = mapped_column(JSON, default=dict)
    pending: Mapped[dict | None] = mapped_column(JSON)  # preview waiting for "yes"


_url = config.database_url()
engine = create_engine(
    _url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if _url.startswith("sqlite") else {},
)
Session = sessionmaker(engine, expire_on_commit=False)
