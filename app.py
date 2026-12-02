"""
Main app. Run with:  streamlit run app.py

Each tab lives in its own file inside features/, so everyone can work on
their own file without stepping on each other.
"""
import httpx
import streamlit as st
try:
    from gotrue.errors import AuthError
except ImportError:
    from supabase_auth.errors import AuthError

from features import calories, chatbot, home, profile, scanner
from shared import auth, db, supabase_client, ui

st.set_page_config(page_title="SafeBite", page_icon="🥗", layout="wide")
ui.apply_style()


@st.fragment
def show_dashboard(username):
    # The Home tab now shows the overview, so the old stat strip isn't repeated on every tab.
    tab_home, tab_profile, tab_scanner, tab_calories, tab_chat = st.tabs(
        ["Home", "Profile", "Food Scanner", "Calories", "Symptom Checker"],
        key=home.TABS_KEY,
        on_change="rerun",
    )
    if tab_home.open:
        with tab_home:
            home.show(username)
    if tab_profile.open:
        with tab_profile:
            profile.show(username)
    if tab_scanner.open:
        with tab_scanner:
            scanner.show(username)
    if tab_calories.open:
        with tab_calories:
            calories.show(username)
    if tab_chat.open:
        with tab_chat:
            chatbot.show(username)
    ui.footer()


page = st.empty()
auth.handle_auth_callback()

page_error = None
try:
    signed_in_user = auth.get_signed_in_user()
except AuthError:
    auth.clear_user_state()
    st.session_state["auth_notice"] = "Your session ended. Sign in again to continue."
    signed_in_user = None
except httpx.HTTPError:
    signed_in_user = None
    page_error = (
        "SafeBite could not reach Supabase to verify your session. "
        "Check your connection and reload."
    )
except supabase_client.SupabaseConfigurationError as exc:
    signed_in_user = None
    page_error = str(exc)

if page_error:
    page_route = "error"
elif signed_in_user:
    page_route = "app"
else:
    page_route = "auth"

if st.session_state.get("_safebite_page_route") != page_route:
    page.empty()
st.session_state["_safebite_page_route"] = page_route

with page.container():
    if page_error:
        st.error(page_error)
        st.stop()

    if page_route == "auth":
        auth.show_page()
        st.stop()

    username = (signed_in_user.get("display_name") or
                signed_in_user.get("email", "").split("@", 1)[0] or
                signed_in_user["id"][:8])

    brand, who, out = st.columns([6, 3, 1.3], vertical_alignment="center")
    with brand:
        st.markdown(ui.brand_html(), unsafe_allow_html=True)
    with who:
        ui.user_chip(username)
    with out:
        if st.button("Sign out", use_container_width=True):
            try:
                auth.sign_out()
            except (AuthError, httpx.HTTPError,
                    supabase_client.SupabaseConfigurationError):
                auth.clear_user_state()
                st.session_state["auth_notice"] = (
                    "You were signed out on this device, but Supabase could not revoke the remote session."
                )
            st.rerun()

    try:
        show_dashboard(username)
    except db.ProfileStorageError as exc:
        st.error(str(exc))
        st.stop()