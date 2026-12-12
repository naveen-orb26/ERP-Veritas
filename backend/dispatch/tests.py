"""
Dispatch lifecycle through the API, as the UI drives it:
create (always PREPARED) -> Confirm Dispatch -> invoice draft -> confirm delivery.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from customers.models import Customer
from dispatch.models import Dispatch
from packing.models import Inspection, Packet
from packing.services import create_packet_service
from product_master.models import Product
from production.models import Production, ProductionBatch, ProductionRequest
from sales.models import SalesOrder, SalesOrderLine
from users.models import User


class DispatchApiLifecycleTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="dispatch.staff@example.com", password="password123", role="staff"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        # Invoice drafts carry prices: manager and above only.
        self.manager = User.objects.create_user(
            email="dispatch.manager@example.com", password="password123", role="manager"
        )
        self.manager_client = APIClient()
        self.manager_client.force_authenticate(user=self.manager)

        customer = Customer.objects.create(
            name="Flow Garments",
            customer_code="CUST-FLOW",
            billing_address="Bengaluru",
            shipping_address="Bengaluru",
            state="Karnataka",
        )
        product = Product.objects.create(
            sr_number="SR-FLOW-01",
            product_name="Flow Button",
            category="BUTTON",
            size_or_variant="24L",
            color="White",
            default_units_per_packet=50,
        )
        self.order = SalesOrder.objects.create(
            order_number="SO-FLOW-001",
            customer=customer,
            order_date=date.today(),
            created_by=self.user,
            status="CONFIRMED",
        )
        self.line = SalesOrderLine.objects.create(
            sales_order=self.order,
            product=product,
            sr_number=product.sr_number,
            quantity=100,
            unit_price=Decimal("2.00"),
            line_total=Decimal("200.00"),
        )
        request = ProductionRequest.objects.create(
            source_type="SALES_ORDER", sales_order_line=self.line, product=product, requested_quantity=100
        )
        job_card = Production.objects.create(
            job_card_number="JC-FLOW-001",
            production_request=request,
            product=product,
            planned_quantity=100,
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=job_card, batch_number="B-FLOW-001", planned_quantity=100, status="INSPECTION_COMPLETE"
        )
        inspection = Inspection.objects.create(
            batch=batch, accepted_quantity=100, rejected_quantity=0, status="COMPLETED"
        )
        for _ in range(2):
            create_packet_service(inspection=inspection, units_in_packet=50, allocation_type="ORDER")

    def _create_payload(self, quantity, **extra):
        payload = {
            "sales_order": self.order.id,
            "dispatch_date": date.today().isoformat(),
            "items": [{"sales_order_line": self.line.id, "dispatched_quantity": quantity}],
        }
        payload.update(extra)
        return payload

    def test_full_lifecycle_starts_prepared_and_ships_only_on_confirm(self):
        # Even if a client asks for DISPATCHED, a new dispatch starts PREPARED.
        res = self.client.post("/api/dispatch/", self._create_payload(100, status="DISPATCHED"), format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data["status"], "PREPARED")
        dispatch_id = res.data["id"]

        # Prepared: packets reserved for the dispatch but still in the factory.
        self.assertEqual(Packet.objects.filter(sales_order_line=self.line, status="AVAILABLE").count(), 2)
        self.line.refresh_from_db()
        self.assertEqual(self.line.dispatched_quantity, 0)
        res = self.manager_client.post(f"/api/dispatch/{dispatch_id}/generate-invoice/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Confirm Dispatch ships the goods.
        res = self.client.post(f"/api/dispatch/{dispatch_id}/dispatch/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertEqual(res.data["status"], "DISPATCHED")
        self.assertEqual(Packet.objects.filter(sales_order_line=self.line, status="DISPATCHED").count(), 2)
        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.line.fulfilled_quantity, 100)
        self.assertEqual(self.line.fulfilment_status, "FULFILLED")
        self.assertEqual(self.order.status, "DISPATCHED")

        # Invoice draft for Tally: staff may not, a manager may.
        res = self.client.post(f"/api/dispatch/{dispatch_id}/generate-invoice/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        res = self.manager_client.post(f"/api/dispatch/{dispatch_id}/generate-invoice/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data["total_amount"], "200.00")

        # Delivery confirmation.
        res = self.client.post(
            f"/api/dispatch/{dispatch_id}/confirm-delivery/",
            {"delivered_date": date.today().isoformat(), "delivery_proof_ref": "POD-1"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertEqual(res.data["status"], "DELIVERED")

    def test_invalid_item_leaves_no_partial_dispatch(self):
        res = self.client.post("/api/dispatch/", self._create_payload(150), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", res.data)
        self.assertFalse(Dispatch.objects.exists())

        res = self.client.post("/api/dispatch/", {"sales_order": self.order.id, "items": []}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Dispatch.objects.exists())

    def test_confirm_dispatch_twice_is_rejected(self):
        res = self.client.post("/api/dispatch/", self._create_payload(50), format="json")
        dispatch_id = res.data["id"]
        self.assertEqual(self.client.post(f"/api/dispatch/{dispatch_id}/dispatch/").status_code, 200)
        res = self.client.post(f"/api/dispatch/{dispatch_id}/dispatch/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("DISPATCHED", res.data["detail"])
