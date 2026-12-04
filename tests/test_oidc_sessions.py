import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from app import create_app


ISSUER = "https://auth.example.test/application/o/petdiary-develop/"


class OIDCSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.provider = Mock()
        self.provider.authorize_redirect.return_value = ("redirect", 302)
        config = dict(TESTING=True, DATA_DIR=self.temp.name, SETUP_TOKEN="setup-test-token",
                      SESSION_COOKIE_SECURE=True, PETDIARY_SESSION_IDLE_MINUTES=1,
                      PETDIARY_SESSION_MAX_MINUTES=5, PETDIARY_OIDC_ISSUER=ISSUER,
                      PETDIARY_OIDC_CLIENT_ID="petdiary-develop",
                      PETDIARY_OIDC_CLIENT_SECRET="fake-client-secret",
                      PETDIARY_OIDC_REDIRECT_URI="https://pet.example.test/auth/oidc/callback",
                      PETDIARY_OIDC_GROUP="petdiary-admins")
        with patch("authlib.integrations.flask_client.OAuth.register", return_value=self.provider):
            self.app = create_app(config)
        self.client = self.app.test_client()
        self.base = "https://pet.example.test"
        self.get("/setup")
        response = self.post("/setup", username="local-admin", password="local-password-123",
                             confirm_password="local-password-123", setup_token="setup-test-token")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.get("/").status_code, 200)
        self.assertEqual(self.post("/logout").status_code, 303)

    def get(self, path):
        return self.client.get(path, base_url=self.base)

    def post(self, path, **data):
        with self.client.session_transaction(base_url=self.base) as sess:
            csrf = sess.get("csrf")
        if csrf:
            data["csrf"] = csrf
        return self.client.post(path, data=data, base_url=self.base)

    def local_login(self):
        self.get("/login")
        return self.post("/login", username="local-admin", password="local-password-123")

    def oidc_login(self, groups):
        self.get("/login")
        self.assertEqual(self.post("/auth/oidc/login").status_code, 302)
        self.provider.authorize_access_token.return_value = {
            "id_token": "mock-validated-by-authlib",
            "userinfo": {"iss": ISSUER, "sub": "test-subject", "groups": groups},
        }
        return self.get("/auth/oidc/callback?code=fake&state=fake")

    def test_allowed_oidc_and_local_fallback(self):
        page = self.get("/login")
        self.assertIn(b"Mit authentik anmelden", page.data)
        self.assertIn("form-action 'self' https://auth.example.test", page.headers["Content-Security-Policy"])
        self.assertEqual(self.oidc_login(["petdiary-admins"]).status_code, 303)
        self.assertEqual(self.get("/").status_code, 200)
        self.post("/logout")
        self.assertEqual(self.local_login().status_code, 303)
        self.assertEqual(self.get("/").status_code, 200)

    def test_denied_group_and_unsolicited_callback(self):
        self.assertEqual(self.get("/auth/oidc/callback").status_code, 401)
        self.provider.authorize_access_token.assert_not_called()
        self.assertEqual(self.oidc_login(["other"]).status_code, 403)
        self.assertEqual(self.get("/").status_code, 303)

    def test_provider_failure_preserves_local_login(self):
        self.provider.authorize_redirect.side_effect = RuntimeError("offline")
        self.get("/login")
        failed = self.post("/auth/oidc/login")
        self.assertEqual(failed.status_code, 503)
        self.assertIn(b'action="/login"', failed.data)
        self.assertEqual(self.post("/login", username="local-admin",
                                   password="local-password-123").status_code, 303)

    def test_idle_status_does_not_refresh_and_activity_does(self):
        self.local_login()
        now = int(time.time())
        with self.client.session_transaction(base_url=self.base) as sess:
            sess["last_activity"] = now - 40
            sess["started_at"] = now - 50
        self.assertEqual(self.get("/session/status").status_code, 200)
        with self.client.session_transaction(base_url=self.base) as sess:
            self.assertEqual(sess["last_activity"], now - 40)
        self.get("/")
        response = self.post("/session/activity")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json["remaining"], 50)
        with self.client.session_transaction(base_url=self.base) as sess:
            sess["started_at"] = now - 100
            sess["last_activity"] = now - 61
        self.assertEqual(self.get("/session/status").status_code, 401)
        self.assertEqual(self.get("/").status_code, 303)

    def test_absolute_expiry_even_when_active(self):
        self.assertEqual(self.oidc_login(["petdiary-admins"]).status_code, 303)
        now = int(time.time())
        with self.client.session_transaction(base_url=self.base) as sess:
            sess["started_at"] = now - 301
            sess["last_activity"] = now
        self.assertEqual(self.get("/session/status").status_code, 401)

    def test_incomplete_oidc_config_preserves_local_login(self):
        self.app = create_app(dict(TESTING=True, DATA_DIR=self.temp.name,
                                   PETDIARY_OIDC_ISSUER=ISSUER,
                                   PETDIARY_OIDC_CLIENT_ID="", PETDIARY_OIDC_CLIENT_SECRET="",
                                   PETDIARY_OIDC_REDIRECT_URI=""))
        self.client = self.app.test_client()
        self.assertNotIn(b"Mit authentik anmelden", self.get("/login").data)
        self.assertEqual(self.local_login().status_code, 303)
        settings = self.get("/settings")
        self.assertEqual(settings.status_code, 200)
        self.assertIn(b"Konfiguration unvollst", settings.data)
        self.assertIn(b"Nicht hinterlegt", settings.data)
        self.assertEqual(self.get("/help/sso").status_code, 200)

    def test_integration_settings_and_help_are_authenticated(self):
        for path in ("/settings", "/help/sso", "/help/home-assistant"):
            response = self.get(path)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.location, "/login")
        self.assertEqual(self.local_login().status_code, 303)
        response = self.get("/settings")
        self.assertEqual(response.status_code, 200)
        for value in (b"SSO / authentik", b"petdiary-admins", b"petdiary-develop",
                      b"Hinterlegt (verborgen)", b"/help/sso", b"/help/home-assistant",
                      b"1 Minuten", b"5 Minuten"):
            self.assertIn(value, response.data)
        self.assertNotIn(b"fake-client-secret", response.data)
        sso = self.get("/help/sso")
        self.assertEqual(sso.status_code, 200)
        self.assertIn(b"Include claims in ID token", sso.data)
        self.assertIn(b"${PETDIARY_OIDC_CLIENT_SECRET}", sso.data)
        self.assertNotIn(b"fake-client-secret", sso.data)
        ha = self.get("/help/home-assistant")
        self.assertEqual(ha.status_code, 200)
        self.assertIn(b"{{ value_json.count }}", ha.data)
        self.assertIn(b"!secret petdiary_authorization", ha.data)
        self.assertIn(b"Bearer DEIN_PETDIARY_API_TOKEN", ha.data)
        self.assertNotIn(b"fake-client-secret", ha.data)

    def test_help_displays_current_sso_login(self):
        self.assertEqual(self.oidc_login(["petdiary-admins"]).status_code, 303)
        self.assertIn(b"authentik (OIDC)", self.get("/settings").data)

    def test_activity_requires_csrf(self):
        self.local_login()
        response = self.client.post("/session/activity", base_url=self.base)
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
