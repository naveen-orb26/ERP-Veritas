"""
P1-T1 — Tally invoice drafts.

The ERP builds invoice drafts from actual dispatches; someone keys them into
Tally and records the Tally reference. Rate and GST come from the Sales Order
line; only quantity is adjustable, within dispatched-but-uninvoiced units.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from activity_log.models import ActivityLog
from customers.models import Customer
from dispatch.models import Dispatch, DispatchItem
from invoicing.models import SalesInvoice
from invoicing.services import (
    adjust_invoice_draft_quantities,
    delete_invoice_draft,
    generate_invoice_draft_for_dispatch,
    mark_invoice_posted_to_tally,
)
from packing.models import Inspection
from packing.services import create_packet_service
from product_master.models import Product
from production.models import Production, ProductionBatch, ProductionRequest
from sales.models import SalesOrder, SalesOrderLine
from users.models import User


class TallyInvoiceDraftTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="accounts.manager@example.com", password="password123", role="manager"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.local_customer = Customer.objects.create(
            name="Local Garments",
            customer_code="CUST-LOCAL",
            billing_address="Bengaluru",
            shipping_address="Bengaluru",
            state="Karnataka",
        )
        self.interstate_customer = Customer.objects.create(
            name="Export House",
            customer_code="CUST-TN",
            billing_address="Tiruppur",
            shipping_address="Tiruppur",
            state="Tamil Nadu",
        )
        self.product = Product.objects.create(
            sr_number="SR-TALLY-01",
            product_name="Polyester Button 24L",
            category="BUTTON",
            size_or_variant="24L",
            color="Black",
            default_units_per_packet=50,
            hsn_code="9606",
            gst_percentage=Decimal("12.00"),
        )
        self._seq = 0

    # -------------------------------------------------
    # helpers
    # -------------------------------------------------

    def _next(self):
        self._seq += 1
        return self._seq

    def _order_line(self, customer, quantity, unit_price, *, interstate=False, agreed=None, excess_price=None):
        order = SalesOrder.objects.create(
            order_number=f"SO-TALLY-{self._next():03d}",
            customer=customer,
            order_date=date.today(),
            created_by=self.user,
            status="CONFIRMED",
        )
        line_total = Decimal(quantity) * unit_price
        tax = line_total * Decimal("0.12")
        line = SalesOrderLine.objects.create(
            sales_order=order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=quantity,
            agreed_fulfilment_quantity=agreed,
            agreed_excess_unit_price=excess_price,
            unit_price=unit_price,
            line_total=line_total,
            gst_percentage=Decimal("12.00"),
            cgst_amount=Decimal("0") if interstate else tax / 2,
            sgst_amount=Decimal("0") if interstate else tax / 2,
            igst_amount=tax if interstate else Decimal("0"),
        )
        return line

    def _pack(self, line, accepted, packet_size):
        n = self._next()
        request = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line,
            product=self.product,
            requested_quantity=accepted,
        )
        job_card = Production.objects.create(
            job_card_number=f"JC-TALLY-{n:03d}",
            production_request=request,
            product=self.product,
            planned_quantity=accepted,
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=job_card,
            batch_number=f"B-TALLY-{n:03d}",
            planned_quantity=accepted,
            status="INSPECTION_COMPLETE",
        )
        inspection = Inspection.objects.create(
            batch=batch, accepted_quantity=accepted, rejected_quantity=0, status="COMPLETED"
        )
        remaining = accepted
        while remaining > 0:
            size = min(packet_size, remaining)
            create_packet_service(inspection=inspection, units_in_packet=size, allocation_type="ORDER")
            remaining -= size

    def _dispatch(self, line, quantity, *, confirm=True):
        dispatch = Dispatch.objects.create(
            dispatch_number=f"DSP-TALLY-{self._next():03d}",
            sales_order=line.sales_order,
            status="PREPARED",
        )
        item = DispatchItem.objects.create(
            dispatch=dispatch, sales_order_line=line, dispatched_quantity=quantity
        )
        if confirm:
            dispatch.status = "DISPATCHED"
            dispatch.save()
        return dispatch, item

    # -------------------------------------------------
    # generation
    # -------------------------------------------------

    def test_draft_uses_dispatched_qty_order_rate_and_intrastate_gst(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)

        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        self.assertEqual(invoice.draft_status, "DRAFT")
        self.assertEqual(invoice.invoice_number, f"INV-{dispatch.dispatch_number}-01")
        self.assertEqual(invoice.created_by, self.user)
        items = list(invoice.items.all())
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].dispatch_item, item)
        self.assertEqual(items[0].quantity, 100)
        self.assertEqual(items[0].rate, Decimal("10.00"))
        self.assertEqual(items[0].amount, Decimal("1000.00"))
        self.assertEqual(items[0].hsn_code, "9606")
        self.assertEqual(items[0].gst_percentage, Decimal("12.00"))
        self.assertEqual(items[0].cgst_amount, Decimal("60.00"))
        self.assertEqual(items[0].sgst_amount, Decimal("60.00"))
        self.assertEqual(items[0].igst_amount, Decimal("0.00"))
        self.assertEqual(invoice.taxable_amount, Decimal("1000.00"))
        self.assertEqual(invoice.tax_amount, Decimal("120.00"))
        self.assertEqual(invoice.total_amount, Decimal("1120.00"))

    def test_interstate_order_line_uses_igst(self):
        line = self._order_line(self.interstate_customer, 100, Decimal("10.00"), interstate=True)
        self._pack(line, 100, 50)
        dispatch, _ = self._dispatch(line, 100)

        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        item = invoice.items.get()
        self.assertEqual(item.igst_amount, Decimal("120.00"))
        self.assertEqual(item.cgst_amount, Decimal("0.00"))
        self.assertEqual(item.sgst_amount, Decimal("0.00"))
        self.assertEqual(invoice.total_amount, Decimal("1120.00"))

    def test_prepared_dispatch_cannot_be_drafted(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, _ = self._dispatch(line, 100, confirm=False)

        with self.assertRaises(ValidationError):
            generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        self.assertFalse(SalesInvoice.objects.filter(dispatch=dispatch).exists())

    def test_fully_drafted_dispatch_cannot_be_drafted_again(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, _ = self._dispatch(line, 100)
        generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        with self.assertRaises(ValidationError) as ctx:
            generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        self.assertIn("Zero uninvoiced quantities remain", str(ctx.exception))

    def test_approved_excess_billed_at_agreed_excess_rate(self):
        # Ordered 100 @10; customer approved 20 extra @12 (Option A).
        line = self._order_line(
            self.local_customer, 100, Decimal("10.00"), agreed=120, excess_price=Decimal("12.00")
        )
        self._pack(line, 120, 60)
        dispatch, _ = self._dispatch(line, 120)

        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        items = list(invoice.items.order_by("id"))
        self.assertEqual([(i.quantity, i.rate, i.is_approved_excess) for i in items], [
            (100, Decimal("10.00"), False),
            (20, Decimal("12.00"), True),
        ])
        self.assertEqual(invoice.taxable_amount, Decimal("1240.00"))

    def test_excess_split_spans_separate_dispatches(self):
        line = self._order_line(
            self.local_customer, 100, Decimal("10.00"), agreed=120, excess_price=Decimal("12.00")
        )
        self._pack(line, 120, 60)
        first, _ = self._dispatch(line, 60)
        second, _ = self._dispatch(line, 60)

        inv1 = generate_invoice_draft_for_dispatch(first.id, user=self.user)
        inv2 = generate_invoice_draft_for_dispatch(second.id, user=self.user)

        self.assertEqual([(i.quantity, i.rate) for i in inv1.items.all()], [(60, Decimal("10.00"))])
        self.assertEqual(
            [(i.quantity, i.rate, i.is_approved_excess) for i in inv2.items.order_by("id")],
            [(40, Decimal("10.00"), False), (20, Decimal("12.00"), True)],
        )

    # -------------------------------------------------
    # quantity adjustment
    # -------------------------------------------------

    def test_reducing_quantity_leaves_remainder_for_a_second_draft(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)
        first = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        first = adjust_invoice_draft_quantities(
            first.id, [{"dispatch_item": item.id, "quantity": 70}], user=self.user
        )
        self.assertEqual(first.items.get().quantity, 70)
        self.assertEqual(first.total_amount, Decimal("784.00"))
        item.refresh_from_db()
        self.assertEqual(item.uninvoiced_quantity, 30)

        second = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        self.assertEqual(second.invoice_number, f"INV-{dispatch.dispatch_number}-02")
        self.assertEqual(second.items.get().quantity, 30)

    def test_quantity_cannot_exceed_dispatched_minus_other_drafts(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)
        first = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        adjust_invoice_draft_quantities(first.id, [{"dispatch_item": item.id, "quantity": 70}])
        second = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        with self.assertRaises(ValidationError) as ctx:
            adjust_invoice_draft_quantities(second.id, [{"dispatch_item": item.id, "quantity": 31}])
        self.assertIn("Only 30", str(ctx.exception))

        with self.assertRaises(ValidationError):
            adjust_invoice_draft_quantities(first.id, [{"dispatch_item": item.id, "quantity": 101}])

    def test_zero_total_and_foreign_dispatch_item_rejected(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 50)
        other_dispatch, other_item = self._dispatch(line, 50)
        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        with self.assertRaises(ValidationError):
            adjust_invoice_draft_quantities(invoice.id, [{"dispatch_item": item.id, "quantity": 0}])
        with self.assertRaises(ValidationError):
            adjust_invoice_draft_quantities(invoice.id, [{"dispatch_item": other_item.id, "quantity": 10}])
        self.assertEqual(invoice.items.get().quantity, 50)

    # -------------------------------------------------
    # Tally posting and deletion
    # -------------------------------------------------

    def test_mark_posted_locks_draft_and_allows_reference_correction(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)
        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        with self.assertRaises(ValidationError):
            mark_invoice_posted_to_tally(invoice.id, tally_invoice_number=" ", tally_invoice_date=date.today())
        with self.assertRaises(ValidationError):
            mark_invoice_posted_to_tally(
                invoice.id,
                tally_invoice_number="VT/101",
                tally_invoice_date=date.today() + timedelta(days=1),
            )

        invoice = mark_invoice_posted_to_tally(
            invoice.id, tally_invoice_number="VT/101", tally_invoice_date=date.today(), user=self.user
        )
        self.assertEqual(invoice.draft_status, "POSTED_TO_TALLY")
        self.assertEqual(invoice.posted_to_tally_by, self.user)
        self.assertIsNotNone(invoice.posted_to_tally_at)

        with self.assertRaises(ValidationError):
            adjust_invoice_draft_quantities(invoice.id, [{"dispatch_item": item.id, "quantity": 10}])
        with self.assertRaises(ValidationError):
            delete_invoice_draft(invoice.id)

        invoice = mark_invoice_posted_to_tally(
            invoice.id, tally_invoice_number="VT/102", tally_invoice_date=date.today(), user=self.user
        )
        self.assertEqual(invoice.tally_invoice_number, "VT/102")
        self.assertTrue(
            ActivityLog.objects.filter(
                module="SalesInvoice", action="UPDATE", description__contains="VT/101"
            ).exists()
        )

    def test_deleting_draft_releases_quantity(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)
        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)

        delete_invoice_draft(invoice.id, user=self.user)

        item.refresh_from_db()
        self.assertEqual(item.uninvoiced_quantity, 100)
        self.assertFalse(SalesInvoice.objects.filter(pk=invoice.id).exists())
        regenerated = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        self.assertEqual(regenerated.items.get().quantity, 100)

    def test_every_draft_action_is_logged(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)

        invoice = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        adjust_invoice_draft_quantities(invoice.id, [{"dispatch_item": item.id, "quantity": 90}], user=self.user)
        second = generate_invoice_draft_for_dispatch(dispatch.id, user=self.user)
        delete_invoice_draft(second.id, user=self.user)
        mark_invoice_posted_to_tally(
            invoice.id, tally_invoice_number="VT/7", tally_invoice_date=date.today(), user=self.user
        )

        actions = list(
            ActivityLog.objects.filter(module="SalesInvoice").order_by("id").values_list("action", flat=True)
        )
        self.assertEqual(actions, ["CREATE", "UPDATE", "CREATE", "DELETE", "STATUS_CHANGE"])
        self.assertTrue(all(log.user_id == self.user.id for log in ActivityLog.objects.filter(module="SalesInvoice")))

    # -------------------------------------------------
    # API
    # -------------------------------------------------

    def test_api_generate_filter_adjust_post_and_no_manual_create(self):
        line = self._order_line(self.local_customer, 100, Decimal("10.00"))
        self._pack(line, 100, 50)
        dispatch, item = self._dispatch(line, 100)
        other_dispatch_line = self._order_line(self.local_customer, 50, Decimal("5.00"))
        self._pack(other_dispatch_line, 50, 50)
        other_dispatch, _ = self._dispatch(other_dispatch_line, 50)
        generate_invoice_draft_for_dispatch(other_dispatch.id, user=self.user)

        res = self.client.post(f"/api/dispatch/{dispatch.id}/generate-invoice/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["draft_status"], "DRAFT")
        self.assertEqual(res.data["dispatch_number"], dispatch.dispatch_number)
        self.assertEqual(res.data["items"][0]["dispatch_item"], item.id)
        self.assertEqual(res.data["total_amount"], "1120.00")
        invoice_id = res.data["id"]

        res = self.client.get(f"/api/invoices/?dispatch={dispatch.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual([inv["id"] for inv in res.data], [invoice_id])

        res = self.client.get("/api/invoices/?draft_status=BOGUS")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        res = self.client.get(f"/api/dispatch/{dispatch.id}/")
        self.assertEqual(res.data["items"][0]["invoiced_quantity"], 100)
        self.assertEqual(res.data["items"][0]["uninvoiced_quantity"], 0)

        res = self.client.post(
            f"/api/invoices/{invoice_id}/adjust-quantities/",
            {"items": [{"dispatch_item": item.id, "quantity": 500}]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", res.data)

        res = self.client.post(
            f"/api/invoices/{invoice_id}/adjust-quantities/",
            {"items": [{"dispatch_item": item.id, "quantity": 40}]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["items"][0]["quantity"], 40)

        res = self.client.post(
            f"/api/invoices/{invoice_id}/mark-posted/",
            {"tally_invoice_number": "VT/55", "tally_invoice_date": date.today().isoformat()},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["draft_status"], "POSTED_TO_TALLY")
        self.assertEqual(res.data["posted_to_tally_by_email"], self.user.email)

        res = self.client.delete(f"/api/invoices/{invoice_id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        res = self.client.post("/api/invoices/", {"invoice_number": "X"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        res = self.client.patch(f"/api/invoices/{invoice_id}/", {"total_amount": "1"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
