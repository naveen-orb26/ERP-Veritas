"""
Credit terms, due dates, manual paid/unpaid marking and payment reminders.
Payments are accounted in Tally; the ERP only tracks whether an invoice was
paid so it can remind (semi-automatic).
"""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils import timezone

from alerts.models import Alert
from company.models import CompanyProfile
from invoicing.services import (
    evaluate_payment_alerts,
    generate_invoice_draft_for_dispatch,
    mark_invoice_payment,
    mark_invoice_posted_to_tally,
    refresh_payment_alerts,
)
from invoicing import tests_tally_drafts
from users.models import User


class PaymentReminderTests(tests_tally_drafts.TallyInvoiceDraftTests):
    """Reuses the Tally draft fixture (orders, packing, dispatch helpers)."""

    def setUp(self):
        super().setUp()
        self.local_customer.credit_days = 30
        self.local_customer.save()
        profile = CompanyProfile.current()
        profile.payment_reminder_days = 7
        profile.save()
        self.today = timezone.localdate()

    def _posted(self, invoice_date, customer=None):
        line = self._order_line(customer or self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, _item = self._dispatch(line, 100)
        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        return mark_invoice_posted_to_tally(
            invoice.id, tally_invoice_number=f"VT/{invoice.id}", tally_invoice_date=invoice_date, user=self.user
        )

    def _open(self, invoice, kind):
        return Alert.objects.filter(invoice=invoice, kind=kind, status="OPEN").first()

    def test_due_date_is_tally_date_plus_credit_days_and_snapshot_kept(self):
        invoice = self._posted(self.today - timedelta(days=2))
        self.assertEqual((invoice.credit_days, invoice.due_date), (30, self.today + timedelta(days=28)))
        # Changing the customer's terms later does not move issued invoices.
        self.local_customer.credit_days = 60
        self.local_customer.save()
        invoice = mark_invoice_posted_to_tally(
            invoice.id, tally_invoice_number="VT/NEW", tally_invoice_date=self.today - timedelta(days=3)
        )
        self.assertEqual(invoice.due_date, self.today + timedelta(days=27))

    def test_no_credit_days_means_no_due_date_and_no_alert(self):
        invoice = self._posted(self.today - timedelta(days=90), customer=self.interstate_customer)
        self.assertIsNone(invoice.due_date)
        self.assertFalse(Alert.objects.filter(invoice=invoice).exists())

    def test_due_soon_then_overdue_then_paid(self):
        invoice = self._posted(self.today - timedelta(days=25))  # due in 5 days
        due = self._open(invoice, "PAYMENT_DUE")
        self.assertIn("due in 5 days", due.title)
        self.assertEqual(due.link, f"/invoices?invoice={invoice.pk}")

        evaluate_payment_alerts(invoice.pk, today=self.today + timedelta(days=8))  # 3 days late
        due.refresh_from_db()
        self.assertEqual(due.status, "RESOLVED")
        overdue = self._open(invoice, "PAYMENT_OVERDUE")
        self.assertEqual(overdue.severity, "CRITICAL")
        self.assertIn("overdue by 3 days", overdue.title)

        mark_invoice_payment(invoice.id, paid=True, paid_on=self.today, remarks="NEFT", user=self.user)
        overdue.refresh_from_db()
        self.assertEqual(overdue.status, "RESOLVED")
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.paid_on), ("PAID", self.today))

        # Marked unpaid again (mistake): reminders come back.
        mark_invoice_payment(invoice.id, paid=False, user=self.user)
        self.assertIsNotNone(self._open(invoice, "PAYMENT_DUE"))

    def test_far_due_date_has_no_reminder_until_window(self):
        invoice = self._posted(self.today)  # due in 30 days, window 7
        self.assertFalse(Alert.objects.filter(invoice=invoice, status="OPEN").exists())
        Alert.objects.all().delete()
        refresh_payment_alerts(today=self.today + timedelta(days=24))
        self.assertIsNotNone(self._open(invoice, "PAYMENT_DUE"))

    def test_mark_payment_guards(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, _item = self._dispatch(line, 100)
        draft = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        with self.assertRaisesMessage(ValidationError, "still a draft"):
            mark_invoice_payment(draft.id, paid=True, paid_on=self.today)
        invoice = mark_invoice_posted_to_tally(
            draft.id, tally_invoice_number="VT/9", tally_invoice_date=self.today - timedelta(days=1)
        )
        for paid_on, message in (
            (None, "Enter the date"),
            (self.today + timedelta(days=1), "future"),
            (self.today - timedelta(days=5), "before the Tally invoice date"),
        ):
            with self.assertRaisesMessage(ValidationError, message):
                mark_invoice_payment(invoice.id, paid=True, paid_on=paid_on)

    def test_api_register_filters_summary_and_role_access(self):
        overdue = self._posted(self.today - timedelta(days=40))
        current = self._posted(self.today)
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, _item = self._dispatch(line, 100)
        draft = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        rows = self.client.get("/api/invoices/").json()
        rows = rows.get("results", rows) if isinstance(rows, dict) else rows
        self.assertEqual(rows[0]["id"], draft.id)  # drafts first
        only_overdue = self.client.get("/api/invoices/?overdue=1").json()
        only_overdue = only_overdue.get("results", only_overdue) if isinstance(only_overdue, dict) else only_overdue
        self.assertEqual([row["id"] for row in only_overdue], [overdue.id])
        self.assertEqual(only_overdue[0]["days_overdue"], 10)

        summary = self.client.get("/api/invoices/summary/").json()
        self.assertEqual((summary["drafts"], summary["unpaid"], summary["overdue"]), ("1", "2", "1"))
        self.assertEqual(Decimal(summary["unpaid_total"]), overdue.total_amount + current.total_amount)

        res = self.client.post(f"/api/invoices/{overdue.id}/mark-payment/",
                               {"paid": True, "paid_on": str(self.today)}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "PAID")
        self.assertEqual(self.client.get("/api/invoices/?payment_status=PAID").json()[0]["id"], overdue.id)

        staff = User.objects.create_user(email="staff.reminder@example.com", password="pw-123456", role="staff")
        self.client.force_authenticate(user=staff)
        self.assertEqual(self.client.post(f"/api/invoices/{current.id}/mark-payment/",
                                          {"paid": True, "paid_on": str(self.today)}, format="json").status_code, 403)
        # Staff never see payment alerts.
        self.assertFalse(any(a["kind"].startswith("PAYMENT") for a in self.client.get("/api/alerts/summary/").json()["latest"]))


# Only the fixture is inherited; the Tally draft tests run in their own module.
for _name in dir(tests_tally_drafts.TallyInvoiceDraftTests):
    if _name.startswith("test_") and _name not in PaymentReminderTests.__dict__:
        setattr(PaymentReminderTests, _name, None)
