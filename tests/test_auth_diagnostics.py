import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shared import auth
from streamlit.testing.v1 import AppTest


class AuthDiagnosticTests(unittest.TestCase):
    def test_signin_screen_only_offers_create_account_as_alternative(self):
        app = AppTest.from_string(
            "from shared.auth import _sign_in_screen\n_sign_in_screen()"
        ).run()

        labels = [button.label for button in app.button]
        self.assertIn("Create an account", labels)
        self.assertNotIn("Forgot password?", labels)

    def test_auth_error_log_includes_code_but_not_error_message(self):
        error = SimpleNamespace(
            status=422,
            code="email_address_not_authorized",
            message="contains private signup details",
        )

        with self.assertLogs("shared.auth", level="WARNING") as captured:
            auth._log_auth_error("signup", error)

        self.assertIn("status=422", captured.output[0])
        self.assertIn("code=email_address_not_authorized", captured.output[0])
        self.assertNotIn("private signup details", captured.output[0])

    def test_signin_callback_authenticates_before_streamlit_reruns(self):
        state = {
            "auth_signin_email": " person@example.com ",
            "auth_signin_password": "correct-password",
        }
        response = object()
        client = SimpleNamespace(
            auth=SimpleNamespace(sign_in_with_password=Mock(return_value=response))
        )

        with patch.object(auth.st, "session_state", state), \
                patch.object(auth.supabase_client, "create_anon_client",
                             return_value=client), \
                patch.object(auth.supabase_client, "store_auth_response",
                             return_value=True) as store_response, \
                patch.object(auth.st, "rerun") as rerun:
            auth._submit_sign_in()

        client.auth.sign_in_with_password.assert_called_once_with({
            "email": "person@example.com",
            "password": "correct-password",
        })
        store_response.assert_called_once_with(response)
        rerun.assert_not_called()
        self.assertNotIn("signin_feedback", state)

if __name__ == "__main__":
    unittest.main()
