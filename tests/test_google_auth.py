"""Google sign-in: the return trip from Google (PKCE code exchange) and its failure cases."""
import time
import unittest
from unittest.mock import patch

from shared import auth, supabase_client


class FakeQueryParams(dict):
    def get(self, key, default=None):
        return super().get(key, default)


class GoogleCallbackTests(unittest.TestCase):
    def setUp(self):
        auth._pending_oauth_flows.clear()
        self.state = {}
        self.params = FakeQueryParams()
        self.st_patches = [
            patch.object(auth.st, "session_state", self.state),
            patch.object(auth.st, "query_params", self.params),
        ]
        for p in self.st_patches:
            p.start()

    def tearDown(self):
        for p in self.st_patches:
            p.stop()

    def test_return_from_google_exchanges_code_with_the_saved_verifier(self):
        auth._remember_flow("flow1", "verifier-abc")
        self.params.update({"oauth_flow": "flow1", "code": "google-code"})
        with patch.object(supabase_client, "finish_oauth", return_value=True) as finish:
            auth.handle_auth_callback()
        finish.assert_called_once_with("google-code", "verifier-abc")
        self.assertEqual(dict(self.params), {})          # URL cleaned up
        self.assertNotIn("auth_notice", self.state)      # no error shown

    def test_a_flow_can_only_be_used_once(self):
        auth._remember_flow("flow1", "verifier-abc")
        self.assertEqual(auth._take_flow("flow1"), "verifier-abc")
        self.assertIsNone(auth._take_flow("flow1"))

    def test_unknown_or_expired_flow_is_rejected_without_calling_supabase(self):
        auth._remember_flow("old", "v")
        auth._pending_oauth_flows()["flows"]["old"] = ("v", time.time() - 1)  # expired
        for flow in ("old", "never-started"):
            self.params.clear()
            self.params.update({"oauth_flow": flow, "code": "c"})
            with patch.object(supabase_client, "finish_oauth") as finish:
                auth.handle_auth_callback()
            finish.assert_not_called()
            self.assertIn("Google sign-in didn't finish", self.state.get("auth_notice", ""))

    def test_google_error_redirect_shows_a_friendly_notice(self):
        auth._remember_flow("flow1", "v")
        self.params.update({"oauth_flow": "flow1", "error": "access_denied",
                            "error_description": "The user cancelled"})
        with patch.object(supabase_client, "finish_oauth") as finish:
            auth.handle_auth_callback()
        finish.assert_not_called()
        self.assertIn("Google sign-in didn't finish", self.state["auth_notice"])
        self.assertEqual(dict(self.params), {})

    def test_google_name_becomes_display_name(self):
        class Session:
            access_token, refresh_token, expires_at = "a", "r", time.time() + 3600

        class User:
            id, email = "u1", "sam@example.com"
            user_metadata = {"full_name": "Sam Lee", "avatar_url": "x"}

        supabase_client._store_session(Session(), User())
        self.assertEqual(self.state[supabase_client.USER_KEY]["display_name"], "Sam Lee")


if __name__ == "__main__":
    unittest.main()
