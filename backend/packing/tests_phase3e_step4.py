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
from packing.services import (
    sync_packet_to_finished_stock,
    dispatch_packet_service,
    pack_reserved_stock_packet_service,
)
from finished_stock.models import FinishedStockPacket, FinishedStockMovement
from finished_stock.services import allocate_stock_packet_to_order_service
from dispatch.models import Dispatch, DispatchItem


class Phase3EStep4PackingTransitionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="step4_packer@veritas.com",
            password="password123",
            role="admin",
            is_staff=True
        )
        self.customer = Customer.objects.create(
            customer_code="CUST-P3E-S4",
            name="Step 4 Customer"
        )
        self.product = Product.objects.create(
            sr_number="SR-P3E-S4-01",
            product_name="Step 4 Packed Button",
            description="Testing packing transition for reserved stock",
            default_units_per_packet=25
        )
        self.other_product = Product.objects.create(
            sr_number="SR-P3E-S4-02",
            product_name="Different Product Button",
            description="Incompatible product",
            default_units_per_packet=25
        )

        # 1. Original manufacturing run that generated finished stock
        self.orig_order = SalesOrder.objects.create(
            order_number="SO-P3E-S4-ORIG",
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
            job_card_number="JC-P3E-S4-ORIG",
            planned_quantity=100,
            status="PRODUCTION_COMPLETE",
            created_by=self.user
        )
        self.orig_batch = ProductionBatch.objects.create(
            production=self.orig_jc,
            batch_number="BATCH-P3E-S4-ORIG",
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

        # 2. Destination Sales Order & Line requiring 60 units
        self.dest_order = SalesOrder.objects.create(
            order_number="SO-P3E-S4-DEST",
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

        # 3. Create unreserved stock packet (100 units)
        self.stock_packet = Packet.objects.create(
            packet_number="PKT-STK-P3E-S4-01",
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

        # 4. Allocate 60 units to dest_line (leaving 40 in retained stock packet)
        self.reserved_packet = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=60,
            user=self.user,
            reason="Reserve 60 units for dest_line"
        )
        self.reserved_packet.refresh_from_db()
        self.stock_packet.refresh_from_db()

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_01_full_reserved_packet_packing(self):
        """1. Full reserved packet packing transitions allocation_type to ORDER."""
        self.assertEqual(self.dest_line.allocated_stock_quantity, 60)
        self.assertEqual(self.dest_line.order_packed_quantity, 0)

        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            user=self.user,
            reason="Full packing test"
        )
        packed.refresh_from_db()
        self.dest_line.refresh_from_db()

        # Invariants:
        self.assertEqual(packed.status, "AVAILABLE")
        self.assertEqual(packed.allocation_type, "ORDER")
        self.assertEqual(packed.reservation_status, "RESERVED")
        self.assertEqual(packed.sales_order_line, self.dest_line)

        # Quantity updates:
        self.assertEqual(self.dest_line.allocated_stock_quantity, 0)
        self.assertEqual(self.dest_line.order_packed_quantity, 60)
        self.assertEqual(self.dest_line.fulfilment_status, "PACKING_COMPLETE")

    def test_02_partial_reserved_packet_packing(self):
        """2. Partial reserved packet packing splits packet and updates quantities."""
        # Pack 25 out of 60
        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            quantity=25,
            user=self.user,
            reason="Partial packing 25 units"
        )
        packed.refresh_from_db()
        self.reserved_packet.refresh_from_db()
        self.dest_line.refresh_from_db()

        # Packed child:
        self.assertEqual(packed.units_in_packet, 25)
        self.assertEqual(packed.allocation_type, "ORDER")
        self.assertEqual(packed.reservation_status, "RESERVED")
        self.assertEqual(packed.sales_order_line, self.dest_line)

        # Retained parent:
        self.assertEqual(self.reserved_packet.units_in_packet, 35)
        self.assertEqual(self.reserved_packet.allocation_type, "STOCK")
        self.assertEqual(self.reserved_packet.reservation_status, "RESERVED")
        self.assertEqual(self.reserved_packet.sales_order_line, self.dest_line)

        # Line quantities:
        self.assertEqual(self.dest_line.order_packed_quantity, 25)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 35)

    def test_03_quantity_conservation_after_partial_packing(self):
        """3. Quantity conservation after partial packing."""
        orig_qty = self.reserved_packet.units_in_packet
        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            quantity=25,
            user=self.user
        )
        self.reserved_packet.refresh_from_db()
        self.assertEqual(packed.units_in_packet + self.reserved_packet.units_in_packet, orig_qty)
        self.assertEqual(packed.parent_packet, self.reserved_packet)
        self.assertTrue(packed.is_split_packet)

    def test_04_correct_order_packed_quantity_after_packing(self):
        """4. Correct order_packed_quantity after sequential packing."""
        self.assertEqual(self.dest_line.order_packed_quantity, 0)

        # Pack 25
        pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=25, user=self.user)
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.order_packed_quantity, 25)

        # Pack remaining 35
        self.reserved_packet.refresh_from_db()
        pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=35, user=self.user)
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.order_packed_quantity, 60)

    def test_05_correct_reduction_in_allocated_stock_quantity(self):
        """5. Correct reduction in allocated_stock_quantity as packing proceeds."""
        self.assertEqual(self.dest_line.allocated_stock_quantity, 60)

        pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=25, user=self.user)
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.allocated_stock_quantity, 35)

        self.reserved_packet.refresh_from_db()
        pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.allocated_stock_quantity, 0)

    def test_06_product_mismatch_rejection(self):
        """6. Incompatible product destination line is rejected."""
        other_line = SalesOrderLine.objects.create(
            sales_order=self.dest_order,
            product=self.other_product,
            sr_number=self.other_product.sr_number,
            quantity=30,
            unit_price=Decimal("15.00"),
            line_total=Decimal("450.00")
        )
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(
                packet_id=self.reserved_packet.id,
                sales_order_line_id=other_line.id,
                user=self.user
            )
        # First caught by reserved destination check or product mismatch
        self.assertTrue(
            "Product mismatch" in str(ctx.exception) or "is reserved for SalesOrderLine" in str(ctx.exception)
        )

    def test_07_unreserved_packet_rejection(self):
        """7. Attempting to pack an unreserved packet is rejected."""
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(
                packet_id=self.stock_packet.id,
                user=self.user
            )
        self.assertIn("Only RESERVED packets can be packed", str(ctx.exception))

    def test_08_already_packed_packet_rejection(self):
        """8. Attempting to pack an already packed packet is rejected."""
        packed = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=packed.id, user=self.user)
        self.assertIn("already been packed for an order", str(ctx.exception))

    def test_09_cancelled_sales_order_rejection(self):
        """9. Cancelled destination SalesOrder is rejected."""
        self.dest_order.status = "CANCELLED"
        self.dest_order.save(update_fields=["status"])
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.assertIn("status 'CANCELLED'", str(ctx.exception))

    def test_10_delivered_sales_order_rejection(self):
        """10. Delivered destination SalesOrder is rejected."""
        self.dest_order.status = "DELIVERED"
        self.dest_order.save(update_fields=["status"])
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.assertIn("status 'DELIVERED'", str(ctx.exception))

    def test_11_fulfilled_or_cancelled_sales_order_line_rejection(self):
        """11. Fulfilled or cancelled SalesOrderLine is rejected."""
        self.dest_line.fulfilment_status = "FULFILLED"
        self.dest_line.save(update_fields=["fulfilment_status"])
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.assertIn("status 'FULFILLED'", str(ctx.exception))

        self.dest_line.fulfilment_status = "CANCELLED"
        self.dest_line.save(update_fields=["fulfilment_status"])
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.assertIn("status 'CANCELLED'", str(ctx.exception))

    def test_12_packing_beyond_outstanding_order_requirement_rejected(self):
        """12. Packing beyond outstanding order requirement is rejected."""
        # Pack 40 of 60 -> 20 remaining needed
        pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=40, user=self.user)
        self.reserved_packet.refresh_from_db()
        self.assertEqual(self.reserved_packet.units_in_packet, 20)

        # Create another reserved packet of 25 units for dest_line (or adjust target)
        # Attempting to pack 25 when only 20 is needed:
        extra_packet = Packet.objects.create(
            packet_number="PKT-STK-P3E-S4-EXTRA",
            packet_sequence=99,
            inspection=self.orig_insp,
            units_in_packet=25,
            status="AVAILABLE",
            allocation_type="STOCK",
            reservation_status="RESERVED",
            sales_order_line=self.dest_line
        )
        sync_packet_to_finished_stock(extra_packet)

        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(packet_id=extra_packet.id, quantity=25, user=self.user)
        self.assertIn("requires only 20 more packed units", str(ctx.exception))

    def test_13_packing_by_incorrect_destination_sales_order_line(self):
        """13. Packing by an incorrect destination line ID is rejected."""
        other_order = SalesOrder.objects.create(
            order_number="SO-P3E-S4-OTHER",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        other_line = SalesOrderLine.objects.create(
            sales_order=other_order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=60,
            unit_price=Decimal("22.00"),
            line_total=Decimal("1320.00")
        )
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(
                packet_id=self.reserved_packet.id,
                sales_order_line_id=other_line.id,
                user=self.user
            )
        self.assertIn(f"reserved for SalesOrderLine #{self.dest_line.id}", str(ctx.exception))

    def test_14_provenance_preservation(self):
        """14. Manufacturing provenance is fully preserved across packing."""
        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            quantity=25,
            user=self.user
        )
        packed.refresh_from_db()
        self.reserved_packet.refresh_from_db()

        for pkt in [packed, self.reserved_packet]:
            self.assertEqual(pkt.originating_sales_order_line, self.orig_line)
            self.assertEqual(pkt.originating_job_card, self.orig_jc)
            self.assertEqual(pkt.originating_batch, self.orig_batch)

    def test_15_finished_stock_packet_synchronization(self):
        """15. FinishedStockPacket is synchronized and no longer appears in unreserved stock."""
        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            user=self.user
        )
        packed.refresh_from_db()
        self.assertEqual(packed.stock_entry.status, "RESERVED")

        # Does NOT appear in available shelf stock
        in_stock_packets = list(FinishedStockPacket.objects.filter(status="IN_STOCK").values_list("packet_id", flat=True))
        self.assertNotIn(packed.id, in_stock_packets)

    def test_16_exactly_once_packing_movement_creation(self):
        """16. Exactly one STOCK_OUT movement is created per packing operation."""
        mvt_before = FinishedStockMovement.objects.count()

        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            user=self.user
        )
        self.assertEqual(FinishedStockMovement.objects.count(), mvt_before + 1)
        mvt = FinishedStockMovement.objects.latest("id")
        self.assertEqual(mvt.movement_type, "STOCK_OUT")
        self.assertEqual(mvt.packet, packed)
        self.assertEqual(mvt.quantity, 60)
        self.assertEqual(mvt.reference_id, self.dest_line.id)
        self.assertEqual(mvt.created_by, self.user)

    def test_17_transaction_rollback_on_forced_failure(self):
        """17. Transaction rollback on forced failure leaves all state intact."""
        orig_res_units = self.reserved_packet.units_in_packet
        orig_mvt_count = FinishedStockMovement.objects.count()

        try:
            with transaction.atomic():
                pack_reserved_stock_packet_service(
                    packet_id=self.reserved_packet.id,
                    quantity=9999,  # Invalid quantity
                    user=self.user
                )
        except Exception:
            pass

        self.reserved_packet.refresh_from_db()
        self.assertEqual(self.reserved_packet.units_in_packet, orig_res_units)
        self.assertEqual(self.reserved_packet.allocation_type, "STOCK")
        self.assertEqual(self.reserved_packet.reservation_status, "RESERVED")
        self.assertEqual(FinishedStockMovement.objects.count(), orig_mvt_count)

    def test_18_existing_dispatch_compatibility(self):
        """18. Packed packet is 100% compatible with existing dispatch workflow."""
        packed = pack_reserved_stock_packet_service(
            packet_id=self.reserved_packet.id,
            user=self.user
        )
        packed.refresh_from_db()
        self.dest_line.refresh_from_db()

        # Available for dispatch:
        self.assertEqual(self.dest_line.available_packed_quantity, 60)

        # Execute dispatch via standard PREPARED -> dispatch_packet_service -> DISPATCHED workflow
        dispatch = Dispatch.objects.create(
            sales_order=self.dest_order,
            status="PREPARED",
            remarks="Dispatching packed stock"
        )
        d_item = DispatchItem.objects.create(
            dispatch=dispatch,
            sales_order_line=self.dest_line,
            dispatched_quantity=60
        )
        dispatch_packet_service(packet=packed, dispatch_item=d_item)

        dispatch.status = "DISPATCHED"
        dispatch.save(update_fields=["status"])

        packed.refresh_from_db()
        self.dest_line.refresh_from_db()
        self.assertEqual(packed.status, "DISPATCHED")
        self.assertEqual(packed.stock_entry.status, "CONSUMED")
        self.assertEqual(self.dest_line.dispatched_quantity, 60)
        self.assertEqual(self.dest_line.fulfilment_status, "FULFILLED")

    def test_19_repeated_partial_packing(self):
        """19. Repeated partial packing in 3 turns conserves quantity and completes order."""
        # Turn 1: pack 20
        p1 = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=20, user=self.user)
        self.reserved_packet.refresh_from_db()
        self.dest_line.refresh_from_db()
        self.assertEqual(p1.units_in_packet, 20)
        self.assertEqual(self.reserved_packet.units_in_packet, 40)
        self.assertEqual(self.dest_line.order_packed_quantity, 20)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 40)

        # Turn 2: pack 25 from remaining
        p2 = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=25, user=self.user)
        self.reserved_packet.refresh_from_db()
        self.dest_line.refresh_from_db()
        self.assertEqual(p2.units_in_packet, 25)
        self.assertEqual(self.reserved_packet.units_in_packet, 15)
        self.assertEqual(self.dest_line.order_packed_quantity, 45)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 15)

        # Turn 3: pack remaining 15
        p3 = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)
        self.dest_line.refresh_from_db()
        self.assertEqual(p3.units_in_packet, 15)
        self.assertEqual(self.dest_line.order_packed_quantity, 60)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 0)
        self.assertEqual(self.dest_line.fulfilment_status, "PACKING_COMPLETE")

    def test_20_no_duplicate_inventory_or_quantity_inflation(self):
        """20. No duplicate inventory or quantity inflation across allocations and packing."""
        # Initially: 100 units total (40 unallocated stock + 60 allocated)
        self.stock_packet.refresh_from_db()
        self.reserved_packet.refresh_from_db()
        self.assertEqual(self.stock_packet.units_in_packet, 40)
        self.assertEqual(self.reserved_packet.units_in_packet, 60)

        # Pack 60 in two turns: 25 and 35
        p1 = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, quantity=25, user=self.user)
        self.reserved_packet.refresh_from_db()
        p2 = pack_reserved_stock_packet_service(packet_id=self.reserved_packet.id, user=self.user)

        # Total units across all packets for this product:
        all_packets = Packet.objects.filter(inspection__batch__production__product=self.product)
        total_units = sum(all_packets.values_list("units_in_packet", flat=True))
        self.assertEqual(total_units, 100)

        # Stock entry counts match packet counts exactly 1:1
        self.assertEqual(FinishedStockPacket.objects.filter(packet__in=all_packets).count(), all_packets.count())

    def test_21_api_packing_endpoints(self):
        """21. API endpoints /api/packets/{id}/pack-reserved/ and /api/stock/{id}/pack/ validate input and succeed."""
        # API 1: /api/packets/{id}/pack-reserved/
        url_packet = f"/api/packets/{self.reserved_packet.id}/pack-reserved/"

        # Invalid string quantity -> 400
        r_str = self.client.post(url_packet, {"quantity": "twenty"}, format="json")
        self.assertEqual(r_str.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", r_str.data)

        # Non-positive quantity -> 400
        r_zero = self.client.post(url_packet, {"quantity": 0}, format="json")
        self.assertEqual(r_zero.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", r_zero.data)

        # Valid partial pack of 20 units via API
        r_ok = self.client.post(url_packet, {"quantity": 20, "reason": "API pack test"}, format="json")
        self.assertEqual(r_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(r_ok.data["allocation_type"], "ORDER")
        self.assertEqual(r_ok.data["units_in_packet"], 20)

        # API 2: /api/stock/{id}/pack/ on retained stock entry (remaining 40 units)
        self.reserved_packet.refresh_from_db()
        url_stock = f"/api/stock/{self.reserved_packet.stock_entry.id}/pack/"
        r_stock_ok = self.client.post(url_stock, {"quantity": 40, "reason": "API stock pack"}, format="json")
        self.assertEqual(r_stock_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(r_stock_ok.data["quantity"], 40)
        self.assertEqual(r_stock_ok.data["allocation_type"], "ORDER")

        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.order_packed_quantity, 60)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 0)
        self.assertEqual(self.dest_line.fulfilment_status, "PACKING_COMPLETE")
