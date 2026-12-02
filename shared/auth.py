"""Supabase email and Google authentication screens and session handling."""
import html
import logging
import secrets
import threading
import time

import httpx
import streamlit as st
try:
    from gotrue.errors import AuthError
except ImportError:
    from supabase_auth.errors import AuthError

from shared import supabase_client, ui

MIN_PASSWORD = 8
AUTH_MODES = ("signin", "signup")
logger = logging.getLogger(__name__)


def _log_auth_error(action, error):
    logger.warning(
        "Supabase %s failed (status=%s, code=%s)",
        action,
        getattr(error, "status", None),
        getattr(error, "code", None),
    )


def _go(mode):
    st.session_state["auth_mode"] = mode


# ---------------------------------------------------------------- Google sign-in
# Google sends the browser back to the app in a brand-new Streamlit session, so the
# PKCE code verifier can't live in st.session_state. It is kept server-side, keyed by
# a random flow id that rides along in the redirect URL, and used once.
GOOGLE_FLOW_TTL = 600  # seconds a started Google sign-in stays valid


@st.cache_resource
def _pending_oauth_flows():
    return {"flows": {}, "lock": threading.Lock()}


def _remember_flow(flow_id, verifier):
    store = _pending_oauth_flows()
    now = time.time()
    with store["lock"]:
        for key in [k for k, (_, exp) in store["flows"].items() if exp < now]:
            del store["flows"][key]
        store["flows"][flow_id] = (verifier, now + GOOGLE_FLOW_TTL)


def _take_flow(flow_id):
    store = _pending_oauth_flows()
    with store["lock"]:
        verifier, expires = store["flows"].pop(flow_id, (None, 0))
    return verifier if expires >= time.time() else None


@st.cache_data(ttl=300, show_spinner=False)
def _google_enabled():
    return supabase_client.oauth_provider_enabled("google")


def _google_sign_in_url():
    """One Google sign-in link per visit, reused across reruns until it expires."""
    cached = st.session_state.get("google_oauth")
    if cached and cached["expires"] > time.time():
        return cached["url"]
    _, _, site_url = supabase_client.settings()
    flow_id = secrets.token_urlsafe(16)
    url, verifier = supabase_client.start_oauth("google", f"{site_url}/?oauth_flow={flow_id}")
    _remember_flow(flow_id, verifier)
    st.session_state["google_oauth"] = {"url": url, "expires": time.time() + GOOGLE_FLOW_TTL - 60}
    return url


def _google_button():
    """'Continue with Google' link, shown only when Google is enabled in Supabase."""
    try:
        if not _google_enabled():
            return
        url = _google_sign_in_url()
    except (httpx.HTTPError, supabase_client.SupabaseConfigurationError):
        return
    # A plain link in the same tab, so Google sends the user back to this tab.
    st.markdown(
        f"<a class='sbx-google' href='{html.escape(url, quote=True)}' target='_self'>"
        "<span class='sbx-google-g'>G</span>Continue with Google</a>",
        unsafe_allow_html=True,
    )
    st.markdown("<div class='sbx-auth-switch'>or use email</div>", unsafe_allow_html=True)


def _handle_google_callback():
    """Finish a Google sign-in when the browser returns with ?oauth_flow=…&code=…"""
    params = st.query_params
    flow_id, code = params.get("oauth_flow"), params.get("code")
    error = params.get("error_description") or params.get("error")
    try:
        if error or not code:
            raise ValueError(error or "missing code")
        verifier = _take_flow(flow_id) if flow_id else None
        if not verifier:
            raise ValueError("unknown or expired sign-in")
        if not supabase_client.finish_oauth(code, verifier):
            raise ValueError("no session returned")
        st.session_state.pop("google_oauth", None)
    except (ValueError, AuthError, httpx.HTTPError, supabase_client.SupabaseConfigurationError) as exc:
        if isinstance(exc, AuthError):
            _log_auth_error("google", exc)
        clear_user_state()
        st.session_state["auth_notice"] = (
            "Google sign-in didn't finish. Please try again, or sign in with your email."
        )
    finally:
        st.query_params.clear()


def _error_message(action):
    if action == "signup":
        return ("We couldn't create the account. Check the email and password requirements, "
                "or try again later.")
    if action == "signin":
        return "We couldn't sign you in. Check your email and password, then try again."
    return "We couldn't complete that request. Check your connection and try again."


def _show_notice():
    notice = st.session_state.pop("auth_notice", None)
    if notice:
        st.info(notice)


def _submit_sign_in():
    email = st.session_state.get("auth_signin_email", "").strip()
    password = st.session_state.get("auth_signin_password", "")
    if not email or not password:
        st.session_state["signin_feedback"] = (
            "error",
            "Enter your email and password.",
        )
        return

    try:
        response = supabase_client.create_anon_client().auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        if not supabase_client.store_auth_response(response):
            st.session_state["signin_feedback"] = (
                "info",
                "Please verify your email using the link we sent before signing in.",
            )
        else:
            st.session_state.pop("signin_feedback", None)
    except AuthError as exc:
        _log_auth_error("signin", exc)
        st.session_state["signin_feedback"] = ("error", _error_message("signin"))
    except (httpx.HTTPError, supabase_client.SupabaseConfigurationError):
        st.session_state["signin_feedback"] = ("error", _error_message("signin"))


