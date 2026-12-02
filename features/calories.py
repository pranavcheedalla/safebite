import re
from datetime import date

import requests
import streamlit as st

from shared import db, ui
from shared.safety import allergy_hits as _allergy_hits_in_text


OPEN_FOOD_FACTS_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"


def allergy_hits(food, user):
    """Allergies from the user's profile found in this food's ingredients or name.

    Returns a list of (allergy, matched_word, severity). Uses the shared matcher,
    so "milk" also catches whey/casein and "egg" skips "eggplant".
    """
    return _allergy_hits_in_text(f"{food.get('ingredients', '')}, {food.get('name', '')}", user)


def show_allergy_alert(food_name, hits):
    """Big red warning shown as soon as a food with an allergen is selected."""
    items = []
    for allergy, word, severity in hits:
        found = "" if word in (allergy.lower(), allergy.lower().rstrip("s")) else f" (found: {word})"
        items.append((f"{allergy.capitalize()}{found}", severity))
    ui.alert(
        "avoid",
        f"⚠️ ALLERGY ALERT: {food_name}",
        items,
        "Contains something on your allergy list. Don't eat this unless you're sure it's safe. "
        "Ingredient data comes from Open Food Facts and may be incomplete, so always check the package label.",
    )


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _serving_grams(serving_size):
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|ml)\b", str(serving_size).lower())
    if not match:
        return None
    amount = float(match.group(1).replace(",", "."))
    unit = match.group(2)
    grams = amount * 1000 if unit == "kg" else amount
    return grams if grams > 0 else None


