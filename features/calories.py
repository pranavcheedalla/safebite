import streamlit as st
from datetime import date
from shared import db

def show(username):
    st.header("Calorie & Protein Tracker")
    
    user = db.get_user(username)
    
    # Calorie goal (leaving protein goal out completely to avoid errors)
    current_goal = user.get("calorie_goal", 2000)
    new_goal = st.number_input("Daily Calorie Goal", min_value=1, value=current_goal)
    
    if new_goal != current_goal:
        user["calorie_goal"] = new_goal
        db.save_user(username, user)
            
    today_str = str(date.today())
    if "calorie_log" not in user:
        user["calorie_log"] = []
        
    today_log = [entry for entry in user["calorie_log"] if entry.get("date") == today_str]
    
    # Calculate totals safely (defaults to 0 if an old entry doesn't have protein)
    total_calories = sum(entry.get("calories", 0) for entry in today_log)
    total_protein = sum(entry.get("protein", 0) for entry in today_log)
    
    col_met1, col_met2 = st.columns(2)
    with col_met1:
        st.metric("Today's Total Calories", f"{total_calories} / {user.get('calorie_goal', 2000)} kcal")
        progress_val = min(total_calories / user.get("calorie_goal", 2000), 1.0)
        st.progress(progress_val)
        if total_calories > user.get("calorie_goal", 2000):
            st.warning("You have exceeded your daily calorie goal!")
            
    with col_met2:
        st.metric("Today's Total Protein", f"{total_protein} g")
        # No progress bar or goal for protein, just the raw number
        
    st.divider()

    st.subheader("Add Food")
    
    with st.form("add_food_form"):
        food_name = st.text_input("Food Name", placeholder="e.g., 1 cup milk")
        
        col_input1, col_input2 = st.columns(2)
        with col_input1:
            cals = st.number_input("Calories", min_value=0, step=1)
        with col_input2:
            protein = st.number_input("Protein (g)", min_value=0, step=1)
            
        submitted = st.form_submit_button("Add to Log")
        
        if submitted:
            if food_name.strip() == "":
                st.error("Please enter a food name.")
            else:
                user["calorie_log"].append({
                    "date": today_str,
                    "name": food_name.capitalize(),
                    "calories": cals,
                    "protein": protein
                })
                db.save_user(username, user)
                st.rerun()

    st.divider()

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