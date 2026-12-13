from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from activity_log.models import ActivityLog
from company.models import CompanyProfile
from company.services import get_company_state
from users.models import User


def _client(role):
    user = User.objects.create_user(email=f"{role}@company.test", password="pw-123456", role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class CompanyProfileTests(TestCase):

    def test_seeded_profile_supplies_the_gst_state(self):
        self.assertEqual(get_company_state(), "Karnataka")

    def test_state_comes_from_the_master_not_code(self):
        profile = CompanyProfile.current()
        profile.state = "Tamil Nadu"
        profile.save()
        self.assertEqual(get_company_state(), "Tamil Nadu")

    def test_missing_state_is_a_clear_error(self):
        CompanyProfile.objects.filter(pk=1).update(state="")
        with self.assertRaisesMessage(ValidationError, "company state is not set"):
            get_company_state()

    def test_everyone_reads_only_admin_writes(self):
        for role in ("staff", "manager", "board"):
            client = _client(role)
            self.assertEqual(client.get("/api/company-profile/").status_code, 200, role)
            self.assertEqual(client.patch("/api/company-profile/", {"state": "Goa"}, format="json").status_code, 403, role)
        admin = _client("admin")
        res = admin.put("/api/company-profile/", {
            "legal_name": "Veritas Trims", "gstin": "29abcde1234f1z5", "state": "Karnataka", "state_code": "29",
        }, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(CompanyProfile.current().gstin, "29ABCDE1234F1Z5")
        self.assertEqual(CompanyProfile.objects.count(), 1)
        self.assertTrue(ActivityLog.objects.filter(module="CompanyProfile", action="UPDATE").exists())

    def test_validation(self):
        admin = _client("admin")
        self.assertEqual(admin.patch("/api/company-profile/", {"state": " "}, format="json").status_code, 400)
        self.assertEqual(admin.patch("/api/company-profile/", {"gstin": "BAD"}, format="json").status_code, 400)
        res = admin.patch("/api/company-profile/", {"gstin": "29ABCDE1234F1Z5", "state_code": "33"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_profile_cannot_be_deleted(self):
        with self.assertRaises(ValidationError):
            CompanyProfile.current().delete()
