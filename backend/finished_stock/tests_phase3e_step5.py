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
from packing.models import Inspection, Packet, ScrapLog
from packing.services import (
    sync_packet_to_finished_stock,
    dispatch_packet_service,
    pack_reserved_stock_packet_service,
    create_packet_service,
    resolve_inspection_rejection,
)
from finished_stock.models import FinishedStockPacket, FinishedStockMovement, StockReworkOperation
from finished_stock.services import (
    allocate_stock_packet_to_order_service,
    create_stock_rework_operation_service,
    record_rework_process_loss_service,
    complete_rework_qc_and_generate_stock_service,
    cancel_stock_rework_operation_service,
    get_rework_lineage_service,
)
from dispatch.models import Dispatch, DispatchItem


class Phase3EStep5ReworkOperationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="rework_operator@veritas.com",
            password="password123",
            role="admin",
            is_staff=True
        )
        self.customer = Customer.objects.create(
            customer_code="CUST-P3E-S5",
            name="Step 5 Customer"
        )
        self.product = Product.objects.create(
            sr_number="SR-P3E-S5-01",
            product_name="Rework Base Button",
            description="Testing rework lifecycle",
            default_units_per_packet=20,
            base_unit="GROSS"
        )
        self.target_product = Product.objects.create(
            sr_number="SR-P3E-S5-02",
            product_name="Rework Target Button",
            description="Recolored or modified button",
            default_units_per_packet=20,
            base_unit="GROSS"
        )

        # 1. Original manufacturing run that generated finished stock
        self.orig_order = SalesOrder.objects.create(
            order_number="SO-P3E-S5-ORIG",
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
            unit_price=Decimal("15.00"),
            line_total=Decimal("1500.00")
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
            job_card_number="JC-P3E-S5-ORIG",
            planned_quantity=100,
            status="PRODUCTION_COMPLETE",
            created_by=self.user
        )
        self.orig_batch = ProductionBatch.objects.create(
            production=self.orig_jc,
            batch_number="BATCH-P3E-S5-ORIG",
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

        # 2. Source finished stock packet (100 units)
        self.stock_packet = Packet.objects.create(
            packet_number="PKT-STK-P3E-S5-01",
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

        # 3. Destination order line (optional rework destination)
        self.dest_order = SalesOrder.objects.create(
            order_number="SO-P3E-S5-DEST",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        self.dest_line = SalesOrderLine.objects.create(
            sales_order=self.dest_order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=40,
            unit_price=Decimal("18.00"),
            line_total=Decimal("720.00")
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    # =========================================================================
    # SOURCE ELIGIBILITY (Tests 1-5)
    # =========================================================================

    def test_01_eligible_unreserved_stock_packet_enters_rework(self):
        """1. Eligible unreserved stock packet enters rework successfully."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=100,
            user=self.user,
            reason="Full rework test"
        )
        self.stock_packet.refresh_from_db()
        self.stock_entry.refresh_from_db()

        self.assertEqual(rework_op.status, "INITIATED")
        self.assertEqual(rework_op.input_quantity, 100)
        self.assertEqual(self.stock_packet.reservation_status, "UNDER_REWORK")
        self.assertEqual(self.stock_entry.status, "UNDER_REWORK")
        self.assertEqual(self.stock_packet.status, "AVAILABLE")

    def test_02_dispatched_packet_rejection(self):
        """2. Dispatched packet is rejected from entering rework."""
        self.stock_packet.status = "DISPATCHED"
        self.stock_packet.save(update_fields=["status"])
        with self.assertRaises(ValidationError) as ctx:
            create_stock_rework_operation_service(
                packet_id=self.stock_packet.id,
                input_quantity=50,
                user=self.user
            )
        self.assertIn("Only AVAILABLE packets can enter rework", str(ctx.exception))

    def test_03_consumed_packet_rejection(self):
        """3. Packet with CONSUMED finished stock is rejected."""
        self.stock_entry.status = "CONSUMED"
        self.stock_entry.save(update_fields=["status"])
        with self.assertRaises(ValidationError) as ctx:
            create_stock_rework_operation_service(
                packet_id=self.stock_packet.id,
                input_quantity=50,
                user=self.user
            )
        self.assertIn("Only 'IN_STOCK' items can enter rework", str(ctx.exception))

    def test_04_reserved_for_order_packet_rejection(self):
        """4. Reserved-for-order packet cannot be silently taken for rework."""
        allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=40,
            user=self.user
        )
        # Allocate splits stock_packet: 40 reserved, 60 remainder.
        # Test on the reserved portion:
        reserved_pkt = Packet.objects.filter(sales_order_line=self.dest_line).first()
        with self.assertRaises(ValidationError) as ctx:
            create_stock_rework_operation_service(
                packet_id=reserved_pkt.id,
                input_quantity=40,
                user=self.user
            )
        self.assertIn("Only UNRESERVED packets can enter rework", str(ctx.exception))

    def test_05_already_under_rework_packet_rejection(self):
        """5. Packet already in rework cannot enter a duplicate rework operation."""
        create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=100,
            user=self.user
        )
        with self.assertRaises(ValidationError) as ctx:
            create_stock_rework_operation_service(
                packet_id=self.stock_packet.id,
                input_quantity=100,
                user=self.user
            )
        self.assertTrue(
            "already associated with an active rework" in str(ctx.exception)
            or "Only UNRESERVED packets can enter rework" in str(ctx.exception)
        )

    # =========================================================================
    # PARTIAL AND FULL REWORK (Tests 6-10)
    # =========================================================================

    def test_06_full_packet_rework(self):
        """6. Full packet rework commits entire packet to rework operation."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=100,
            user=self.user
        )
        self.assertIsNone(rework_op.retained_remainder)
        self.assertEqual(rework_op.source_packet, self.stock_packet)
        self.assertEqual(rework_op.source_packet.units_in_packet, 100)

    def test_07_partial_packet_rework(self):
        """7. Partial rework splits 40 units into rework, retaining 60 in remainder."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user,
            reason="Rework 40 of 100"
        )
        self.stock_packet.refresh_from_db()
        rework_pkt = rework_op.source_packet

        self.assertEqual(self.stock_packet.units_in_packet, 60)
        self.assertEqual(rework_pkt.units_in_packet, 40)
        self.assertEqual(rework_pkt.reservation_status, "UNDER_REWORK")

    def test_08_retained_remainder_remains_in_stock_and_unreserved(self):
        """8. Retained remainder remains physically AVAILABLE, UNRESERVED, and IN_STOCK."""
        create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        self.stock_packet.refresh_from_db()
        self.assertEqual(self.stock_packet.units_in_packet, 60)
        self.assertEqual(self.stock_packet.status, "AVAILABLE")
        self.assertEqual(self.stock_packet.reservation_status, "UNRESERVED")
        self.assertEqual(self.stock_packet.allocation_type, "STOCK")
        self.assertEqual(self.stock_packet.stock_entry.status, "IN_STOCK")

    def test_09_original_provenance_survives_packet_splitting(self):
        """9. Both portions retain original manufacturing provenance after split."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        self.stock_packet.refresh_from_db()
        rework_pkt = rework_op.source_packet

        for pkt in [self.stock_packet, rework_pkt]:
            self.assertEqual(pkt.originating_sales_order_line, self.orig_line)
            self.assertEqual(pkt.originating_job_card, self.orig_jc)
            self.assertEqual(pkt.originating_batch, self.orig_batch)

    def test_10_total_quantity_conservation_maintained(self):
        """10. Original quantity = Retained remainder + Rework input quantity."""
        orig_qty = self.stock_packet.units_in_packet
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=35,
            user=self.user
        )
        self.stock_packet.refresh_from_db()
        self.assertEqual(self.stock_packet.units_in_packet + rework_op.input_quantity, orig_qty)

    # =========================================================================
    # JOB CARD AND OPERATION (Tests 11-15)
    # =========================================================================

    def test_11_rework_job_card_has_is_rework_true(self):
        """11. Rework Job Card is explicitly identified with is_rework=True."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=50,
            user=self.user
        )
        jc = rework_op.rework_job_card
        self.assertIsNotNone(jc)
        self.assertTrue(jc.is_rework)
        self.assertEqual(jc.planned_quantity, 50)
        self.assertEqual(jc.batches.first().planned_quantity, 50)

    def test_12_original_sales_order_relationship_preserved(self):
        """12. Original provenance links back to originating sales order."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=50,
            user=self.user
        )
        rework_pkt = rework_op.source_packet
        self.assertEqual(rework_pkt.originating_sales_order_line.sales_order, self.orig_order)

    def test_13_no_new_customer_requirement_created(self):
        """13. Rework creation does not alter customer order line quantities."""
        orig_line_qty = self.orig_line.quantity
        dest_line_qty = self.dest_line.quantity

        create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            destination_sales_order_line_id=self.dest_line.id,
            user=self.user
        )
        self.orig_line.refresh_from_db()
        self.dest_line.refresh_from_db()

        self.assertEqual(self.orig_line.quantity, orig_line_qty)
        self.assertEqual(self.dest_line.quantity, dest_line_qty)

    def test_14_destination_sales_order_line_recorded_separately(self):
        """14. Destination line is recorded as context on StockReworkOperation."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            destination_sales_order_line_id=self.dest_line.id,
            user=self.user
        )
        self.assertEqual(rework_op.destination_sales_order_line, self.dest_line)

    def test_15_duplicate_operation_creation_rejected(self):
        """15. Calling rework again on the same packet while active is rejected."""
        create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=100,
            user=self.user
        )
        with self.assertRaises(ValidationError):
            create_stock_rework_operation_service(
                packet_id=self.stock_packet.id,
                input_quantity=100,
                user=self.user
            )

    # =========================================================================
    # LOSS AND INSPECTION (Tests 16-22)
    # =========================================================================

    def test_16_valid_process_loss_recorded(self):
        """16. Process loss updates loss_quantity, output_quantity, and batch.actual_quantity."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        updated = record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            reason="Shaving loss",
            weight_kg=Decimal("1.250"),
            user=self.user
        )
        self.assertEqual(updated.loss_quantity, 5)
        self.assertEqual(updated.output_quantity, 35)

        batch = updated.rework_job_card.batches.first()
        self.assertEqual(batch.actual_quantity, 35)

        # ScrapLog created
        scrap = ScrapLog.objects.filter(batch=batch).first()
        self.assertIsNotNone(scrap)
        self.assertEqual(scrap.quantity, 5)
        self.assertIsNone(scrap.inspection)

    def test_17_process_loss_exceeding_input_rejected(self):
        """17. Process loss cannot exceed input quantity."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        with self.assertRaises(ValidationError) as ctx:
            record_rework_process_loss_service(
                rework_operation_id=rework_op.id,
                loss_quantity=41,
                user=self.user
            )
        self.assertIn("cannot exceed rework input quantity", str(ctx.exception))

    def test_18_output_quantity_inconsistent_with_loss_rejected(self):
        """18. Negative process loss rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        with self.assertRaises(ValidationError) as ctx:
            record_rework_process_loss_service(
                rework_operation_id=rework_op.id,
                loss_quantity=-1,
                user=self.user
            )
        self.assertIn("cannot be negative", str(ctx.exception))

    def test_19_qc_accepted_plus_rejected_mismatch_rejected(self):
        """19. QC accepted + rejected must equal output quantity submitted for QC."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        # Output is 35. Try submitting 30:
        with self.assertRaises(ValidationError) as ctx:
            complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=25,
                rejected_quantity=5,  # Total 30 != 35
                user=self.user
            )
        self.assertIn("must equal actual output submitted for QC", str(ctx.exception))

    def test_20_valid_rework_inspection_passes(self):
        """20. Valid rework inspection completes with 40 = 5 loss + 3 rejected + 32 accepted."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        completed = complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=32,
            rejected_quantity=3,
            inspection_remarks="Passed QC",
            user=self.user
        )
        self.assertEqual(completed.status, "COMPLETED")
        self.assertIsNotNone(completed.reinspection)
        self.assertTrue(completed.reinspection.is_reinspection)
        self.assertEqual(completed.reinspection.accepted_quantity, 32)
        self.assertEqual(completed.reinspection.rejected_quantity, 3)

    def test_21_qc_rejection_uses_existing_scrap_resolver(self):
        """21. QC rejected output is resolved to SCRAP via Phase 3B resolver."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=30,
            rejected_quantity=5,
            user=self.user
        )
        rework_op.refresh_from_db()
        insp = rework_op.reinspection
        self.assertEqual(insp.rejected_resolution, "SCRAPPED")
        self.assertEqual(insp.remaining_rejected_quantity, 0)

        # ScrapLog exists for the rejection
        rej_scrap = ScrapLog.objects.filter(inspection=insp).first()
        self.assertIsNotNone(rej_scrap)
        self.assertEqual(rej_scrap.quantity, 5)

    def test_22_original_manufacturing_inspection_remains_unchanged(self):
        """22. Original manufacturing inspection remains completely unchanged."""
        orig_insp_accepted = self.orig_insp.accepted_quantity
        orig_insp_rejected = self.orig_insp.rejected_quantity

        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=32,
            rejected_quantity=3,
            user=self.user
        )
        self.orig_insp.refresh_from_db()
        self.assertEqual(self.orig_insp.accepted_quantity, orig_insp_accepted)
        self.assertEqual(self.orig_insp.rejected_quantity, orig_insp_rejected)
        self.assertFalse(self.orig_insp.is_reinspection)

    # =========================================================================
    # STOCK GENERATION AND CONSUMPTION (Tests 23-29)
    # =========================================================================

    def test_23_source_stock_not_consumed_at_operation_creation(self):
        """23. Source stock is not marked CONSUMED when rework is initiated."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        rework_pkt = rework_op.source_packet
        self.assertNotEqual(rework_pkt.stock_entry.status, "CONSUMED")
        self.assertEqual(rework_pkt.stock_entry.status, "UNDER_REWORK")

    def test_24_source_stock_not_consumed_during_execution(self):
        """24. Source stock is not marked CONSUMED after recording process loss."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        rework_pkt = rework_op.source_packet
        rework_pkt.stock_entry.refresh_from_db()
        self.assertEqual(rework_pkt.stock_entry.status, "UNDER_REWORK")

    def test_25_accepted_output_generates_new_packets(self):
        """25. Accepted output generates new packets with quality FIRST_QUALITY."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=35,
            rejected_quantity=0,
            units_per_packet=20,
            user=self.user
        )
        rework_op.refresh_from_db()
        output_packets = Packet.objects.filter(inspection=rework_op.reinspection)
        self.assertEqual(output_packets.count(), 2)  # 20 + 15
        total_output = sum(output_packets.values_list("units_in_packet", flat=True))
        self.assertEqual(total_output, 35)

    def test_26_rejected_output_does_not_generate_stock_packets(self):
        """26. Rejected output quantity does not generate any stock packets."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=0,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=0,
            rejected_quantity=40,
            user=self.user
        )
        rework_op.refresh_from_db()
        output_packets = Packet.objects.filter(inspection=rework_op.reinspection)
        self.assertEqual(output_packets.count(), 0)

    def test_27_source_stock_consumed_only_after_successful_reconciliation(self):
        """27. Source FinishedStockPacket transitions to CONSUMED upon completion."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        rework_pkt = rework_op.source_packet

        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=5, user=self.user)
        rework_pkt.stock_entry.refresh_from_db()
        self.assertEqual(rework_pkt.stock_entry.status, "UNDER_REWORK")

        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=35,
            rejected_quantity=0,
            user=self.user
        )
        rework_pkt.stock_entry.refresh_from_db()
        self.assertEqual(rework_pkt.stock_entry.status, "CONSUMED")
        # Physical status is NOT DISPATCHED:
        rework_pkt.refresh_from_db()
        self.assertEqual(rework_pkt.status, "AVAILABLE")

    def test_28_failed_output_generation_rolls_back_source_consumption(self):
        """28. Atomic failure rolls back so source stock is not consumed."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=5, user=self.user)

        try:
            with transaction.atomic():
                complete_rework_qc_and_generate_stock_service(
                    rework_operation_id=rework_op.id,
                    accepted_quantity=999,  # Force failure
                    rejected_quantity=0,
                    user=self.user
                )
        except Exception:
            pass

        rework_pkt = rework_op.source_packet
        rework_pkt.stock_entry.refresh_from_db()
        self.assertEqual(rework_pkt.stock_entry.status, "UNDER_REWORK")

    def test_29_output_packets_preserve_original_and_rework_lineage(self):
        """29. Output packets preserve original provenance and rework inspection linkage."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=0, user=self.user)
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=40,
            rejected_quantity=0,
            user=self.user
        )
        rework_op.refresh_from_db()
        output_packet = Packet.objects.filter(inspection=rework_op.reinspection).first()

        # Original provenance:
        self.assertEqual(output_packet.originating_sales_order_line, self.orig_line)
        self.assertEqual(output_packet.originating_job_card, self.orig_jc)
        self.assertEqual(output_packet.originating_batch, self.orig_batch)

        # Rework lineage:
        self.assertEqual(output_packet.inspection, rework_op.reinspection)
        self.assertEqual(output_packet.inspection.batch.production, rework_op.rework_job_card)

    # =========================================================================
    # CANCELLATION AND MOVEMENTS (Tests 30-35)
    # =========================================================================

    def test_30_valid_pre_execution_cancellation_releases_stock(self):
        """30. Valid pre-execution cancellation restores source stock to IN_STOCK/UNRESERVED."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        rework_pkt = rework_op.source_packet

        cancelled = cancel_stock_rework_operation_service(
            rework_operation_id=rework_op.id,
            reason="Customer cancelled rework",
            user=self.user
        )
        self.assertEqual(cancelled.status, "CANCELLED")
        rework_pkt.refresh_from_db()
        self.assertEqual(rework_pkt.reservation_status, "UNRESERVED")
        self.assertEqual(rework_pkt.stock_entry.status, "IN_STOCK")

    def test_31_cancellation_after_execution_rejected(self):
        """31. Cancellation after batch stage execution has begun is rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        batch = rework_op.rework_job_card.batches.first()
        from production.models import BatchStage
        BatchStage.objects.create(batch=batch, stage_name="Turning", sequence=1, status="IN_PROGRESS")

        with self.assertRaises(ValidationError) as ctx:
            cancel_stock_rework_operation_service(
                rework_operation_id=rework_op.id,
                user=self.user
            )
        self.assertIn("batch stage(s) have already started", str(ctx.exception))

    def test_32_cancellation_after_process_loss_rejected(self):
        """32. Cancellation after process loss is rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        with self.assertRaises(ValidationError) as ctx:
            cancel_stock_rework_operation_service(
                rework_operation_id=rework_op.id,
                user=self.user
            )
        self.assertTrue("Process loss (5)" in str(ctx.exception) or "REINSPECTION_PENDING" in str(ctx.exception) or "status 'IN_PROGRESS'" in str(ctx.exception))

    def test_33_correct_movement_entries_created_exactly_once(self):
        """33. Movements SENT_TO_REWORK and REWORK_CONSUMED are created exactly once."""
        mvt_count_initial = FinishedStockMovement.objects.count()

        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        # Exactly one SENT_TO_REWORK
        self.assertEqual(FinishedStockMovement.objects.count(), mvt_count_initial + 1)
        mvt1 = FinishedStockMovement.objects.latest("id")
        self.assertEqual(mvt1.movement_type, "SENT_TO_REWORK")
        self.assertEqual(mvt1.quantity, 40)
        self.assertEqual(mvt1.packet, rework_op.source_packet)

        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=0, user=self.user)
        # No extra movement on process loss
        self.assertEqual(FinishedStockMovement.objects.count(), mvt_count_initial + 1)

        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=40,
            rejected_quantity=0,
            user=self.user
        )
        # Exactly one REWORK_CONSUMED added
        self.assertEqual(FinishedStockMovement.objects.count(), mvt_count_initial + 2)
        mvt2 = FinishedStockMovement.objects.latest("id")
        self.assertEqual(mvt2.movement_type, "REWORK_CONSUMED")
        self.assertEqual(mvt2.quantity, 40)
        self.assertEqual(mvt2.packet, rework_op.source_packet)

    def test_34_rework_never_creates_dispatched_movement(self):
        """34. Rework operation never creates a DISPATCHED FinishedStockMovement."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=0, user=self.user)
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=40,
            rejected_quantity=0,
            user=self.user
        )
        dispatched_mvts = FinishedStockMovement.objects.filter(
            reference_id=rework_op.id,
            movement_type="DISPATCHED"
        )
        self.assertEqual(dispatched_mvts.count(), 0)

    def test_35_rework_never_changes_source_packet_to_dispatched(self):
        """35. Rework operation never changes source packet status to DISPATCHED."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        rework_pkt = rework_op.source_packet
        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=5, user=self.user)
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=35,
            rejected_quantity=0,
            user=self.user
        )
        rework_pkt.refresh_from_db()
        self.assertNotEqual(rework_pkt.status, "DISPATCHED")
        self.assertEqual(rework_pkt.status, "AVAILABLE")

    # =========================================================================
    # REGRESSION AND API (Tests 36-39)
    # =========================================================================

    def test_36_phase_3b_scrap_resolver_remains_scrap_only(self):
        """36. Phase 3B rejection resolver strictly forbids MOVE_TO_STOCK."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(rework_operation_id=rework_op.id, loss_quantity=0, user=self.user)
        batch = rework_op.rework_job_card.batches.first()

        insp = Inspection.objects.create(
            batch=batch,
            accepted_quantity=35,
            rejected_quantity=5,
            is_reinspection=True,
            status="COMPLETED"
        )
        with self.assertRaises(ValidationError) as ctx:
            resolve_inspection_rejection(
                inspection_id=insp.id,
                action="MOVE_TO_STOCK",
                quantity=5,
                user=self.user
            )
        self.assertIn("MOVE_TO_STOCK is no longer permitted", str(ctx.exception))

    def test_37_phase_3c_stock_allocation_and_packing_remain_unchanged(self):
        """37. Allocation and packing from Steps 3-4 function normally alongside rework."""
        # 1. Allocate 40 units to dest_line
        allocated = allocate_stock_packet_to_order_service(
            packet_id=self.stock_packet.id,
            sales_order_line_id=self.dest_line.id,
            quantity=40,
            user=self.user
        )
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.allocated_stock_quantity, 40)

        # 2. Pack reserved stock
        packed = pack_reserved_stock_packet_service(
            packet_id=allocated.id,
            user=self.user
        )
        self.dest_line.refresh_from_db()
        self.assertEqual(self.dest_line.order_packed_quantity, 40)
        self.assertEqual(self.dest_line.allocated_stock_quantity, 0)
        self.assertEqual(packed.allocation_type, "ORDER")

    def test_38_phase_3d_shortage_recovery_remains_unchanged(self):
        """38. Rework Job Card does not interfere with shortage recovery flags."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        jc = rework_op.rework_job_card
        self.assertTrue(jc.is_rework)
        self.assertFalse(jc.is_shortage_recovery)

    def test_39_api_endpoints_end_to_end(self):
        """39. DRF API endpoints: create, record-loss, complete-qc, and lineage."""
        # 1. Create rework via API POST /api/stock-rework/
        r_create = self.client.post("/api/stock-rework/", {
            "source_packet_id": self.stock_packet.id,
            "input_quantity": 40,
            "reason": "API rework test",
        }, format="json")
        self.assertEqual(r_create.status_code, status.HTTP_201_CREATED)
        rework_id = r_create.data["id"]

        # 2. Record process loss via API POST /api/stock-rework/{id}/record-loss/
        r_loss = self.client.post(f"/api/stock-rework/{rework_id}/record-loss/", {
            "loss_quantity": 5,
            "reason": "API loss",
            "weight_kg": "0.850",
        }, format="json")
        self.assertEqual(r_loss.status_code, status.HTTP_200_OK)
        self.assertEqual(r_loss.data["loss_quantity"], 5)
        self.assertEqual(r_loss.data["output_quantity"], 35)

        # 3. Complete QC via API POST /api/stock-rework/{id}/complete-qc/
        r_qc = self.client.post(f"/api/stock-rework/{rework_id}/complete-qc/", {
            "accepted_quantity": 30,
            "rejected_quantity": 5,
            "remarks": "API QC done",
            "units_per_packet": 15,
        }, format="json")
        self.assertEqual(r_qc.status_code, status.HTTP_200_OK)
        self.assertEqual(r_qc.data["status"], "COMPLETED")

        # 4. Lineage via API GET /api/stock-rework/{id}/lineage/
        r_lin = self.client.get(f"/api/stock-rework/{rework_id}/lineage/")
        self.assertEqual(r_lin.status_code, status.HTTP_200_OK)
        self.assertIn("rework_operation", r_lin.data)
        self.assertIn("source_packet", r_lin.data)
        self.assertIn("rework_job_card", r_lin.data)
        self.assertIn("reinspection", r_lin.data)
        self.assertEqual(len(r_lin.data["output_packets"]), 2)  # 15 + 15 = 30
        self.assertEqual(len(r_lin.data["movements"]), 2)  # SENT_TO_REWORK + REWORK_CONSUMED


    def test_40_rework_does_not_inflate_destination_order_active_production_or_block_shortage_recovery(self):
        """40. Rework with destination line does not inflate active production or block shortage recovery."""
        from production.models import ProductionRequest, Production, ProductionBatch
        from packing.models import Inspection

        # Setup an order line with 100 units
        so = SalesOrder.objects.create(customer=self.customer, order_number="SO-TEST-40", order_date=timezone.now().date(), created_by=self.user)
        line = SalesOrderLine.objects.create(
            sales_order=so,
            product=self.product,
            quantity=100,
            agreed_fulfilment_quantity=100,
            unit_price=Decimal("10.00"),
            line_total=Decimal("1000.00"),
        )
        # Ordinary production: 100 requested, produce 80 accepted, 0 remaining active
        pr = ProductionRequest.objects.create(
            product=self.product,
            requested_quantity=100,
            sales_order_line=line,
            status="COMPLETED"
        )
        jc = Production.objects.create(
            production_request=pr,
            product=self.product,
            planned_quantity=100,
            status="PRODUCTION_COMPLETE",
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            planned_quantity=100,
            actual_quantity=100,
            status="INSPECTION_COMPLETE",
        )
        insp = Inspection.objects.create(
            batch=batch,
            accepted_quantity=80,
            rejected_quantity=20,
            status="COMPLETED",
        )
        # Verify genuine shortage of 20
        line.refresh_from_db()
        self.assertEqual(line.cumulative_accepted_quantity, 80)
        self.assertEqual(line.active_planned_production_quantity, 0)
        self.assertFalse(line.has_pending_production)
        self.assertEqual(line.commercial_shortage_quantity, 20)
        self.assertEqual(line.outstanding_unproduced_quantity, 20)

        # Now create a rework operation targeting this order line
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=20,
            destination_sales_order_line_id=line.id,
            user=self.user
        )

        # Verify destination line calculations are completely unaffected by internal rework
        line.refresh_from_db()
        self.assertEqual(line.active_planned_production_quantity, 0)
        self.assertFalse(line.has_pending_production)
        self.assertEqual(line.commercial_shortage_quantity, 20)
        self.assertEqual(line.outstanding_unproduced_quantity, 20)
        # Rework job card is marked rework, not ordinary production
        self.assertTrue(rework_op.rework_job_card.is_rework)
        self.assertIsNone(rework_op.rework_job_card.production_request.sales_order_line)

    def test_41_duplicate_process_loss_recording_is_rejected(self):
        """41. Recording process loss twice on the same rework operation is rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        self.assertEqual(rework_op.status, "INITIATED")

        # First recording succeeds
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        rework_op.refresh_from_db()
        self.assertEqual(rework_op.status, "REINSPECTION_PENDING")

        # Second recording must be rejected
        with self.assertRaises(ValidationError) as ctx:
            record_rework_process_loss_service(
                rework_operation_id=rework_op.id,
                loss_quantity=2,
                user=self.user
            )
        self.assertIn("REINSPECTION_PENDING", str(ctx.exception))

    def test_42_qc_completion_without_prior_process_loss_accounting_is_rejected(self):
        """42. Submitting QC completion without recording process loss first is rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        self.assertEqual(rework_op.status, "INITIATED")

        # Attempt to complete QC directly
        with self.assertRaises(ValidationError) as ctx:
            complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=40,
                rejected_quantity=0,
                user=self.user
            )
        self.assertIn("Process-loss accounting must be completed", str(ctx.exception))

    def test_43_duplicate_qc_completion_is_rejected(self):
        """43. Calling complete_rework_qc_and_generate_stock_service twice is rejected."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=30,
            rejected_quantity=5,
            user=self.user
        )
        rework_op.refresh_from_db()
        self.assertEqual(rework_op.status, "COMPLETED")

        # Attempting second completion must fail
        with self.assertRaises(ValidationError) as ctx:
            complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=30,
                rejected_quantity=5,
                user=self.user
            )
        self.assertIn("COMPLETED", str(ctx.exception))

    def test_44_output_packet_generation_with_destination_line_updates_allocated_stock_quantity_only(self):
        """44. Rework output targeting destination line increments allocated_stock_quantity only, preserving order_packed, fulfilled, and cumulative accepted."""
        initial_order_packed = self.dest_line.order_packed_quantity
        initial_fulfilled = self.dest_line.fulfilled_quantity
        initial_allocated = self.dest_line.allocated_stock_quantity
        initial_accepted = self.dest_line.cumulative_accepted_quantity

        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            destination_sales_order_line_id=self.dest_line.id,
            user=self.user
        )
        record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=4,
            user=self.user
        )
        complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=36,
            rejected_quantity=0,
            units_per_packet=36,
            user=self.user
        )

        self.dest_line.refresh_from_db()
        # allocated_stock_quantity is updated
        self.assertEqual(self.dest_line.allocated_stock_quantity, initial_allocated + 36)
        # order_packed_quantity is unchanged (NOT physically packed to order yet)
        self.assertEqual(self.dest_line.order_packed_quantity, initial_order_packed)
        # fulfilled_quantity is unchanged
        self.assertEqual(self.dest_line.fulfilled_quantity, initial_fulfilled)
        # cumulative_accepted_quantity on destination line is NOT inflated by internal rework inspection!
        self.assertEqual(self.dest_line.cumulative_accepted_quantity, initial_accepted)

    def test_45_stock_rework_operation_raw_delete_and_put_returns_405(self):
        """45. StockReworkOperationViewSet rejects raw DELETE and PUT with HTTP 405 Method Not Allowed."""
        rework_op = create_stock_rework_operation_service(
            packet_id=self.stock_packet.id,
            input_quantity=40,
            user=self.user
        )
        # Raw DELETE must be rejected with 405
        r_delete = self.client.delete(f"/api/stock-rework/{rework_op.id}/")
        self.assertEqual(r_delete.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # Raw PUT must be rejected with 405
        r_put = self.client.put(f"/api/stock-rework/{rework_op.id}/", data={}, format="json")
        self.assertEqual(r_put.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # Approved cancel action continues to work
        r_cancel = self.client.post(f"/api/stock-rework/{rework_op.id}/cancel/", data={"reason": "Cancelled via approved action"}, format="json")
        self.assertEqual(r_cancel.status_code, status.HTTP_200_OK)
        rework_op.refresh_from_db()
        self.assertEqual(rework_op.status, "CANCELLED")

