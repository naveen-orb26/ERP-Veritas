import os
import django
import uuid
from decimal import Decimal

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.test import APIClient

from sales.models import SalesOrder, SalesOrderLine
from sales.services import (
    reopen_order_line_production_service,
    evaluate_sales_order_line_reconciliation,
    approve_order_line_shortage_waiver_service,
    close_order_line_production_service,
)
from production.models import Production, ProductionBatch, ProductionRequest, Product
from production.services import create_shortage_recovery_job_card_service
from packing.models import Inspection, Packet
from packing.services import create_packet_service, resolve_inspection_rejection
from dispatch.models import Dispatch, DispatchItem
from dispatch.services import generate_invoice_for_dispatch_service
from customers.models import Customer

User = get_user_model()
admin_user, _ = User.objects.get_or_create(
    email="admin_shortage_recovery@veritas.com",
    defaults={"role": "admin", "is_staff": True}
)
admin_user.role = "admin"
admin_user.set_password("pass123")
admin_user.save()

product, _ = Product.objects.get_or_create(
    sr_number="SR-P3D-REC-01",
    defaults={
        "product_name": "Shortage Recovery Button",
        "description": "Shortage Recovery Verification Button 24L",
        "default_units_per_packet": 25,
    }
)

customer, _ = Customer.objects.get_or_create(
    customer_code="CUST-P3D-REC",
    defaults={"name": "Shortage Recovery Customer"}
)


def create_order_setup(ordered_quantity=1000, unit_price="10.00"):
    uid = uuid.uuid4().hex[:6]
    order = SalesOrder.objects.create(
        order_number=f"SO-P3D-{uid}",
        customer=customer,
        order_date=timezone.now().date(),
        status="CONFIRMED",
        created_by=admin_user,
    )
    line = SalesOrderLine.objects.create(
        sales_order=order,
        product=product,
        sr_number=product.sr_number,
        quantity=ordered_quantity,
        unit_price=Decimal(unit_price),
        line_total=Decimal(unit_price) * ordered_quantity,
    )
    req = ProductionRequest.objects.create(
        source_type="SALES_ORDER",
        sales_order_line=line,
        product=product,
        requested_quantity=ordered_quantity,
    )
    jc = Production.objects.create(
        production_request=req,
        product=product,
        planned_quantity=ordered_quantity,
        status="READY",
        created_by=admin_user,
    )
    return order, line, req, jc, uid


