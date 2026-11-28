"""
Main app. Run with:  streamlit run app.py

Each tab lives in its own file inside features/, so everyone can work on
their own file without stepping on each other.
"""
import streamlit as st
from features import calories, chatbot, profile, scanner
from shared import auth, db, ui

st.set_page_config(page_title="SafeBite", page_icon="🥗", layout="wide")
ui.apply_style()

if "username" not in st.session_state:
    st.session_state.username = ""

# Signed out: sign in / create account / forgot password.
if not st.session_state.username:
    auth.show_page()
    st.stop()

username = st.session_state.username

# Top bar
brand, who, out = st.columns([6, 3, 1.3], vertical_alignment="center")
with brand:
    st.markdown(ui.brand_html(), unsafe_allow_html=True)
with who:
    ui.user_chip(username)
with out:
    if st.button("Sign out", use_container_width=True):
        st.session_state.username = ""
        st.rerun()

# The stats strip sits above the tabs but is filled in after they run,
# so its numbers are never one click behind.
stats_slot = st.container()

tab_profile, tab_scanner, tab_calories, tab_chat = st.tabs(
    ["Profile", "Food Scanner", "Calories", "Symptom Checker"]
)
with tab_profile:
    profile.show(username)
with tab_scanner:
    scanner.show(username)
with tab_calories:
    calories.show(username)
with tab_chat:
    chatbot.show(username)

with stats_slot:
    ui.stat_strip(db.get_user(username))