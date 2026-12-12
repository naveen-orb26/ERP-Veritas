import uuid
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sampling.models import DevelopmentSample
from sales.models import SalesOrder, SalesOrderLine
from sales.services import (
    evaluate_sales_order_line_reconciliation,
    approve_order_surplus_service,
    retain_order_surplus_as_stock_service,
    approve_order_line_shortage_waiver_service,
)
from production.models import ProductionRequest, Production, ProductionBatch, BatchStage
from production.services import (
    create_shortage_recovery_job_card_service,
)
from packing.models import (
    Inspection,
    Packet,
    ScrapLog,
    InspectionRejectionResolution,
)
from packing.serializers import InspectionCreateSerializer
from packing.services import (
    create_packet_service,
    resolve_inspection_rejection,
    complete_inspection_workflow,
    sync_packet_to_finished_stock,
    dispatch_packet_service,
    pack_reserved_stock_packet_service,
    split_packet_service,
)
from finished_stock.models import (
    FinishedStockPacket,
    FinishedStockMovement,
    StockReworkOperation,
)
from finished_stock.services import (
    allocate_stock_packet_to_order_service,
    create_stock_rework_operation_service,
    record_rework_process_loss_service,
    complete_rework_qc_and_generate_stock_service,
    cancel_stock_rework_operation_service,
    get_rework_lineage_service,
)
from dispatch.models import Dispatch, DispatchItem, DispatchPacket
from dispatch.services import (
    generate_invoice_for_dispatch_service,
    confirm_delivery_service,
)
from invoicing.models import SalesInvoice, SalesInvoiceItem


