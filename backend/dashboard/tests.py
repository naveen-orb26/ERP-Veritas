"""P2-C analytics: definitions, periods and access (board/admin only)."""

from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from dashboard.analytics import build_analytics, open_backlog, resolve_period
from invoicing import tests_tally_drafts
from invoicing.services import generate_invoice_draft_for_dispatch
from packing.models import Inspection
from users.models import User


class AnalyticsTests(tests_tally_drafts.TallyInvoiceDraftTests):
    """Reuses the Tally draft fixture: confirmed orders, packing, dispatch."""

    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()

    def test_period_totals_from_transactions(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 20)
        dispatch, _ = self._dispatch(line, 60)
        generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        Inspection.objects.filter(batch__production__production_request__sales_order_line=line).update(rejected_quantity=25)

        data = build_analytics("30d")
        totals = data["totals"]
        self.assertEqual((totals["orders_units"], totals["orders_value"], totals["orders_count"]), (100, Decimal("1000.00"), 1))
        self.assertEqual((totals["dispatched_units"], totals["invoiced_value"]), (60, Decimal("600.00")))
        self.assertEqual((totals["accepted_units"], totals["rejected_units"], totals["rejection_rate"]), (100, 25, Decimal("20.00")))
        self.assertEqual(len(data["series"]), 30)
        today_bucket = data["series"][-1]
        self.assertEqual((today_bucket["ordered_units"], today_bucket["dispatched_units"]), (100, 60))
        self.assertEqual(data["top_customers"][0]["dispatched"], 60)
        # Nothing happened in the previous 30 days.
        self.assertEqual(data["previous"]["orders_units"], 0)

    def test_backlog_uses_effective_target_and_excess_rate(self):
        # Ordered 100 @10, customer approved 20 extra @12 (Option A); 60 shipped.
        line = self._order_line(self.local_customer, 100, Decimal("10.00"), agreed=120, excess_price=Decimal("12.00"))
        self._pack(line, 120, 60)
        self._dispatch(line, 60)
        # Direct update: a late promise date (save() would recompute lead days).
        type(line.sales_order).objects.filter(pk=line.sales_order_id).update(
            expected_delivery_date=self.today - timedelta(days=3)
        )
        backlog = open_backlog(self.today)
        row = backlog["oldest"][0]
        self.assertEqual((row["target"], row["dispatched"], row["remaining"], row["days_late"]), (120, 60, 60, 3))
        self.assertEqual(row["remaining_value"], Decimal("40") * 10 + Decimal("20") * 12)
        self.assertEqual((backlog["late_lines"], backlog["units"]), (1, 60))

    def test_prepared_dispatch_and_cancelled_orders_do_not_count(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        self._dispatch(line, 50, confirm=False)  # still PREPARED
        cancelled = self._order_line(self.local_customer, 40, Decimal("5.00"))
        cancelled.sales_order.status = "CANCELLED"
        cancelled.sales_order.save()
        totals = build_analytics("30d")["totals"]
        self.assertEqual((totals["orders_units"], totals["dispatched_units"]), (100, 0))

    def test_periods(self):
        today = date(2026, 12, 13)
        self.assertEqual(resolve_period("30d", today)["start"], date(2026, 11, 14))
        twelve = resolve_period("12m", today)
        self.assertEqual((twelve["start"], twelve["granularity"]), (date(2026, 1, 1), "month"))
        fy = resolve_period("fy", today)  # company year starts in April by default
        self.assertEqual((fy["start"], fy["previous_start"], fy["previous_end"]), (date(2026, 4, 1), date(2025, 4, 1), date(2025, 12, 13)))
        self.assertEqual(resolve_period("fy", date(2027, 2, 1))["start"], date(2026, 4, 1))

    def test_board_only_and_range_validation(self):
        self.assertEqual(self.client.get("/api/dashboard/analytics/").status_code, 403)  # manager
        board = User.objects.create_user(email="board.analytics@example.com", password="pw-123456", role="board")
        self.client.force_authenticate(user=board)
        self.assertEqual(self.client.get("/api/dashboard/analytics/?range=fy").status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard/analytics/?range=forever").status_code, 400)
        overview = self.client.get("/api/dashboard/overview/").json()
        self.assertIn("backlog", overview["snapshot"])


for _name in dir(tests_tally_drafts.TallyInvoiceDraftTests):
    if _name.startswith("test_") and _name not in AnalyticsTests.__dict__:
        setattr(AnalyticsTests, _name, None)
