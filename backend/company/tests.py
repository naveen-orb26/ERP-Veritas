from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from activity_log.models import ActivityLog
from alerts.models import Alert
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

    def test_everyone_reads_nobody_writes_directly(self):
        for role in ("staff", "manager", "board", "admin"):
            client = _client(role)
            self.assertEqual(client.get("/api/company-profile/").status_code, 200, role)
            self.assertIn(client.patch("/api/company-profile/", {"state": "Goa"}, format="json").status_code, (403, 405), role)
        self.assertEqual(CompanyProfile.current().state, "Karnataka")

    def test_change_needs_owner_and_admin(self):
        admin, board = _client("admin"), _client("board")
        manager = _client("manager")
        # Managers cannot even propose.
        self.assertEqual(manager.post("/api/company-profile/changes/", {"state": "Goa"}, format="json").status_code, 403)
        res = admin.post("/api/company-profile/changes/", {
            "legal_name": "Veritas Trims", "gstin": "29abcde1234f1z5", "state_code": "29", "reason": "Initial setup",
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        change_id = res.data["id"]
        self.assertEqual(res.data["needs_role"], "board")
        # Nothing applied yet; a second proposal waits.
        self.assertEqual(CompanyProfile.current().legal_name, "")
        self.assertEqual(board.post("/api/company-profile/changes/", {"phone": "1"}, format="json").status_code, 400)
        # The proposer (or another admin) cannot approve their own side.
        self.assertEqual(admin.post(f"/api/company-profile/changes/{change_id}/approve/").status_code, 400)
        self.assertTrue(Alert.objects.filter(kind="APPROVAL_PENDING", status="OPEN").exists())
        res = board.post(f"/api/company-profile/changes/{change_id}/approve/", {"note": "OK"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        profile = CompanyProfile.current()
        self.assertEqual((profile.legal_name, profile.gstin), ("Veritas Trims", "29ABCDE1234F1Z5"))
        self.assertFalse(Alert.objects.filter(kind="APPROVAL_PENDING", status="OPEN").exists())
        self.assertTrue(ActivityLog.objects.filter(module="CompanyProfile", action="APPROVE").exists())

    def test_second_admin_cannot_stand_in_for_the_owner(self):
        first = User.objects.create_user(email="a1@company.test", password="pw-123456", role="admin")
        second = User.objects.create_user(email="a2@company.test", password="pw-123456", role="admin")
        c1, c2 = APIClient(), APIClient()
        c1.force_authenticate(user=first)
        c2.force_authenticate(user=second)
        change_id = c1.post("/api/company-profile/changes/", {"phone": "080-1234"}, format="json").data["id"]
        res = c2.post(f"/api/company-profile/changes/{change_id}/approve/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("owner (board)", res.data["detail"])

    def test_reject_cancel_and_validation(self):
        admin, board = _client("admin"), _client("board")
        self.assertEqual(admin.post("/api/company-profile/changes/", {"state": " "}, format="json").status_code, 400)
        self.assertEqual(admin.post("/api/company-profile/changes/", {"gstin": "BAD"}, format="json").status_code, 400)
        self.assertEqual(admin.post("/api/company-profile/changes/", {"state": "Karnataka"}, format="json").status_code, 400)  # nothing changed
        change_id = board.post("/api/company-profile/changes/", {"payment_reminder_days": 10}, format="json").data["id"]
        self.assertEqual(admin.post(f"/api/company-profile/changes/{change_id}/cancel/").status_code, 400)  # not the proposer
        res = admin.post(f"/api/company-profile/changes/{change_id}/reject/", {"note": "Keep 7"}, format="json")
        self.assertEqual(res.data["status"], "REJECTED")
        self.assertEqual(CompanyProfile.current().payment_reminder_days, 7)
        change_id = board.post("/api/company-profile/changes/", {"payment_reminder_days": 5}, format="json").data["id"]
        self.assertEqual(board.post(f"/api/company-profile/changes/{change_id}/cancel/").data["status"], "CANCELLED")

    def test_setup_status(self):
        board = _client("board")
        data = board.get("/api/setup-status/").json()
        items = {item["key"]: item for item in data["items"]}
        self.assertFalse(data["complete"])
        self.assertFalse(items["company_profile"]["done"])
        self.assertIn("Legal name", items["company_profile"]["detail"])
        self.assertFalse(items["approvers"]["done"])  # only a board user exists
        _client("admin")
        self.assertTrue({i["key"]: i for i in board.get("/api/setup-status/").json()["items"]}["approvers"]["done"])
        self.assertEqual(_client("manager").get("/api/setup-status/").status_code, 403)

    def test_profile_cannot_be_deleted(self):
        with self.assertRaises(ValidationError):
            CompanyProfile.current().delete()
