"""
P2-B: activity log coverage and the board/admin activity log API.

Every successful API write is logged exactly once by
activity_log.middleware.ActivityLogMiddleware; invoice drafts and payments
log from their own services; sign-in/out log in authentication/views.py.
"""

from datetime import date
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from activity_log.models import ActivityLog
from customers.models import Customer
from dispatch.tests import DispatchApiLifecycleTests
from product_master.models import Product
from sales.models import SalesOrder
from users.models import User


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class SalesOrderActivityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(email="mgr@log.test", password="pw-123456", role="manager")
        cls.staff = User.objects.create_user(email="staff@log.test", password="pw-123456", role="staff")
        cls.customer = Customer.objects.create(
            name="Log Garments",
            customer_code="CUST-LOG",
            billing_address="Bengaluru",
            shipping_address="Bengaluru",
            state="Karnataka",
        )
        cls.product = Product.objects.create(
            sr_number="SR-LOG-01",
            product_name="Log Button",
            category="BUTTON",
            size_or_variant="24L",
            color="Blue",
            default_units_per_packet=50,
        )

    def _create_order(self):
        res = _client(self.manager).post(
            "/api/sales-orders/",
            {
                "customer": self.customer.id,
                "order_date": date.today().isoformat(),
                "remarks": "first",
                "lines": [{"product": self.product.id, "quantity": 500, "unit_price": "2.50"}],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        return res.data

    def test_create_returns_id_and_logs_once_with_order_number(self):
        data = self._create_order()
        self.assertIn("id", data)
        order = SalesOrder.objects.get(pk=data["id"])
        self.assertEqual(data["order_number"], order.order_number)

        logs = ActivityLog.objects.filter(module="SalesOrder")
        self.assertEqual(logs.count(), 1)
        log = logs.get()
        self.assertEqual((log.action, log.reference_id, log.user), ("CREATE", str(order.id), self.manager))
        self.assertIn(order.order_number, log.description)
        self.assertIn("lines: 1 item(s)", log.description)
        self.assertEqual(log.ip_address, "127.0.0.1")

    def test_status_action_and_update_diff_are_logged(self):
        order_id = self._create_order()["id"]
        client = _client(self.manager)

        self.assertEqual(client.post(f"/api/sales-orders/{order_id}/confirm/").status_code, 200)
        confirm = ActivityLog.objects.filter(module="SalesOrder", action="APPROVE").get()
        self.assertIn("confirmed", confirm.description)
        self.assertIn("status: DRAFT → CONFIRMED", confirm.description)

        self.assertEqual(client.post(f"/api/sales-orders/{order_id}/hold/").status_code, 200)
        self.assertTrue(
            ActivityLog.objects.filter(module="SalesOrder", action="STATUS_CHANGE", description__contains="put on hold").exists()
        )

    def test_failed_or_denied_requests_are_not_logged(self):
        # Validation failure
        res = _client(self.manager).post("/api/sales-orders/", {"lines": []}, format="json")
        self.assertEqual(res.status_code, 400)
        # Permission failure: staff cannot create orders
        res = _client(self.staff).post(
            "/api/sales-orders/",
            {"customer": self.customer.id, "order_date": date.today().isoformat(), "lines": []},
            format="json",
        )
        self.assertEqual(res.status_code, 403)
        self.assertFalse(ActivityLog.objects.exists())

    def test_reads_are_not_logged(self):
        _client(self.staff).get("/api/sales-orders/")
        self.assertFalse(ActivityLog.objects.exists())

    def test_a_broken_log_write_never_breaks_the_operation(self):
        with mock.patch("activity_log.middleware.log_activity", side_effect=RuntimeError("db down")):
            with self.assertLogs("activity_log.middleware", level="ERROR"):
                data = self._create_order()
        self.assertTrue(SalesOrder.objects.filter(pk=data["id"]).exists())

    def test_master_data_delete_is_logged_with_its_reference(self):
        product = Product.objects.create(
            sr_number="SR-LOG-DEL",
            product_name="Temp",
            category="BUTTON",
            size_or_variant="18L",
            color="Red",
            default_units_per_packet=10,
        )
        res = _client(self.manager).delete(f"/api/products/{product.id}/")
        self.assertIn(res.status_code, (200, 204))
        log = ActivityLog.objects.get(module="Product")
        self.assertEqual((log.action, log.reference_id), ("DELETE", str(product.id)))
        self.assertIn("SR-LOG-DEL", log.description)


class DispatchActivityTests(TestCase):
    """The full dispatch lifecycle leaves exactly one entry per step."""

    setUp = DispatchApiLifecycleTests.setUp
    _create_payload = DispatchApiLifecycleTests._create_payload

    def test_dispatch_lifecycle_and_invoice_draft_each_logged_once(self):
        res = self.client.post("/api/dispatch/", self._create_payload(100), format="json")
        self.assertEqual(res.status_code, 201, res.data)
        dispatch_id = res.data["id"]
        number = res.data["dispatch_number"]

        self.assertEqual(self.client.post(f"/api/dispatch/{dispatch_id}/dispatch/").status_code, 200)
        res = self.manager_client.post(f"/api/dispatch/{dispatch_id}/generate-invoice/")
        self.assertIn(res.status_code, (200, 201), res.data)
        self.assertEqual(self.client.post(f"/api/dispatch/{dispatch_id}/confirm-delivery/").status_code, 200)

        dispatch_logs = list(
            ActivityLog.objects.filter(module="Dispatch").order_by("id").values_list("action", "description")
        )
        self.assertEqual([a for a, _ in dispatch_logs], ["CREATE", "STATUS_CHANGE", "STATUS_CHANGE"])
        self.assertTrue(all(number in d for _, d in dispatch_logs))
        self.assertIn("PREPARED → DISPATCHED", dispatch_logs[1][1])
        self.assertIn("DISPATCHED → DELIVERED", dispatch_logs[2][1])
        # Invoice draft: logged by the invoicing service only, not twice.
        self.assertEqual(ActivityLog.objects.filter(module="SalesInvoice").count(), 1)


class ActivityLogApiTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.users = {
            role: User.objects.create_user(email=f"{role}@logapi.test", password="pw-123456", role=role)
            for role in ("staff", "manager", "board", "admin")
        }
        ActivityLog.objects.create(user=cls.users["manager"], action="CREATE", module="SalesOrder",
                                   reference_id="7", description="Sales order SO-1: created.")
        ActivityLog.objects.create(user=cls.users["staff"], action="STATUS_CHANGE", module="Dispatch",
                                   reference_id="9", description="Dispatch DSP-9: delivery confirmed.")

    def test_only_board_and_admin_can_read(self):
        self.assertIn(APIClient().get("/api/activity-logs/").status_code, (401, 403))
        for role, expected in (("staff", 403), ("manager", 403), ("board", 200), ("admin", 200)):
            self.assertEqual(_client(self.users[role]).get("/api/activity-logs/").status_code, expected, role)
            self.assertEqual(_client(self.users[role]).get("/api/activity-logs/facets/").status_code, expected, role)

    def test_log_is_read_only_and_reading_writes_nothing(self):
        client = _client(self.users["admin"])
        before = ActivityLog.objects.count()
        self.assertEqual(client.post("/api/activity-logs/", {}, format="json").status_code, 405)
        self.assertEqual(client.delete(f"/api/activity-logs/{ActivityLog.objects.first().id}/").status_code, 405)
        self.assertEqual(ActivityLog.objects.count(), before)

    def test_filters_and_pagination(self):
        client = _client(self.users["board"])
        data = client.get("/api/activity-logs/").json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["results"][0]["module"], "Dispatch")  # newest first
        self.assertEqual(data["results"][0]["user_email"], "staff@logapi.test")

        self.assertEqual(client.get("/api/activity-logs/?module=SalesOrder").json()["count"], 1)
        self.assertEqual(client.get("/api/activity-logs/?action=STATUS_CHANGE").json()["count"], 1)
        self.assertEqual(client.get(f"/api/activity-logs/?user={self.users['manager'].id}").json()["count"], 1)
        self.assertEqual(client.get("/api/activity-logs/?q=DSP-9").json()["count"], 1)
        self.assertEqual(client.get("/api/activity-logs/?page_size=1").json()["next"] is not None, True)
        self.assertEqual(client.get("/api/activity-logs/?action=NOPE").status_code, 400)
        self.assertEqual(client.get("/api/activity-logs/?date_from=bad").status_code, 400)

        today = timezone.localdate().isoformat()  # server time zone
        self.assertEqual(client.get(f"/api/activity-logs/?date_from={today}&date_to={today}").json()["count"], 2)
        self.assertEqual(client.get("/api/activity-logs/?date_to=2000-01-01").json()["count"], 0)
        # Offset-aware bounds, as the viewer sends them (UTC+05:30 here).
        from urllib.parse import quote
        local = timezone.localtime(timezone.now(), timezone.get_fixed_timezone(330)).date().isoformat()
        start, end = quote(f"{local}T00:00:00+05:30"), quote(f"{local}T23:59:59.999+05:30")
        self.assertEqual(client.get(f"/api/activity-logs/?date_from={start}&date_to={end}").json()["count"], 2)

        facets = client.get("/api/activity-logs/facets/").json()
        self.assertEqual(facets["modules"], ["Dispatch", "SalesOrder"])
        self.assertEqual(len(facets["users"]), 2)


class AuthActivityTests(TestCase):

    def test_sign_in_success_and_failure_are_logged_without_secrets(self):
        user = User.objects.create_user(email="login@log.test", password="Right-Pass-123", role="staff")
        client = APIClient()
        self.assertEqual(
            client.post("/api/auth/login/", {"email": user.email, "password": "Right-Pass-123"}, format="json").status_code,
            200,
        )
        client.post("/api/auth/login/", {"email": user.email, "password": "Wrong-Pass-999"}, format="json")

        logs = ActivityLog.objects.filter(module="Auth").order_by("id")
        self.assertEqual([log.action for log in logs], ["LOGIN", "LOGIN"])
        self.assertEqual(logs[0].user, user)
        self.assertIsNone(logs[1].user)
        self.assertIn("Failed", logs[1].description)
        for log in logs:
            self.assertNotIn("Pass", log.description)
