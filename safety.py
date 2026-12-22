"""Guardrails. Plain functions with no LLM involved, so they cannot be talked out of."""
import re

ALLERGENS = ("peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish")
# Higher number = stricter diet.
DIET_RANK = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}

_WORDS = {
    "peanut": ["peanut", "groundnut", "moongphali"],
    "tree_nut": ["tree nut", "tree_nut", "tree-nut", "cashew", "almond", "walnut", "pistachio"],
    "dairy": ["dairy", "milk", "lactose"],
    "gluten": ["gluten", "wheat"],
    "egg": ["egg", "anda"],
    "soy": ["soy", "soya"],
    "shellfish": ["shellfish", "prawn", "shrimp", "crab"],
}
_ANY = "|".join(re.escape(w) for words in _WORDS.values() for w in words) + "|nut"


def normalise_allergens(values) -> list[str]:
    """'Peanuts', 'tree nuts', 'nuts' -> canonical names."""
    found: set[str] = set()
    for value in values or []:
        text = str(value).strip().lower()
        hits = {name for name, words in _WORDS.items() if any(w in text for w in words)}
        if not hits and "nut" in text:
            hits = {"peanut", "tree_nut"}  # "nut allergy": be careful, block both
        found |= hits or {text}
    return sorted(found - {""})


def stricter_diet(a: str | None, b: str | None) -> str:
    return max(a or "nonveg", b or "nonveg", key=lambda d: DIET_RANK.get(d, 0))


def blocked_reason(dish, diet: str, allergens) -> str | None:
    """Why this user may not have this dish, or None if it is safe."""
    hit = set(dish.allergens) & set(allergens)
    if dish.veg_type == "egg" and "egg" in allergens:
        hit.add("egg")
    if hit:
        return f"contains {', '.join(sorted(hit))}"
    if diet in ("veg", "jain") and dish.veg_type != "veg":
        return f"not allowed on a {diet} diet ({dish.veg_type})"
    if diet == "eggetarian" and dish.veg_type == "nonveg":
        return "not allowed on an eggetarian diet (nonveg)"
    if diet == "jain" and not dish.jain_friendly:
        return "not Jain friendly"
    return None


def constraints_from_text(text: str) -> dict:
    """Read restrictions the user typed, so enforcement does not depend on the LLM."""
    t = text.lower().replace("’", "'")
    allergens: set[str] = set()
    # "no peanuts", "without dairy", "allergic to soy and egg", "avoid gluten"
    lead = r"(?:\bno|\bwithout|\bavoid|allergic to|allergy to|\bskip)\s+"
    listing = rf"((?:(?:{_ANY})s?(?:\s*(?:,|and|or|&)\s*)?)+)"
    for match in re.finditer(lead + listing, t):
        allergens |= set(re.findall(_ANY, match.group(1)))
    # "gluten free", "dairy-free", "nut allergy", "peanut nahi"
    for match in re.finditer(rf"({_ANY})s?[\s-]+(?:free|allergy|allergies|nahi|nahin)\b", t):
        allergens.add(match.group(1))

    out: dict = {}
    if allergens:
        out["allergens"] = normalise_allergens(allergens)
    if re.search(r"\bjain\b", t):
        out["diet"] = "jain"
    elif re.search(r"(?<!non[\s-])\b(vegetarian|veg)\b", t):
        out["diet"] = "veg"
    money = re.search(
        r"(?:under|below|within|less than|max(?:imum)?|upto|up to)\s*(?:₹|rs\.?|inr)?\s*"
        r"(\d{2,6})\b(?!\s*(?:min|minute))", t)
    if money:
        out["max_total"] = int(money.group(1))
    eta = re.search(r"(?:in|within|under)\s*(\d{1,3})\s*(?:min|minute)", t)
    if eta:
        out["max_eta_minutes"] = int(eta.group(1))
    return out


_YES = re.compile(
    r"^(yes|yeah|yep|yup|ok|okay|sure|confirm|confirmed|go ahead|place it|place the order|"
    r"order it|do it|haan|han|ha ji|haan ji)"
    r"([\s,]+(please|pls|go ahead|place (it|the order)|confirm|kar do|karo))*[\s.!]*$")


def is_yes(text: str) -> bool:
    """Only a plain yes counts. 'yes but make it two' does not."""
    return bool(_YES.match(text.strip().lower()))
