import json
import streamlit as st
from datetime import date
from google import genai
from google.genai.errors import APIError
from google.genai import types
from streamlit.errors import StreamlitSecretNotFoundError
from shared import db


@st.cache_data(ttl=86400, show_spinner=False)
def lookup_food_with_gemini(food_text, api_key):
    """Ask Gemini to clean up the food name and estimate calories and protein."""
    schema = {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING"},
            "calories": {"type": "NUMBER"},
            "protein": {"type": "NUMBER"},
            "notes": {"type": "STRING"}
        },
        "required": ["name", "calories", "protein", "notes"]
    }

    prompt = (
        f"Estimate the total calories (kcal) and protein (grams) for this food entry: '{food_text}'. "
        "Fix any spelling typos in 'name' and include the portion size in parentheses "
        "(if no portion was given, assume 1 standard serving). "
        "Keep 'notes' to a short 1-sentence assumption (e.g., 'Based on 1 cup of 2% milk')."
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        return json.loads(response.text)
    except (APIError, json.JSONDecodeError, TypeError, ValueError) as e:
        st.error(f"Could not get nutrition info from Gemini: {e}")
        return None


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

    # --- Gemini Food Lookup & Log ---
    st.subheader("Add Food (AI Lookup)")

    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except StreamlitSecretNotFoundError:
        api_key = ""
    if not api_key:
        st.error("Missing GEMINI_API_KEY in `.streamlit/secrets.toml`.")
        return

    if "ai_food_result" not in st.session_state:
        st.session_state.ai_food_result = None

    col_input, col_btn = st.columns([4, 1])
    with col_input:
        food_query = st.text_input(
            "What did you eat?",
            placeholder="e.g., 2 cups cooked white rice, 1 cup milk, 100g tofu"
        )
    with col_btn:
        st.write("")
        st.write("")
        lookup_clicked = st.button("Look Up", use_container_width=True)

    if lookup_clicked:
        if food_query.strip() == "":
            st.warning("Please type a food first.")
        else:
            with st.spinner("Estimating nutrition..."):
                st.session_state.ai_food_result = lookup_food_with_gemini(food_query.strip(), api_key)

    # Show preview so the user can confirm before logging
    if st.session_state.ai_food_result:
        res = st.session_state.ai_food_result
        cals = round(res["calories"])
        protein = round(res["protein"], 1)

        st.info(f"**{res['name']}** — **{cals} kcal** | **{protein} g protein**\n\n_{res['notes']}_")

        if st.button("Add to Log", type="primary"):
            user["calorie_log"].append({
                "date": today_str,
                "name": res["name"],
                "calories": cals,
                "protein": protein
            })
            db.save_user(username, user)
            st.session_state.ai_food_result = None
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
                col2.write(f"{entry.get('calories', 0)} kcal")
                col3.write(f"{entry.get('protein', 0)} g")

                if col4.button("Remove", key=f"remove_{i}"):
                    user["calorie_log"].pop(i)
                    db.save_user(username, user)
                    st.rerun()