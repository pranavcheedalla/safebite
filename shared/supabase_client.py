"""Supabase configuration and per-Streamlit-session client helpers."""
import time


class SupabaseConfigurationError(RuntimeError):
    """Raised when the app is missing its Supabase deployment settings."""


class SupabaseSessionError(RuntimeError):
    """Raised when no usable signed-in Supabase session is available."""


SESSION_KEY = "supabase_session"
USER_KEY = "supabase_user"


def _session_state():
    import streamlit as st
    return st.session_state


def settings():
    import streamlit as st

    if not st.secrets.load_if_toml_exists():
        raise SupabaseConfigurationError(
            "Supabase settings are missing. Configure [supabase] url, anon_key, "
            "and site_url in Streamlit secrets."
        )

    try:
        config = st.secrets["supabase"]
        url = str(config["url"]).strip()
        anon_key = str(config["anon_key"]).strip()
        site_url = str(config["site_url"]).strip().rstrip("/")
    except (KeyError, TypeError, AttributeError, FileNotFoundError) as exc:
        raise SupabaseConfigurationError(
            "Supabase settings are missing. Configure [supabase] url, anon_key, "
            "and site_url in Streamlit secrets."
        ) from exc

    if not url or not anon_key or not site_url:
        raise SupabaseConfigurationError(
            "Supabase settings are incomplete. Configure [supabase] url, anon_key, "
            "and site_url in Streamlit secrets."
        )
    return url, anon_key, site_url


def create_anon_client():
    from supabase import create_client
    from supabase._sync.client import SupabaseException

    url, anon_key, _ = settings()
    try:
        return create_client(url, anon_key)
    except SupabaseException as exc:
        raise SupabaseConfigurationError(
            "The Supabase URL or anon key is invalid. Check your Streamlit secrets."
        ) from exc


def _store_session(session, user=None):
    if session is None:
        clear_session()
        return False

    expires_at = getattr(session, "expires_at", None)
    if expires_at is None:
        expires_at = time.time() + (getattr(session, "expires_in", 3600) or 3600)
    state = _session_state()
    state[SESSION_KEY] = {
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
        "expires_at": float(expires_at),
    }

    if user is not None:
        metadata = getattr(user, "user_metadata", None) or {}
        display_name = metadata.get("display_name", "")
        state[USER_KEY] = {
            "id": user.id,
            "email": user.email or "",
            "display_name": display_name if isinstance(display_name, str) else "",
        }
    return True


def store_auth_response(response):
    """Persist only the current user's Supabase session in server-side state."""
    return _store_session(response.session, getattr(response, "user", None))


def current_user():
    return _session_state().get(USER_KEY)


def clear_session():
    state = _session_state()
    state.pop(SESSION_KEY, None)
    state.pop(USER_KEY, None)


def authenticated_user_id():
    user = current_user()
    if not user or not user.get("id"):
        raise SupabaseSessionError("Sign in to access your profile.")
    return user["id"]


def authenticated_client():
    """Build a client authenticated as the current user, refreshing if needed."""
    state = _session_state()
    session = state.get(SESSION_KEY)
    if not session or not session.get("access_token") or not session.get("refresh_token"):
        raise SupabaseSessionError("Your session has ended. Please sign in again.")

    client = create_anon_client()
    if session.get("expires_at", 0) <= time.time() + 60:
        response = client.auth.refresh_session(session["refresh_token"])
        if not _store_session(response.session, getattr(response, "user", None)):
            raise SupabaseSessionError("Your session has ended. Please sign in again.")
        session = state[SESSION_KEY]

    client.postgrest.auth(session["access_token"])
    return client


def sign_out_remote():
    """Revoke this session when possible, then always discard local tokens."""
    state = _session_state()
    session = state.get(SESSION_KEY)
    if not session:
        clear_session()
        return

    try:
        client = create_anon_client()
        client.auth.set_session(session["access_token"], session["refresh_token"])
        client.auth.sign_out({"scope": "local"})
    finally:
        clear_session()