class BaseIntegrationTestCase(TestCase):
    """Shared fixtures and factories for Phase 3A-3E Integration Benchmark."""

    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.user = User.objects.create_user(
            email=f"e2e_operator_{uuid.uuid4().hex[:6]}@veritas.com",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        self.client.force_authenticate(user=self.user)

        self.customer = Customer.objects.create(
            customer_code=f"CUST-{uuid.uuid4().hex[:6]}",
            name="Apex Garments International",
            billing_address="Plot 44, Peenya Industrial Area, Bengaluru",
            shipping_address="Plot 44, Peenya Industrial Area, Bengaluru",
            state="Karnataka",
        )

        self.product = Product.objects.create(
            sr_number=f"SR-INT-{uuid.uuid4().hex[:6]}",
            product_name="Polyester 4-Hole Rim Pearl Button 24L",
            category="Button",
            size_or_variant="24L",
            color="Pearl White",
            base_unit="PCS",
            units_per_base_unit=1,
            default_units_per_packet=25,
        )

        self.sample = DevelopmentSample.objects.create(
            reference_code=f"SMP-INT-{uuid.uuid4().hex[:6]}",
            product_name=self.product.product_name,
            mid_code="BTN",
            customer=self.customer,
            status="APPROVED",
        )
        self.product.development_sample = self.sample
        self.product.save(update_fields=["development_sample"])

    def create_order_and_line(self, ordered_quantity=1000, unit_price="2.50", customer=None):
        target_customer = customer or self.customer
        uid = uuid.uuid4().hex[:6]
        order = SalesOrder.objects.create(
            order_number=f"SO-INT-{uid}",
            customer=target_customer,
            order_date=timezone.localdate(),
            status="CONFIRMED",
            created_by=self.user,
        )
        line = SalesOrderLine.objects.create(
            sales_order=order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=ordered_quantity,
            agreed_fulfilment_quantity=ordered_quantity,
            unit_price=Decimal(unit_price),
            line_total=Decimal(unit_price) * ordered_quantity,
        )
        return order, line

    def execute_batch_stages_to_completion(self, batch):
        """Advances all stages of a batch sequentially until PRODUCTION_COMPLETE."""
        batch.create_default_stages()
        stages = list(batch.stages.order_by("sequence"))
        for st in stages:
            st.status = "IN_PROGRESS"
            st.started_at = timezone.now()
            st.save(update_fields=["status", "started_at"])

            st.status = "COMPLETED"
            st.completed_at = timezone.now()
            st.save(update_fields=["status", "completed_at"])

        batch.status = "PRODUCTION_COMPLETE"
        batch.end_time = timezone.now()
        batch.save(update_fields=["status", "end_time"])


# ==============================================================================
# MAIN SCENARIO A: Complete Order-to-Delivery Lifecycle
# ==============================================================================

class Phase3A3EMainScenarioATests(BaseIntegrationTestCase):
    """
    Main Scenario A:
    Step 1: Customer Order & SalesOrderLine
    Step 2: ProductionRequest, Job Card, Batch & Stage execution
    Step 3: Quality Inspection (Accepted + Rejected) & Phase 3B SCRAP-only resolution
    Step 4: Surplus Reconciliation & Option B (Retain Surplus as Finished Stock)
    Step 5: Stock Allocation to Second Order (STOCK/RESERVED & movement tracking)
    Step 6: Physical Packing of Reserved Stock (full and partial split conservation)
    Step 7: Dispatch (PREPARED gating, DISPATCHED transition, stock consumption)
    Step 8: Sales Invoice generation (dispatched quantity basis, idempotency)
    Step 9: Customer Delivery Confirmation (metadata recorded, invoices unchanged)
    """

    def test_01_complete_order_to_delivery_lifecycle_with_surplus_and_allocation(self):
        # ----------------------------------------------------------------------
        # STEP 1: Create Customer Order & Sales Order Line
        # ----------------------------------------------------------------------
        order_1, line_1 = self.create_order_and_line(ordered_quantity=1000, unit_price="2.50")
        self.assertEqual(line_1.quantity, 1000)
        self.assertEqual(line_1.effective_fulfilment_target, 1000)
        self.assertEqual(line_1.dispatched_quantity, 0)
        self.assertEqual(line_1.fulfilled_quantity, 0)

        # ----------------------------------------------------------------------
        # STEP 2: Create Production Request, Job Card, Batch & Stages
        # ----------------------------------------------------------------------
        pr_1 = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line_1,
            product=self.product,
            requested_quantity=1000,
            status="PENDING",
        )
        jc_1 = Production.objects.create(
            production_request=pr_1,
            product=self.product,
            planned_quantity=1000,
            status="IN_PROGRESS",
            created_by=self.user,
        )
        batch_1 = ProductionBatch.objects.create(
            production=jc_1,
            batch_number=f"BAT-INT-A1-{uuid.uuid4().hex[:6]}",
            planned_quantity=1000,
            status="PLANNED",
        )
        self.execute_batch_stages_to_completion(batch_1)
        batch_1.refresh_from_db()
        self.assertEqual(batch_1.status, "PRODUCTION_COMPLETE")
        self.assertEqual(batch_1.stage_progress["completed"], 4)

        # ----------------------------------------------------------------------
        # STEP 3: Complete Inspection via Serializer & Resolve Rejection to SCRAP
        # ----------------------------------------------------------------------
        # Inspector accepts 1150 (surplus overrun) and rejects 50 (pinhole defects)
        # Total inspected output = 1200
        serializer_data = {
            "batch": batch_1.id,
            "accepted_quantity": 1150,
            "rejected_quantity": 50,
            "remarks": "E2E inspection with genuine manufacturing surplus and scrap",
        }
        serializer = InspectionCreateSerializer(data=serializer_data, context={"request": type("Req", (), {"user": self.user})()})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        inspection_1 = serializer.save()

        self.assertEqual(inspection_1.total_inspected, 1200)
        self.assertEqual(inspection_1.accepted_quantity, 1150)
        self.assertEqual(inspection_1.rejected_quantity, 50)
        self.assertEqual(inspection_1.rejected_resolution, "PENDING_DECISION")
        self.assertEqual(inspection_1.remaining_rejected_quantity, 50)

        # Resolve rejected 50 units via Phase 3B SCRAP-only resolution
        res = resolve_inspection_rejection(
            inspection_id=inspection_1.id,
            action="SCRAP",
            quantity=50,
            reason="Pinhole porosity",
            remarks="Scrapped per QC audit",
            user=self.user,
            weight_kg=Decimal("1.250"),
        )
        inspection_1.refresh_from_db()
        self.assertEqual(inspection_1.rejected_resolution, "SCRAPPED")
        self.assertEqual(inspection_1.remaining_rejected_quantity, 0)
        self.assertIsNotNone(res.scrap_log)
        self.assertEqual(res.scrap_log.quantity, 50)
        self.assertEqual(res.scrap_log.product, self.product)
        self.assertEqual(res.scrap_log.job_card, jc_1)
        self.assertEqual(res.scrap_log.batch, batch_1)
        self.assertEqual(res.scrap_log.weight_kg, Decimal("1.250"))

        # Strict integrity: zero finished stock packets created from rejected units
        self.assertEqual(FinishedStockPacket.objects.filter(packet__inspection=inspection_1).count(), 0)

        # ----------------------------------------------------------------------
        # STEP 4: Surplus Reconciliation & Option B (Retain Surplus as Finished Stock)
        # ----------------------------------------------------------------------
        line_1.refresh_from_db()
        self.assertEqual(line_1.cumulative_accepted_quantity, 1150)
        self.assertFalse(line_1.has_pending_production)
        self.assertEqual(line_1.commercial_surplus_quantity, 150)
        self.assertEqual(line_1.unresolved_surplus_quantity, 150)
        self.assertEqual(line_1.fulfilment_status, "SURPLUS_PENDING_DECISION")

        # Pack the unambiguous 1,000 units as ORDER packets (40 packets of 25)
        order_packets_created = []
        for _ in range(40):
            pkt = create_packet_service(
                inspection=inspection_1,
                units_in_packet=25,
                allocation_type="ORDER",
                sales_order_line=line_1,
            )
            order_packets_created.append(pkt)

        inspection_1.refresh_from_db()
        line_1.refresh_from_db()
        self.assertEqual(inspection_1.accepted_packed_quantity, 1000)
        self.assertEqual(inspection_1.remaining_to_pack, 150)
        self.assertEqual(line_1.order_packed_quantity, 1000)

        # Firewall check: Packet.clean() forbids packing surplus units as ORDER packets without approval
        with self.assertRaises(ValidationError) as ctx:
            dummy_pkt = Packet(
                packet_number=f"PKT-INV-{uuid.uuid4().hex[:6]}",
                packet_sequence=99,
                inspection=inspection_1,
                units_in_packet=25,
                allocation_type="ORDER",
                sales_order_line=line_1,
            )
            dummy_pkt.full_clean()
        self.assertIn("Any excess production requires customer commercial approval", str(ctx.exception))

        # Execute Option B: Retain commercial excess as finished stock
        updated_line_1, stock_packets = retain_order_surplus_as_stock_service(
            sales_order_line_id=line_1.id,
            user=self.user,
            approval_reason="Customer strictly accepted contracted 1000 units; excess 150 retained as stock",
            units_per_packet=25,
        )
        self.assertEqual(len(stock_packets), 6)  # 150 / 25 = 6 stock packets
        self.assertEqual(updated_line_1.quantity, 1000)  # Immutable original quantity
        self.assertEqual(updated_line_1.agreed_fulfilment_quantity, 1000)
        self.assertEqual(updated_line_1.fulfilment_status, "SURPLUS_RETAINED_AS_STOCK")
        self.assertEqual(updated_line_1.unresolved_surplus_quantity, 0)

        # Verify stock packet provenance
        for sp in stock_packets:
            self.assertEqual(sp.allocation_type, "STOCK")
            self.assertEqual(sp.reservation_status, "UNRESERVED")
            self.assertEqual(sp.quality_grade, "FIRST_QUALITY")
            self.assertEqual(sp.originating_sales_order_line, line_1)
            self.assertEqual(sp.originating_job_card, jc_1)
            self.assertEqual(sp.originating_batch, batch_1)
            self.assertEqual(sp.inspection, inspection_1)
            self.assertIsNone(sp.sales_order_line)
            # Verify 1:1 FinishedStockPacket synchronization
            fsp = FinishedStockPacket.objects.get(packet=sp)
            self.assertEqual(fsp.status, "IN_STOCK")

        # Duplicate surplus retention is blocked
        with self.assertRaises((ValidationError, DRFValidationError)):
            retain_order_surplus_as_stock_service(
                sales_order_line_id=line_1.id,
                user=self.user,
                approval_reason="Duplicate attempt",
            )

        # ----------------------------------------------------------------------
        # STEP 5: Allocate Finished Stock to a Second Order
        # ----------------------------------------------------------------------
        customer_2 = Customer.objects.create(
            customer_code=f"CUST-B-{uuid.uuid4().hex[:6]}",
            name="Beacon Tailoring Corp",
        )
        order_2, line_2 = self.create_order_and_line(ordered_quantity=100, unit_price="2.60", customer=customer_2)

        # Allocate 4 stock packets (100 units) from Order 1 surplus to Order 2
        allocated_packets = []
        for i in range(4):
            sp = stock_packets[i]
            allocated_pkt = allocate_stock_packet_to_order_service(
                packet_id=sp.id,
                sales_order_line_id=line_2.id,
                quantity=25,
                user=self.user,
                reason="Allocated from surplus stock",
            )
            allocated_packets.append(allocated_pkt)

        line_2.refresh_from_db()
        self.assertEqual(line_2.allocated_stock_quantity, 100)
        # Crucial integrity: allocation is NOT packing, NOT dispatch, NOT fulfilment
        self.assertEqual(line_2.order_packed_quantity, 0)
        self.assertEqual(line_2.dispatched_quantity, 0)
        self.assertEqual(line_2.fulfilled_quantity, 0)

        for ap in allocated_packets:
            ap.refresh_from_db()
            self.assertEqual(ap.allocation_type, "STOCK")
            self.assertEqual(ap.reservation_status, "RESERVED")
            self.assertEqual(ap.sales_order_line, line_2)
            # Originating provenance strictly preserved
            self.assertEqual(ap.originating_sales_order_line, line_1)
            self.assertEqual(ap.originating_job_card, jc_1)
            fsp = FinishedStockPacket.objects.get(packet=ap)
            self.assertEqual(fsp.status, "RESERVED")

        # Verify ALLOCATED_TO_ORDER movements logged
        movements = FinishedStockMovement.objects.filter(
            packet__in=allocated_packets,
            movement_type="ALLOCATED_TO_ORDER"
        )
        self.assertEqual(movements.count(), 4)

        # ----------------------------------------------------------------------
        # STEP 6: Physically Pack Reserved Stock (Full and Partial Split)
        # ----------------------------------------------------------------------
        # 6a. Full packet packing (packet 0: 25 units)
        packed_full = pack_reserved_stock_packet_service(
            packet_id=allocated_packets[0].id,
            sales_order_line_id=line_2.id,
            quantity=25,
            user=self.user,
            reason="Physical packing of reserved stock",
        )
        packed_full.refresh_from_db()
        self.assertEqual(packed_full.allocation_type, "ORDER")
        self.assertEqual(packed_full.reservation_status, "RESERVED")
        self.assertEqual(packed_full.sales_order_line, line_2)
        fsp_full = FinishedStockPacket.objects.get(packet=packed_full)
        self.assertEqual(fsp_full.status, "RESERVED")

        # 6b. Partial packet packing (packet 1: pack 15 units out of 25)
        packed_partial = pack_reserved_stock_packet_service(
            packet_id=allocated_packets[1].id,
            sales_order_line_id=line_2.id,
            quantity=15,
            user=self.user,
            reason="Partial packing of reserved stock",
        )
        packed_partial.refresh_from_db()
        self.assertEqual(packed_partial.units_in_packet, 15)
        self.assertEqual(packed_partial.allocation_type, "ORDER")
        self.assertEqual(packed_partial.reservation_status, "RESERVED")

        # Original parent retained remainder (10 units)
        allocated_packets[1].refresh_from_db()
        self.assertEqual(allocated_packets[1].units_in_packet, 10)
        self.assertEqual(allocated_packets[1].allocation_type, "STOCK")
        self.assertEqual(allocated_packets[1].reservation_status, "RESERVED")

        # Quantity conservation: 15 + 10 = 25
        self.assertEqual(packed_partial.units_in_packet + allocated_packets[1].units_in_packet, 25)

        line_2.refresh_from_db()
        # Total physically packed so far = 25 + 15 = 40
        self.assertEqual(line_2.order_packed_quantity, 40)
        # Order 2 is NOT marked fulfilled merely because it is packed
        self.assertEqual(line_2.dispatched_quantity, 0)
        self.assertEqual(line_2.fulfilled_quantity, 0)
        self.assertNotEqual(line_2.fulfilment_status, "FULFILLED")

        # Verify STOCK_OUT movements recorded
        stock_out_movs = FinishedStockMovement.objects.filter(
            packet__in=[packed_full, packed_partial],
            movement_type="STOCK_OUT"
        )
        self.assertEqual(stock_out_movs.count(), 2)

        # ----------------------------------------------------------------------
        # STEP 7: Dispatch (PREPARED gating, DISPATCHED transition)
        # ----------------------------------------------------------------------
        # Create PREPARED Dispatch for Order 1 (1000 units)
        dsp_1 = Dispatch.objects.create(
            sales_order=order_1,
            status="PREPARED",
            transporter="Veritas Cargo Fleet",
            awb_number="AWB-VRT-001",
        )
        item_1 = DispatchItem.objects.create(
            dispatch=dsp_1,
            sales_order_line=line_1,
            dispatched_quantity=1000,
        )

        line_1.refresh_from_db()
        # While PREPARED: dispatched_quantity remains 0, fulfilled remains 0, invoice blocked
        self.assertEqual(line_1.dispatched_quantity, 0)
        self.assertEqual(line_1.fulfilled_quantity, 0)
        self.assertFalse(dsp_1.is_eligible_for_invoice)

        with self.assertRaises(ValidationError) as ctx:
            generate_invoice_for_dispatch_service(dsp_1.id)
        self.assertIn("Goods must be DISPATCHED before an invoice can be generated", str(ctx.exception))

        # Transition to DISPATCHED
        dsp_1.status = "DISPATCHED"
        dsp_1.save()

        line_1.refresh_from_db()
        order_1.refresh_from_db()
        self.assertEqual(line_1.dispatched_quantity, 1000)
        self.assertEqual(line_1.fulfilled_quantity, 1000)
        self.assertEqual(line_1.fulfilment_status, "FULFILLED")
        self.assertEqual(order_1.status, "DISPATCHED")

        # Finished stock consumed
        for pkt in order_packets_created:
            pkt.refresh_from_db()
            self.assertEqual(pkt.status, "DISPATCHED")
            fsp = FinishedStockPacket.objects.get(packet=pkt)
            self.assertEqual(fsp.status, "CONSUMED")

        # Anti-duplication: no packet can be dispatched twice
        with self.assertRaises(ValidationError):
            dispatch_packet_service(order_packets_created[0], item_1)

        # ----------------------------------------------------------------------
        # STEP 8: Sales Invoice Generation
        # ----------------------------------------------------------------------
        self.assertTrue(dsp_1.is_eligible_for_invoice)
        invoice = generate_invoice_for_dispatch_service(dsp_1.id, remarks="E2E Lifecycle Final Invoice")

        self.assertIsNotNone(invoice)
        self.assertEqual(invoice.dispatch, dsp_1)
        self.assertEqual(invoice.sales_order, order_1)
        self.assertEqual(invoice.customer, self.customer)
        self.assertEqual(invoice.total_amount, Decimal("2500.00"))  # 1000 * 2.50

        invoice_items = list(invoice.items.all())
        self.assertEqual(len(invoice_items), 1)
        self.assertEqual(invoice_items[0].quantity, 1000)
        self.assertEqual(invoice_items[0].rate, Decimal("2.50"))
        self.assertEqual(invoice_items[0].amount, Decimal("2500.00"))

        # Idempotency / over-invoicing block: second invoice attempt rejected
        with self.assertRaises(ValidationError) as ctx:
            generate_invoice_for_dispatch_service(dsp_1.id)
        self.assertIn("Zero uninvoiced quantities remain", str(ctx.exception))

        # ----------------------------------------------------------------------
        # STEP 9: Customer Delivery Confirmation
        # ----------------------------------------------------------------------
        delivered_date = timezone.localdate()
        confirmed_dsp = confirm_delivery_service(
            dispatch_id=dsp_1.id,
            delivered_date=delivered_date,
            delivery_proof_ref="POD-APEX-9988",
            notes="Signed by receiving warehouse manager",
        )
        confirmed_dsp.refresh_from_db()
        self.assertEqual(confirmed_dsp.status, "DELIVERED")
        self.assertEqual(confirmed_dsp.delivered_date, delivered_date)
        self.assertEqual(confirmed_dsp.delivery_proof_ref, "POD-APEX-9988")
        self.assertEqual(confirmed_dsp.delivery_notes, "Signed by receiving warehouse manager")

        # Invoices unchanged and not duplicated
        self.assertEqual(SalesInvoice.objects.filter(dispatch=dsp_1).count(), 1)
        self.assertEqual(SalesInvoiceItem.objects.filter(invoice=invoice).count(), 1)

        # Order fulfilment remains based on dispatch, not delivery confirmation
        line_1.refresh_from_db()
        self.assertEqual(line_1.fulfilled_quantity, 1000)
        self.assertEqual(line_1.fulfilment_status, "FULFILLED")

    def test_08_allocated_surplus_stock_completes_destination_order_delivery_lifecycle(self):
        """
        Gap A Verification:
        1. Retain finished stock from an original Sales Order surplus (Option B).
        2. Create second Sales Order (Customer B, Line B).
        3. Allocate retained stock to Line B.
        4. Execute physical packing transition (pack_reserved_stock_packet_service) including at least one partial split.
        5. Create Dispatch for Order B (PREPARED state).
        6. Verify Dispatch gating:
           - Line B dispatched_quantity is 0.
           - Line B fulfilled_quantity is 0.
           - Invoice generation is blocked while PREPARED.
        7. Transition Order B dispatch to DISPATCHED.
        8. Verify:
           - Line B dispatched_quantity increases to dispatched amount.
           - Line B fulfilled_quantity updates correctly.
           - Line B fulfilment_status reflects fulfillment.
           - Order B status updates to DISPATCHED.
           - Originating Sales Order and line are unaffected.
        9. Generate Sales Invoice for Order B dispatch:
           - Invoice linked to Dispatch B and Order B.
           - Item quantity and line rate match Order B.
           - Invoice amounts are calculated correctly.
        10. Confirm delivery for Dispatch B:
            - Status reaches DELIVERED.
            - Delivered date and proof reference are recorded.
            - Delivery confirmation does NOT alter or duplicate invoices.
        11. Verify final stock state:
            - Dispatched packets marked DISPATCHED.
            - FinishedStockPacket status marked CONSUMED.
            - Remaining retained packets remain available or allocated as expected.
        """
        # 1. Create original Sales Order 1 and Line 1 (1000 units, rate 2.50)
        order_1, line_1 = self.create_order_and_line(ordered_quantity=1000, unit_price="2.50")
        pr_1 = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line_1,
            product=self.product,
            requested_quantity=1000,
        )
        jc_1 = Production.objects.create(
            production_request=pr_1,
            product=self.product,
            planned_quantity=1000,
            status="IN_PROGRESS",
            created_by=self.user,
        )
        batch_1 = ProductionBatch.objects.create(
            production=jc_1,
            batch_number=f"BAT-GAP-A1-{uuid.uuid4().hex[:6]}",
            planned_quantity=1000,
            status="PLANNED",
        )
        self.execute_batch_stages_to_completion(batch_1)

        # Inspect with surplus: 1100 accepted, 0 rejected
        insp_1 = Inspection.objects.create(batch=batch_1, accepted_quantity=1100, rejected_quantity=0, status="COMPLETED")
        complete_inspection_workflow(insp_1)

        # Pack 1000 units for Order 1 (40 packets of 25)
        for _ in range(40):
            create_packet_service(
                inspection=insp_1,
                units_in_packet=25,
                allocation_type="ORDER",
                sales_order_line=line_1,
            )

        # Retain 100 units surplus as finished stock (Option B) -> 4 stock packets of 25
        _, stock_packets = retain_order_surplus_as_stock_service(
            sales_order_line_id=line_1.id,
            user=self.user,
            approval_reason="Retain 100 units surplus as finished stock",
            units_per_packet=25,
        )
        self.assertEqual(len(stock_packets), 4)

        # 2. Create second Sales Order 2 (Customer 2, 60 units @ 3.00)
        cust_2 = Customer.objects.create(
            customer_code=f"CUST-G2-{uuid.uuid4().hex[:6]}",
            name="Destination Brand Ltd",
            billing_address="12 Silk Route, Surat",
            shipping_address="12 Silk Route, Surat",
            state="Gujarat",
        )
        order_2, line_2 = self.create_order_and_line(
            ordered_quantity=60,
            unit_price="3.00",
            customer=cust_2,
        )

        # 3. Allocate finished stock from Order 1 surplus to Order 2:
        # Allocate full packet 0 (25 units)
        alloc_0 = allocate_stock_packet_to_order_service(
            packet_id=stock_packets[0].id,
            sales_order_line_id=line_2.id,
            quantity=25,
            user=self.user,
            reason="Allocating surplus stock packet 0",
        )
        # Allocate full packet 1 (25 units)
        alloc_1 = allocate_stock_packet_to_order_service(
            packet_id=stock_packets[1].id,
            sales_order_line_id=line_2.id,
            quantity=25,
            user=self.user,
            reason="Allocating surplus stock packet 1",
        )
        # Allocate partial packet 2 (10 units out of 25; leaves 15 units unreserved)
        alloc_2 = allocate_stock_packet_to_order_service(
            packet_id=stock_packets[2].id,
            sales_order_line_id=line_2.id,
            quantity=10,
            user=self.user,
            reason="Allocating 10 units from surplus stock packet 2",
        )

        # Verify provenance & reservation state
        for ap in [alloc_0, alloc_1, alloc_2]:
            ap.refresh_from_db()
            self.assertEqual(ap.originating_sales_order_line, line_1)
            self.assertEqual(ap.originating_job_card, jc_1)
            self.assertEqual(ap.sales_order_line, line_2)
            self.assertEqual(ap.reservation_status, "RESERVED")
            self.assertEqual(ap.allocation_type, "STOCK")
            fsp = FinishedStockPacket.objects.get(packet=ap)
            self.assertEqual(fsp.status, "RESERVED")

        line_2.refresh_from_db()
        self.assertEqual(line_2.allocated_stock_quantity, 60)
        self.assertEqual(line_2.order_packed_quantity, 0)
        self.assertEqual(line_2.dispatched_quantity, 0)
        self.assertEqual(line_2.fulfilled_quantity, 0)

        # 4. Physically pack reserved stock including at least one partial split
        # 4a. Pack alloc_0 (full 25 units)
        packed_0 = pack_reserved_stock_packet_service(
            packet_id=alloc_0.id,
            sales_order_line_id=line_2.id,
            quantity=25,
            user=self.user,
            reason="Physical packing of reserved stock 0",
        )
        # 4b. Pack alloc_1 (partial split: 15 units packed, 10 units retained as RESERVED stock)
        packed_1 = pack_reserved_stock_packet_service(
            packet_id=alloc_1.id,
            sales_order_line_id=line_2.id,
            quantity=15,
            user=self.user,
            reason="Partial packing of reserved stock 1",
        )
        # 4c. Pack alloc_2 (full 10 units)
        packed_2 = pack_reserved_stock_packet_service(
            packet_id=alloc_2.id,
            sales_order_line_id=line_2.id,
            quantity=10,
            user=self.user,
            reason="Physical packing of reserved stock 2",
        )

        line_2.refresh_from_db()
        self.assertEqual(line_2.order_packed_quantity, 50)  # 25 + 15 + 10
        self.assertEqual(line_2.allocated_stock_quantity, 10)  # remainder in alloc_1
        self.assertEqual(line_2.dispatched_quantity, 0)
        self.assertEqual(line_2.fulfilled_quantity, 0)

        # 4d. Pack the remaining 10 units from alloc_1
        packed_3 = pack_reserved_stock_packet_service(
            packet_id=alloc_1.id,
            sales_order_line_id=line_2.id,
            quantity=10,
            user=self.user,
            reason="Packing remaining 10 units of reserved stock 1",
        )

        line_2.refresh_from_db()
        self.assertEqual(line_2.order_packed_quantity, 60)
        self.assertEqual(line_2.allocated_stock_quantity, 0)
        self.assertEqual(line_2.fulfilment_status, "PACKING_COMPLETE")

        # 5. Create Dispatch for Order 2 (PREPARED state)
        dsp_2 = Dispatch.objects.create(
            sales_order=order_2,
            status="PREPARED",
            transporter="Express Line",
            awb_number="AWB-DEST-001",
        )
        item_2 = DispatchItem.objects.create(
            dispatch=dsp_2,
            sales_order_line=line_2,
            dispatched_quantity=60,
        )

        # 6. Verify Dispatch gating while PREPARED
        line_2.refresh_from_db()
        self.assertEqual(line_2.dispatched_quantity, 0)
        self.assertEqual(line_2.fulfilled_quantity, 0)
        self.assertFalse(dsp_2.is_eligible_for_invoice)

        with self.assertRaises(ValidationError) as ctx:
            generate_invoice_for_dispatch_service(dsp_2.id)
        self.assertIn("Goods must be DISPATCHED before an invoice can be generated", str(ctx.exception))

        # 7. Transition destination dispatch to DISPATCHED
        dsp_2.status = "DISPATCHED"
        dsp_2.save()

        # 8. Verify post-dispatch metrics on Order 2 and line isolation on Order 1
        line_2.refresh_from_db()
        order_2.refresh_from_db()
        self.assertEqual(line_2.dispatched_quantity, 60)
        self.assertEqual(line_2.fulfilled_quantity, 60)
        self.assertEqual(line_2.fulfilment_status, "FULFILLED")
        self.assertEqual(order_2.status, "DISPATCHED")

        line_1.refresh_from_db()
        order_1.refresh_from_db()
        self.assertEqual(line_1.dispatched_quantity, 0)
        self.assertEqual(line_1.fulfilled_quantity, 0)

        # 9. Generate Sales Invoice for Order 2
        self.assertTrue(dsp_2.is_eligible_for_invoice)
        inv_2 = generate_invoice_for_dispatch_service(dsp_2.id, remarks="Destination Order Final Invoice")
        self.assertIsNotNone(inv_2)
        self.assertEqual(inv_2.dispatch, dsp_2)
        self.assertEqual(inv_2.sales_order, order_2)
        self.assertEqual(inv_2.customer, cust_2)
        self.assertEqual(inv_2.total_amount, Decimal("180.00"))  # 60 * 3.00

        inv_items = list(inv_2.items.all())
        self.assertEqual(len(inv_items), 1)
        self.assertEqual(inv_items[0].quantity, 60)
        self.assertEqual(inv_items[0].rate, Decimal("3.00"))
        self.assertEqual(inv_items[0].amount, Decimal("180.00"))

        # 10. Confirm delivery for Dispatch 2
        delivered_date = timezone.localdate()
        confirmed_dsp_2 = confirm_delivery_service(
            dispatch_id=dsp_2.id,
            delivered_date=delivered_date,
            delivery_proof_ref="POD-DEST-001",
            notes="Signed by destination warehouse supervisor",
        )
        confirmed_dsp_2.refresh_from_db()
        self.assertEqual(confirmed_dsp_2.status, "DELIVERED")
        self.assertEqual(confirmed_dsp_2.delivered_date, delivered_date)
        self.assertEqual(confirmed_dsp_2.delivery_proof_ref, "POD-DEST-001")

        # Invoices unchanged and not duplicated
        self.assertEqual(SalesInvoice.objects.filter(dispatch=dsp_2).count(), 1)
        self.assertEqual(SalesInvoiceItem.objects.filter(invoice=inv_2).count(), 1)

        # 11. Verify final stock state
        for p in [packed_0, packed_1, packed_2, packed_3]:
            p.refresh_from_db()
            self.assertEqual(p.status, "DISPATCHED")
            fsp = FinishedStockPacket.objects.get(packet=p)
            self.assertEqual(fsp.status, "CONSUMED")

        # Untouched packet 3 remains IN_STOCK and UNRESERVED
        stock_packets[3].refresh_from_db()
        self.assertEqual(stock_packets[3].units_in_packet, 25)
        self.assertEqual(stock_packets[3].reservation_status, "UNRESERVED")
        fsp_3 = FinishedStockPacket.objects.get(packet=stock_packets[3])
        self.assertEqual(fsp_3.status, "IN_STOCK")

        # Retained remainder from packet 2 (15 units) remains IN_STOCK and UNRESERVED
        stock_packets[2].refresh_from_db()
        self.assertEqual(stock_packets[2].units_in_packet, 15)
        self.assertEqual(stock_packets[2].reservation_status, "UNRESERVED")
        fsp_2 = FinishedStockPacket.objects.get(packet=stock_packets[2])
        self.assertEqual(fsp_2.status, "IN_STOCK")