def _sign_in_screen():
    ui.form_heading("Welcome back", "Sign in to check your food against your profile.")
    _google_button()
    with st.form("sign_in_form"):
        st.text_input("Email", key="auth_signin_email", autocomplete="email")
        st.text_input("Password", key="auth_signin_password", type="password",
                      autocomplete="current-password")
        st.form_submit_button("Sign in", type="primary",
                              use_container_width=True, on_click=_submit_sign_in)

    feedback = st.session_state.pop("signin_feedback", None)
    if feedback:
        kind, message = feedback
        if kind == "info":
            st.info(message)
        else:
            st.error(message)

    st.markdown("<div class='sbx-auth-switch'>New to SafeBite?</div>",
                unsafe_allow_html=True)
    st.button("Create an account", on_click=_go, args=("signup",),
              use_container_width=True)


def _sign_up_screen():
    ui.form_heading("Create your account", "Sign up with Google, or with an email address you can access.")
    _google_button()
    with st.form("sign_up_form"):
        email = st.text_input("Email", autocomplete="email")
        password = st.text_input("Password", type="password",
                                 help=f"Use at least {MIN_PASSWORD} characters.",
                                 autocomplete="new-password")
        confirm = st.text_input("Confirm password", type="password",
                                autocomplete="new-password")
        submit = st.form_submit_button("Create account", type="primary",
                                       use_container_width=True)

    if submit:
        email = email.strip()
        if not email:
            st.error("Enter your email address.")
        elif len(password) < MIN_PASSWORD:
            st.error(f"Use a password with at least {MIN_PASSWORD} characters.")
        elif password != confirm:
            st.error("The two passwords don't match.")
        else:
            try:
                _, _, site_url = supabase_client.settings()
                response = supabase_client.create_anon_client().auth.sign_up({
                    "email": email,
                    "password": password,
                    "options": {
                        "email_redirect_to": site_url,
                    },
                })
                if supabase_client.store_auth_response(response):
                    st.rerun()
                st.session_state["auth_notice"] = (
                    "Check your inbox for a verification link. Once verified, return here "
                    "to sign in. If you already have an account, sign in."
                )
                _go("signin")
                st.rerun()
            except AuthError as exc:
                _log_auth_error("signup", exc)
                st.error(_error_message("signup"))
            except (httpx.HTTPError,
                    supabase_client.SupabaseConfigurationError):
                st.error(_error_message("signup"))

    st.button("I already have an account", on_click=_go, args=("signin",),
              use_container_width=True)


def handle_auth_callback():
    """Consume one-time Supabase email links and Google sign-in returns before rendering the auth gate."""
    if "oauth_flow" in st.query_params or "code" in st.query_params:
        _handle_google_callback()
        return
    token_hash = st.query_params.get("token_hash")
    flow_type = st.query_params.get("type")
    if not token_hash and not flow_type:
        return

    if flow_type != "email" or not token_hash:
        st.session_state["auth_mode"] = "signin"
        st.session_state["auth_notice"] = (
            "That verification link is incomplete or unsupported. Request a new verification email."
        )
        st.query_params.clear()
        return

    try:
        response = supabase_client.create_anon_client().auth.verify_otp({
            "token_hash": token_hash,
            "type": flow_type,
        })
        supabase_client.clear_session()
        st.session_state["auth_mode"] = "signin"
        st.session_state["auth_notice"] = "Email verified. You can now sign in."
    except (AuthError, httpx.HTTPError, supabase_client.SupabaseSessionError,
            supabase_client.SupabaseConfigurationError):
        clear_user_state()
        st.session_state["auth_mode"] = "signin"
        st.session_state["auth_notice"] = (
            "That verification link is invalid or expired. Request a new verification email."
        )
    finally:
        st.query_params.clear()


def get_signed_in_user():
    user = supabase_client.current_user()
    if not user:
        return None
    try:
        supabase_client.authenticated_client()
    except supabase_client.SupabaseSessionError:
        supabase_client.clear_session()
        st.session_state["auth_mode"] = "signin"
        st.session_state["auth_notice"] = "Your session ended. Sign in again to continue."
        return None
    return supabase_client.current_user()


def sign_out():
    try:
        supabase_client.sign_out_remote()
    finally:
        clear_user_state()


def clear_user_state():
    for key in list(st.session_state.keys()):
        if key != "auth_mode":
            del st.session_state[key]
    st.session_state["auth_mode"] = "signin"


def show_page():
    """Render the signed-out authentication screens."""
    try:
        supabase_client.settings()
    except supabase_client.SupabaseConfigurationError as exc:
        st.error(str(exc))
        st.caption("For local development, add the Supabase settings described in the README.")
        return

    st.session_state.setdefault("auth_mode", "signin")
    if st.session_state["auth_mode"] not in AUTH_MODES:
        st.session_state["auth_mode"] = "signin"
    _show_notice()

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(ui.hero_html(), unsafe_allow_html=True)
    with right:
        mode = st.session_state["auth_mode"]
        if mode == "signup":
            _sign_up_screen()
        else:
            _sign_in_screen()
