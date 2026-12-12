from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from rest_framework import status

from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from dispatch.models import Dispatch, DispatchItem
from invoicing.models import SalesInvoice, SalesInvoiceItem, Payment
from invoicing.services import validate_payment
from users.models import User


class InvoicingPaymentBackendTests(TestCase):

    def setUp(self):
        # Create users
        self.manager_user = User.objects.create_user(
            email="manager1@example.com",
            password="password123",
            role="manager"
        )
        self.employee_user = User.objects.create_user(
            email="emp1@example.com",
            password="password123",
            role="employee"
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.manager_user)

        # Create Customer & Other Customer
        self.customer = Customer.objects.create(
            name="Alpha Corp",
            customer_code="CUST-ALPHA-01",
            billing_address="123 Alpha Industrial Area",
            shipping_address="123 Alpha Industrial Area",
            state="Maharashtra"
        )
        self.other_customer = Customer.objects.create(
            name="Beta Corp",
            customer_code="CUST-BETA-02",
            billing_address="456 Beta Industrial Area",
            shipping_address="456 Beta Industrial Area",
            state="Gujarat"
        )

        # Create Product
        self.product = Product.objects.create(
            sr_number="SR-BTN-01",
            product_name="Polyester Button 24L",
            category="BUTTON",
            size_or_variant="24L",
            color="Pearl White",
            default_units_per_packet=100
        )

        # Create Sales Order & Line
        self.sales_order = SalesOrder.objects.create(
            order_number="SO-TEST-001",
            customer=self.customer,
            order_date=date.today(),
            created_by=self.manager_user,
            status="CONFIRMED"
        )
        self.order_line = SalesOrderLine.objects.create(
            sales_order=self.sales_order,
            product=self.product,
            quantity=1000,
            unit_price=Decimal("10.00"),
            line_total=Decimal("10000.00")
        )

        # Standard Test Invoice (Total: 10,000.00)
        self.invoice = SalesInvoice.objects.create(
            invoice_number="INV-TEST-001",
            customer=self.customer,
            sales_order=self.sales_order,
            total_amount=Decimal("10000.00"),
            status="UNPAID"
        )
        self.invoice_item = SalesInvoiceItem.objects.create(
            invoice=self.invoice,
            product=self.product,
            sales_order_line=self.order_line,
            quantity=1000,
            rate=Decimal("10.00"),
            amount=Decimal("10000.00")
        )

    # 1. Invoice with no payments reports zero amount paid and full balance
    def test_01_invoice_with_no_payments_reports_zero_paid_and_full_balance(self):
        self.assertEqual(self.invoice.amount_paid, Decimal("0.00"))
        self.assertEqual(self.invoice.balance_due, Decimal("10000.00"))
        self.assertEqual(self.invoice.status, "UNPAID")
        self.assertIsInstance(self.invoice.amount_paid, Decimal)
        self.assertIsInstance(self.invoice.balance_due, Decimal)

    # 2. One partial payment updates amount paid, balance, and status
    def test_02_single_partial_payment_updates_amount_paid_balance_and_status(self):
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "4000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK",
            "remarks": "First installment"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal("4000.00"))
        self.assertEqual(self.invoice.balance_due, Decimal("6000.00"))
        self.assertEqual(self.invoice.status, "PARTIAL")

    # 3. Multiple partial payments update cumulative balance correctly
    def test_03_multiple_partial_payments_update_cumulative_balance(self):
        # Payment 1: 3,000
        self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "3000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")

        # Payment 2: 2,500
        self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "2500.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "UPI"
        }, format="json")

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal("5500.00"))
        self.assertEqual(self.invoice.balance_due, Decimal("4500.00"))
        self.assertEqual(self.invoice.status, "PARTIAL")

    # 4. Exact final payment changes status to PAID
    def test_04_exact_final_payment_changes_status_to_paid(self):
        # Pay 6,000 first
        self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "6000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")

        # Pay remaining 4,000 exactly
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "4000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "CASH"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal("10000.00"))
        self.assertEqual(self.invoice.balance_due, Decimal("0.00"))
        self.assertEqual(self.invoice.status, "PAID")

    # 5. Zero payment is rejected
    def test_05_zero_payment_rejected(self):
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "0.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "CASH"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("greater than zero", str(response.data))

    # 6. Negative payment is rejected
    def test_06_negative_payment_rejected(self):
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "-500.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "CASH"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # 7. Payment greater than balance is rejected
    def test_07_payment_greater_than_balance_rejected(self):
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "10000.01",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("exceeds remaining balance", str(response.data))

    # 8. Payment against a fully paid invoice is rejected
    def test_08_payment_against_fully_paid_invoice_rejected(self):
        # Pay in full
        self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "10000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")

        # Attempt additional payment
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "100.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("fully paid", str(response.data))

    # 9. Payment against a cancelled invoice is rejected
    def test_09_payment_against_cancelled_invoice_rejected(self):
        # Update status directly in DB without triggering clean choice validation
        SalesInvoice.objects.filter(pk=self.invoice.pk).update(status="CANCELLED")
        self.invoice.refresh_from_db()

        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "1000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cancelled", str(response.data).lower())

    # 10. Customer mismatch is rejected
    def test_10_customer_mismatch_rejected(self):
        response = self.client.post("/api/payments/", {
            "customer": self.other_customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "1000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("customer does not match", str(response.data).lower())

    # 11. Future payment date is rejected
    def test_11_future_payment_date_rejected(self):
        future_date = (date.today() + timedelta(days=2)).isoformat()
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "1000.00",
            "payment_date": future_date,
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("future", str(response.data).lower())

    # 12. Invalid invoice ID returns controlled API response
    def test_12_invalid_invoice_id_returns_controlled_error(self):
        response = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": 999999,
            "amount_paid": "1000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # 13. Payment status remains correct after payment deletion
    def test_13_payment_status_correct_after_payment_deletion(self):
        res1 = self.client.post("/api/payments/", {
            "customer": self.customer.id,
            "sales_invoice": self.invoice.id,
            "amount_paid": "4000.00",
            "payment_date": date.today().isoformat(),
            "payment_mode": "BANK"
        }, format="json")
        payment_id = res1.data["id"]

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PARTIAL")

        # Delete the payment
        del_res = self.client.delete(f"/api/payments/{payment_id}/")
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal("0.00"))
        self.assertEqual(self.invoice.balance_due, Decimal("10000.00"))
        self.assertEqual(self.invoice.status, "UNPAID")

    # 14. Dispatch-linked invoice creation cannot bypass PREPARED dispatch restrictions through manual API
    def test_14_cannot_create_invoice_for_prepared_dispatch_via_manual_api(self):
        prep_dispatch = Dispatch.objects.create(
            dispatch_number="DSP-PREP-01",
            sales_order=self.sales_order,
            status="PREPARED"
        )

        response = self.client.post("/api/invoices/", {
            "invoice_number": "INV-PREP-BYPASS",
            "customer": self.customer.id,
            "dispatch": prep_dispatch.id,
            "sales_order": self.sales_order.id,
            "total_amount": "5000.00",
            "status": "UNPAID",
            "items": [
                {
                    "product": self.product.id,
                    "quantity": 500,
                    "rate": "10.00",
                    "amount": "5000.00"
                }
            ]
        }, format="json")
        # clean() raises ValidationError because dispatch is in PREPARED status
        self.assertNotEqual(response.status_code, status.HTTP_201_CREATED)

    # 15. Invoice item quantities cannot exceed actual dispatched quantities through write paths
    def test_15_invoice_item_quantity_cannot_exceed_dispatched_quantity(self):
        from production.models import Production, ProductionBatch, ProductionRequest
        from packing.models import Inspection
        from packing.services import create_packet_service

        req = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.order_line,
            product=self.product,
            requested_quantity=100
        )
        jc = Production.objects.create(
            job_card_number="JC-TEST-001",
            production_request=req,
            product=self.product,
            planned_quantity=100,
            created_by=self.manager_user
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            batch_number="B-TEST-001",
            planned_quantity=100,
            status="INSPECTION_COMPLETE"
        )
        insp = Inspection.objects.create(
            batch=batch,
            accepted_quantity=100,
            rejected_quantity=0,
            status="COMPLETED"
        )

        create_packet_service(
            inspection=insp,
            units_in_packet=100,
            allocation_type="ORDER"
        )

        dsp = Dispatch.objects.create(
            dispatch_number="DSP-TEST-02",
            sales_order=self.sales_order,
            status="PREPARED"
        )
        dsp_item = DispatchItem.objects.create(
            dispatch=dsp,
            sales_order_line=self.order_line,
            dispatched_quantity=100
        )
        dsp.status = "DISPATCHED"
        dsp.save()

        inv = SalesInvoice.objects.create(
            invoice_number="INV-DSP-TEST-02",
            customer=self.customer,
            dispatch=dsp,
            sales_order=self.sales_order,
            total_amount=Decimal("1000.00")
        )

        # Attempt to bill 150 units when only 100 were dispatched
        with self.assertRaises(ValidationError) as ctx:
            item = SalesInvoiceItem(
                invoice=inv,
                dispatch_item=dsp_item,
                sales_order_line=self.order_line,
                product=self.product,
                quantity=150,
                rate=Decimal("10.00"),
                amount=Decimal("1500.00")
            )
            item.full_clean()
        self.assertIn("Only 100 uninvoiced units remain", str(ctx.exception))

    # 16. Invoice serializer exposes derived amount_paid and balance_due
    def test_16_invoice_serializer_exposes_amount_paid_and_balance_due(self):
        # Add a 3,000 payment
        Payment.objects.create(
            customer=self.customer,
            sales_invoice=self.invoice,
            amount_paid=Decimal("3000.00"),
            payment_mode="BANK"
        )

        response = self.client.get(f"/api/invoices/{self.invoice.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["amount_paid"], "3000.00")
        self.assertEqual(response.data["balance_due"], "7000.00")
        self.assertEqual(response.data["total_amount"], "10000.00")
