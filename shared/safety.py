"""
SHARED SAFETY CHECKS

One place that decides whether a food is safe for a user, so every tab
(Scanner, Calories, Home, Symptom Checker) flags the same things the same way.

    check_food(product, user) -> (level, reasons)   level: "safe" | "caution" | "avoid"
    allergy_hits(text, user)  -> [(allergy, matched_word, severity), ...]
    find_match(term, text)    -> matched word or None ("milk" also finds whey, casein...)

Moved here from features/scanner.py; scanner.py re-exports these names.
"""
import re

from shared.interactions import FOOD_DRUG_INTERACTIONS


# ------------------------------------------------------------- matching data
_MILK = ["milk", "dairy", "whey", "casein", "caseinate", "lactose", "buttermilk",
         "cheese", "yogurt", "yoghurt", "ghee", "lactoglobulin"]
_WHEAT = ["wheat", "gluten", "semolina", "spelt", "durum", "farina", "bulgur",
          "couscous", "seitan"]
_TREE_NUTS = ["nut", "almond", "hazelnut", "walnut", "cashew", "pecan",
              "pistachio", "macadamia", "brazil nut"]
_SOY = ["soy", "soya", "soybean", "soja", "edamame", "tofu", "miso", "tempeh"]
RELATED_TERMS = {
    "milk": _MILK, "dairy": _MILK, "lactose": _MILK,
    "egg": ["egg", "albumin", "albumen", "ovalbumin", "lysozyme", "mayonnaise", "meringue"],
    "peanut": ["peanut", "groundnut", "arachis"],
    "nut": _TREE_NUTS + ["peanut", "groundnut"],
    "tree nut": _TREE_NUTS,
    "soy": _SOY, "soybean": _SOY,
    "wheat": _WHEAT, "gluten": _WHEAT + ["barley", "rye"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "crayfish", "crustacean",
                  "mollusc", "mollusk", "clam", "oyster", "mussel", "scallop", "squid"],
    "fish": ["fish", "anchovy", "anchovies", "cod", "salmon", "tuna", "tilapia",
             "haddock", "sardine"],
    "sesame": ["sesame", "tahini"],
    "sulfite": ["sulfite", "sulphite", "sulphur dioxide", "sulfur dioxide"],
}
LEVEL_RANK = {"safe": 0, "caution": 1, "avoid": 2}


def _singular(word):
    word = word.strip().lower()
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def term_variants(term):
    base = _singular(term)
    variants = [base, term.strip().lower()] + RELATED_TERMS.get(base, [])
    return list(dict.fromkeys(v for v in variants if v))


def contains_term(term, text):
    """Whole-word match: 'egg' matches 'eggs' but not 'eggplant'."""
    pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?:e?s)?(?![a-z0-9])"
    return re.search(pattern, text) is not None


def find_match(term, text):
    for variant in term_variants(term):
        if contains_term(variant, text):
            return variant
    return None


def check_food(product, user):
    """Returns (level, reasons). level is "safe", "caution" or "avoid"."""
    level = "safe"
    reasons = []

    def raise_level(new):
        nonlocal level
        if LEVEL_RANK[new] > LEVEL_RANK[level]:      # never downgrade
            level = new

    def add(reason):
        if reason not in reasons:
            reasons.append(reason)

    if not any([
        user.get("allergies"),
        user.get("medications"),
        user.get("avoid_foods"),
    ]):
        raise_level("caution")
        add(
            "No personal restrictions are saved. "
            "A personalized assessment cannot be completed."
        )

    ingredients = (product.get("ingredients") or "").lower()
    allergens = [str(a).lower() for a in (product.get("allergens") or [])]
    traces = [str(a).lower() for a in (product.get("traces") or [])]
    searchable = ingredients + ", " + ", ".join(allergens)
    name_searchable = (product.get("name") or "").lower()
    trace_text = ", ".join(traces)

    if not ingredients.strip() and not allergens and not traces:
        raise_level("caution")
        add("This product has no ingredient or allergen information, so it can't be checked.")

    for allergy in user.get("allergies", []):
        hit = find_match(allergy, searchable)
        if hit:
            raise_level("avoid")
            if hit in (allergy.strip().lower(), _singular(allergy)):
                add(f"Contains {allergy}, which is on your allergy list.")
            else:
                add(f"Contains {hit}, a source of {allergy} (on your allergy list).")
        else:
            name_hit = find_match(allergy, name_searchable)
            if name_hit:
                raise_level("avoid")
                add(
                    f"Product name suggests {name_hit}, which matches your allergy list. "
                    "Verify the physical product label."
                )
            else:
                trace_hit = find_match(allergy, trace_text)
                if trace_hit:
                    details = user.get("allergy_details", {}).get(allergy.strip().lower(), {})
                    severity = str(
                        details.get("severity", "")
                    ).strip().lower()

                    if severity == "severe":
                        raise_level("avoid")
                    else:
                        raise_level("caution")

                    severity_note = (
                        f" Your allergy is marked {severity}."
                        if severity else ""
                    )

                    add(
                        f"May contain {trace_hit}, "
                        f"a possible source of {allergy}."
                        f"{severity_note}"
                    )

    for medication in user.get("medications", []):
        for drug, pairs in FOOD_DRUG_INTERACTIONS.items():
            if contains_term(drug, medication.lower()):
                for food, message in pairs:
                    if find_match(food, searchable):
                        raise_level("caution")
                        add(f"{medication}: {message}")

    for food in user.get("avoid_foods", []):
        if find_match(food, searchable):
            raise_level("caution")
            add(f"Contains {food}, which is on your foods-to-avoid list.")

    return level, reasons


def allergy_hits(text, user):
    """Allergies from the user's profile found in a piece of text (ingredients, food name).

    Returns a list of (allergy, matched_word, severity), severity "" if not set.
    """
    text = (text or "").lower()
    details = user.get("allergy_details", {})
    hits = []
    for allergy in user.get("allergies", []):
        word = find_match(allergy, text)
        if word:
            severity = str(details.get(allergy.strip().lower(), {}).get("severity", "")).strip()
            hits.append((allergy, word, severity))
    return hits
