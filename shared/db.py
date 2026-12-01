"""Per-user profile storage in Supabase Postgres."""
import httpx
from postgrest.exceptions import APIError

from shared import supabase_client


class ProfileStorageError(RuntimeError):
    """Raised when the authenticated user's profile cannot be read or saved."""


def empty_user():
    return {
        "allergies": [],
        "medications": [],
        "avoid_foods": [],
        "scan_history": [],
        "calorie_log": [],
        "calorie_goal": 2000,
        "files": [],
    }


def _with_defaults(user):
    result = dict(user or {})
    for key, value in empty_user().items():
        if key not in result:
            result[key] = value
    return result


def get_user(username=None):
    """Fetch the profile belonging to the authenticated session.

    username remains an optional compatibility argument for existing feature
    call sites. Ownership is always derived from the Supabase auth session.
    """
    user_id = supabase_client.authenticated_user_id()
    client = supabase_client.authenticated_client()
    try:
        response = (
            client.table("user_profiles")
            .select("data")
            .eq("user_id", user_id)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        raise ProfileStorageError(
            "Could not load your profile from Supabase. Check the connection and database setup."
        ) from exc
    rows = response.data or []
    if not rows:
        profile = empty_user()
        try:
            client.table("user_profiles").upsert(
                {"user_id": user_id, "data": profile}
            ).execute()
        except (APIError, httpx.HTTPError) as exc:
            raise ProfileStorageError(
                "Could not create your profile in Supabase. Check that the database schema is installed."
            ) from exc
        return profile
    return _with_defaults(rows[0].get("data"))


def save_user(username, user):
    """Save a profile under the authenticated user's ID; RLS enforces ownership."""
    user_id = supabase_client.authenticated_user_id()
    client = supabase_client.authenticated_client()
    try:
        client.table("user_profiles").upsert(
            {"user_id": user_id, "data": _with_defaults(user)}
        ).execute()
    except (APIError, httpx.HTTPError) as exc:
        raise ProfileStorageError(
            "Could not save your profile to Supabase. Check the connection and database setup."
        ) from exc