# ==============================================================================
# MAIN SCENARIO B: Shortage Recovery
# ==============================================================================

class Phase3A3EMainScenarioBTests(BaseIntegrationTestCase):
    """
    Main Scenario B:
    1. Inspection API accepts genuine yield shortfall (850 accepted, 0 rejected on 1000 plan).
    2. Zero synthetic rejection created.
    3. Original ordered quantity remains immutable.
    4. Commercial shortage calculated correctly (150 units).
    5. Shortage recovery Job Card created through approved service.
    6. Recovery Job Card links to original SalesOrderLine and parent Job Card.
    7. Duplicate active recovery Job Cards strictly blocked.
    8. Rework ProductionRequests do not affect shortage calculations.
    9. Approved shortage waiver reduces effective target without modifying original ordered quantity.
    10. Subsequent accepted production correctly reconciles outstanding quantity.
    """

    def test_02_shortage_recovery_lifecycle_and_reconciliation(self):
        order, line = self.create_order_and_line(ordered_quantity=1000, unit_price="3.00")
        pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line,
            product=self.product,
            requested_quantity=1000,
        )
        jc = Production.objects.create(
            production_request=pr,
            product=self.product,
            planned_quantity=1000,
            status="IN_PROGRESS",
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            batch_number=f"BAT-INT-B1-{uuid.uuid4().hex[:6]}",
            planned_quantity=1000,
            status="PLANNED",
        )
        self.execute_batch_stages_to_completion(batch)

        # 1 & 2. Inspection accepts genuine yield shortfall (850 accepted, 0 rejected)
        serializer_data = {
            "batch": batch.id,
            "accepted_quantity": 850,
            "rejected_quantity": 0,
            "remarks": "Yield shortfall: 850 usable units out of 1000 planned",
        }
        serializer = InspectionCreateSerializer(data=serializer_data, context={"request": type("Req", (), {"user": self.user})()})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        inspection = serializer.save()

        self.assertEqual(inspection.accepted_quantity, 850)
        self.assertEqual(inspection.rejected_quantity, 0)

        # 3 & 4. Line commercial shortage calculated accurately
        line.refresh_from_db()
        self.assertEqual(line.quantity, 1000)  # Immutable original quantity
        self.assertEqual(line.cumulative_accepted_quantity, 850)
        self.assertFalse(line.has_pending_production)
        self.assertEqual(line.commercial_shortage_quantity, 150)
        self.assertEqual(line.outstanding_unproduced_quantity, 150)
        self.assertEqual(line.fulfilment_status, "SHORTAGE_PENDING_APPROVAL")

        # 8. Rework isolation test: internal rework PR must NOT affect shortage calculations!
        rework_pr = ProductionRequest.objects.create(
            source_type="REWORK",
            sales_order_line=None,
            product=self.product,
            requested_quantity=50,
        )
        rework_jc = Production.objects.create(
            production_request=rework_pr,
            product=self.product,
            planned_quantity=50,
            status="IN_PROGRESS",
            is_rework=True,
            created_by=self.user,
        )
        line.refresh_from_db()
        self.assertEqual(line.commercial_shortage_quantity, 150)
        self.assertEqual(line.outstanding_unproduced_quantity, 150)
        self.assertFalse(line.has_pending_production)

        # 5 & 6. Shortage recovery Job Card creation
        recovery_jc = create_shortage_recovery_job_card_service(
            sales_order_line_id=line.id,
            user=self.user,
            planned_quantity=150,
            parent_job_card_id=jc.id,
            remarks="Phase 3D shortage recovery for 150 yield shortfall",
        )
        self.assertIsNotNone(recovery_jc)
        self.assertTrue(recovery_jc.is_shortage_recovery)
        self.assertEqual(recovery_jc.parent_job_card, jc)
        self.assertEqual(recovery_jc.planned_quantity, 150)
        self.assertEqual(recovery_jc.production_request.sales_order_line, line)

        line.refresh_from_db()
        self.assertTrue(line.has_pending_production)
        self.assertEqual(line.fulfilment_status, "PARTIALLY_PRODUCED")

        # 7. Anti-duplication: duplicate recovery Job Cards blocked
        with self.assertRaises((ValidationError, DRFValidationError)) as ctx:
            create_shortage_recovery_job_card_service(
                sales_order_line_id=line.id,
                user=self.user,
                planned_quantity=150,
            )
        self.assertIn("active production batches remain in progress", str(ctx.exception))

        # 10. Execute recovery batch and reconcile
        recovery_batch = ProductionBatch.objects.create(
            production=recovery_jc,
            batch_number=f"BAT-REC-B2-{uuid.uuid4().hex[:6]}",
            planned_quantity=150,
            status="PLANNED",
        )
        self.execute_batch_stages_to_completion(recovery_batch)

        rec_serializer = InspectionCreateSerializer(
            data={"batch": recovery_batch.id, "accepted_quantity": 150, "rejected_quantity": 0},
            context={"request": type("Req", (), {"user": self.user})()}
        )
        self.assertTrue(rec_serializer.is_valid(), rec_serializer.errors)
        rec_inspection = rec_serializer.save()

        line.refresh_from_db()
        self.assertEqual(line.cumulative_accepted_quantity, 1000)  # 850 + 150 = 1000
        self.assertFalse(line.has_pending_production)
        self.assertEqual(line.commercial_shortage_quantity, 0)
        self.assertEqual(line.unresolved_surplus_quantity, 0)
        self.assertEqual(line.fulfilment_status, "INSPECTION_COMPLETE")

    def test_02b_shortage_waiver_path(self):
        """Path A: Customer agrees to waive the shortage, locking the reduced effective target."""
        order, line = self.create_order_and_line(ordered_quantity=1000, unit_price="3.00")
        pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line, product=self.product, requested_quantity=1000)
        jc = Production.objects.create(production_request=pr, product=self.product, planned_quantity=1000, status="IN_PROGRESS", created_by=self.user)
        batch = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-WV-{uuid.uuid4().hex[:6]}", planned_quantity=1000, status="PLANNED")
        self.execute_batch_stages_to_completion(batch)

        insp = Inspection.objects.create(batch=batch, accepted_quantity=800, rejected_quantity=0, status="COMPLETED")
        complete_inspection_workflow(insp)

        line.refresh_from_db()
        self.assertEqual(line.commercial_shortage_quantity, 200)

        # Approve shortage waiver for 200 units
        waived_line = approve_order_line_shortage_waiver_service(
            sales_order_line_id=line.id,
            waived_quantity=200,
            customer_approval_ref="CUST-AMEND-800",
            user=self.user,
            notes="Customer accepted 800 units partial delivery",
        )
        self.assertEqual(waived_line.quantity, 1000)  # Original quantity preserved
        self.assertEqual(waived_line.effective_fulfilment_target, 800)
        self.assertEqual(waived_line.waived_quantity, 200)
        self.assertTrue(waived_line.has_valid_shortage_waiver)
        self.assertEqual(waived_line.fulfilment_status, "SHORTAGE_WAIVED")

        # Scheduling recovery on waived line is strictly blocked
        with self.assertRaises((ValidationError, DRFValidationError)) as ctx:
            create_shortage_recovery_job_card_service(sales_order_line_id=line.id, user=self.user)
        self.assertIn("was already formally waived", str(ctx.exception))


