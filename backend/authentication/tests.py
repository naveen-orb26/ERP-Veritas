"""
Sign-in security: only the account's own password works, failures give one
generic message, inactive accounts are refused, nothing secret is printed.
"""

import io
from contextlib import redirect_stdout

from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User

GENERIC = "Invalid email or password."


class LoginSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="Real.User@login.test", password="Own-Pass-4821", role="manager")

    def login(self, email, password):
        return APIClient().post("/api/auth/login/", {"email": email, "password": password}, format="json")

    def test_own_password_signs_in_case_insensitive_email(self):
        res = self.login("real.user@LOGIN.test", "Own-Pass-4821")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access_token", res.cookies)

    def test_shared_fallback_passwords_are_refused(self):
        for password in ("admin", "admin123", "password"):
            res = self.login(self.user.email, password)
            self.assertEqual(res.status_code, 401, password)
            self.assertNotIn("access_token", res.cookies)

    def test_no_prefix_username_shortcut(self):
        self.assertEqual(self.login("real.user", "Own-Pass-4821").status_code, 401)

    def test_unknown_account_and_wrong_password_look_identical(self):
        unknown = self.login("nobody@login.test", "whatever")
        wrong = self.login(self.user.email, "Wrong-Pass-1")
        self.assertEqual((unknown.status_code, wrong.status_code), (401, 401))
        self.assertEqual(unknown.json(), {"detail": GENERIC})
        self.assertEqual(wrong.json(), {"detail": GENERIC})

    def test_inactive_account_is_refused(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(self.login(self.user.email, "Own-Pass-4821").status_code, 401)

    def test_empty_or_odd_input_is_rejected_cleanly(self):
        self.assertEqual(self.login("", "").status_code, 401)
        self.assertEqual(APIClient().post("/api/auth/login/", {"email": 123, "password": 456}, format="json").status_code, 401)

    def test_cookie_auth_prints_nothing(self):
        client = APIClient()
        client.post("/api/auth/login/", {"email": self.user.email, "password": "Own-Pass-4821"}, format="json")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(out.getvalue(), "")
