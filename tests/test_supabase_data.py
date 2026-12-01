import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shared import db, supabase_client


def make_session(access_token="access", refresh_token="refresh", expires_at=None):
    return SimpleNamespace(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at if expires_at is not None else time.time() + 3600,
        expires_in=3600,
    )


def make_user(user_id="user-1", email="person@example.com", name="Person"):
    return SimpleNamespace(
        id=user_id,
        email=email,
        user_metadata={"display_name": name},
    )


class SupabaseSessionTests(unittest.TestCase):
    def test_auth_response_is_stored_in_streamlit_session_state(self):
        state = {}
        response = SimpleNamespace(session=make_session(), user=make_user())

        with patch.object(supabase_client, "_session_state", return_value=state):
            self.assertTrue(supabase_client.store_auth_response(response))

        self.assertEqual(state["supabase_user"]["id"], "user-1")
        self.assertEqual(state["supabase_user"]["display_name"], "Person")
        self.assertEqual(state["supabase_session"]["access_token"], "access")

    def test_missing_session_cannot_access_user_profile(self):
        with patch.object(supabase_client, "_session_state", return_value={}):
            with self.assertRaises(supabase_client.SupabaseSessionError):
                supabase_client.authenticated_user_id()

    def test_invalid_supabase_key_is_reported_as_configuration_error(self):
        with patch.object(
            supabase_client,
            "settings",
            return_value=("https://example.supabase.co", "invalid-key", "http://localhost:8501"),
        ):
            with self.assertRaises(supabase_client.SupabaseConfigurationError):
                supabase_client.create_anon_client()

    def test_authenticated_client_uses_current_access_token(self):
        state = {
            "supabase_session": {
                "access_token": "user-jwt",
                "refresh_token": "refresh",
                "expires_at": time.time() + 3600,
            },
            "supabase_user": {"id": "user-1"},
        }
        client = SimpleNamespace(postgrest=SimpleNamespace(auth=Mock()))

        with patch.object(supabase_client, "_session_state", return_value=state), \
                patch.object(supabase_client, "create_anon_client", return_value=client):
            result = supabase_client.authenticated_client()

        self.assertIs(result, client)
        client.postgrest.auth.assert_called_once_with("user-jwt")

    def test_expiring_session_is_refreshed_before_database_access(self):
        state = {
            "supabase_session": {
                "access_token": "old-jwt",
                "refresh_token": "refresh",
                "expires_at": 0,
            },
            "supabase_user": {"id": "user-1"},
        }
        auth = SimpleNamespace(
            refresh_session=Mock(return_value=SimpleNamespace(
                session=make_session("new-jwt", "new-refresh"),
                user=make_user(),
            ))
        )
        postgrest = SimpleNamespace(auth=Mock())
        client = SimpleNamespace(auth=auth, postgrest=postgrest)

        with patch.object(supabase_client, "_session_state", return_value=state), \
                patch.object(supabase_client, "create_anon_client", return_value=client):
            supabase_client.authenticated_client()

        auth.refresh_session.assert_called_once_with("refresh")
        postgrest.auth.assert_called_once_with("new-jwt")
        self.assertEqual(state["supabase_session"]["refresh_token"], "new-refresh")


class ProfileStorageTests(unittest.TestCase):
    def setUp(self):
        self.user_id = "authenticated-user-id"
        self.query = Mock()
        self.table = Mock()
        self.table.select.return_value = self.query
        self.table.upsert.return_value = self.query
        self.query.eq.return_value = self.query
        self.client = Mock()
        self.client.table.return_value = self.table

    def test_profile_lookup_is_scoped_to_authenticated_identity(self):
        profile = {"allergies": ["milk"]}
        self.query.execute.return_value = SimpleNamespace(data=[{"data": profile}])

        with patch.object(db.supabase_client, "authenticated_user_id",
                          return_value=self.user_id), \
                patch.object(db.supabase_client, "authenticated_client",
                             return_value=self.client):
            result = db.get_user("untrusted-display-name")

        self.assertEqual(result["allergies"], ["milk"])
        self.assertEqual(result["calorie_goal"], 2000)
        self.query.eq.assert_called_once_with("user_id", self.user_id)

    def test_new_profile_is_created_for_authenticated_identity(self):
        self.query.execute.return_value = SimpleNamespace(data=[])

        with patch.object(db.supabase_client, "authenticated_user_id",
                          return_value=self.user_id), \
                patch.object(db.supabase_client, "authenticated_client",
                             return_value=self.client):
            result = db.get_user()

        self.assertEqual(result["allergies"], [])
        self.assertEqual(result["calorie_goal"], 2000)
        self.table.upsert.assert_called_once()
        saved = self.table.upsert.call_args.args[0]
        self.assertEqual(saved["user_id"], self.user_id)

    def test_save_uses_authenticated_identity_not_display_name(self):
        user = {"allergies": ["peanut"]}

        with patch.object(db.supabase_client, "authenticated_user_id",
                          return_value=self.user_id), \
                patch.object(db.supabase_client, "authenticated_client",
                             return_value=self.client):
            db.save_user("some-other-name", user)

        saved = self.table.upsert.call_args.args[0]
        self.assertEqual(saved["user_id"], self.user_id)
        self.assertEqual(saved["data"]["allergies"], ["peanut"])


if __name__ == "__main__":
    unittest.main()