# ==============================================================================
# MAIN SCENARIO C: Finished Stock Rework
# ==============================================================================

class Phase3A3EMainScenarioCTests(BaseIntegrationTestCase):
    """
    Main Scenario C:
    IN_STOCK -> UNDER_REWORK -> REINSPECTION_PENDING -> COMPLETED
    1. Create eligible finished stock.
    2. Start partial rework (40 units of 50).
    3. Remainder (10 units) left available and unreserved.
    4. Rework ProductionRequest has sales_order_line=None.
    5. Destination line remains on StockReworkOperation.
    6. Record process loss exactly once.
    7. Create ScrapLog for non-zero process loss.
    8. Prevent QC before process-loss accounting.
    9. Complete rework QC using approved workflow.
    10. Resolve rejected output through SCRAP-only resolver.
    11. Generate accepted output packets.
    12. Preserve original provenance and rework lineage.
    13. Verify destination reservation if applicable.
    14. Consume source stock only after successful reconciliation.
    15. Reject duplicate process-loss recording and duplicate QC completion.
    16. Never mark the original source packet DISPATCHED.
    """

    def test_03_finished_stock_rework_complete_lifecycle(self):
        # 1. Setup initial finished stock packet (50 units)
        source_order, source_line = self.create_order_and_line(ordered_quantity=100)
        source_pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=source_line, product=self.product, requested_quantity=100)
        source_jc = Production.objects.create(production_request=source_pr, product=self.product, planned_quantity=100, status="COMPLETED", created_by=self.user)
        source_batch = ProductionBatch.objects.create(production=source_jc, batch_number=f"BAT-SRC-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="INSPECTION_COMPLETE")
        source_insp = Inspection.objects.create(batch=source_batch, accepted_quantity=100, rejected_quantity=0, status="COMPLETED")

        source_packet = create_packet_service(
            inspection=source_insp,
            units_in_packet=50,
            allocation_type="STOCK",
        )
        self.assertEqual(source_packet.reservation_status, "UNRESERVED")
        self.assertEqual(source_packet.units_in_packet, 50)

        # Create destination order for reworked output
        dest_order, dest_line = self.create_order_and_line(ordered_quantity=30)

        # 2 & 3. Start partial rework (take 40 units out of 50)
        rework_op = create_stock_rework_operation_service(
            packet_id=source_packet.id,
            input_quantity=40,
            destination_sales_order_line_id=dest_line.id,
            reason="Color shade adjustment rework",
            user=self.user,
        )
        self.assertIsNotNone(rework_op)
        self.assertEqual(rework_op.status, "INITIATED")
        self.assertEqual(rework_op.input_quantity, 40)

        # Remainder packet (10 units) stays UNRESERVED and IN_STOCK
        source_packet.refresh_from_db()
        self.assertEqual(source_packet.units_in_packet, 10)
        self.assertEqual(source_packet.allocation_type, "STOCK")
        self.assertEqual(source_packet.reservation_status, "UNRESERVED")
        fsp_rem = FinishedStockPacket.objects.get(packet=source_packet)
        self.assertEqual(fsp_rem.status, "IN_STOCK")

        # Rework child packet (40 units) is UNDER_REWORK
        rework_child = rework_op.source_packet
        self.assertEqual(rework_child.units_in_packet, 40)
        self.assertEqual(rework_child.reservation_status, "UNDER_REWORK")

        # 4 & 5. Rework isolation: PR.sales_order_line is None! Destination is on StockReworkOperation
        self.assertIsNone(rework_op.rework_job_card.production_request.sales_order_line)
        self.assertEqual(rework_op.destination_sales_order_line, dest_line)
        self.assertTrue(rework_op.rework_job_card.is_rework)

        # 8. Prevent QC before process-loss accounting
        with self.assertRaises(ValidationError) as ctx:
            complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=35,
                rejected_quantity=0,
                user=self.user,
            )
        self.assertIn("Process-loss accounting must be completed", str(ctx.exception))

        # 6 & 7. Record process loss (5 units lost during turning/polishing rework)
        rework_op = record_rework_process_loss_service(
            rework_operation_id=rework_op.id,
            loss_quantity=5,
            reason="Loss during rework turning",
            user=self.user,
            weight_kg=Decimal("0.125"),
        )
        self.assertEqual(rework_op.status, "REINSPECTION_PENDING")
        self.assertEqual(rework_op.loss_quantity, 5)
        self.assertEqual(rework_op.output_quantity, 35)

        rework_batch = rework_op.rework_job_card.batches.first()
        self.assertEqual(rework_batch.actual_quantity, 35)  # 40 - 5 = 35 submitted for QC

        # ScrapLog created for process loss
        scrap_loss = ScrapLog.objects.filter(batch=rework_batch, inspection__isnull=True).first()
        self.assertIsNotNone(scrap_loss)
        self.assertEqual(scrap_loss.quantity, 5)
        self.assertEqual(scrap_loss.weight_kg, Decimal("0.125"))

        # Duplicate process loss rejected
        with self.assertRaises(ValidationError):
            record_rework_process_loss_service(
                rework_operation_id=rework_op.id,
                loss_quantity=5,
                user=self.user,
            )

        # 9, 10, 11. Complete rework QC: 30 accepted, 5 rejected (30 + 5 = 35 actual quantity)
        rework_op = complete_rework_qc_and_generate_stock_service(
            rework_operation_id=rework_op.id,
            accepted_quantity=30,
            rejected_quantity=5,
            units_per_packet=30,
            user=self.user,
        )
        rework_op.refresh_from_db()
        self.assertEqual(rework_op.status, "COMPLETED")
        self.assertEqual(rework_op.reinspection.accepted_quantity, 30)
        self.assertEqual(rework_op.reinspection.rejected_quantity, 5)

        output_packets = list(Packet.objects.filter(inspection=rework_op.reinspection))
        self.assertEqual(len(output_packets), 1)

        # Rework quantity conservation: Input (40) = Loss (5) + QC Rejected (5) + QC Accepted (30)
        self.assertEqual(
            rework_op.input_quantity,
            rework_op.loss_quantity + rework_op.reinspection.rejected_quantity + rework_op.reinspection.accepted_quantity
        )

        # 12 & 13. Accepted output packet allocated to destination order line
        out_pkt = output_packets[0]
        self.assertEqual(out_pkt.units_in_packet, 30)
        self.assertEqual(out_pkt.allocation_type, "STOCK")
        self.assertEqual(out_pkt.reservation_status, "RESERVED")
        self.assertEqual(out_pkt.sales_order_line, dest_line)

        # Provenance: preserved original order line, batch, and job card
        self.assertEqual(out_pkt.originating_sales_order_line, source_line)
        self.assertEqual(out_pkt.originating_batch, source_batch)

        # Lineage check
        lineage = get_rework_lineage_service(rework_op.id)
        self.assertEqual(lineage["rework_operation"]["id"], rework_op.id)
        self.assertEqual(lineage["source_packet"]["id"], rework_child.id)
        self.assertEqual(len(lineage["output_packets"]), 1)
        # Exactly 2 scrap logs: 1 for process loss (5 units) and 1 for QC rejection (5 units)
        self.assertEqual(len(lineage["scrap_logs"]), 2)

        # 14 & 16. Source stock entry is CONSUMED, source Packet is NEVER marked DISPATCHED
        rework_child.stock_entry.refresh_from_db()
        self.assertEqual(rework_child.stock_entry.status, "CONSUMED")
        rework_child.refresh_from_db()
        self.assertNotEqual(rework_child.status, "DISPATCHED")

        # 15. Duplicate QC completion rejected
        with self.assertRaises(ValidationError):
            complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=30,
                rejected_quantity=5,
                user=self.user,
            )