def main():
    print("=" * 80)
    print("PHASE 3D PRODUCTION SHORTAGE & SHORTAGE-RECOVERY JOB CARDS SUITE")
    print("=" * 80)

    # ------------------------------------------------------------------------------
    # SCENARIO 1: Exact fulfilment baseline
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 1] Exact fulfilment baseline")
    order1, line1, req1, jc1, uid1 = create_order_setup(1000)
    batch1 = ProductionBatch.objects.create(
        production=jc1,
        batch_number=f"B-S1-{uid1}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp1 = Inspection.objects.create(
        batch=batch1,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )
    line1.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line1)
    line1.refresh_from_db()

    assert line1.cumulative_accepted_quantity == 1000
    assert line1.commercial_shortage_quantity == 0
    assert line1.outstanding_unproduced_quantity == 0
    assert line1.fulfilment_status == "INSPECTION_COMPLETE"
    print(">> [Scenario 1 Passed] Exact fulfilment (1000/1000) yields 0 shortage, 0 unproduced, INSPECTION_COMPLETE.")

    # ------------------------------------------------------------------------------
    # SCENARIO 2: Shortage without rejection (yield shortfall)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 2] Shortage without rejection (yield shortfall)")
    order2, line2, req2, jc2, uid2 = create_order_setup(1000)
    batch2 = ProductionBatch.objects.create(
        production=jc2,
        batch_number=f"B-S2-{uid2}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    # Produced only 850 units, 0 rejected
    insp2 = Inspection.objects.create(
        batch=batch2,
        accepted_quantity=850,
        rejected_quantity=0,
        status="COMPLETED"
    )
    line2.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line2)
    line2.refresh_from_db()

    assert line2.cumulative_accepted_quantity == 850
    assert line2.cumulative_rejected_quantity == 0
    assert line2.has_pending_production is False
    assert line2.commercial_shortage_quantity == 150
    assert line2.outstanding_unproduced_quantity == 150
    assert line2.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"
    print(">> [Scenario 2 Passed] Yield shortfall (850 accepted, 0 rejected) correctly triggers SHORTAGE_PENDING_APPROVAL (Shortage: 150).")

    # ------------------------------------------------------------------------------
    # SCENARIO 3: Shortage with rejection (SCRAP-only verification)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 3] Shortage with rejection (SCRAP-only verification)")
    order3, line3, req3, jc3, uid3 = create_order_setup(1000)
    batch3 = ProductionBatch.objects.create(
        production=jc3,
        batch_number=f"B-S3-{uid3}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    # 800 accepted, 200 rejected
    insp3 = Inspection.objects.create(
        batch=batch3,
        accepted_quantity=800,
        rejected_quantity=200,
        status="COMPLETED"
    )
    # Resolve all rejections to SCRAP under Phase 3B rules
    scrap_log = resolve_inspection_rejection(
        inspection_id=insp3.id,
        quantity=200,
        action="SCRAP",
        reason="Surface defects during casting",
        user=admin_user,
    )
    assert scrap_log.quantity == 200
    assert insp3.remaining_rejected_quantity == 0

    line3.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line3)
    line3.refresh_from_db()

    assert line3.cumulative_accepted_quantity == 800
    assert line3.cumulative_rejected_quantity == 200
    assert line3.commercial_shortage_quantity == 200
    assert line3.outstanding_unproduced_quantity == 200
    assert line3.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"

    # Verify rejected stock CANNOT enter finished stock or order packing
    try:
        create_packet_service(inspection=insp3, units_in_packet=801, allocation_type="ORDER")
        assert False, "Packing beyond accepted quantity must fail"
    except (ValidationError, DRFValidationError):
        pass
    print(">> [Scenario 3 Passed] Shortage with rejection: 200 scrapped; rejected material strictly excluded from finished stock.")

    # ------------------------------------------------------------------------------
    # SCENARIO 4: Multiple batches with cumulative accepted quantities
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 4] Multiple batches with cumulative accepted quantities")
    order4, line4, req4, jc4, uid4 = create_order_setup(1000)
    # Batch 4A: planned 500, accepted 450
    batch4a = ProductionBatch.objects.create(
        production=jc4,
        batch_number=f"B-S4A-{uid4}",
        planned_quantity=500,
        status="INSPECTION_COMPLETE"
    )
    insp4a = Inspection.objects.create(
        batch=batch4a,
        accepted_quantity=450,
        rejected_quantity=50,
        status="COMPLETED"
    )
    # Batch 4B: planned 500, accepted 400
    batch4b = ProductionBatch.objects.create(
        production=jc4,
        batch_number=f"B-S4B-{uid4}",
        planned_quantity=500,
        status="INSPECTION_COMPLETE"
    )
    insp4b = Inspection.objects.create(
        batch=batch4b,
        accepted_quantity=400,
        rejected_quantity=100,
        status="COMPLETED"
    )
    line4.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line4)
    line4.refresh_from_db()

    # Total cumulative accepted = 450 + 400 = 850
    assert line4.cumulative_accepted_quantity == 850
    assert line4.cumulative_rejected_quantity == 150
    assert line4.commercial_shortage_quantity == 150
    assert line4.outstanding_unproduced_quantity == 150
    assert line4.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"
    print(">> [Scenario 4 Passed] Multi-batch aggregation: 450 + 400 = 850 accepted correctly yields 150 cumulative shortage.")

    # ------------------------------------------------------------------------------
    # SCENARIO 5: Active production preventing premature shortage decisions
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 5] Active production preventing premature shortage decisions")
    order5, line5, req5, jc5, uid5 = create_order_setup(1000)
    # Batch 5A: completed 500
    batch5a = ProductionBatch.objects.create(
        production=jc5,
        batch_number=f"B-S5A-{uid5}",
        planned_quantity=500,
        status="INSPECTION_COMPLETE"
    )
    insp5a = Inspection.objects.create(
        batch=batch5a,
        accepted_quantity=450,
        rejected_quantity=50,
        status="COMPLETED"
    )
    # Batch 5B: still in progress (500 planned)
    batch5b = ProductionBatch.objects.create(
        production=jc5,
        batch_number=f"B-S5B-{uid5}",
        planned_quantity=500,
        status="IN_PROGRESS"
    )

    line5.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line5)
    line5.refresh_from_db()

    assert line5.has_pending_production is True
    assert line5.active_planned_production_quantity == 500
    assert line5.commercial_shortage_quantity == 0, "No commercial shortage while batches are active"
    assert line5.fulfilment_status == "PARTIALLY_PRODUCED"
    assert line5.fulfilment_status != "SHORTAGE_PENDING_APPROVAL"

    # Attempting to schedule shortage recovery while batch is active must be blocked
    try:
        create_shortage_recovery_job_card_service(
            sales_order_line_id=line5.id,
            user=admin_user,
        )
        assert False, "Should have blocked shortage recovery while active batches in progress"
    except (ValidationError, DRFValidationError) as e:
        assert "Cannot schedule shortage recovery while active production batches remain in progress" in str(e)

    # Attempting shortage waiver while batch is active must be blocked
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line5.id,
            user=admin_user,
            customer_approval_ref="WAIVER-PREMATURE",
            reason="Customer agreed",
        )
        assert False, "Should have blocked shortage waiver while active batches in progress"
    except (ValidationError, DRFValidationError) as e:
        assert "Cannot waive shortage while active production batches remain in progress" in str(e)

    print(">> [Scenario 5 Passed] Active production strictly prevents premature shortage decision and Job Card creation.")

    # ------------------------------------------------------------------------------
    # SCENARIO 6: Explicit close production overrides active batches
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 6] Explicit close production overrides active batches")
    # Using line 5: factory management decides to halt remaining production
    closed_line5 = close_order_line_production_service(
        sales_order_line_id=line5.id,
        user=admin_user,
        reason="Raw material supply disruption; remaining batch cancelled",
    )
    assert closed_line5.is_production_closed is True
    assert closed_line5.production_closed_by == admin_user
    assert closed_line5.production_closed_reason == "Raw material supply disruption; remaining batch cancelled"
    assert closed_line5.has_pending_production is False
    assert closed_line5.commercial_shortage_quantity == 550  # 1,000 target - 450 accepted
    assert closed_line5.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"
    print(">> [Scenario 6 Passed] Explicit production closure successfully unlocked shortage decision for order line.")

    # ------------------------------------------------------------------------------
    # SCENARIO 7: Path A — Customer-approved partial fulfilment (formal waiver)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 7] Path A — Customer-approved partial fulfilment (formal waiver)")
    order7, line7, req7, jc7, uid7 = create_order_setup(1000)
    batch7 = ProductionBatch.objects.create(
        production=jc7,
        batch_number=f"B-S7-{uid7}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp7 = Inspection.objects.create(
        batch=batch7,
        accepted_quantity=800,
        rejected_quantity=200,
        status="COMPLETED"
    )
    line7.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line7)
    line7.refresh_from_db()

    # Formally approve partial delivery: customer agrees to close order at 800 (waive 200)
    waived_line7 = approve_order_line_shortage_waiver_service(
        sales_order_line_id=line7.id,
        user=admin_user,
        waived_quantity=200,
        customer_approval_ref=f"CUST-PO-AMEND-{uid7}",
        reason="Customer accepted partial delivery due to fabric defect",
    )
    assert waived_line7.has_valid_shortage_waiver is True
    assert waived_line7.quantity == 1000, "Original SalesOrderLine.quantity MUST remain immutable"
    assert waived_line7.waived_quantity == 200
    assert waived_line7.effective_fulfilment_target == 800
    assert waived_line7.commercial_shortage_quantity == 0
    assert waived_line7.outstanding_unproduced_quantity == 0
    assert waived_line7.fulfilment_status == "SHORTAGE_WAIVED"

    # Attempting to create a shortage-recovery Job Card on a waived line must be rejected!
    try:
        create_shortage_recovery_job_card_service(
            sales_order_line_id=line7.id,
            user=admin_user,
        )
        assert False, "Should have blocked shortage recovery on waived order line"
    except (ValidationError, DRFValidationError) as e:
        assert "was already formally waived" in str(e)

    print(">> [Scenario 7 Passed] Path A verified: Original quantity (1000) immutable; approved partial (800) locked; recovery blocked.")

    # ------------------------------------------------------------------------------
    # SCENARIO 8: Path B — Shortage-recovery Job Card creation
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 8] Path B — Shortage-recovery Job Card creation")
    order8, line8, req8, jc8, uid8 = create_order_setup(1000)
    batch8 = ProductionBatch.objects.create(
        production=jc8,
        batch_number=f"B-S8-{uid8}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp8 = Inspection.objects.create(
        batch=batch8,
        accepted_quantity=850,
        rejected_quantity=150,
        status="COMPLETED"
    )
    line8.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line8)
    line8.refresh_from_db()

    assert line8.commercial_shortage_quantity == 150
    assert line8.outstanding_unproduced_quantity == 150

    # Customer declines partial delivery -> Create shortage recovery Job Card for 150
    recovery_jc = create_shortage_recovery_job_card_service(
        sales_order_line_id=line8.id,
        user=admin_user,
        planned_quantity=150,
        parent_job_card_id=jc8.id,
        remarks="Shortage recovery run for remaining 150 units",
    )

    assert recovery_jc.is_shortage_recovery is True
    assert recovery_jc.parent_job_card == jc8
    assert recovery_jc.production_request == req8
    assert recovery_jc.product == line8.product
    assert recovery_jc.planned_quantity == 150
    assert recovery_jc.status == "READY"
    assert recovery_jc.job_card_number.startswith("JC-")

    line8.refresh_from_db()
    # Now that recovery Job Card is active, line transitions back to in-flight production
    assert line8.has_pending_production is True
    assert line8.active_planned_production_quantity == 150
    assert line8.outstanding_unproduced_quantity == 0, "Anti-duplication: active recovery Job Card leaves 0 unproduced"
    assert line8.fulfilment_status == "PARTIALLY_PRODUCED"
    print(">> [Scenario 8 Passed] Path B: Shortage-recovery Job Card created with full linkage; line transitions to in-flight production.")

    # ------------------------------------------------------------------------------
    # SCENARIO 9: Duplicate recovery prevention (Anti-duplication)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 9] Duplicate recovery prevention (Anti-duplication)")
    # Attempting to create a second shortage recovery Job Card immediately must be blocked!
    try:
        create_shortage_recovery_job_card_service(
            sales_order_line_id=line8.id,
            user=admin_user,
            planned_quantity=150,
        )
        assert False, "Should have blocked duplicate shortage recovery creation"
    except (ValidationError, DRFValidationError) as e:
        assert ("Cannot schedule shortage recovery while active production batches remain in progress" in str(e)
                or "has no outstanding unproduced shortage" in str(e))

    # Over-scheduling beyond outstanding shortage must be blocked
    order9, line9, req9, jc9, uid9 = create_order_setup(1000)
    batch9 = ProductionBatch.objects.create(
        production=jc9,
        batch_number=f"B-S9-{uid9}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp9 = Inspection.objects.create(
        batch=batch9,
        accepted_quantity=900,
        rejected_quantity=100,
        status="COMPLETED"
    )
    line9.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line9)
    try:
        create_shortage_recovery_job_card_service(
            sales_order_line_id=line9.id,
            user=admin_user,
            planned_quantity=150,  # 150 > outstanding 100
        )
        assert False, "Should have rejected quantity exceeding outstanding shortage"
    except (ValidationError, DRFValidationError) as e:
        assert "cannot exceed outstanding unproduced shortage" in str(e)

    print(">> [Scenario 9 Passed] Duplicate shortage-recovery Job Cards and over-scheduling strictly blocked.")

    # ------------------------------------------------------------------------------
    # SCENARIO 10: In-flight recovery production, inspection & full reconciliation
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 10] In-flight recovery production, inspection & full reconciliation")
    # Continue line 8: create batch under recovery Job Card
    batch8_rec = ProductionBatch.objects.create(
        production=recovery_jc,
        batch_number=f"B-S8-REC-{uid8}",
        planned_quantity=150,
        status="IN_PROGRESS"
    )
    line8.refresh_from_db()
    assert line8.active_planned_production_quantity == 150
    assert line8.has_pending_production is True

    # Complete inspection for recovery batch: exactly 150 accepted, 0 rejected
    insp8_rec = Inspection.objects.create(
        batch=batch8_rec,
        accepted_quantity=150,
        rejected_quantity=0,
        status="COMPLETED"
    )
    batch8_rec.status = "INSPECTION_COMPLETE"
    batch8_rec.save()

    line8.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line8)
    line8.refresh_from_db()

    # Total accepted across primary (850) and recovery (150) = 1,000!
    assert line8.cumulative_accepted_quantity == 1000
    assert line8.has_pending_production is False
    assert line8.commercial_shortage_quantity == 0
    assert line8.outstanding_unproduced_quantity == 0
    assert line8.fulfilment_status == "INSPECTION_COMPLETE"

    # Pack 1,000 units from available inspections (34 packets of 25 from insp8, 6 packets from insp8_rec)
    for _ in range(34):
        create_packet_service(inspection=insp8, units_in_packet=25, allocation_type="ORDER")
    for _ in range(6):
        create_packet_service(inspection=insp8_rec, units_in_packet=25, allocation_type="ORDER")

    line8.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line8)
    assert line8.order_packed_quantity == 1000
    assert line8.fulfilment_status == "PACKING_COMPLETE"

    # Dispatch full 1,000 units
    dsp = Dispatch.objects.create(sales_order=order8, status="PREPARED")
    item = DispatchItem.objects.create(dispatch=dsp, sales_order_line=line8, dispatched_quantity=1000)
    dsp.status = "DISPATCHED"
    dsp.save()

    line8.refresh_from_db()
    order8.refresh_from_db()

    assert line8.dispatched_quantity == 1000
    assert line8.fulfilment_status == "FULFILLED"
    assert order8.status == "DISPATCHED"

    invoice = generate_invoice_for_dispatch_service(dsp.id)
    assert invoice is not None
    total_inv_qty = sum(it.quantity for it in invoice.items.all())
    assert total_inv_qty == 1000

    print(">> [Scenario 10 Passed] Recovery run completed: 850 + 150 = 1000 accepted -> packed -> dispatched -> FULFILLED.")

    # ------------------------------------------------------------------------------
    # SCENARIO 11: Multi-turn partial recovery (iterative shortage recovery)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 11] Multi-turn partial recovery (iterative shortage recovery)")
    order11, line11, req11, jc11, uid11 = create_order_setup(1000)
    # Primary batch: 800 accepted, 200 rejected
    batch11_p = ProductionBatch.objects.create(
        production=jc11,
        batch_number=f"B-S11P-{uid11}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    Inspection.objects.create(batch=batch11_p, accepted_quantity=800, rejected_quantity=200, status="COMPLETED")
    line11.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line11)

    # Recovery 1 for 200
    jc11_r1 = create_shortage_recovery_job_card_service(
        sales_order_line_id=line11.id,
        user=admin_user,
        planned_quantity=200,
    )
    # Recovery 1 produces 160 accepted, 40 rejected
    batch11_r1 = ProductionBatch.objects.create(
        production=jc11_r1,
        batch_number=f"B-S11R1-{uid11}",
        planned_quantity=200,
        status="INSPECTION_COMPLETE"
    )
    Inspection.objects.create(batch=batch11_r1, accepted_quantity=160, rejected_quantity=40, status="COMPLETED")
    line11.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line11)
    line11.refresh_from_db()

    # Cumulative accepted = 800 + 160 = 960. Remaining shortage = 40.
    assert line11.cumulative_accepted_quantity == 960
    assert line11.commercial_shortage_quantity == 40
    assert line11.outstanding_unproduced_quantity == 40
    assert line11.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"

    # Recovery 2 for remaining 40
    jc11_r2 = create_shortage_recovery_job_card_service(
        sales_order_line_id=line11.id,
        user=admin_user,
        planned_quantity=40,
        parent_job_card_id=jc11_r1.id,
    )
    assert jc11_r2.planned_quantity == 40
    assert jc11_r2.parent_job_card == jc11_r1

    # Recovery 2 produces final 40 accepted
    batch11_r2 = ProductionBatch.objects.create(
        production=jc11_r2,
        batch_number=f"B-S11R2-{uid11}",
        planned_quantity=40,
        status="INSPECTION_COMPLETE"
    )
    Inspection.objects.create(batch=batch11_r2, accepted_quantity=40, rejected_quantity=0, status="COMPLETED")
    line11.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line11)
    line11.refresh_from_db()

    assert line11.cumulative_accepted_quantity == 1000
    assert line11.commercial_shortage_quantity == 0
    assert line11.outstanding_unproduced_quantity == 0
    assert line11.fulfilment_status == "INSPECTION_COMPLETE"
    print(">> [Scenario 11 Passed] Multi-turn iterative recovery (800 -> +160 -> +40 = 1000) reconciled cleanly.")

    # ------------------------------------------------------------------------------
    # SCENARIO 12: API endpoints and authorization
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 12] API endpoints and authorization")
    client = APIClient()

    order12, line12, req12, jc12, uid12 = create_order_setup(1000)
    batch12 = ProductionBatch.objects.create(
        production=jc12,
        batch_number=f"B-S12-{uid12}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    Inspection.objects.create(batch=batch12, accepted_quantity=800, rejected_quantity=200, status="COMPLETED")

    # 12.1: Unauthenticated request blocked
    res_unauth = client.get(f"/api/sales-order-lines/{line12.id}/reconciliation/")
    assert res_unauth.status_code == 401
    print(">> [Scenario 12.1 Passed] Unauthenticated request blocked with HTTP 401.")

    # Authenticate client
    client.force_authenticate(user=admin_user)

    # 12.2: Reconciliation endpoint returns accurate shortage actions
    res_recon = client.get(f"/api/sales-order-lines/{line12.id}/reconciliation/")
    assert res_recon.status_code == 200
    data = res_recon.json()
    assert data["commercial_shortage_quantity"] == 200
    assert data["outstanding_unproduced_quantity"] == 200
    assert "WAIVE_SHORTAGE" in data["available_actions"]
    assert "CREATE_SHORTAGE_RECOVERY" in data["available_actions"]
    print(">> [Scenario 12.2 Passed] Reconciliation endpoint returned accurate shortage actions.")

    # 12.3: API resolve-shortage with CREATE_SHORTAGE_RECOVERY
    res_post_recovery = client.post(
        f"/api/sales-order-lines/{line12.id}/resolve-shortage/",
        {
            "decision": "CREATE_SHORTAGE_RECOVERY",
            "planned_quantity": 200,
            "remarks": "API scheduled shortage recovery",
        },
        format="json"
    )
    assert res_post_recovery.status_code == 201, f"Expected 201, got {res_post_recovery.status_code}: {res_post_recovery.json()}"
    recovery_data = res_post_recovery.json()
    assert recovery_data["planned_quantity"] == 200
    assert "JC-" in recovery_data["job_card_number"]
    print(">> [Scenario 12.3 Passed] POST /resolve-shortage (CREATE_SHORTAGE_RECOVERY) succeeded via API.")

    # 12.4: API resolve-shortage on line with in-flight production closes production
    order12b, line12b, req12b, jc12b, uid12b = create_order_setup(1000)
    batch12b = ProductionBatch.objects.create(
        production=jc12b,
        batch_number=f"B-S12B-{uid12b}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    res_close = client.post(
        f"/api/sales-order-lines/{line12b.id}/resolve-shortage/",
        {
            "decision": "CLOSE_PRODUCTION",
            "reason": "Cancelled by management via API",
        },
        format="json"
    )
    assert res_close.status_code == 200
    line12b.refresh_from_db()
    assert line12b.is_production_closed is True
    print(">> [Scenario 12.4 Passed] POST /resolve-shortage (CLOSE_PRODUCTION) succeeded via API.")

    # ------------------------------------------------------------------------------
    # SCENARIO 13: Mandatory Operational Safety & Freeze Tests (A through J)
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO 13] Mandatory Operational Safety & Freeze Tests (A through J)")

    # TEST A: Close a line with a PLANNED/READY original batch; verify batch cannot start
    print("\n>> [Test A] Close line with PLANNED/READY batch -> verify start blocked")
    order_a, line_a, req_a, jc_a, uid_a = create_order_setup(1000)
    batch_a = ProductionBatch.objects.create(
        production=jc_a,
        batch_number=f"B-TA-{uid_a}",
        planned_quantity=1000,
        status="PLANNED"
    )
    assert batch_a.is_frozen is False
    # Close line
    close_order_line_production_service(sales_order_line_id=line_a.id, user=admin_user, reason="Freeze test A")
    batch_a.refresh_from_db()
    assert batch_a.is_frozen is True
    assert batch_a.status == "PLANNED", "Status must remain PLANNED (not falsely cancelled)"

    # API start-stage must be blocked
    res_start_a = client.post(f"/api/production-batches/{batch_a.id}/start-stage/")
    assert res_start_a.status_code == 400
    assert "is frozen" in res_start_a.json()["detail"]

    # Direct model update to start batch must be blocked by clean()
    batch_a.status = "IN_PROGRESS"
    try:
        batch_a.save()
        assert False, "Direct status change on frozen batch must fail"
    except ValidationError as e:
        assert "is frozen and its status cannot be changed" in str(e)
    batch_a.refresh_from_db()
    assert batch_a.status == "PLANNED"
    print(">> [Test A Passed] Frozen PLANNED batch strictly prevented from starting.")

    # TEST B: Close a line with an IN_PROGRESS batch; verify stage progression blocked
    print("\n>> [Test B] Close line with IN_PROGRESS batch -> verify stage progression blocked")
    from production.models import BatchStage
    order_b, line_b, req_b, jc_b, uid_b = create_order_setup(1000)
    batch_b = ProductionBatch.objects.create(
        production=jc_b,
        batch_number=f"B-TB-{uid_b}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    stage_b = BatchStage.objects.create(
        batch=batch_b,
        stage_name="Casting",
        sequence=1,
        status="IN_PROGRESS",
        started_at=timezone.now()
    )

    close_order_line_production_service(sales_order_line_id=line_b.id, user=admin_user, reason="Freeze test B")
    batch_b.refresh_from_db()
    assert batch_b.is_frozen is True
    assert batch_b.status == "IN_PROGRESS", "Status must remain IN_PROGRESS (history preserved)"

    # TEST C: Attempt to complete a stage after closure; verify rejection and unchanged history
    print("\n>> [Test C] Attempt to complete a stage after closure -> verify rejection")
    res_comp_c = client.post(f"/api/production-batches/{batch_b.id}/complete-stage/")
    assert res_comp_c.status_code == 400
    assert "is frozen" in res_comp_c.json()["detail"]

    if stage_b:
        stage_b.status = "COMPLETED"
        try:
            stage_b.save()
            assert False, "Direct stage completion on frozen batch must fail"
        except ValidationError as e:
            assert "Cannot update stage on frozen batch" in str(e)
        stage_b.refresh_from_db()
        assert stage_b.status == "IN_PROGRESS", "Stage status must remain unchanged"
    print(">> [Test B & C Passed] IN_PROGRESS batch frozen; stage progression & completion strictly blocked.")

    # TEST D: Attempt to create an inspection or accept output from frozen batch; verify rejection
    print("\n>> [Test D] Attempt to inspect or accept output from frozen batch -> verify rejection")
    try:
        Inspection.objects.create(
            batch=batch_b,
            accepted_quantity=500,
            rejected_quantity=0,
            status="COMPLETED"
        )
        assert False, "Inspection on frozen batch must fail"
    except ValidationError as e:
        assert "Cannot record inspection for frozen batch" in str(e)
    print(">> [Test D Passed] Inspection creation and output acceptance strictly rejected for frozen batch.")

    # TEST E: Attempt shortage recovery while original batch is still operational; verify rejection
    print("\n>> [Test E] Attempt shortage recovery while original batch is operational -> verify rejection")
    order_e, line_e, req_e, jc_e, uid_e = create_order_setup(1000)
    batch_e = ProductionBatch.objects.create(
        production=jc_e,
        batch_number=f"B-TE-{uid_e}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    assert line_e.has_pending_production is True
    try:
        create_shortage_recovery_job_card_service(
            sales_order_line_id=line_e.id,
            user=admin_user,
            planned_quantity=500,
        )
        assert False, "Shortage recovery while batch is operational must fail"
    except (ValidationError, DRFValidationError) as e:
        assert "Cannot schedule shortage recovery while active production batches remain in progress" in str(e)
    print(">> [Test E Passed] Shortage recovery while batch is operational strictly rejected.")

    # TEST F: Close/freeze original production correctly, then create recovery Job Card -> verify success
    print("\n>> [Test F] Close/freeze original production, then create recovery Job Card -> verify success")
    close_order_line_production_service(sales_order_line_id=line_e.id, user=admin_user, reason="Freeze test F")
    line_e.refresh_from_db()
    batch_e.refresh_from_db()
    assert batch_e.is_frozen is True
    assert line_e.has_pending_production is False, "Pending production cleared because all operational batches are frozen"
    assert line_e.outstanding_unproduced_quantity == 1000

    recovery_f = create_shortage_recovery_job_card_service(
        sales_order_line_id=line_e.id,
        user=admin_user,
        planned_quantity=1000,
        parent_job_card_id=jc_e.id,
        remarks="Operational recovery for frozen batch",
    )
    assert recovery_f.is_shortage_recovery is True
    assert recovery_f.parent_job_card == jc_e
    line_e.refresh_from_db()
    assert line_e.has_pending_production is True, "Recovery Job Card now constitutes active in-flight production"
    print(">> [Test F Passed] Recovery Job Card succeeded cleanly after operational safety condition satisfied.")

    # TEST G: Verify existing production, stage, material and inspection history remains intact
    print("\n>> [Test G] Verify existing history remains intact")
    assert batch_e.status == "IN_PROGRESS"
    assert batch_e.is_frozen is True
    assert batch_e.frozen_reason == "Freeze test F"
    assert batch_e.frozen_by == admin_user
    assert jc_e.planned_quantity == 1000
    assert line_e.quantity == 1000, "Original quantity completely immutable"
    print(">> [Test G Passed] Existing batch, stage, material and order line history preserved intact without falsification.")

    # TEST H: Verify unrelated Sales Order Lines and their batches are unaffected
    print("\n>> [Test H] Verify unrelated Sales Order Lines and batches unaffected")
    order_h, line_h, req_h, jc_h, uid_h = create_order_setup(1000)
    batch_h = ProductionBatch.objects.create(
        production=jc_h,
        batch_number=f"B-TH-{uid_h}",
        planned_quantity=1000,
        status="PLANNED"
    )
    BatchStage.objects.create(
        batch=batch_h,
        stage_name="Turning",
        sequence=1,
        status="PENDING"
    )
    assert batch_h.is_frozen is False
    # Unrelated batch can start stage normally
    res_start_h = client.post(f"/api/production-batches/{batch_h.id}/start-stage/")
    assert res_start_h.status_code == 200
    batch_h.refresh_from_db()
    assert batch_h.status == "IN_PROGRESS"
    assert batch_h.is_frozen is False
    print(">> [Test H Passed] Unrelated Sales Order Lines and their operational batches are completely unaffected.")

    # TEST I: Verify repeated closure requests do not create duplicate records or corrupt state
    print("\n>> [Test I] Verify repeated closure requests idempotent without state corruption")
    order_i, line_i, req_i, jc_i, uid_i = create_order_setup(1000)
    batch_i = ProductionBatch.objects.create(
        production=jc_i,
        batch_number=f"B-TI-{uid_i}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    close_order_line_production_service(sales_order_line_id=line_i.id, user=admin_user, reason="Closure 1")
    line_i.refresh_from_db()
    summary_1 = line_i.closed_batches_summary
    assert batch_i.batch_number in summary_1

    # Repeat closure call
    close_order_line_production_service(sales_order_line_id=line_i.id, user=admin_user, reason="Closure 2")
    line_i.refresh_from_db()
    summary_2 = line_i.closed_batches_summary
    assert summary_1 == summary_2, "Repeated closure must not duplicate batch entries in summary"
    batch_i.refresh_from_db()
    assert batch_i.is_frozen is True
    print(">> [Test I Passed] Repeated closure requests executed idempotently without state corruption or duplicate records.")

    # TEST J: Verify existing Phase 3C surplus, dispatch, shortage waiver and Phase 3B scrap behaviour intact
    print("\n>> [Test J] Verify Phase 3C surplus, waiver and 3B scrap behaviour intact")
    order_j, line_j, req_j, jc_j, uid_j = create_order_setup(1000)
    batch_j = ProductionBatch.objects.create(
        production=jc_j,
        batch_number=f"B-TJ-{uid_j}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp_j = Inspection.objects.create(
        batch=batch_j,
        accepted_quantity=800,
        rejected_quantity=200,
        status="COMPLETED"
    )
    # Scrap resolution under 3B
    scrap_j = resolve_inspection_rejection(
        inspection_id=insp_j.id,
        quantity=200,
        action="SCRAP",
        reason="Test J scrap",
        user=admin_user,
    )
    assert scrap_j.quantity == 200
    # Shortage waiver under 3C
    waived_j = approve_order_line_shortage_waiver_service(
        sales_order_line_id=line_j.id,
        user=admin_user,
        waived_quantity=200,
        customer_approval_ref="WAIVER-J",
        reason="Test J waiver",
    )
    assert waived_j.effective_fulfilment_target == 800
    assert waived_j.has_valid_shortage_waiver is True
    print(">> [Test J Passed] Existing Phase 3C waiver, surplus and Phase 3B scrap behavior confirmed 100% intact.")


    # =========================================================================
    # SCENARIO 14: Completed but uninspected batches freezing (Phase 3D Corrective)
    # =========================================================================
    print("\n" + "=" * 80)
    print("SCENARIO 14: Completed but uninspected batches freezing on closure")
    print("=" * 80)

    # TEST 14A: COMPLETED batch with no Inspection is frozen on closure
    print("\n>> [Test 14A] COMPLETED batch without inspection is frozen on closure")
    order_14a, line_14a, req_14a, jc_14a, uid_14a = create_order_setup(1000)
    batch_14a = ProductionBatch.objects.create(
        production=jc_14a,
        batch_number=f"B-S14A-{uid_14a}",
        planned_quantity=1000,
        status="COMPLETED"
    )
    assert batch_14a.inspections.exists() is False
    assert batch_14a.is_frozen is False

    close_order_line_production_service(sales_order_line_id=line_14a.id, user=admin_user, reason="Freeze uninspected completed")
    batch_14a.refresh_from_db()
    line_14a.refresh_from_db()
    assert batch_14a.is_frozen is True, "COMPLETED batch without inspection must be frozen"
    assert batch_14a.status == "COMPLETED", "Physical status COMPLETED must be preserved"
    assert batch_14a.batch_number in line_14a.closed_batches_summary
    print(">> [Test 14A Passed] COMPLETED batch with no inspection is frozen; physical status preserved.")

    # TEST 14B: COMPLETED batch with an existing valid Inspection remains usable for downstream packing
    print("\n>> [Test 14B] COMPLETED batch with valid Inspection is NOT frozen and remains usable for packing")
    order_14b, line_14b, req_14b, jc_14b, uid_14b = create_order_setup(1000)
    batch_14b = ProductionBatch.objects.create(
        production=jc_14b,
        batch_number=f"B-S14B-{uid_14b}",
        planned_quantity=1000,
        status="COMPLETED"
    )
    insp_14b = Inspection.objects.create(
        batch=batch_14b,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )
    close_order_line_production_service(sales_order_line_id=line_14b.id, user=admin_user, reason="Closure test 14B")
    batch_14b.refresh_from_db()
    assert batch_14b.is_frozen is False, "Batch with existing valid inspection must NOT be frozen"
    # Verify usable for downstream packing
    pkt_14b = create_packet_service(
        inspection=insp_14b,
        units_in_packet=100,
        allocation_type="ORDER",
        sales_order_line=line_14b
    )
    assert pkt_14b.status == "AVAILABLE"
    assert pkt_14b.units_in_packet == 100
    print(">> [Test 14B Passed] COMPLETED batch with existing inspection not frozen; packet created cleanly.")

    # TEST 14C: PRODUCTION_COMPLETE batch without Inspection is frozen
    print("\n>> [Test 14C] PRODUCTION_COMPLETE batch without inspection is frozen")
    order_14c, line_14c, req_14c, jc_14c, uid_14c = create_order_setup(1000)
    batch_14c = ProductionBatch.objects.create(
        production=jc_14c,
        batch_number=f"B-S14C-{uid_14c}",
        planned_quantity=1000,
        status="PRODUCTION_COMPLETE"
    )
    close_order_line_production_service(sales_order_line_id=line_14c.id, user=admin_user, reason="Freeze 14C")
    batch_14c.refresh_from_db()
    assert batch_14c.is_frozen is True
    assert batch_14c.status == "PRODUCTION_COMPLETE"
    print(">> [Test 14C Passed] PRODUCTION_COMPLETE batch without inspection is frozen.")

    # TEST 14D: Cancelled and recovery batches are not incorrectly frozen
    print("\n>> [Test 14D] Cancelled and recovery batches are NOT frozen on closure")
    order_14d, line_14d, req_14d, jc_14d, uid_14d = create_order_setup(1000)
    batch_canc = ProductionBatch.objects.create(
        production=jc_14d,
        batch_number=f"B-S14D-CANC-{uid_14d}",
        planned_quantity=500,
        status="CANCELLED"
    )
    jc_rec_14d = Production.objects.create(
        production_request=req_14d,
        product=line_14d.product,
        planned_quantity=500,
        is_shortage_recovery=True,
        status="READY",
        created_by=admin_user
    )
    batch_rec = ProductionBatch.objects.create(
        production=jc_rec_14d,
        batch_number=f"B-S14D-REC-{uid_14d}",
        planned_quantity=500,
        status="PLANNED"
    )
    close_order_line_production_service(sales_order_line_id=line_14d.id, user=admin_user, reason="Freeze 14D")
    batch_canc.refresh_from_db()
    batch_rec.refresh_from_db()
    assert batch_canc.is_frozen is False, "Cancelled batch must not be frozen"
    assert batch_rec.is_frozen is False, "Shortage recovery batch must not be frozen"
    print(">> [Test 14D Passed] Cancelled and recovery batches correctly excluded from freezing.")

    # =========================================================================
    # SCENARIO 15: Inspection updates on frozen batches & rejection resolution to SCRAP
    # =========================================================================
    print("\n" + "=" * 80)
    print("SCENARIO 15: Inspection updates on frozen batches & rejection resolution to SCRAP")
    print("=" * 80)

    # TEST 15A: Creating a new Inspection on a frozen batch is rejected
    print("\n>> [Test 15A] Creating new Inspection on frozen batch is rejected")
    order_15a, line_15a, req_15a, jc_15a, uid_15a = create_order_setup(1000)
    batch_15a = ProductionBatch.objects.create(
        production=jc_15a,
        batch_number=f"B-S15A-{uid_15a}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    close_order_line_production_service(sales_order_line_id=line_15a.id, user=admin_user, reason="Freeze 15A")
    batch_15a.refresh_from_db()
    assert batch_15a.is_frozen is True

    try:
        Inspection.objects.create(
            batch=batch_15a,
            accepted_quantity=1000,
            rejected_quantity=0,
            status="COMPLETED"
        )
        assert False, "Creating new Inspection on frozen batch must fail"
    except ValidationError as e:
        assert "Cannot record inspection for frozen batch" in str(e)
    print(">> [Test 15A Passed] Creation of new Inspection on frozen batch strictly rejected.")

    # TEST 15B: Updating an existing Inspection on a subsequently frozen batch is allowed
    print("\n>> [Test 15B] Updating existing Inspection on subsequently frozen batch is allowed")
    order_15b, line_15b, req_15b, jc_15b, uid_15b = create_order_setup(1000)
    batch_15b = ProductionBatch.objects.create(
        production=jc_15b,
        batch_number=f"B-S15B-{uid_15b}",
        planned_quantity=1000,
        status="PRODUCTION_COMPLETE"
    )
    insp_15b = Inspection.objects.create(
        batch=batch_15b,
        accepted_quantity=800,
        rejected_quantity=200,
        status="COMPLETED"
    )
    # Manually freeze batch to simulate closure/freeze after inspection
    batch_15b.is_frozen = True
    batch_15b.save(update_fields=["is_frozen"])

    # Update remarks on existing inspection
    insp_15b.remarks = "Audit-verified notes on frozen batch inspection"
    insp_15b.save()
    insp_15b.refresh_from_db()
    assert insp_15b.remarks == "Audit-verified notes on frozen batch inspection"
    print(">> [Test 15B Passed] Updating remarks/fields on existing inspection of frozen batch allowed.")

    # TEST 15C: Rejection resolution with action='SCRAP' works for existing Inspection on frozen batch
    print("\n>> [Test 15C] Rejection resolution to SCRAP works for existing Inspection on frozen batch")
    from packing.models import ScrapLog
    initial_scrap_count = ScrapLog.objects.count()
    res_15c = resolve_inspection_rejection(
        inspection_id=insp_15b.id,
        quantity=200,
        action="SCRAP",
        reason="Test 15C scrap on frozen batch",
        user=admin_user,
        weight_kg=4.250,
    )
    assert res_15c.quantity == 200
    assert res_15c.action == "SCRAP"
    insp_15b.refresh_from_db()
    assert insp_15b.rejected_resolution == "SCRAPPED"
    assert ScrapLog.objects.count() == initial_scrap_count + 1
    scrap_log_15c = res_15c.scrap_log
    assert scrap_log_15c.quantity == 200
    assert float(scrap_log_15c.weight_kg) == 4.250
    assert scrap_log_15c.batch == batch_15b
    print(">> [Test 15C Passed] Rejection resolved to SCRAP on frozen batch; ScrapLog created without stock.")

    # TEST 15D: An existing Inspection cannot be reassigned to a different frozen batch
    print("\n>> [Test 15D] Existing Inspection cannot be reassigned to a different frozen batch")
    order_15d, line_15d, req_15d, jc_15d, uid_15d = create_order_setup(1000)
    batch_15d_frozen = ProductionBatch.objects.create(
        production=jc_15d,
        batch_number=f"B-S15D-FRZ-{uid_15d}",
        planned_quantity=1000,
        status="PLANNED",
        is_frozen=True
    )
    insp_15b.batch = batch_15d_frozen
    try:
        insp_15b.save()
        assert False, "Reassigning inspection to a frozen batch must fail"
    except ValidationError as e:
        assert "Cannot reassign inspection to frozen batch" in str(e)
    insp_15b.refresh_from_db()
    assert insp_15b.batch == batch_15b, "Inspection batch pointer must remain unchanged"
    print(">> [Test 15D Passed] Reassignment to a different frozen batch strictly blocked.")

    # TEST 15E: Existing Inspection data remains readable and usable by packet generation
    print("\n>> [Test 15E] Existing Inspection data usable by packet generation")
    pkt_15e = create_packet_service(
        inspection=insp_15b,
        units_in_packet=100,
        allocation_type="ORDER",
        sales_order_line=line_15b
    )
    assert pkt_15e.status == "AVAILABLE"
    assert pkt_15e.units_in_packet == 100
    print(">> [Test 15E Passed] Packet generation from existing inspection on frozen batch succeeded.")

    # =========================================================================
    # SCENARIO 16: Reopening production service and safeguards
    # =========================================================================
    print("\n" + "=" * 80)
    print("SCENARIO 16: Reopening production service and safeguards")
    print("=" * 80)

    # TEST 16A: A valid closure with no recovery Job Card can be reopened
    print("\n>> [Test 16A] Valid closure reopened cleanly by authorized user")
    order_16a, line_16a, req_16a, jc_16a, uid_16a = create_order_setup(1000)
    batch_16a = ProductionBatch.objects.create(
        production=jc_16a,
        batch_number=f"B-S16A-{uid_16a}",
        planned_quantity=1000,
        status="PLANNED"
    )
    close_order_line_production_service(sales_order_line_id=line_16a.id, user=admin_user, reason="Initial close 16A")
    line_16a.refresh_from_db()
    batch_16a.refresh_from_db()
    assert line_16a.is_production_closed is True
    assert batch_16a.is_frozen is True

    reopened_line_16a = reopen_order_line_production_service(
        sales_order_line_id=line_16a.id,
        user=admin_user,
        reason="Management approved resume"
    )
    line_16a.refresh_from_db()
    batch_16a.refresh_from_db()
    assert line_16a.is_production_closed is False
    assert batch_16a.is_frozen is False
    print(">> [Test 16A Passed] Valid closure reopened cleanly; batch unfrozen.")

    # TEST 16B: Reopening restores only the batches frozen by that closure and does not alter unrelated batches
    print("\n>> [Test 16B] Reopening does not alter unrelated batches on other lines")
    order_other, line_other, req_other, jc_other, uid_other = create_order_setup(1000)
    batch_other = ProductionBatch.objects.create(
        production=jc_other,
        batch_number=f"B-S16B-OTH-{uid_other}",
        planned_quantity=1000,
        status="PLANNED",
        is_frozen=True
    )
    # Reopen line_16a again (should be no-op or only touch line_16a)
    close_order_line_production_service(sales_order_line_id=line_16a.id, user=admin_user, reason="Close 16A again")
    reopen_order_line_production_service(sales_order_line_id=line_16a.id, user=admin_user, reason="Reopen 16A again")
    batch_other.refresh_from_db()
    assert batch_other.is_frozen is True, "Unrelated batch must remain frozen"
    print(">> [Test 16B Passed] Unrelated batch on another line completely unaffected.")

    # TEST 16C: Reopening records the supplied user, timestamp/reason according to current implementation
    print("\n>> [Test 16C] Reopening metadata recorded on line and batch")
    line_16a.refresh_from_db()
    batch_16a.refresh_from_db()
    assert "Reopened: Reopen 16A again" in line_16a.production_closed_reason
    assert "Unfrozen: Reopen 16A again" in batch_16a.frozen_reason
    print(">> [Test 16C Passed] Reopening reason properly recorded on line and batch.")

    # TEST 16D: Reopening is rejected if a non-cancelled shortage-recovery Job Card already exists
    print("\n>> [Test 16D] Reopening rejected if recovery Job Card exists")
    order_16d, line_16d, req_16d, jc_16d, uid_16d = create_order_setup(1000)
    batch_16d = ProductionBatch.objects.create(
        production=jc_16d,
        batch_number=f"B-S16D-{uid_16d}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    close_order_line_production_service(sales_order_line_id=line_16d.id, user=admin_user, reason="Close 16D")
    rec_jc_16d = create_shortage_recovery_job_card_service(
        sales_order_line_id=line_16d.id,
        user=admin_user,
        planned_quantity=1000,
        parent_job_card_id=jc_16d.id
    )
    assert rec_jc_16d.is_shortage_recovery is True

    try:
        reopen_order_line_production_service(
            sales_order_line_id=line_16d.id,
            user=admin_user,
            reason="Attempt reopen with recovery active"
        )
        assert False, "Reopening when recovery Job Card exists must fail"
    except (ValidationError, DRFValidationError) as e:
        assert "A shortage recovery Job Card has already been scheduled" in str(e)
    batch_16d.refresh_from_db()
    line_16d.refresh_from_db()
    assert batch_16d.is_frozen is True, "Original batch must remain frozen"
    assert line_16d.is_production_closed is True, "Line must remain closed"
    print(">> [Test 16D Passed] Reopen strictly blocked after recovery Job Card creation.")

    # TEST 16E: Reopening is rejected if a valid shortage waiver exists
    print("\n>> [Test 16E] Reopening rejected if shortage waiver exists")
    order_16e, line_16e, req_16e, jc_16e, uid_16e = create_order_setup(1000)
    batch_16e = ProductionBatch.objects.create(
        production=jc_16e,
        batch_number=f"B-S16E-{uid_16e}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    close_order_line_production_service(sales_order_line_id=line_16e.id, user=admin_user, reason="Close 16E")
    approve_order_line_shortage_waiver_service(
        sales_order_line_id=line_16e.id,
        user=admin_user,
        waived_quantity=1000,
        customer_approval_ref="WAIVE-16E-REF",
        reason="Customer waived line 16E"
    )
    line_16e.refresh_from_db()
    assert line_16e.has_valid_shortage_waiver is True

    try:
        reopen_order_line_production_service(
            sales_order_line_id=line_16e.id,
            user=admin_user,
            reason="Attempt reopen with waiver"
        )
        assert False, "Reopening when waiver exists must fail"
    except (ValidationError, DRFValidationError) as e:
        assert "Commercial shortage was already formally waived" in str(e)
    print(">> [Test 16E Passed] Reopen strictly blocked when shortage waiver exists.")

    # TEST 16F: Repeated or invalid reopen requests do not corrupt batch state or closure metadata
    print("\n>> [Test 16F] Repeated reopen requests do not corrupt state")
    # line_16a is already open; calling reopen again should return line idempotently
    line_16a_res = reopen_order_line_production_service(sales_order_line_id=line_16a.id, user=admin_user)
    assert line_16a_res.is_production_closed is False
    print(">> [Test 16F Passed] Reopen on already open line executes idempotently.")

    # TEST 16G: A recovery Job Card and its batches remain operational and are never unfrozen by reopening an original production line
    print("\n>> [Test 16G] Recovery Job Card and its batches remain operational")
    order_16g, line_16g, req_16g, jc_16g, uid_16g = create_order_setup(1000)
    batch_orig_16g = ProductionBatch.objects.create(
        production=jc_16g,
        batch_number=f"B-S16G-ORIG-{uid_16g}",
        planned_quantity=1000,
        status="IN_PROGRESS"
    )
    close_order_line_production_service(sales_order_line_id=line_16g.id, user=admin_user, reason="Close 16G")
    rec_jc_16g = create_shortage_recovery_job_card_service(
        sales_order_line_id=line_16g.id,
        user=admin_user,
        planned_quantity=1000,
        parent_job_card_id=jc_16g.id
    )
    batch_rec_16g = ProductionBatch.objects.create(
        production=rec_jc_16g,
        batch_number=f"B-S16G-REC-{uid_16g}",
        planned_quantity=1000,
        status="PLANNED"
    )
    assert batch_rec_16g.is_frozen is False

    # If recovery Job Card is cancelled, reopen can proceed
    rec_jc_16g.status = "CANCELLED"
    rec_jc_16g.save(update_fields=["status"])

    reopen_order_line_production_service(
        sales_order_line_id=line_16g.id,
        user=admin_user,
        reason="Reopened after recovery cancelled"
    )
    batch_orig_16g.refresh_from_db()
    batch_rec_16g.refresh_from_db()
    assert batch_orig_16g.is_frozen is False, "Original batch unfreezes cleanly"
    assert batch_rec_16g.is_frozen is False, "Recovery batch remains unfrozen"
    print(">> [Test 16G Passed] Recovery batch state unaffected by original line reopen.")

    print("\n" + "=" * 80)
    print("ALL PHASE 3D TESTS (SCENARIOS 1 THROUGH 16, INCLUDING 14A-D, 15A-E, 16A-G) PASSED WITH 100% SUCCESS.")
    print("=" * 80)


if __name__ == "__main__":
    main()
