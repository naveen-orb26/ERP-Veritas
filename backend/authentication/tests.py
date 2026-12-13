"""
Sign-in security: only the account's own password works, failures give one
generic message, inactive accounts are refused, nothing secret is printed.
"""

import io
from contextlib import redirect_stdout

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from users.models import User

GENERIC = "Invalid email or password."


class LoginSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="Real.User@login.test", password="Own-Pass-4821", role="manager")

    def setUp(self):
        cache.clear()  # failed-attempt counters live in the cache

    def login(self, email, password):
        return APIClient().post("/api/auth/login/", {"email": email, "password": password}, format="json")

    def test_own_password_signs_in_case_insensitive_email(self):
        res = self.login("real.user@LOGIN.test", "Own-Pass-4821")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access_token", res.cookies)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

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


@override_settings(LOGIN_MAX_FAILURES_PER_EMAIL=3, LOGIN_MAX_FAILURES_PER_IP=6, LOGIN_LOCKOUT_SECONDS=600)
class LoginThrottleTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="locked@login.test", password="Own-Pass-4821", role="staff")
        cls.other = User.objects.create_user(email="other@login.test", password="Other-Pass-7712", role="staff")

    def setUp(self):
        cache.clear()

    def login(self, email, password, ip="10.0.0.1"):
        return APIClient().post(
            "/api/auth/login/", {"email": email, "password": password}, format="json", REMOTE_ADDR=ip
        )

    def test_account_locks_after_failures_even_for_the_right_password(self):
        for _ in range(3):
            self.assertEqual(self.login(self.user.email, "wrong").status_code, 401)
        locked = self.login(self.user.email, "Own-Pass-4821")
        self.assertEqual(locked.status_code, 429)
        self.assertIn("Try again in 10 minutes", locked.json()["detail"])
        self.assertNotIn("access_token", locked.cookies)
        # Another account from another address is unaffected.
        self.assertEqual(self.login(self.other.email, "Other-Pass-7712", ip="10.0.0.2").status_code, 200)

    def test_success_clears_the_count(self):
        for _ in range(2):
            self.login(self.user.email, "wrong")
        self.assertEqual(self.login(self.user.email, "Own-Pass-4821").status_code, 200)
        for _ in range(2):
            self.assertEqual(self.login(self.user.email, "wrong").status_code, 401)
        self.assertEqual(self.login(self.user.email, "Own-Pass-4821").status_code, 200)

    def test_one_address_trying_many_accounts_is_limited(self):
        for n in range(6):
            self.login(f"guess{n}@login.test", "x", ip="10.9.9.9")
        self.assertEqual(self.login(self.other.email, "Other-Pass-7712", ip="10.9.9.9").status_code, 429)
        self.assertEqual(self.login(self.other.email, "Other-Pass-7712", ip="10.9.9.8").status_code, 200)

    @override_settings(AUTH_COOKIE_SECURE=True)
    def test_cookies_are_secure_when_configured(self):
        res = self.login(self.user.email, "Own-Pass-4821")
        self.assertTrue(res.cookies["access_token"]["secure"])
        self.assertTrue(res.cookies["refresh_token"]["secure"])

    def test_forged_forwarded_header_does_not_bypass_the_address_limit(self):
        for n in range(6):
            APIClient().post("/api/auth/login/", {"email": f"g{n}@login.test", "password": "x"}, format="json",
                             REMOTE_ADDR="10.7.7.7", HTTP_X_FORWARDED_FOR=f"203.0.113.{n}")
        self.assertEqual(self.login(self.other.email, "Other-Pass-7712", ip="10.7.7.7").status_code, 429)
