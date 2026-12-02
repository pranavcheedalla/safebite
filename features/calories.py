import json
import streamlit as st
from datetime import date
from google import genai
from google.genai.errors import APIError
from google.genai import types
from streamlit.errors import StreamlitSecretNotFoundError
from shared import db, ui
from shared.safety import allergy_hits as _allergy_hits_in_text

# "-latest" aliases always point at Google's current model, so they don't get retired.
# The lite model is fastest; the second is a backup when the first is busy.
GEMINI_MODELS = ["gemini-flash-lite-latest", "gemini-flash-latest", "gemini-3.5-flash"]


@st.cache_data(ttl=86400, show_spinner=False)
def lookup_food_with_gemini(food_text, api_key):
    """Ask Gemini to clean up the food name, estimate calories and protein,
    and list typical ingredients (used for the allergy check)."""
    schema = {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING"},
            "calories": {"type": "NUMBER"},
            "protein": {"type": "NUMBER"},
            "notes": {"type": "STRING"},
            "ingredients": {"type": "STRING"}
        },
        "required": ["name", "calories", "protein", "notes", "ingredients"]
    }

    prompt = (
        f"Estimate the total calories (kcal) and protein (grams) for this food entry: '{food_text}'. "
        "Fix any spelling typos in 'name' and include the portion size in parentheses "
        "(if no portion was given, assume 1 standard serving). "
        "Keep 'notes' to a short 1-sentence assumption (e.g., 'Based on 1 cup of 2% milk'). "
        "In 'ingredients', list the typical ingredients of this food as a comma-separated list, "
        "naming any common allergens plainly (milk, egg, peanut, tree nuts, wheat, soy, fish, "
        "shellfish, sesame)."
    )

    try:
        client = genai.Client(api_key=api_key)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
        )
        # Try each model in turn: a busy (503) or retired (404) model falls through to the next.
        for i, model in enumerate(GEMINI_MODELS):
            try:
                response = client.models.generate_content(model=model, contents=prompt, config=config)
                break
            except APIError as e:
                if i == len(GEMINI_MODELS) - 1 or getattr(e, "code", None) not in (404, 429, 500, 503):
                    raise
        return json.loads(response.text)
    except (APIError, json.JSONDecodeError, TypeError, ValueError) as e:
        st.error(f"Could not get nutrition info from Gemini: {e}")
        return None


def allergy_hits(food, user, typed=""):
    """Allergies from the user's profile found in the typed text, the food name
    or its typical ingredients. Returns [(allergy, matched_word, severity), ...].
    Uses the shared matcher, so "milk" also catches whey/cheese and "egg" skips "eggplant"."""
    text = f"{typed}, {food.get('name', '')}, {food.get('ingredients', '')}"
    return _allergy_hits_in_text(text, user)


def show_allergy_alert(food_name, hits):
    """Big red warning shown as soon as a looked-up food matches an allergy."""
    items = []
    for allergy, word, severity in hits:
        found = "" if word in (allergy.lower(), allergy.lower().rstrip("s")) else f" (found: {word})"
        items.append((f"{allergy.capitalize()}{found}", severity))
    ui.alert(
        "avoid",
        f"⚠️ ALLERGY ALERT: {food_name}",
        items,
        "This food usually contains something on your allergy list. Ingredients are an AI estimate "
        "for a typical version, so check the package label or ask how it was made.",
    )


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
        goal = st.number_input("Daily calorie goal", min_value=800, max_value=6000,
                               value=max(800, min(6000, current_goal)), step=100)
        if goal != current_goal:
            user["calorie_goal"] = goal
            db.save_user(username, user)
    kcal_left = goal - total_calories
    with tiles_col:
        ui.tiles([
            {"label": "Calories today", "value": total_calories, "unit": f"/ {goal} kcal",
             "progress": total_calories / goal,
             "sub": f"{kcal_left} kcal left" if kcal_left >= 0 else f"{-kcal_left} kcal over your goal"},
            {"label": "Protein today", "value": total_protein, "unit": "g",
             "sub": f"{len(today_log)} food{'s' if len(today_log) != 1 else ''} logged"},
        ])

    # --- Gemini Food Lookup & Log ---
    st.subheader("Add food")

    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except StreamlitSecretNotFoundError:
        api_key = ""
    if not api_key:
        st.error("Missing GEMINI_API_KEY in `.streamlit/secrets.toml`.")
        return

    if "ai_food_result" not in st.session_state:
        st.session_state.ai_food_result = None

    col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
    with col_input:
        food_query = st.text_input(
            "What did you eat?",
            placeholder="e.g., 2 cups cooked white rice, 1 cup milk, 100g tofu"
        )
    with col_btn:
        lookup_clicked = st.button("Look up", use_container_width=True)

    if lookup_clicked:
        if food_query.strip() == "":
            st.warning("Please type a food first.")
        else:
            with st.spinner("Estimating nutrition..."):
                result = lookup_food_with_gemini(food_query.strip(), api_key)
            st.session_state.ai_food_result = dict(result, typed=food_query.strip()) if result else None

    # Show preview so the user can confirm before logging
    if st.session_state.ai_food_result:
        res = st.session_state.ai_food_result

        hits = allergy_hits(res, user, res.get("typed", ""))
        if hits:
            # Pop-up notice the moment a flagged food comes back, plus the big banner.
            if st.session_state.get("calories_alerted_for") != res["name"]:
                st.session_state.calories_alerted_for = res["name"]
                st.toast(f"⚠️ {res['name']} may contain {', '.join(a for a, _, _ in hits)}!", icon="🚨")
            show_allergy_alert(res["name"], hits)

        # Portion: Gemini estimates the amount typed (or 1 serving); scale it here without a new lookup.
        amount_col, note_col = st.columns([1, 3], vertical_alignment="bottom")
        with amount_col:
            servings = st.number_input(
                "How many?", min_value=0.25, max_value=20.0, value=1.0, step=0.25,
                key=f"servings_{res['name']}",
                help="Multiplies the portion shown. You can also type an amount, e.g. \"2 cups rice\".",
            )
        with note_col:
            st.caption(f"× the portion in the name. {res.get('notes', '')}")
        cals = round(res["calories"] * servings)
        protein = round(res["protein"] * servings, 1)
        log_name = res["name"] if servings == 1 else f"{res['name']} × {servings:g}"

        ui.card("Will log", [(log_name, f"{cals} kcal · {protein} g protein", "avoid" if hits else None)])

        confirmed = True
        if hits:
            confirmed = st.checkbox(
                f"I understand this may contain {', '.join(a for a, _, _ in hits)} and want to log it anyway",
                key=f"allergy_confirm_{res['name']}",
            )

        if st.button("Add to Log", type="primary", disabled=not confirmed):
            entry = {
                "date": today_str,
                "name": log_name,
                "calories": cals,
                "protein": protein
            }
            if res.get("ingredients"):
                entry["ingredients"] = res["ingredients"]  # lets Home re-check later
            if hits:
                entry["allergens"] = [a for a, _, _ in hits]
            user["calorie_log"].append(entry)
            db.save_user(username, user)
            st.session_state.ai_food_result = None
            st.rerun()

    # --- Today's Foods List ---
    st.subheader("Today's food")
    if not today_log:
        ui.card("Today's food", [], empty="Nothing logged yet today. Look up a food above to add it.")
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
