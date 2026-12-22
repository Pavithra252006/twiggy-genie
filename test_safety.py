import pytest

from app import safety


@pytest.mark.parametrize("text,expected", [
    ("something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
     {"allergens": ["peanut"], "diet": "veg", "max_total": 300, "max_eta_minutes": 30}),
    ("chinese food, I am allergic to soy", {"allergens": ["soy"]}),
    ("a vegetarian dinner without dairy under 350", {"allergens": ["dairy"], "diet": "veg", "max_total": 350}),
    ("jain food, gluten free", {"allergens": ["gluten"], "diet": "jain"}),
    ("nut allergy here", {"allergens": ["peanut", "tree_nut"]}),
    ("no egg or dairy please", {"allergens": ["dairy", "egg"]}),
    ("egg fried rice please", {}),
    ("non-veg biryani for two", {}),
])
def test_constraints_from_text(text, expected):
    assert safety.constraints_from_text(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("yes", True), ("Yes, place it!", True), ("haan kar do", True), ("go ahead", True),
    ("yes but make it two", False), ("no", False), ("yesterday's order", False),
    ("ok what about something else", False),
])
def test_is_yes(text, expected):
    assert safety.is_yes(text) is expected
