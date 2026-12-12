from django.test import TestCase
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from production.models import ProductionRequest, Production, ProductionBatch, BatchStage
from packing.models import Inspection, Packet, ScrapLog
from dispatch.models import Dispatch, DispatchItem


class StockAccountingAndReconciliationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="stock@veritas.com",
            password="password123",
            role="employee",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.customer = Customer.objects.create(
            customer_code="CUST-TEST-01",
            name="Test Apparel Global",
            billing_address="123 Garment Way",
            shipping_address="123 Garment Way",
        )

        self.product = Product.objects.create(
            sr_number="SR-TEST-BTN-01",
            product_name="Standard 4H 20L Button",
            category="Button",
            size_or_variant="20L-4H",
            color="Pearl White",
            base_unit="GROSS",
            units_per_base_unit=144,
            default_units_per_packet=5,
        )

        self.sales_order = SalesOrder.objects.create(
            customer=self.customer,
            order_date=timezone.localdate(),
            status="CONFIRMED",
            created_by=self.user,
        )

        self.sales_line = SalesOrderLine.objects.create(
            sales_order=self.sales_order,
            product=self.product,
            sr_number="SR-TEST-BTN-01",
            quantity=20,  # 20 Gross
            unit_price=Decimal("150.00"),
            line_total=Decimal("3000.00"),
        )

        self.pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.sales_line,
            product=self.product,
            requested_quantity=20,
            status="IN_PROGRESS",
        )

        self.job_card = Production.objects.create(
            production_request=self.pr,
            product=self.product,
            planned_quantity=20,
            status="IN_PROGRESS",
            created_by=self.user,
        )

        self.batch = ProductionBatch.objects.create(
            production=self.job_card,
            planned_quantity=20,
            status="PRODUCTION_COMPLETE",
        )

        # Complete inspection: 16 accepted, 4 rejected
        self.inspection = Inspection.objects.create(
            batch=self.batch,
            status="COMPLETED",
            accepted_quantity=16,
            rejected_quantity=4,
            inspected_by=self.user,
        )

    def test_inspection_initial_state_and_invariants(self):
        self.assertEqual(self.inspection.accepted_quantity, 16)
        self.assertEqual(self.inspection.rejected_quantity, 4)
        self.assertEqual(self.inspection.total_inspected, 20)
        self.assertEqual(self.inspection.shortage_quantity, 4)
        self.assertEqual(self.inspection.remaining_to_pack, 16)
        self.assertEqual(self.inspection.rejected_resolution, "PENDING_DECISION")

    def test_packet_creation_cannot_exceed_accepted_quantity(self):
        # Create packet within limit
        p1 = Packet.objects.create(
            inspection=self.inspection,
            units_in_packet=10,
        )
        self.assertEqual(self.inspection.remaining_to_pack, 6)

        # Attempting to create a packet with 10 units (exceeding 6 remaining) must raise ValidationError
        p2 = Packet(
            inspection=self.inspection,
            units_in_packet=10,
        )
        with self.assertRaises(ValidationError):
            p2.clean()

    def test_generate_packets_endpoint_and_batch_packing_completion(self):
        # Generate packets with 5 units per packet
        # 16 units accepted -> 3 packets of 5, 1 packet of 1 (total 4 packets)
        response = self.client.post(
            "/api/packets/generate/",
            {
                "inspection": self.inspection.id,
                "units_per_packet": 5,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["packets_created"], 4)
        self.assertEqual(self.inspection.remaining_to_pack, 0)

        # Batch status must auto-transition to PACKING_COMPLETE
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.status, "PACKING_COMPLETE")

    def test_resolve_rejection_as_scrap(self):
        response = self.client.post(
            f"/api/inspections/{self.inspection.id}/resolve-rejection/",
            {
                "action": "SCRAP",
                "reason": "Chipped edges during turning",
                "remarks": "Not usable for customer",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["resolution"], "SCRAPPED")

        self.inspection.refresh_from_db()
        self.assertEqual(self.inspection.rejected_resolution, "SCRAPPED")

        # Verify ScrapLog was created
        self.assertEqual(ScrapLog.objects.filter(inspection=self.inspection).count(), 1)
        scrap = ScrapLog.objects.get(inspection=self.inspection)
        self.assertEqual(scrap.quantity, 4)
        self.assertEqual(scrap.reason, "Chipped edges during turning")

        # Attempting to resolve again must fail
        dup_res = self.client.post(
            f"/api/inspections/{self.inspection.id}/resolve-rejection/",
            {"action": "SCRAP"},
            format="json",
        )
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_resolve_rejection_as_move_to_stock(self):
        # Create fresh job card and batch with 2 rejected units
        job_card2 = Production.objects.create(
            production_request=self.pr,
            product=self.product,
            planned_quantity=10,
            status="IN_PROGRESS",
            created_by=self.user,
        )
        batch2 = ProductionBatch.objects.create(
            production=job_card2,
            planned_quantity=10,
            status="PRODUCTION_COMPLETE",
        )
        insp2 = Inspection.objects.create(
            batch=batch2,
            status="COMPLETED",
            accepted_quantity=8,
            rejected_quantity=2,
            inspected_by=self.user,
        )

        response = self.client.post(
            f"/api/inspections/{insp2.id}/resolve-rejection/",
            {
                "action": "MOVE_TO_STOCK",
                "reason": "Slight shade variance, acceptable for generic stock",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("MOVE_TO_STOCK", str(response.data))
        self.assertIn("no longer permitted", str(response.data))

    def test_atomic_dispatch_and_sales_order_fulfillment(self):
        # Pack 10 units for the sales order line
        p1 = Packet.objects.create(
            inspection=self.inspection,
            units_in_packet=5,
        )
        p2 = Packet.objects.create(
            inspection=self.inspection,
            units_in_packet=5,
        )

        dispatch = Dispatch.objects.create(
            sales_order=self.sales_order,
        )

        # Dispatch 10 units
        item = DispatchItem.objects.create(
            dispatch=dispatch,
            sales_order_line=self.sales_line,
            dispatched_quantity=10,
        )

        # Verify packets marked DISPATCHED
        p1.refresh_from_db()
        p2.refresh_from_db()
        self.assertEqual(p1.status, "DISPATCHED")
        self.assertEqual(p2.status, "DISPATCHED")

        # Verify sales line fulfilled quantity updated and order partially dispatched
        self.sales_line.refresh_from_db()
        self.assertEqual(self.sales_line.fulfilled_quantity, 10)
        self.assertEqual(self.sales_line.remaining_to_dispatch, 10)

        self.sales_order.refresh_from_db()
        self.assertEqual(self.sales_order.status, "PARTIALLY_DISPATCHED")
