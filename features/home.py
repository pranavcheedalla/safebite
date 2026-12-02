"""
HOME  (shared: the first tab after sign-in)

Pulls the other tabs together: today's calories, anything that needs attention,
recent scans and food, and quick buttons that jump to the other tabs.
It only reads the user's data; each tab still owns its own saving.
"""
from datetime import date, datetime, timedelta

import streamlit as st

from shared import db, ui
from shared.safety import allergy_hits

TABS_KEY = "safebite_main_tabs"  # must match the key used for st.tabs in app.py


def go_to(tab_label):
    st.session_state[TABS_KEY] = tab_label


def _scan_date(item):
    try:
        return datetime.strptime(item.get("time", ""), "%Y-%m-%d %H:%M").date()
    except ValueError:
        return None


def needs_attention(user, today):
    """Everything worth warning about right now, as (text, badge) pairs."""
    items = []
    # Today's food, re-checked against the CURRENT allergy list, so an allergy
    # added after logging still gets flagged.
    for entry in user.get("calorie_log", []):
        if entry.get("date") != today:
            continue
        text = f"{entry.get('ingredients', '')}, {entry.get('name', '')}"
        for allergy, _, severity in allergy_hits(text, user):
            items.append((f"Logged today: {entry.get('name', 'Food')} contains {allergy}", severity))
    # Scans from the last 7 days that came back "avoid".
    week_ago = date.fromisoformat(today) - timedelta(days=7)
    for scan in reversed(user.get("scan_history", [])):
        scanned = _scan_date(scan)
        if scan.get("level") == "avoid" and scanned and scanned >= week_ago:
            items.append((f"Scanned {scan.get('time', '')[:10]}: {scan.get('name', 'Product')} (avoid)", ""))
    return items


def show(username):
    user = db.get_user(username)
    current_date = date.today()
    today = str(current_date)

    ui.section(f"Hi, {username}", "Here's your day at a glance.",
               eyebrow=f"{current_date.strftime('%A, %B')} {current_date.day}")

    # 1. First-time setup: nothing can be flagged without a profile.
    if not (user.get("allergies") or user.get("medications") or user.get("avoid_foods")):
        ui.alert("caution", "Finish setting up your profile",
                 note="Add your allergies, medications and foods to avoid. Until then, "
                      "SafeBite can't flag anything in your scans or meals.")
        st.button("Set up my profile →", type="primary", on_click=go_to, args=("Profile",),
                  key="home_setup_profile")

    # 2. Anything that needs attention, impossible to miss.
    attention = needs_attention(user, today)
    if attention:
        ui.alert("avoid", f"⚠️ {len(attention)} thing{'s' if len(attention) != 1 else ''} need your attention",
                 attention, "Based on the allergies saved in your profile. Always check the package label.")

    # 3. Today at a glance.
    log_today = [e for e in user.get("calorie_log", []) if e.get("date") == today]
    calories = round(sum(e.get("calories", 0) for e in log_today))
    protein = round(sum(e.get("protein", 0) for e in log_today), 1)
    goal = int(user.get("calorie_goal") or 2000)
    week_ago = date.today() - timedelta(days=7)
    scans_week = [s for s in user.get("scan_history", []) if (_scan_date(s) or date.min) >= week_ago]

    to_avoid = sum(s.get("level") == "avoid" for s in scans_week)
    kcal_left = goal - calories
    ui.tiles([
        {"label": "Calories today", "value": calories, "unit": f"/ {goal} kcal",
         "progress": calories / goal if goal else 0,
         "sub": f"{kcal_left} kcal left" if kcal_left >= 0 else f"{-kcal_left} kcal over your goal"},
        {"label": "Protein today", "value": protein, "unit": "g",
         "sub": f"from {len(log_today)} logged food{'s' if len(log_today) != 1 else ''}"},
        {"label": "Scans this week", "value": len(scans_week),
         "sub": f"{to_avoid} marked avoid" if to_avoid else "None marked avoid"},
        {"label": "Allergies tracked", "value": len(user.get("allergies", [])),
         "sub": ", ".join(user.get("allergies", [])[:4]) or "Add them in Profile"},
    ])

    # 4. Quick actions.
    b1, b2, b3, b4 = st.columns(4)
    b1.button("📷 Scan a food", on_click=go_to, args=("Food Scanner",), use_container_width=True, key="home_go_scan")
    b2.button("🍽️ Log a meal", on_click=go_to, args=("Calories",), use_container_width=True, key="home_go_log")
    b3.button("🩺 Check symptoms", on_click=go_to, args=("Symptom Checker",), use_container_width=True, key="home_go_chat")
    b4.button("👤 Edit profile", on_click=go_to, args=("Profile",), use_container_width=True, key="home_go_profile")

    # 5. Recent activity.
    left, right = st.columns(2)
    with left:
        rows = []
        for e in log_today:
            flagged = allergy_hits(f"{e.get('ingredients', '')}, {e.get('name', '')}", user)
            rows.append((e.get("name", "Food"), f"{round(e.get('calories', 0))} kcal",
                         "avoid" if flagged else "safe"))
        ui.card("Today's food", rows, empty="Nothing logged yet today.")
    with right:
        recent = [s for s in user.get("scan_history", []) if s.get("name")][-5:][::-1]
        rows = [(s["name"], s.get("time", "")[:10], s.get("level")) for s in recent]
        ui.card("Recent scans", rows, empty="No scans saved yet.")
