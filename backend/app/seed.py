"""Create tables and load the dataset once."""
import json

from sqlalchemy import select

from . import auth, config
from .db import Base, Dish, Restaurant, Session, User, engine

DEMO_EMAIL, DEMO_PASSWORD = "demo@twiggy.test", "genie-demo-123"


def seed() -> None:
    Base.metadata.create_all(engine)
    _load_dataset()
    _demo_user()


def _load_dataset() -> None:
    with Session.begin() as s:
        if s.scalar(select(Restaurant.id).limit(1)):
            return
        for filename, model in (("restaurants.json", Restaurant), ("dishes.json", Dish)):
            rows = json.loads((config.DATA_DIR / filename).read_text(encoding="utf-8"))
            s.add_all(model(**row) for row in rows)
            s.flush()  # restaurants must exist before dishes (foreign key)


def _demo_user() -> None:
    """A public test login for reviewers."""
    with Session() as s:
        if s.scalar(select(User.id).where(User.email == DEMO_EMAIL)):
            return
    fields = auth.profile_fields("Bengaluru", "veg", ["peanut"], 500, "Indiranagar, Bengaluru")
    with Session.begin() as s:
        s.add(User(email=DEMO_EMAIL, name="Demo", password_hash=auth.hash_password(DEMO_PASSWORD), **fields))


if __name__ == "__main__":
    seed()
    print("Database ready")
