import streamlit as st
from datetime import date
from shared import db

def show(username):
    st.header("Nutrition Tracker")
    
    user = db.get_user(username)
    
    # 1. Set Daily Goals
    col_goal1, col_goal2 = st.columns(2)
    
    current_cal_goal = user.get("calorie_goal", 2000)
    current_pro_goal = user.get("protein_goal", 150)
    
    with col_goal1:
        new_cal_goal = st.number_input("Daily Calorie Goal", min_value=1, value=current_cal_goal)
    with col_goal2:
        new_pro_goal = st.number_input("Daily Protein Goal (g)", min_value=1, value=current_pro_goal)
    
    if new_cal_goal != current_cal_goal or new_pro_goal != current_pro_goal:
        user["calorie_goal"] = new_cal_goal
        user["protein_goal"] = new_pro_goal
        db.save_user(username, user)
        
    today_str = str(date.today())
    if "calorie_log" not in user:
        user["calorie_log"] = []
        
    # Calculate today's totals
    today_log = [entry for entry in user["calorie_log"] if entry.get("date") == today_str]
    total_calories = sum(entry.get("calories", 0) for entry in today_log)
    total_protein = sum(entry.get("protein", 0) for entry in today_log)
    
    # 2. Display Progress Metrics
    col_met1, col_met2 = st.columns(2)
    
    with col_met1:
        st.metric("Total Calories", f"{total_calories} / {user['calorie_goal']} kcal")
        cal_prog = min(total_calories / user["calorie_goal"], 1.0)
        st.progress(cal_prog)
        if total_calories > user["calorie_goal"]:
            st.warning("Calorie goal exceeded!")
            
    with col_met2:
        st.metric("Total Protein", f"{total_protein} / {user['protein_goal']} g")
        pro_prog = min(total_protein / user["protein_goal"], 1.0) if user["protein_goal"] > 0 else 0.0
        st.progress(pro_prog)
        if total_protein >= user["protein_goal"]:
            st.success("Protein goal reached! 💪")
        
    st.divider()

    # 3. Manual Food Entry Form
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

    # 4. Today's Logged Foods
    st.subheader("Today's Foods")
    if not today_log:
        st.info("No foods logged today yet.")
    else:
        for i, entry in enumerate(user["calorie_log"]):
            if entry.get("date") == today_str:
                col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
                
                col1.write(entry["name"])
                col2.write(f"{entry.get('calories', 0)} kcal")
                col3.write(f"{entry.get('protein', 0)} g")
                
                if col4.button("Remove", key=f"remove_{i}"):
                    user["calorie_log"].pop(i)
                    db.save_user(username, user)
                    st.rerun()