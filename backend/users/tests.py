"""User management screen API (admin only)."""

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User


class UserManagementTests(TestCase):

    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(email="root@users.test", password="Root-Pass-9182", role="admin")
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_only_admin(self):
        for role in ("board", "manager", "staff"):
            user = User.objects.create_user(email=f"{role}@users.test", password="Some-Pass-9182", role=role)
            client = APIClient()
            client.force_authenticate(user=user)
            self.assertEqual(client.get("/api/users/").status_code, 403, role)

    def test_create_edit_and_django_admin_follows_role(self):
        res = self.client.post("/api/users/", {"email": "New.Person@Users.test", "full_name": "New Person",
                                              "role": "manager", "password": "Fresh-Pass-4471"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("password", res.data)
        user = User.objects.get(email="new.person@users.test")
        self.assertTrue(user.check_password("Fresh-Pass-4471"))
        self.assertFalse(user.is_staff)
        self.assertEqual(self.client.post("/api/users/", {"email": "new.person@users.test", "role": "staff",
                                                         "password": "Fresh-Pass-4471"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/users/", {"email": "weak@users.test", "role": "staff",
                                                         "password": "123"}, format="json").status_code, 400)
        res = self.client.patch(f"/api/users/{user.id}/", {"role": "admin"}, format="json")
        self.assertEqual(res.data["role"], "admin")
        user.refresh_from_db()
        self.assertTrue(user.is_staff and user.is_superuser)

    def test_guards(self):
        self.assertEqual(self.client.patch(f"/api/users/{self.admin.id}/", {"role": "board"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/users/{self.admin.id}/", {"is_active": False}, format="json").status_code, 400)
        other = User.objects.create_user(email="other@users.test", password="Other-Pass-7712", role="admin")
        # Demoting the other admin is fine while this one remains; email cannot be changed.
        self.assertEqual(self.client.patch(f"/api/users/{other.id}/", {"role": "board", "email": "x@y.z"}, format="json").status_code, 200)
        other.refresh_from_db()
        self.assertEqual((other.role, other.email), ("board", "other@users.test"))

    def test_password_reset_and_unlock(self):
        user = User.objects.create_user(email="locked@users.test", password="Old-Pass-5521", role="staff")
        for _ in range(5):
            APIClient().post("/api/auth/login/", {"email": user.email, "password": "wrong"}, format="json", REMOTE_ADDR="10.1.1.1")
        self.assertTrue(self.client.get(f"/api/users/{user.id}/").data["is_locked"])
        self.assertFalse(self.client.post(f"/api/users/{user.id}/unlock/").data["is_locked"])
        res = self.client.post(f"/api/users/{user.id}/set-password/", {"password": "New-Pass-6632"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        user.refresh_from_db()
        self.assertTrue(user.check_password("New-Pass-6632"))
        login = APIClient().post("/api/auth/login/", {"email": user.email, "password": "New-Pass-6632"}, format="json", REMOTE_ADDR="10.1.1.2")
        self.assertEqual(login.status_code, 200)