def search_open_food_facts(query):
    """Search Open Food Facts for foods with nutrition information."""
    params = {
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 10,
        "fields": (
            "product_name,brands,nutriments,ingredients_text,serving_size"
        ),
    }
    response = requests.get(
        OPEN_FOOD_FACTS_SEARCH_URL,
        params=params,
        headers={"User-Agent": "SafeBite-StudentProject/1.0"},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    results = []
    for food in data.get("products", []):
        name = (food.get("product_name") or "").strip()
        if not name:
            continue
        brand = food.get("brands")
        if brand:
            name = f"{name} ({brand})"

        nutrients = food.get("nutriments") or {}
        cals_100g = _number(nutrients.get("energy-kcal_100g"))
        if cals_100g is None:
            energy_kj = _number(nutrients.get("energy_100g"))
            if energy_kj is not None:
                cals_100g = energy_kj / 4.184
        if cals_100g is None:
            continue
        protein_100g = _number(nutrients.get("proteins_100g")) or 0

        # Build unit options (unit label -> grams per 1 unit)
        units = {}
        grams_per_serving = _serving_grams(food.get("serving_size"))
        if grams_per_serving:
            units[f"Serving ({round(grams_per_serving)}g)"] = grams_per_serving
        units["Cup (approx. 240g)"] = 240.0
        units["Ounce (28.3g)"] = 28.35
        units["Gram (1g)"] = 1.0

        results.append({
            "name": name,
            "calories_100g": round(cals_100g, 1),
            "protein_100g": round(protein_100g, 1),
            "ingredients": food.get("ingredients_text") or "",
            "units": units,
            "label": f"{name} — {round(cals_100g)} kcal, {round(protein_100g, 1)}g protein (per 100g)"
        })

    return results


def show(username):
    ui.section("Calories & Protein", "Log what you eat. Anything matching your allergies is flagged before it's added.",
               eyebrow="Track")

    user = db.get_user(username)

    today_str = str(date.today())
    if "calorie_log" not in user:
        user["calorie_log"] = []

    today_log = [entry for entry in user["calorie_log"] if entry.get("date") == today_str]

    # Calculate totals safely
    total_calories = round(sum(entry.get("calories", 0) for entry in today_log))
    total_protein = round(sum(entry.get("protein", 0) for entry in today_log), 1)

    tiles_col, goal_col = st.columns([3, 1], vertical_alignment="bottom")
    with goal_col:
        # Calorie goal (the only place it's edited)
        current_goal = int(user.get("calorie_goal") or 2000)
        new_goal = st.number_input("Daily calorie goal", min_value=800, max_value=6000,
                                   value=max(800, min(6000, current_goal)), step=100)
        if new_goal != current_goal:
            user["calorie_goal"] = new_goal
            db.save_user(username, user)
    goal = new_goal
    kcal_left = goal - total_calories
    with tiles_col:
        ui.tiles([
            {"label": "Calories today", "value": total_calories, "unit": f"/ {goal} kcal",
             "progress": total_calories / goal,
             "sub": f"{kcal_left} kcal left" if kcal_left >= 0 else f"{-kcal_left} kcal over your goal"},
            {"label": "Protein today", "value": total_protein, "unit": "g",
             "sub": f"{len(today_log)} food{'s' if len(today_log) != 1 else ''} logged"},
        ])

    # --- Open Food Facts search & log ---
    st.subheader("Add food")

    if "search_results" not in st.session_state:
        st.session_state.search_results = []

    col_search, col_btn = st.columns([4, 1])
    with col_search:
        query = st.text_input("Search for a food", placeholder="e.g., milk, tofu, white rice")
    with col_btn:
        st.write("")
        st.write("")
        search_clicked = st.button("Search", use_container_width=True)

    if search_clicked:
        if query.strip() == "":
            st.warning("Please type a food to search.")
        else:
            try:
                with st.spinner("Searching Open Food Facts..."):
                    st.session_state.search_results = search_open_food_facts(query.strip())
                if not st.session_state.search_results:
                    st.info("No foods with calorie information found. Try a simpler search term.")
            except requests.exceptions.RequestException as exc:
                st.error(f"Could not search Open Food Facts: {exc}")

    # Show dropdown if we have search results
    if st.session_state.search_results:
        labels = [item["label"] for item in st.session_state.search_results]
        selected_label = st.selectbox("Select the closest match:", labels)
        selected_food = next(item for item in st.session_state.search_results if item["label"] == selected_label)

        hits = allergy_hits(selected_food, user)
        if hits:
            # Pop-up notice the moment a flagged food is picked, plus the big banner.
            if st.session_state.get("calories_alerted_for") != selected_label:
                st.session_state.calories_alerted_for = selected_label
                st.toast(f"⚠️ {selected_food['name']} contains {', '.join(a for a, _, _ in hits)}!", icon="🚨")
            show_allergy_alert(selected_food["name"], hits)
        elif user.get("allergies") and not selected_food["ingredients"]:
            st.warning(
                "This food has no ingredient list, so SafeBite can't check it for your allergies. "
                "Check the label before eating."
            )

        col_qty, col_unit = st.columns([1, 2])
        with col_unit:
            unit_options = list(selected_food["units"].keys())
            selected_unit = st.selectbox("Unit", unit_options)
            grams_per_unit = selected_food["units"][selected_unit]
        with col_qty:
            default_qty = 100.0 if selected_unit == "Gram (1g)" else 1.0
            step_size = 10.0 if selected_unit == "Gram (1g)" else 0.25
            quantity = st.number_input("Quantity", min_value=0.1, value=default_qty, step=step_size)

        total_grams = quantity * grams_per_unit
        # Calculate scaled nutrition
        calc_cals = round((selected_food["calories_100g"] * total_grams) / 100)
        calc_protein = round((selected_food["protein_100g"] * total_grams) / 100, 1)

        st.caption(f"Will log: **{calc_cals} kcal** | **{calc_protein} g protein** ({round(total_grams)}g total)")

        confirmed = True
        if hits:
            confirmed = st.checkbox(
                f"I understand this contains {', '.join(a for a, _, _ in hits)} and want to log it anyway",
                key=f"allergy_confirm_{selected_label}",
            )

        if st.button("Add to Log", type="primary", disabled=not confirmed):
            unit_short = selected_unit.split(" (")[0]
            entry = {
                "date": today_str,
                "name": f"{selected_food['name']} ({quantity:g} x {unit_short})",
                "calories": calc_cals,
                "protein": calc_protein
            }
            if selected_food["ingredients"]:
                entry["ingredients"] = selected_food["ingredients"]  # lets Home re-check later
            if hits:
                entry["allergens"] = [a for a, _, _ in hits]
            user["calorie_log"].append(entry)
            db.save_user(username, user)
            st.session_state.search_results = []
            st.rerun()

    # --- Today's Foods List ---
    st.subheader("Today's food")
    if not today_log:
        ui.card("Today's food", [], empty="Nothing logged yet today. Search for a food above to add it.")
    else:
        with st.container(key="sbx-card-today-food"):
            for i, entry in enumerate(user["calorie_log"]):
                if entry.get("date") == today_str:
                    col1, col2, col3, col4 = st.columns([3, 1, 1, 1], vertical_alignment="center")

                    col1.write(entry.get("name", "Unknown"))
                    if entry.get("allergens"):
                        col1.markdown(f":red[**⚠️ Contains {', '.join(entry['allergens'])}**]")
                    col2.write(f"{entry.get('calories', 0)} kcal")
                    col3.write(f"{entry.get('protein', 0)} g")

                    if col4.button("Remove", key=f"remove_{i}"):
                        user["calorie_log"].pop(i)
                        db.save_user(username, user)
                        st.rerun()
