import html

import streamlit as st
import requests
from datetime import date
from shared import db
from features.scanner import find_match


def allergy_hits(food, user):
    """Allergies from the user's profile found in this food.

    Returns a list of (allergy, matched_word, severity). Uses the scanner's
    matcher, so "milk" also catches whey/casein and "egg" skips "eggplant".
    """
    text = f"{food.get('ingredients', '')}, {food.get('name', '')}".lower()
    details = user.get("allergy_details", {})
    hits = []
    for allergy in user.get("allergies", []):
        word = find_match(allergy, text)
        if word:
            severity = str(details.get(allergy.strip().lower(), {}).get("severity", "")).strip()
            hits.append((allergy, word, severity))
    return hits


def show_allergy_alert(food_name, hits):
    """Big red warning shown as soon as a food with an allergen is selected."""
    rows = []
    for allergy, word, severity in hits:
        source = "" if word in (allergy.lower(), allergy.lower().rstrip("s")) else f" (found: {word})"
        badge = f" <b style='background:#fff;color:#B3261E;padding:1px 8px;border-radius:4px'>{html.escape(severity.upper())}</b>" if severity else ""
        rows.append(f"<li style='margin:4px 0'><b>{html.escape(allergy.capitalize())}</b>{html.escape(source)}{badge}</li>")
    st.markdown(
        "<div style='background:#B3261E;color:#fff;border:3px solid #5C0F0A;border-radius:12px;"
        "padding:20px 24px;margin:12px 0;box-shadow:5px 5px 0 #5C0F0A'>"
        "<div style='font-size:2rem;font-weight:800;line-height:1.1;color:#fff'>⚠️ ALLERGY ALERT</div>"
        f"<div style='font-size:1.1rem;margin:8px 0 4px;color:#fff'><b>{html.escape(food_name)}</b> "
        "contains something on your allergy list:</div>"
        f"<ul style='font-size:1.1rem;margin:0;padding-left:22px;color:#fff'>{''.join(rows)}</ul>"
        "<div style='margin-top:10px;font-size:.95rem;color:#fff'>Do not eat this unless you are sure it is safe. "
        "Ingredient data comes from the USDA and may be incomplete, so always check the package label.</div>"
        "</div>",
        unsafe_allow_html=True,
    )

def search_usda_foods(query, api_key):
    """Search USDA FoodData Central and return food options with serving units."""
    url = "https://api.nal.usda.gov/fdc/v1/foods/search"
    params = {
        "api_key": api_key,
        "query": query,
        "pageSize": 10
    }
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.RequestException as e:
        st.error(f"Could not connect to nutrition API: {e}")
        return []

    results = []
    for food in data.get("foods", []):
        name = food.get("description", "Unknown Food").title()
        brand = food.get("brandOwner")
        if brand:
            name = f"{name} ({brand.title()})"

        cals_100g = 0
        protein_100g = 0

        for nutrient in food.get("foodNutrients", []):
            n_id = nutrient.get("nutrientId")
            n_name = nutrient.get("nutrientName", "")
            unit = nutrient.get("unitName", "")

            # Nutrient ID 1008 is Energy (KCAL), 1003 is Protein (G)
            if n_id == 1008 or (n_name == "Energy" and unit == "KCAL"):
                cals_100g = nutrient.get("value", 0)
            elif n_id == 1003 or n_name == "Protein":
                protein_100g = nutrient.get("value", 0)

        # Build unit options (unit label -> grams per 1 unit)
        units = {}

        # 1. Pull branded serving size if available (e.g., "1 cup", "1/4 cup")
        serving_size = food.get("servingSize")
        serving_unit = food.get("servingSizeUnit", "").lower()
        household_text = food.get("householdServingFullText")
        if serving_size and serving_unit in ("g", "ml", "grm"):
            label = f"{household_text.title()} ({round(serving_size)}g)" if household_text else f"1 Serving ({round(serving_size)}g)"
            units[label] = float(serving_size)

        # 2. Pull USDA household measures if available (cups, tbsp, slices, etc.)
        for measure in food.get("foodMeasures", []):
            desc = measure.get("disseminationText", "")
            gram_weight = measure.get("gramWeight")
            if desc and gram_weight and "quantity not specified" not in desc.lower():
                units[f"{desc} ({round(gram_weight)}g)"] = float(gram_weight)

        # 3. Always include standard fallback units
        has_cup = any("cup" in u.lower() for u in units)
        if not has_cup:
            units["Cup (approx. 240g)"] = 240.0
        units["Ounce (28.3g)"] = 28.35
        units["Gram (1g)"] = 1.0

        results.append({
            "name": name,
            "calories_100g": round(cals_100g, 1),
            "protein_100g": round(protein_100g, 1),
            "ingredients": food.get("ingredients") or "",
            "units": units,
            "label": f"{name} — {round(cals_100g)} kcal, {round(protein_100g, 1)}g protein (per 100g)"
        })

    return results


def show(username):
    st.header("Calorie & Protein Tracker")

    user = db.get_user(username)

    # Calorie goal
    current_goal = user.get("calorie_goal", 2000)
    new_goal = st.number_input("Daily Calorie Goal", min_value=1, value=current_goal)

    if new_goal != current_goal:
        user["calorie_goal"] = new_goal
        db.save_user(username, user)

    today_str = str(date.today())
    if "calorie_log" not in user:
        user["calorie_log"] = []

    today_log = [entry for entry in user["calorie_log"] if entry.get("date") == today_str]

    # Calculate totals safely
    total_calories = round(sum(entry.get("calories", 0) for entry in today_log))
    total_protein = round(sum(entry.get("protein", 0) for entry in today_log), 1)

    col_met1, col_met2 = st.columns(2)
    with col_met1:
        goal = user.get("calorie_goal", 2000)
        st.metric("Today's Total Calories", f"{total_calories} / {goal} kcal")
        progress_val = min(total_calories / goal, 1.0)
        st.progress(progress_val)
        if total_calories > goal:
            st.warning("You have exceeded your daily calorie goal!")

    with col_met2:
        st.metric("Today's Total Protein", f"{total_protein} g")

    st.divider()

    # --- API Food Search & Log ---
    st.subheader("Search & Add Food")

    api_key = st.secrets.get("USDA_API_KEY", "")
    if not api_key:
        st.error("Missing USDA_API_KEY in `.streamlit/secrets.toml`.")
        return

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
            with st.spinner("Searching..."):
                st.session_state.search_results = search_usda_foods(query.strip(), api_key)
            if not st.session_state.search_results:
                st.info("No matching foods found. Try a simpler search term.")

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
            if hits:
                entry["allergens"] = [a for a, _, _ in hits]
            user["calorie_log"].append(entry)
            db.save_user(username, user)
            st.session_state.search_results = []
            st.rerun()

    st.divider()

    # --- Today's Foods List ---
    st.subheader("Today's Foods")
    if not today_log:
        st.info("No foods logged today yet.")
    else:
        for i, entry in enumerate(user["calorie_log"]):
            if entry.get("date") == today_str:
                col1, col2, col3, col4 = st.columns([3, 1, 1, 1])

                col1.write(entry.get("name", "Unknown"))
                if entry.get("allergens"):
                    col1.markdown(f":red[**⚠️ Contains {', '.join(entry['allergens'])}**]")
                col2.write(f"{entry.get('calories', 0)} kcal")
                col3.write(f"{entry.get('protein', 0)} g")

                if col4.button("Remove", key=f"remove_{i}"):
                    user["calorie_log"].pop(i)
                    db.save_user(username, user)
                    st.rerun()
