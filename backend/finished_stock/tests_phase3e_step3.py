from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework.test import APIClient
from rest_framework import status

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from production.models import Production, ProductionRequest, ProductionBatch
from packing.models import Inspection, Packet
from packing.services import sync_packet_to_finished_stock
from finished_stock.models import FinishedStockPacket, FinishedStockMovement
from finished_stock.services import allocate_stock_packet_to_order_service


class Phase3EStep3StockAllocationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="stock_alloc_tester@veritas.com",
            password="password123",
            role="admin",
            is_staff=True
        )
        self.customer = Customer.objects.create(
            customer_code="CUST-P3E-S3",
            name="Step 3 Customer"
        )
        self.product = Product.objects.create(
            sr_number="SR-P3E-S3-01",
            product_name="Step 3 Stock Button",
            description="Testing finished stock allocation",
            default_units_per_packet=25
        )
        self.other_product = Product.objects.create(
            sr_number="SR-P3E-S3-02",
            product_name="Incompatible Button",
            description="Different product",
            default_units_per_packet=25
        )

        # Original manufacturing run that generated finished stock
        self.orig_order = SalesOrder.objects.create(
            order_number="SO-P3E-ORIG-01",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        self.orig_line = SalesOrderLine.objects.create(
            sales_order=self.orig_order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=100,
            unit_price=Decimal("20.00"),
            line_total=Decimal("2000.00")
        )
        self.orig_pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.orig_line,
            product=self.product,
            requested_quantity=100
        )
        self.orig_jc = Production.objects.create(
            production_request=self.orig_pr,
            product=self.product,
            job_card_number="JC-P3E-ORIG-01",
            planned_quantity=100,
            status="PRODUCTION_COMPLETE",
            created_by=self.user
        )
        self.orig_batch = ProductionBatch.objects.create(
            production=self.orig_jc,
            batch_number="BATCH-P3E-ORIG-01",
            planned_quantity=100,
            status="PRODUCTION_COMPLETE"
        )
        self.orig_insp = Inspection.objects.create(
            batch=self.orig_batch,
            accepted_quantity=100,
            rejected_quantity=0,
            status="COMPLETED",
            inspected_by=self.user
        )

        # Create unreserved finished stock packet of 100 units
        self.stock_packet = Packet.objects.create(
            packet_number="PKT-STK-P3E-001",
            packet_sequence=1,
            inspection=self.orig_insp,
            units_in_packet=100,
            status="AVAILABLE",
            allocation_type="STOCK",
            reservation_status="UNRESERVED",
            originating_sales_order_line=self.orig_line,
            originating_job_card=self.orig_jc,
            originating_batch=self.orig_batch
        )
        self.stock_entry = sync_packet_to_finished_stock(self.stock_packet)

        # Destination sales order needing 60 units of self.product
        self.dest_order = SalesOrder.objects.create(
            order_number="SO-P3E-DEST-01",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        self.dest_line = SalesOrderLine.objects.create(
            sales_order=self.dest_order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=60,
            unit_price=Decimal("22.00"),
            line_total=Decimal("1320.00")
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_full_packet_allocation(self):
        """1. Full packet allocation assigns packet to destination line."""
        # Create packet with exact 60 units to allocate in full
        exact_packet = Packet.objects.create(
            packet_number="PKT-STK-EXACT-01",
            packet_sequence=2,
            inspection=self.orig_insp,
            units_in_packet=60,
            status="AVAILABLE",
            allocation_type="STOCK",
            reservation_status="UNRESERVED"
        )
        jc_count_before = Production.objects.count()
        pr_count_before = ProductionRequest.objects.count()
        mvt_count_before = FinishedStockMovement.objects.count()

        allocated = allocate_stock_packet_to_order_service(
            packet_id=exact_packet.id,
            sales_order_line_id=self.dest_line.id,
            user=self.user,
            reason="Full stock allocation"
        )
        allocated.refresh_from_db()

        # Invariants:
        self.assertEqual(allocated.status, "AVAILABLE")
        self.assertEqual(allocated.allocation_type, "STOCK")
        self.assertEqual(allocated.reservation_status, "RESERVED")
        self.assertEqual(allocated.sales_order_line, self.dest_line)
        self.assertEqual(allocated.stock_entry.status, "RESERVED")

        # Provenance:
        self.assertEqual(allocated.originating_sales_order_line, self.orig_line)
        self.assertEqual(allocated.originating_job_card, self.orig_jc)
        self.assertEqual(allocated.originating_batch, self.orig_batch)

        # Movement:
        self.assertEqual(FinishedStockMovement.objects.count(), mvt_count_before + 1)
        mvt = FinishedStockMovement.objects.latest("id")
        self.assertEqual(mvt.movement_type, "ALLOCATED_TO_ORDER")
        self.assertEqual(mvt.packet, allocated)
        self.assertEqual(mvt.quantity, 60)
        self.assertEqual(mvt.reference_id, self.dest_line.id)

        # Isolation checks:
        self.assertEqual(self.dest_line.order_packed_quantity, 0)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 60)
        self.assertEqual(self.dest_line.dispatched_quantity, 0)
        self.assertNotEqual(self.dest_line.fulfilment_status, "PACKING_COMPLETE")
        self.assertNotEqual(self.dest_line.fulfilment_status, "FULFILLED")
        self.assertEqual(Production.objects.count(), jc_count_before)
        self.assertEqual(ProductionRequest.objects.count(), pr_count_before)

    def test_partial_packet_allocation_and_quantity_conservation(self):
        """2. Partial packet allocation splits packet and conserves quantity."""
        # 100 gross in stock_packet -> allocate 40 to dest_line (needs 60)
        allocated = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=40,
            user=self.user
        )
        allocated.refresh_from_db()
        self.stock_packet.refresh_from_db()

        # Quantity conservation: 40 allocated + 60 retained = 100
        self.assertEqual(allocated.units_in_packet, 40)
        self.assertEqual(self.stock_packet.units_in_packet, 60)
        self.assertEqual(allocated.parent_packet, self.stock_packet)
        self.assertTrue(allocated.is_split_packet)

        # Retained parent remains unreserved and IN_STOCK
        self.assertEqual(self.stock_packet.status, "AVAILABLE")
        self.assertEqual(self.stock_packet.reservation_status, "UNRESERVED")
        self.assertEqual(self.stock_packet.stock_entry.status, "IN_STOCK")

        # Child packet is allocated and RESERVED
        self.assertEqual(allocated.status, "AVAILABLE")
        self.assertEqual(allocated.allocation_type, "STOCK")
        self.assertEqual(allocated.reservation_status, "RESERVED")
        self.assertEqual(allocated.sales_order_line, self.dest_line)
        self.assertEqual(allocated.stock_entry.status, "RESERVED")

        # Provenance passed to child:
        self.assertEqual(allocated.originating_sales_order_line, self.orig_line)
        self.assertEqual(allocated.originating_job_card, self.orig_jc)
        self.assertEqual(allocated.originating_batch, self.orig_batch)

    def test_product_mismatch_rejected(self):
        """3. Incompatible product is rejected."""
        incompatible_line = SalesOrderLine.objects.create(
            sales_order=self.dest_order,
            product=self.other_product,
            sr_number=self.other_product.sr_number,
            quantity=50,
            unit_price=Decimal("10.00"),
            line_total=Decimal("500.00")
        )
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=incompatible_line.id,
                user=self.user
            )
        self.assertIn("Product mismatch", str(ctx.exception))

    def test_allocation_exceeding_remaining_requirement_rejected(self):
        """4. Allocating more than line's remaining requirement is rejected."""
        # dest_line needs 60; attempt to allocate entire 100 packet
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                user=self.user
            )
        self.assertIn("requires only 60 more units", str(ctx.exception))

        # Attempt to allocate 65 explicitly
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=65,
                user=self.user
            )
        self.assertIn("requires only 60 more units", str(ctx.exception))

    def test_already_reserved_packet_cannot_be_allocated_again(self):
        """5. Already reserved packet cannot be double-allocated."""
        # Allocate 40
        allocated = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=40,
            user=self.user
        )
        # Attempt to allocate the already allocated packet again
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=allocated.id,
                sales_order_line_id=self.dest_line.id,
                user=self.user
            )
        self.assertIn("already 'RESERVED'", str(ctx.exception))

    def test_cumulative_allocations_respect_target(self):
        """6. Multiple allocations up to exact target succeed, over target fails."""
        # Allocate 40
        alloc1 = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=40,
            user=self.user
        )
        self.assertEqual(self.dest_line.allocated_stock_quantity, 40)

        # Remaining needed is 20 (60 - 40). Retained packet has 60.
        # Allocating 20 succeeds:
        self.stock_packet.refresh_from_db()
        alloc2 = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=20,
            user=self.user
        )
        self.assertEqual(self.dest_line.allocated_stock_quantity, 60)

        # Now requirement is 0. Any further allocation to dest_line is rejected.
        self.stock_packet.refresh_from_db()
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=10,
                user=self.user
            )
        self.assertIn("requires only 0 more units", str(ctx.exception))

    def test_transaction_rollback_leaves_source_stock_unchanged_on_failure(self):
        """7. Transaction rollback leaves source stock completely intact upon failure."""
        orig_units = self.stock_packet.units_in_packet
        orig_mvt_count = FinishedStockMovement.objects.count()

        # Simulate failure by attempting allocation with invalid line id
        try:
            with transaction.atomic():
                allocate_stock_packet_to_order_service(
                    packet_id=self.stock_packet.id,
                    sales_order_line_id=999999,
                    quantity=30,
                    user=self.user
                )
        except Exception:
            pass

        self.stock_packet.refresh_from_db()
        self.assertEqual(self.stock_packet.units_in_packet, orig_units)
        self.assertEqual(self.stock_packet.reservation_status, "UNRESERVED")
        self.assertEqual(self.stock_packet.stock_entry.status, "IN_STOCK")
        self.assertEqual(FinishedStockMovement.objects.count(), orig_mvt_count)

    def test_allocation_against_cancelled_sales_order_rejected(self):
        """8. Allocation against a CANCELLED SalesOrder is rejected."""
        self.dest_order.status = "CANCELLED"
        self.dest_order.save(update_fields=["status"])

        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=30,
                user=self.user
            )
        self.assertIn("status 'CANCELLED'", str(ctx.exception))

    def test_allocation_against_delivered_sales_order_rejected(self):
        """9. Allocation against a DELIVERED SalesOrder is rejected."""
        self.dest_order.status = "DELIVERED"
        self.dest_order.save(update_fields=["status"])

        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=30,
                user=self.user
            )
        self.assertIn("status 'DELIVERED'", str(ctx.exception))

    def test_allocation_against_fulfilled_sales_order_line_rejected(self):
        """10. Allocation against a FULFILLED SalesOrderLine is rejected."""
        self.dest_line.fulfilment_status = "FULFILLED"
        self.dest_line.save(update_fields=["fulfilment_status"])

        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=30,
                user=self.user
            )
        self.assertIn("status 'FULFILLED'", str(ctx.exception))

    def test_allocation_against_cancelled_sales_order_line_rejected(self):
        """11. Allocation against a CANCELLED SalesOrderLine is rejected."""
        self.dest_line.fulfilment_status = "CANCELLED"
        self.dest_line.save(update_fields=["fulfilment_status"])

        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=self.stock_packet.id,
                sales_order_line_id=self.dest_line.id,
                quantity=30,
                user=self.user
            )
        self.assertIn("status 'CANCELLED'", str(ctx.exception))

    def test_valid_allocation_via_api(self):
        """12. Valid allocation request via POST /api/stock/{id}/allocate/ succeeds."""
        url = f"/api/stock/{self.stock_entry.id}/allocate/"
        response = self.client.post(
            url,
            {"sales_order_line_id": self.dest_line.id, "quantity": 40, "reason": "API alloc test"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "RESERVED")
        self.assertEqual(response.data["quantity"], 40)
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.allocated_stock_quantity, 40)

    def test_api_invalid_quantity_type_rejected_with_400(self):
        """13. Non-integer quantity ('twenty') returns HTTP 400 Bad Request with field errors."""
        url = f"/api/stock/{self.stock_entry.id}/allocate/"
        response = self.client.post(
            url,
            {"sales_order_line_id": self.dest_line.id, "quantity": "twenty"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", response.data)

    def test_api_zero_and_negative_quantity_rejected_with_400(self):
        """14. Zero and negative quantity values return HTTP 400 Bad Request."""
        url = f"/api/stock/{self.stock_entry.id}/allocate/"
        # Zero quantity
        r_zero = self.client.post(
            url,
            {"sales_order_line_id": self.dest_line.id, "quantity": 0},
            format="json"
        )
        self.assertEqual(r_zero.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", r_zero.data)

        # Negative quantity
        r_neg = self.client.post(
            url,
            {"sales_order_line_id": self.dest_line.id, "quantity": -25},
            format="json"
        )
        self.assertEqual(r_neg.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", r_neg.data)

    def test_api_missing_or_invalid_line_id_rejected_with_400(self):
        """15. Missing, invalid, or non-existent SalesOrderLine ID returns HTTP 400 Bad Request."""
        url = f"/api/stock/{self.stock_entry.id}/allocate/"
        # Missing line id
        r_missing = self.client.post(
            url,
            {"quantity": 10},
            format="json"
        )
        self.assertEqual(r_missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_order_line_id", r_missing.data)

        # String line id
        r_str = self.client.post(
            url,
            {"sales_order_line_id": "invalid_line_id", "quantity": 10},
            format="json"
        )
        self.assertEqual(r_str.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_order_line_id", r_str.data)

        # Non-positive line id
        r_zero_id = self.client.post(
            url,
            {"sales_order_line_id": 0, "quantity": 10},
            format="json"
        )
        self.assertEqual(r_zero_id.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_order_line_id", r_zero_id.data)

        # Non-existent line id
        r_nonexistent = self.client.post(
            url,
            {"sales_order_line_id": 999999, "quantity": 10},
            format="json"
        )
        self.assertEqual(r_nonexistent.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", r_nonexistent.data)
        self.assertIn("does not exist", r_nonexistent.data["detail"])

    def test_failed_allocation_leaves_packet_quantities_and_movements_unchanged(self):
        """16. Failed allocation calls leave packet quantities, reservation states, and movements unchanged."""
        orig_units = self.stock_packet.units_in_packet
        orig_status = self.stock_packet.status
        orig_res_status = self.stock_packet.reservation_status
        orig_stock_status = self.stock_entry.status
        orig_mvt_count = FinishedStockMovement.objects.count()

        url = f"/api/stock/{self.stock_entry.id}/allocate/"

        # Series of failing requests:
        # 1. Invalid quantity
        self.client.post(url, {"sales_order_line_id": self.dest_line.id, "quantity": "invalid"}, format="json")
        # 2. Non-existent line
        self.client.post(url, {"sales_order_line_id": 888888, "quantity": 10}, format="json")
        # 3. Excessive quantity (> remaining requirement)
        self.client.post(url, {"sales_order_line_id": self.dest_line.id, "quantity": 90}, format="json")

        # Verify nothing mutated
        self.stock_packet.refresh_from_db()
        self.stock_entry.refresh_from_db()
        self.assertEqual(self.stock_packet.units_in_packet, orig_units)
        self.assertEqual(self.stock_packet.status, orig_status)
        self.assertEqual(self.stock_packet.reservation_status, orig_res_status)
        self.assertEqual(self.stock_entry.status, orig_stock_status)
        self.assertEqual(FinishedStockMovement.objects.count(), orig_mvt_count)
