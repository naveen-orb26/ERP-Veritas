from django.test import TestCase
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db import transaction
from decimal import Decimal

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from production.models import ProductionRequest, Production, ProductionBatch
from packing.models import Inspection, Packet, ScrapLog, InspectionRejectionResolution
from finished_stock.models import FinishedStockPacket
from dispatch.models import Dispatch, DispatchItem, DispatchPacket
from dispatch.services import validate_dispatch
from packing.services import (
    create_packet_service,
    resolve_inspection_rejection,
    dispatch_packet_service,
    sync_packet_to_finished_stock,
    bulk_sync_packets_to_finished_stock,
)


class Phase2VerificationTests(TestCase):
    """
    Test suite verifying the 10 Phase 2 architectural requirements:
    1. Rejected stock reclassification does not reduce accepted packing eligibility.
    2. Partial rejection resolution.
    3. Resolution beyond remaining rejected quantity is rejected.
    4. Duplicate resolution requests prevented.
    5. FinishedStockPacket creation and status synchronisation.
    6. Valid order packet dispatch.
    7. Wrong-order packet dispatch prevention.
    8. FIRST_QUALITY versus SECONDS eligibility.
    9. Cumulative versus currently available packed quantities.
    10. Transaction rollback and concurrent quantity conflicts where practical.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            email="phase2_test@veritas.com",
            password="password123",
            role="employee",
        )

        self.customer = Customer.objects.create(
            customer_code="CUST-P2-01",
            name="Phase 2 Apparel Global",
            billing_address="123 Garment Way",
            shipping_address="123 Garment Way",
        )

        self.product = Product.objects.create(
            sr_number="SR-P2-BTN-01",
            product_name="Phase 2 4H Button",
            category="Button",
            size_or_variant="20L-4H",
            color="Pearl White",
            base_unit="GROSS",
            units_per_base_unit=144,
            default_units_per_packet=10,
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
            sr_number="SR-P2-BTN-01",
            quantity=100,  # 100 Gross
            unit_price=Decimal("150.00"),
            line_total=Decimal("15000.00"),
        )

        self.prod_request = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.sales_line,
            product=self.product,
            requested_quantity=100,
            status="IN_PROGRESS",
        )

        self.production = Production.objects.create(
            production_request=self.prod_request,
            product=self.product,
            planned_quantity=100,
            status="IN_PROGRESS",
            created_by=self.user,
        )

        self.batch = ProductionBatch.objects.create(
            production=self.production,
            batch_number="BATCH-P2-001",
            planned_quantity=100,
            status="PRODUCTION_COMPLETE",
        )

        self.inspection = Inspection.objects.create(
            batch=self.batch,
            accepted_quantity=80,
            rejected_quantity=20,
            status="COMPLETED",
            inspected_by=self.user,
        )

    # -------------------------------------------------------------------------
    # 1. Rejected stock reclassification does not reduce accepted packing eligibility
    # -------------------------------------------------------------------------
    def test_rejected_stock_reclassification_does_not_reduce_accepted_packing_eligibility(self):
        """Resolving rejected stock to scrap creates a ScrapLog and does not reduce accepted quota."""
        self.assertEqual(self.inspection.remaining_to_pack, 80)
        self.assertEqual(self.inspection.accepted_packed_quantity, 0)

        # Resolve the 20 rejected units as SCRAP (Phase 3B rule)
        res = resolve_inspection_rejection(
            inspection_id=self.inspection.id,
            action="SCRAP",
            quantity=20,
            reason="Surface blemishes",
            user=self.user,
        )

        self.inspection.refresh_from_db()
        # ScrapLog was created and no packets were generated
        self.assertIsNotNone(res.scrap_log)
        self.assertIsNone(res.packet)

        # Crucial assertion: remaining accepted packing eligibility is still exactly 80!
        self.assertEqual(self.inspection.remaining_to_pack, 80)
        self.assertEqual(self.inspection.accepted_packed_quantity, 0)

        # Now pack the full 80 accepted units in 2 packets of 40
        pkt1 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )
        pkt2 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )

        self.inspection.refresh_from_db()
        self.assertEqual(self.inspection.accepted_packed_quantity, 80)
        self.assertEqual(self.inspection.packed_quantity, 80)  # Only accepted units are packed; scrap generates no packets

    # -------------------------------------------------------------------------
    # 2. Partial rejection resolution
    # -------------------------------------------------------------------------
    def test_partial_rejection_resolution(self):
        """Rejections can be resolved in partial increments across SCRAP and MOVE_TO_STOCK."""
        insp = Inspection.objects.create(
            batch=self.batch,
            accepted_quantity=50,
            rejected_quantity=30,
            status="COMPLETED",
            inspected_by=self.user,
        )
        self.assertEqual(insp.remaining_rejected_quantity, 30)
        self.assertEqual(insp.resolved_rejected_quantity, 0)
        self.assertEqual(insp.rejected_resolution, "PENDING_DECISION")

        # Step 1: Partially resolve 10 as SCRAP
        res1 = resolve_inspection_rejection(
            inspection_id=insp.id,
            action="SCRAP",
            quantity=10,
            reason="Cracked during tumbling",
            user=self.user,
        )
        insp.refresh_from_db()
        self.assertEqual(insp.resolved_rejected_quantity, 10)
        self.assertEqual(insp.remaining_rejected_quantity, 20)
        self.assertEqual(insp.rejected_resolution, "PARTIALLY_RESOLVED")
        self.assertIsNotNone(res1.scrap_log)

        # Step 2: Attempting MOVE_TO_STOCK is blocked under Phase 3B rules
        with self.assertRaises(ValidationError) as ctx:
            resolve_inspection_rejection(
                inspection_id=insp.id,
                action="MOVE_TO_STOCK",
                quantity=12,
                user=self.user,
            )
        self.assertIn("MOVE_TO_STOCK is no longer permitted", str(ctx.exception))

        # Partially resolve 12 as SCRAP
        res2 = resolve_inspection_rejection(
            inspection_id=insp.id,
            action="SCRAP",
            quantity=12,
            reason="Minor color variation",
            user=self.user,
        )
        insp.refresh_from_db()
        self.assertEqual(insp.resolved_rejected_quantity, 22)
        self.assertEqual(insp.remaining_rejected_quantity, 8)
        self.assertEqual(insp.rejected_resolution, "PARTIALLY_RESOLVED")
        self.assertIsNotNone(res2.scrap_log)

        # Step 3: Resolve the remaining 8 as SCRAP
        res3 = resolve_inspection_rejection(
            inspection_id=insp.id,
            action="SCRAP",
            quantity=8,
            reason="Severe warp",
            user=self.user,
        )
        insp.refresh_from_db()
        self.assertEqual(insp.resolved_rejected_quantity, 30)
        self.assertEqual(insp.remaining_rejected_quantity, 0)
        self.assertEqual(insp.rejected_resolution, "SCRAPPED")

        # Verify all 3 append-only history records
        resolutions = insp.rejection_resolutions.order_by("created_at")
        self.assertEqual(resolutions.count(), 3)
        self.assertEqual([r.quantity for r in resolutions], [10, 12, 8])

    # -------------------------------------------------------------------------
    # 3. Resolution beyond remaining rejected quantity is rejected
    # -------------------------------------------------------------------------
    def test_resolution_beyond_remaining_rejected_quantity_fails(self):
        """Attempting to resolve more than remaining rejected units raises ValidationError."""
        # 20 rejected units initially
        resolve_inspection_rejection(
            inspection_id=self.inspection.id,
            action="SCRAP",
            quantity=15,
            user=self.user,
        )
        self.inspection.refresh_from_db()
        self.assertEqual(self.inspection.remaining_rejected_quantity, 5)

        # Attempt to resolve 6 (which exceeds remaining 5)
        with self.assertRaises(ValidationError) as ctx:
            resolve_inspection_rejection(
                inspection_id=self.inspection.id,
                action="MOVE_TO_STOCK",
                quantity=6,
                user=self.user,
            )
        self.assertIn("Only 5 rejected units remain", str(ctx.exception))

        # Attempt zero or negative quantity
        with self.assertRaises(ValidationError):
            resolve_inspection_rejection(
                inspection_id=self.inspection.id,
                action="SCRAP",
                quantity=0,
                user=self.user,
            )
        with self.assertRaises(ValidationError):
            resolve_inspection_rejection(
                inspection_id=self.inspection.id,
                action="SCRAP",
                quantity=-5,
                user=self.user,
            )

    # -------------------------------------------------------------------------
    # 4. Duplicate resolution requests prevented
    # -------------------------------------------------------------------------
    def test_duplicate_resolution_requests_prevented(self):
        """Once all rejected units are resolved, subsequent resolution requests are rejected."""
        resolve_inspection_rejection(
            inspection_id=self.inspection.id,
            action="SCRAP",
            quantity=20,
            user=self.user,
        )
        self.inspection.refresh_from_db()
        self.assertEqual(self.inspection.remaining_rejected_quantity, 0)

        with self.assertRaises(ValidationError) as ctx:
            resolve_inspection_rejection(
                inspection_id=self.inspection.id,
                action="SCRAP",
                quantity=20,
                user=self.user,
            )
        self.assertIn("already been resolved", str(ctx.exception))

    # -------------------------------------------------------------------------
    # 5. FinishedStockPacket creation and synchronisation
    # -------------------------------------------------------------------------
    def test_finished_stock_packet_creation_and_synchronisation(self):
        """Every packet maintains an exact 1:1 FinishedStockPacket record with synchronized status."""
        pkt = create_packet_service(
            inspection=self.inspection,
            units_in_packet=30,
        )
        # Exactly one FinishedStockPacket exists
        stock_entries = FinishedStockPacket.objects.filter(packet=pkt)
        self.assertEqual(stock_entries.count(), 1)
        stock_entry = stock_entries.first()
        self.assertEqual(stock_entry.status, "IN_STOCK")

        # Idempotent call to sync_packet_to_finished_stock produces no duplicates
        entry2 = sync_packet_to_finished_stock(pkt)
        self.assertEqual(entry2.id, stock_entry.id)
        self.assertEqual(FinishedStockPacket.objects.filter(packet=pkt).count(), 1)

        # Bulk synchronization test
        bulk_sync_packets_to_finished_stock([pkt.id], "DISPATCHED")
        stock_entry.refresh_from_db()
        self.assertEqual(stock_entry.status, "CONSUMED")

        bulk_sync_packets_to_finished_stock([pkt.id], "AVAILABLE")
        stock_entry.refresh_from_db()
        self.assertEqual(stock_entry.status, "IN_STOCK")

    # -------------------------------------------------------------------------
    # 6. Valid order packet dispatch
    # -------------------------------------------------------------------------
    def test_valid_order_packet_dispatch(self):
        """Valid FIRST_QUALITY ORDER packets can be successfully dispatched against their sales line."""
        pkt1 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )
        pkt2 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )

        # Dispatch 40 units
        validate_dispatch(self.sales_line, 40)
        dispatch = Dispatch.objects.create(
            sales_order=self.sales_order,
            dispatch_date=timezone.localdate(),
        )
        item = DispatchItem.objects.create(
            dispatch=dispatch,
            sales_order_line=self.sales_line,
            dispatched_quantity=40,
        )

        # One packet allocated and dispatched
        self.assertEqual(item.packets.count(), 1)
        dispatched_pkt = item.packets.first().packet
        dispatched_pkt.refresh_from_db()
        self.assertEqual(dispatched_pkt.status, "DISPATCHED")

        # FinishedStockPacket synchronized to CONSUMED
        fsp = FinishedStockPacket.objects.get(packet=dispatched_pkt)
        self.assertEqual(fsp.status, "CONSUMED")

        # Sales line status and quantities updated
        self.sales_line.refresh_from_db()
        self.assertEqual(self.sales_line.dispatched_quantity, 40)
        self.assertEqual(self.sales_line.fulfilled_quantity, 40)
        self.assertEqual(self.sales_line.available_packed_quantity, 40)
        self.assertEqual(self.sales_line.cumulative_packed_quantity, 80)

    # -------------------------------------------------------------------------
    # 7. Wrong-order packet dispatch prevention
    # -------------------------------------------------------------------------
    def test_wrong_order_packet_dispatch_prevention(self):
        """Packets allocated to Order Line A cannot be dispatched for Order Line B."""
        # Create second order and line
        order2 = SalesOrder.objects.create(
            customer=self.customer,
            order_date=timezone.localdate(),
            status="CONFIRMED",
            created_by=self.user,
        )
        line2 = SalesOrderLine.objects.create(
            sales_order=order2,
            product=self.product,
            sr_number="SR-P2-BTN-01",
            quantity=50,
            unit_price=Decimal("150.00"),
            line_total=Decimal("7500.00"),
        )

        # Packet belongs to self.sales_line
        pkt = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )
        self.assertEqual(pkt.sales_order_line, self.sales_line)

        # Attempt to validate dispatch for line2 (which has 0 packed units)
        with self.assertRaises(Exception) as ctx:
            validate_dispatch(line2, 40)
        self.assertIn("Not enough eligible packed stock", str(ctx.exception))

        # Attempt to create DispatchPacket linking line2's item to pkt
        dispatch2 = Dispatch.objects.create(
            sales_order=order2,
            dispatch_date=timezone.localdate(),
        )
        item2 = DispatchItem(
            dispatch=dispatch2,
            sales_order_line=line2,
            dispatched_quantity=40,
        )
        # Avoid save() allocating; check clean directly
        dp = DispatchPacket(dispatch_item=item2, packet=pkt)
        with self.assertRaises(ValidationError) as ctx:
            dp.clean()
        self.assertIn("Packet belongs to order line", str(ctx.exception))

    # -------------------------------------------------------------------------
    # 8. FIRST_QUALITY versus SECONDS eligibility
    # -------------------------------------------------------------------------
    def test_first_quality_versus_seconds_eligibility(self):
        # Create a SECONDS packet (seconds quality grade)
        seconds_packet = create_packet_service(
            inspection=self.inspection,
            units_in_packet=20,
            quality_grade="SECONDS",
            allocation_type="STOCK",
        )
        self.assertEqual(seconds_packet.quality_grade, "SECONDS")

        # Customer order line has 0 FIRST_QUALITY packets available
        self.assertEqual(self.sales_line.available_packed_quantity, 0)

        # validate_dispatch must fail even though 20 units exist in stock
        with self.assertRaises(Exception) as ctx:
            validate_dispatch(self.sales_line, 20)
        self.assertIn("Available first-quality units: 0", str(ctx.exception))

        # Direct attempt to dispatch SECONDS packet fails validation
        dispatch = Dispatch.objects.create(
            sales_order=self.sales_order,
            dispatch_date=timezone.localdate(),
        )
        item = DispatchItem(
            dispatch=dispatch,
            sales_order_line=self.sales_line,
            dispatched_quantity=20,
        )
        dp = DispatchPacket(dispatch_item=item, packet=seconds_packet)
        with self.assertRaises(ValidationError) as ctx:
            dp.clean()
        self.assertIn("Only FIRST_QUALITY packets are eligible", str(ctx.exception))

    # -------------------------------------------------------------------------
    # 9. Cumulative versus currently available packed quantities
    # -------------------------------------------------------------------------
    def test_cumulative_versus_currently_available_packed_quantities(self):
        """packed_quantity semantics are strictly preserved alongside distinct availability metrics."""
        # Pack 80 units in 2 packets of 40
        pkt1 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )
        pkt2 = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )

        self.sales_line.refresh_from_db()
        # Before dispatch:
        self.assertEqual(self.sales_line.packed_quantity, 80)
        self.assertEqual(self.sales_line.cumulative_packed_quantity, 80)
        self.assertEqual(self.sales_line.available_packed_quantity, 80)
        self.assertEqual(self.sales_line.dispatched_quantity, 0)
        self.assertEqual(self.sales_line.remaining_to_pack, 20)  # 100 ordered - 80 packed
        self.assertEqual(self.sales_line.remaining_to_dispatch, 100)

        # Dispatch 40 units
        dispatch = Dispatch.objects.create(
            sales_order=self.sales_order,
            dispatch_date=timezone.localdate(),
        )
        DispatchItem.objects.create(
            dispatch=dispatch,
            sales_order_line=self.sales_line,
            dispatched_quantity=40,
        )

        self.sales_line.refresh_from_db()
        # After dispatch:
        # 1. Cumulative packed quantity remains 80 (not reduced!)
        self.assertEqual(self.sales_line.packed_quantity, 80)
        self.assertEqual(self.sales_line.cumulative_packed_quantity, 80)
        # 2. Currently available packed quantity is 40
        self.assertEqual(self.sales_line.available_packed_quantity, 40)
        # 3. Dispatched quantity is 40
        self.assertEqual(self.sales_line.dispatched_quantity, 40)
        # 4. Remaining to dispatch is 60
        self.assertEqual(self.sales_line.remaining_to_dispatch, 60)
        # 5. Remaining ordered to pack is 20
        self.assertEqual(self.sales_line.remaining_to_pack, 20)

    # -------------------------------------------------------------------------
    # 10. Transaction rollback and concurrent quantity conflicts where practical
    # -------------------------------------------------------------------------
    def test_transaction_rollback_and_atomic_conflict_handling(self):
        """Atomic rollback ensures no partial states when validation or operations fail."""
        initial_packet_count = Packet.objects.count()
        initial_res_count = InspectionRejectionResolution.objects.count()
        initial_scrap_count = ScrapLog.objects.count()

        # Attempt an invalid resolution beyond available rejected units
        try:
            with transaction.atomic():
                resolve_inspection_rejection(
                    inspection_id=self.inspection.id,
                    action="MOVE_TO_STOCK",
                    quantity=999,  # Invalid
                    user=self.user,
                )
        except ValidationError:
            pass

        # Verify nothing was created in DB
        self.assertEqual(Packet.objects.count(), initial_packet_count)
        self.assertEqual(InspectionRejectionResolution.objects.count(), initial_res_count)
        self.assertEqual(ScrapLog.objects.count(), initial_scrap_count)

        # Concurrent conflict protection: dispatching an already dispatched packet fails atomically
        pkt = create_packet_service(
            inspection=self.inspection,
            units_in_packet=40,
        )
        dispatch = Dispatch.objects.create(
            sales_order=self.sales_order,
            dispatch_date=timezone.localdate(),
        )
        item = DispatchItem(
            dispatch=dispatch,
            sales_order_line=self.sales_line,
            dispatched_quantity=40,
        )
        # Dispatch once
        dispatch_packet_service(pkt, item)
        pkt.refresh_from_db()
        self.assertEqual(pkt.status, "DISPATCHED")

        # Attempt to dispatch again (simulate race condition)
        with self.assertRaises(ValidationError) as ctx:
            dispatch_packet_service(pkt, item)
        self.assertIn("not available for dispatch", str(ctx.exception))