# ==============================================================================
# SECTION 8: Failure, Rollback & Invariant Protection Tests
# ==============================================================================

class Phase3A3EFailureAndRollbackTests(BaseIntegrationTestCase):
    """
    Failure, Rollback & Boundary Invariant Tests:
    - Duplicate inspection prevention
    - Duplicate surplus retention prevention
    - Duplicate stock allocation prevention
    - Invalid reserved-stock packing rejections
    - Duplicate dispatch prevention
    - Invoice attempt before dispatch prevention
    - Over-invoicing prevention
    - Duplicate process loss & QC before loss prevention
    - Duplicate rework QC completion prevention
    - Invalid stage progression prevention
    - Batch freeze protection
    - Atomic rollback on simulated service failure
    """

    def test_04_duplicate_inspection_prevention(self):
        order, line = self.create_order_and_line(100)
        pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line, product=self.product, requested_quantity=200)
        jc = Production.objects.create(production_request=pr, product=self.product, planned_quantity=200, status="IN_PROGRESS", created_by=self.user)
        batch = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-DUP-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="PLANNED")
        self.execute_batch_stages_to_completion(batch)

        # First inspection succeeds
        serializer_1 = InspectionCreateSerializer(data={"batch": batch.id, "accepted_quantity": 100, "rejected_quantity": 0})
        self.assertTrue(serializer_1.is_valid())
        serializer_1.save()

        # Second inspection on same batch is rejected by serializer
        serializer_2 = InspectionCreateSerializer(data={"batch": batch.id, "accepted_quantity": 100, "rejected_quantity": 0})
        self.assertFalse(serializer_2.is_valid())
        self.assertIn("Inspection already exists for this batch", str(serializer_2.errors))

    def test_05_invalid_reserved_stock_packing_rejections(self):
        order, line = self.create_order_and_line(100)
        pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line, product=self.product, requested_quantity=100)
        jc = Production.objects.create(production_request=pr, product=self.product, planned_quantity=100, status="COMPLETED", created_by=self.user)
        batch = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-INV-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="INSPECTION_COMPLETE")
        insp = Inspection.objects.create(batch=batch, accepted_quantity=100, rejected_quantity=0, status="COMPLETED")

        # Create unreserved stock packet
        stock_pkt = create_packet_service(inspection=insp, units_in_packet=50, allocation_type="STOCK")

        # Attempting to pack an UNRESERVED stock packet without prior allocation must be rejected
        with self.assertRaises(ValidationError) as ctx:
            pack_reserved_stock_packet_service(
                packet_id=stock_pkt.id,
                sales_order_line_id=line.id,
                quantity=50,
                user=self.user,
            )
        self.assertIn("Only RESERVED packets can be packed", str(ctx.exception))

    def test_06_batch_freeze_protection(self):
        order, line = self.create_order_and_line(100)
        pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line, product=self.product, requested_quantity=200)
        jc = Production.objects.create(production_request=pr, product=self.product, planned_quantity=200, status="IN_PROGRESS", created_by=self.user)
        batch = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-FRZ-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="IN_PROGRESS")
        batch.create_default_stages()

        # Freeze the batch
        batch.is_frozen = True
        batch.frozen_reason = "Order line closed by management"
        batch.save(update_fields=["is_frozen", "frozen_reason"])

        # Attempting stage progression on frozen batch is rejected
        r_start = self.client.post(f"/api/production-batches/{batch.id}/start-stage/")
        self.assertEqual(r_start.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("frozen", str(r_start.data))

        # Attempting to change status of frozen batch is rejected by model clean
        batch.status = "PRODUCTION_COMPLETE"
        with self.assertRaises(ValidationError) as ctx:
            batch.save()
        self.assertIn("is frozen and its status cannot be changed", str(ctx.exception))

        # Create a second batch that reached PRODUCTION_COMPLETE before freezing
        batch_2 = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-FRZ2-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="PLANNED")
        self.execute_batch_stages_to_completion(batch_2)
        batch_2.is_frozen = True
        batch_2.frozen_reason = "Closed after production completion"
        batch_2.save(update_fields=["is_frozen", "frozen_reason"])

        # Attempting new inspection on subsequently frozen batch is rejected
        serializer = InspectionCreateSerializer(data={"batch": batch_2.id, "accepted_quantity": 100, "rejected_quantity": 0})
        self.assertTrue(serializer.is_valid())
        with self.assertRaises(ValidationError) as ctx:
            serializer.save()
        self.assertIn("Cannot record inspection for frozen batch", str(ctx.exception))

    def test_07_atomic_rollback_on_simulated_service_failure(self):
        """Verify that an exception inside an atomic service leaves zero partial state."""
        order, line = self.create_order_and_line(100)
        pr = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line, product=self.product, requested_quantity=100)
        jc = Production.objects.create(production_request=pr, product=self.product, planned_quantity=100, status="COMPLETED", created_by=self.user)
        batch = ProductionBatch.objects.create(production=jc, batch_number=f"BAT-RB-{uuid.uuid4().hex[:6]}", planned_quantity=100, status="INSPECTION_COMPLETE")
        insp = Inspection.objects.create(batch=batch, accepted_quantity=100, rejected_quantity=0, status="COMPLETED")

        pkt = create_packet_service(inspection=insp, units_in_packet=50, allocation_type="STOCK")
        initial_packet_count = Packet.objects.count()
        initial_fsp_count = FinishedStockPacket.objects.count()
        initial_movement_count = FinishedStockMovement.objects.count()

        # Simulate atomic failure during packet allocation by forcing an error
        try:
            with transaction.atomic():
                allocate_stock_packet_to_order_service(
                    packet_id=pkt.id,
                    sales_order_line_id=line.id,
                    quantity=30,  # triggers split: 30 allocated, 20 retained
                    user=self.user,
                )
                raise RuntimeError("Simulated mid-transaction database crash!")
        except RuntimeError:
            pass

        # Verify 100% clean rollback
        pkt.refresh_from_db()
        self.assertEqual(pkt.units_in_packet, 50)
        self.assertEqual(pkt.reservation_status, "UNRESERVED")
        self.assertEqual(Packet.objects.count(), initial_packet_count)
        self.assertEqual(FinishedStockPacket.objects.count(), initial_fsp_count)
        self.assertEqual(FinishedStockMovement.objects.count(), initial_movement_count)

    def test_09_duplicate_allocation_cannot_reserve_same_physical_stock_twice(self):
        """
        Gap B Verification:
        1. Setup an unreserved finished-stock packet (50 units).
        2. Allocate a partial quantity (30 units) to Destination Order 1.
        3. Attempt to allocate the already allocated/reserved packet again to Destination Order 2.
        4. Verify the attempt is rejected with appropriate validation error.
        5. Verify total allocated quantity does NOT exceed physical quantity.
        6. Verify no duplicate ALLOCATED_TO_ORDER movements are logged.
        7. Verify source and destination packet states remain consistent.
        8. Verify the retained remainder of the original packet CAN legitimately be allocated later
           without reusing the already reserved portion.
        """
        # 1. Setup unreserved finished-stock packet (50 units)
        order_src, line_src = self.create_order_and_line(50)
        pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line_src,
            product=self.product,
            requested_quantity=50,
        )
        jc = Production.objects.create(
            production_request=pr,
            product=self.product,
            planned_quantity=50,
            status="COMPLETED",
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            batch_number=f"BAT-DUP-{uuid.uuid4().hex[:6]}",
            planned_quantity=50,
            status="INSPECTION_COMPLETE",
        )
        insp = Inspection.objects.create(batch=batch, accepted_quantity=50, rejected_quantity=0, status="COMPLETED")
        stock_pkt = create_packet_service(inspection=insp, units_in_packet=50, allocation_type="STOCK")

        _, line_dest1 = self.create_order_and_line(30)
        _, line_dest2 = self.create_order_and_line(30)

        # 2. Allocate partial packet (30 units out of 50) to line_dest1
        alloc_pkt = allocate_stock_packet_to_order_service(
            packet_id=stock_pkt.id,
            sales_order_line_id=line_dest1.id,
            quantity=30,
            user=self.user,
            reason="Initial partial allocation to Dest Order 1",
        )
        alloc_pkt.refresh_from_db()
        stock_pkt.refresh_from_db()
        self.assertEqual(alloc_pkt.units_in_packet, 30)
        self.assertEqual(alloc_pkt.reservation_status, "RESERVED")
        self.assertEqual(alloc_pkt.sales_order_line, line_dest1)
        self.assertEqual(stock_pkt.units_in_packet, 20)
        self.assertEqual(stock_pkt.reservation_status, "UNRESERVED")

        initial_movements_count = FinishedStockMovement.objects.filter(movement_type="ALLOCATED_TO_ORDER").count()

        # 3 & 4. Attempt to allocate the already allocated/reserved packet (alloc_pkt) again to line_dest2
        with self.assertRaises(ValidationError) as ctx:
            allocate_stock_packet_to_order_service(
                packet_id=alloc_pkt.id,
                sales_order_line_id=line_dest2.id,
                quantity=30,
                user=self.user,
                reason="Invalid second allocation of same physical packet",
            )
        self.assertIn("already 'RESERVED'", str(ctx.exception))

        # 5 & 6. Verify total allocated quantity and movement count
        alloc_pkt.refresh_from_db()
        self.assertEqual(alloc_pkt.units_in_packet, 30)
        self.assertEqual(alloc_pkt.reservation_status, "RESERVED")
        # No extra ALLOCATED_TO_ORDER movement was recorded
        self.assertEqual(
            FinishedStockMovement.objects.filter(movement_type="ALLOCATED_TO_ORDER").count(),
            initial_movements_count,
        )

        # 7. Source and destination packet states remain consistent
        fsp_alloc = FinishedStockPacket.objects.get(packet=alloc_pkt)
        self.assertEqual(fsp_alloc.status, "RESERVED")
        fsp_stock = FinishedStockPacket.objects.get(packet=stock_pkt)
        self.assertEqual(fsp_stock.status, "IN_STOCK")

        # Line 1 allocated quantity is 30, Line 2 allocated quantity is 0
        line_dest1.refresh_from_db()
        line_dest2.refresh_from_db()
        self.assertEqual(line_dest1.allocated_stock_quantity, 30)
        self.assertEqual(line_dest2.allocated_stock_quantity, 0)

        # 8. Retained remainder (20 units) of original packet CAN legitimately be allocated to line_dest2
        alloc_pkt_2 = allocate_stock_packet_to_order_service(
            packet_id=stock_pkt.id,
            sales_order_line_id=line_dest2.id,
            quantity=20,
            user=self.user,
            reason="Legitimate allocation of remaining 20 units to Dest Order 2",
        )
        alloc_pkt_2.refresh_from_db()
        self.assertEqual(alloc_pkt_2.units_in_packet, 20)
        self.assertEqual(alloc_pkt_2.reservation_status, "RESERVED")
        self.assertEqual(alloc_pkt_2.sales_order_line, line_dest2)

        line_dest2.refresh_from_db()
        self.assertEqual(line_dest2.allocated_stock_quantity, 20)

        # Total allocated across both allocations: 30 + 20 = 50 (exact conservation of original 50 units)
        self.assertEqual(alloc_pkt.units_in_packet + alloc_pkt_2.units_in_packet, 50)
        self.assertEqual(
            FinishedStockMovement.objects.filter(movement_type="ALLOCATED_TO_ORDER").count(),
            initial_movements_count + 1,
        )
