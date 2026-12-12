import os
import sys
import uuid
from decimal import Decimal
import django

# Setup Django environment
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from django.utils import timezone

from sales.models import SalesOrder, SalesOrderLine
from sales.services import (
    evaluate_sales_order_line_reconciliation,
    approve_order_line_shortage_waiver_service,
)
from production.models import Production, ProductionBatch, ProductionRequest, Product
from packing.models import Inspection, Packet
from packing.services import create_packet_service
from dispatch.models import Dispatch, DispatchItem, DispatchPacket
from dispatch.services import generate_invoice_for_dispatch_service, confirm_delivery_service
from customers.models import Customer
from finished_stock.models import FinishedStockPacket

User = get_user_model()
admin_user, _ = User.objects.get_or_create(
    email="audit_lifecycle@veritas.com",
    defaults={"role": "admin", "is_staff": True}
)
admin_user.role = "admin"
admin_user.set_password("pass123")
admin_user.save()

product, _ = Product.objects.get_or_create(
    sr_number="SR-P3C-DLC-01",
    defaults={
        "product_name": "Dispatch Lifecycle Button",
        "description": "Lifecycle Audit Button 24L",
        "default_units_per_packet": 25,
    }
)

customer, _ = Customer.objects.get_or_create(
    customer_code="CUST-P3C-DLC",
    defaults={"name": "Lifecycle Audit Customer"}
)


def create_order_setup(ordered_quantity=1000, unit_price="10.00"):
    uid = uuid.uuid4().hex[:6]
    order = SalesOrder.objects.create(
        order_number=f"SO-DLC-{uid}",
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
        status="COMPLETED",
        created_by=admin_user,
    )
    return order, line, req, jc, uid


def main():
    print("=" * 80)
    print("PHASE 3C CORRECTIVE DISPATCH LIFECYCLE AUTOMATED TEST SUITE")
    print("=" * 80)

    # ------------------------------------------------------------------------------
    # SCENARIO A: Prepared dispatch gating
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO A] Prepared dispatch gating")
    order_a, line_a, req_a, jc_a, uid_a = create_order_setup(1000)
    batch_a = ProductionBatch.objects.create(
        production=jc_a,
        batch_number=f"B-SCA-{uid_a}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp_a = Inspection.objects.create(
        batch=batch_a,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )

    # Pack 1,000 units (40 packets of 25)
    for _ in range(40):
        create_packet_service(inspection=insp_a, units_in_packet=25, allocation_type="ORDER")

    line_a.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line_a)
    line_a.refresh_from_db()
    assert line_a.order_packed_quantity == 1000
    assert line_a.fulfilment_status == "PACKING_COMPLETE"

    # Create PREPARED Dispatch and DispatchItem for 1,000
    dsp_a = Dispatch.objects.create(sales_order=order_a, status="PREPARED")
    item_a = DispatchItem.objects.create(dispatch=dsp_a, sales_order_line=line_a, dispatched_quantity=1000)

    line_a.refresh_from_db()
    order_a.refresh_from_db()

    # Assert dispatched quantity remains 0
    assert line_a.dispatched_quantity == 0, f"Expected 0 dispatched qty, got {line_a.dispatched_quantity}"
    # Assert line is not fulfilled
    assert line_a.fulfilled_quantity == 0, f"Expected 0 fulfilled qty, got {line_a.fulfilled_quantity}"
    assert line_a.fulfilment_status != "FULFILLED", "Line must not be FULFILLED under PREPARED dispatch"
    assert line_a.fulfilment_status == "PACKING_COMPLETE"
    assert order_a.status == "CONFIRMED"

    # Assert invoice generation is blocked
    assert dsp_a.is_eligible_for_invoice is False
    try:
        generate_invoice_for_dispatch_service(dsp_a.id)
        assert False, "Should have blocked invoice generation for PREPARED dispatch"
    except ValidationError as e:
        assert "Goods must be DISPATCHED before an invoice can be generated" in str(e)
        print(">> [Scenario A Passed] PREPARED dispatch strictly gated: dispatched_qty=0, not fulfilled, invoice blocked.")

    # ------------------------------------------------------------------------------
    # SCENARIO B: Actual dispatch transition
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO B] Actual dispatch transition")
    # Transition the same Dispatch from Scenario A to DISPATCHED
    dsp_a.status = "DISPATCHED"
    dsp_a.save()

    line_a.refresh_from_db()
    order_a.refresh_from_db()

    # Assert dispatched quantity becomes 1,000
    assert line_a.dispatched_quantity == 1000, f"Expected 1000 dispatched qty, got {line_a.dispatched_quantity}"
    # Assert the line becomes FULFILLED
    assert line_a.fulfilled_quantity == 1000
    assert line_a.fulfilment_status == "FULFILLED"
    assert order_a.status == "DISPATCHED"

    # Assert invoice generation becomes eligible
    assert dsp_a.is_eligible_for_invoice is True
    invoice_b = generate_invoice_for_dispatch_service(dsp_a.id)
    assert invoice_b is not None
    assert invoice_b.total_amount == Decimal("10000.00")
    print(">> [Scenario B Passed] Transition to DISPATCHED updated dispatched_qty to 1000, line to FULFILLED, invoice generated.")

    # ------------------------------------------------------------------------------
    # SCENARIO C: Repeated saves
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO C] Repeated saves (no double-counting)")
    item_a.refresh_from_db()
    item_a.save()
    item_a.save()
    dsp_a.save()
    dsp_a.save()

    line_a.refresh_from_db()
    order_a.refresh_from_db()
    assert line_a.dispatched_quantity == 1000
    assert line_a.fulfilled_quantity == 1000
    assert line_a.fulfilment_status == "FULFILLED"
    assert order_a.status == "DISPATCHED"
    print(">> [Scenario C Passed] Repeated saves of Dispatch and DispatchItem confirmed idempotent; zero double-counting.")

    # ------------------------------------------------------------------------------
    # SCENARIO D: Multiple dispatches
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO D] Multiple dispatches (600 then 400)")
    order_d, line_d, req_d, jc_d, uid_d = create_order_setup(1000)
    batch_d = ProductionBatch.objects.create(
        production=jc_d,
        batch_number=f"B-SCD-{uid_d}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp_d = Inspection.objects.create(
        batch=batch_d,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )

    for _ in range(40):
        create_packet_service(inspection=insp_d, units_in_packet=25, allocation_type="ORDER")

    # Dispatch 1: 600 units in PREPARED
    dsp_d1 = Dispatch.objects.create(sales_order=order_d, status="PREPARED")
    item_d1 = DispatchItem.objects.create(dispatch=dsp_d1, sales_order_line=line_d, dispatched_quantity=600)

    line_d.refresh_from_db()
    assert line_d.dispatched_quantity == 0
    assert line_d.fulfilment_status != "FULFILLED"

    # Transition Dispatch 1 to DISPATCHED
    dsp_d1.status = "DISPATCHED"
    dsp_d1.save()

    line_d.refresh_from_db()
    order_d.refresh_from_db()
    assert line_d.dispatched_quantity == 600
    assert line_d.fulfilled_quantity == 600
    assert line_d.fulfilment_status == "PARTIALLY_DISPATCHED"
    assert line_d.fulfilment_status != "FULFILLED"
    assert order_d.status == "PARTIALLY_DISPATCHED"
    print(">> [Scenario D Step 1] 600 dispatched -> line is PARTIALLY_DISPATCHED (not fulfilled).")

    # Dispatch 2: 400 units in PREPARED
    dsp_d2 = Dispatch.objects.create(sales_order=order_d, status="PREPARED")
    item_d2 = DispatchItem.objects.create(dispatch=dsp_d2, sales_order_line=line_d, dispatched_quantity=400)

    line_d.refresh_from_db()
    assert line_d.dispatched_quantity == 600
    assert line_d.fulfilment_status == "PARTIALLY_DISPATCHED"

    # Transition Dispatch 2 to DISPATCHED
    dsp_d2.status = "DISPATCHED"
    dsp_d2.save()

    line_d.refresh_from_db()
    order_d.refresh_from_db()
    assert line_d.dispatched_quantity == 1000
    assert line_d.fulfilled_quantity == 1000
    assert line_d.fulfilment_status == "FULFILLED"
    assert order_d.status == "DISPATCHED"
    print(">> [Scenario D Passed] Line became FULFILLED only after second dispatch actually transitioned to DISPATCHED.")

    # ------------------------------------------------------------------------------
    # SCENARIO E: Prepared item edits/deletion
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO E] Prepared item edits/deletion")
    order_e, line_e, req_e, jc_e, uid_e = create_order_setup(1000)
    batch_e = ProductionBatch.objects.create(
        production=jc_e,
        batch_number=f"B-SCE-{uid_e}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp_e = Inspection.objects.create(
        batch=batch_e,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )

    for _ in range(40):
        create_packet_service(inspection=insp_e, units_in_packet=25, allocation_type="ORDER")

    # Initial available packed is 1,000
    assert line_e.available_packed_quantity == 1000

    # Create PREPARED dispatch with item of 500 units (20 packets of 25)
    dsp_e = Dispatch.objects.create(sales_order=order_e, status="PREPARED")
    item_e = DispatchItem.objects.create(dispatch=dsp_e, sales_order_line=line_e, dispatched_quantity=500)

    line_e.refresh_from_db()
    assert line_e.dispatched_quantity == 0
    assert line_e.fulfilled_quantity == 0
    assert line_e.available_packed_quantity == 500  # 500 locked into prepared dispatch
    assert item_e.packets.count() == 20

    # Edit PREPARED item to 300 units (12 packets)
    item_e.dispatched_quantity = 300
    item_e.save()

    line_e.refresh_from_db()
    assert line_e.dispatched_quantity == 0
    assert line_e.available_packed_quantity == 700  # 300 locked, 700 available
    assert item_e.packets.count() == 12

    # Delete PREPARED item
    item_e.delete()

    line_e.refresh_from_db()
    assert line_e.dispatched_quantity == 0
    assert line_e.fulfilled_quantity == 0
    assert line_e.available_packed_quantity == 1000  # all 1000 units restored to available
    assert DispatchPacket.objects.filter(dispatch_item__id=item_e.id).count() == 0  # zero orphaned packets
    print(">> [Scenario E Passed] PREPARED item edited & deleted cleanly: 0 fulfilment credited, packet allocations restored.")

    # ------------------------------------------------------------------------------
    # SCENARIO F: Dispatched item protection
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO F] Dispatched item protection (immutability & deletion block)")
    order_f, line_f, req_f, jc_f, uid_f = create_order_setup(1000)
    batch_f = ProductionBatch.objects.create(
        production=jc_f,
        batch_number=f"B-SCF-{uid_f}",
        planned_quantity=1000,
        status="INSPECTION_COMPLETE"
    )
    insp_f = Inspection.objects.create(
        batch=batch_f,
        accepted_quantity=1000,
        rejected_quantity=0,
        status="COMPLETED"
    )

    for _ in range(40):
        create_packet_service(inspection=insp_f, units_in_packet=25, allocation_type="ORDER")

    dsp_f = Dispatch.objects.create(sales_order=order_f, status="PREPARED")
    item_f = DispatchItem.objects.create(dispatch=dsp_f, sales_order_line=line_f, dispatched_quantity=1000)
    dsp_f.status = "DISPATCHED"
    dsp_f.save()

    # 1. Attempt to edit DISPATCHED item quantity
    item_f.refresh_from_db()
    item_f.dispatched_quantity = 800
    try:
        item_f.save()
        assert False, "Should have rejected editing quantity of DISPATCHED item"
    except ValidationError as e:
        assert "Cannot modify items of a dispatch that has already been DISPATCHED or DELIVERED" in str(e)
        print(">> [Scenario F.1 Passed] Direct edit on DISPATCHED item rejected safely.")

    # 2. Attempt to delete DISPATCHED item
    item_f.refresh_from_db()
    try:
        item_f.delete()
        assert False, "Should have rejected deleting DISPATCHED item"
    except ValidationError as e:
        assert "Cannot delete items from a dispatch that has already been DISPATCHED or DELIVERED" in str(e)
        print(">> [Scenario F.2 Passed] Deletion on DISPATCHED item rejected safely.")

    # 3. Attempt to delete DISPATCHED Dispatch
    dsp_f.refresh_from_db()
    try:
        dsp_f.delete()
        assert False, "Should have rejected deleting DISPATCHED dispatch"
    except ValidationError as e:
        assert "Cannot delete a dispatch that has already been DISPATCHED or DELIVERED" in str(e)
        print(">> [Scenario F.3 Passed] Deletion of DISPATCHED dispatch rejected safely.")

    # ------------------------------------------------------------------------------
    # SCENARIO G: Multi-line SalesOrder
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO G] Multi-line SalesOrder lifecycle aggregation")
    uid_g = uuid.uuid4().hex[:6]
    order_g = SalesOrder.objects.create(
        order_number=f"SO-DLG-{uid_g}",
        customer=customer,
        order_date=timezone.now().date(),
        status="CONFIRMED",
        created_by=admin_user,
    )
    line_g1 = SalesOrderLine.objects.create(
        sales_order=order_g,
        product=product,
        sr_number=product.sr_number,
        quantity=1000,
        unit_price=Decimal("10.00"),
        line_total=Decimal("10000.00"),
    )
    line_g2 = SalesOrderLine.objects.create(
        sales_order=order_g,
        product=product,
        sr_number=product.sr_number,
        quantity=1000,
        unit_price=Decimal("10.00"),
        line_total=Decimal("10000.00"),
    )

    req_g1 = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line_g1, product=product, requested_quantity=1000)
    req_g2 = ProductionRequest.objects.create(source_type="SALES_ORDER", sales_order_line=line_g2, product=product, requested_quantity=1000)

    jc_g1 = Production.objects.create(production_request=req_g1, product=product, planned_quantity=1000, status="COMPLETED", created_by=admin_user)
    jc_g2 = Production.objects.create(production_request=req_g2, product=product, planned_quantity=1000, status="COMPLETED", created_by=admin_user)

    batch_g1 = ProductionBatch.objects.create(production=jc_g1, batch_number=f"B-SCG1-{uid_g}", planned_quantity=1000, status="INSPECTION_COMPLETE")
    batch_g2 = ProductionBatch.objects.create(production=jc_g2, batch_number=f"B-SCG2-{uid_g}", planned_quantity=1000, status="INSPECTION_COMPLETE")

    insp_g1 = Inspection.objects.create(batch=batch_g1, accepted_quantity=1000, rejected_quantity=0, status="COMPLETED")
    insp_g2 = Inspection.objects.create(batch=batch_g2, accepted_quantity=1000, rejected_quantity=0, status="COMPLETED")

    for _ in range(40):
        create_packet_service(inspection=insp_g1, units_in_packet=25, allocation_type="ORDER")
        create_packet_service(inspection=insp_g2, units_in_packet=25, allocation_type="ORDER")

    # Order has 2 lines of 1,000 -> Total order quantity = 2,000
    assert order_g.total_order_quantity == 2000

    # Dispatch Line 1 fully (1,000), leave Line 2 undispatched
    dsp_g1 = Dispatch.objects.create(sales_order=order_g, status="PREPARED")
    item_g1 = DispatchItem.objects.create(dispatch=dsp_g1, sales_order_line=line_g1, dispatched_quantity=1000)
    dsp_g1.status = "DISPATCHED"
    dsp_g1.save()

    line_g1.refresh_from_db()
    line_g2.refresh_from_db()
    order_g.refresh_from_db()

    # Assert Line 1 is fulfilled, Line 2 is not, and SalesOrder is PARTIALLY_DISPATCHED
    assert line_g1.fulfilment_status == "FULFILLED", "Line 1 must be FULFILLED"
    assert line_g2.fulfilment_status != "FULFILLED", "Line 2 must NOT be FULFILLED"
    assert order_g.status == "PARTIALLY_DISPATCHED", f"Order must be PARTIALLY_DISPATCHED, got {order_g.status}"
    assert order_g.status != "DISPATCHED"
    print(">> [Scenario G Step 1] Line 1 fulfilled, Line 2 undispatched -> Order is PARTIALLY_DISPATCHED.")

    # Dispatch Line 2 fully (1,000)
    dsp_g2 = Dispatch.objects.create(sales_order=order_g, status="PREPARED")
    item_g2 = DispatchItem.objects.create(dispatch=dsp_g2, sales_order_line=line_g2, dispatched_quantity=1000)
    dsp_g2.status = "DISPATCHED"
    dsp_g2.save()

    line_g2.refresh_from_db()
    order_g.refresh_from_db()

    assert line_g2.fulfilment_status == "FULFILLED", "Line 2 must be FULFILLED"
    assert order_g.status == "DISPATCHED", f"Order must be DISPATCHED once all lines met target, got {order_g.status}"
    print(">> [Scenario G Passed] Multi-line aggregation verified: order became DISPATCHED only when both lines completed.")

    # ------------------------------------------------------------------------------
    # SCENARIO H: Shortage waiver aggregation & approval evidence hardening
    # ------------------------------------------------------------------------------
    print("\n[SCENARIO H] Shortage waiver aggregation & approval evidence hardening")
    # Order target 1,000, accepted production 800
    order_h, line_h, req_h, jc_h, uid_h = create_order_setup(1000)
    batch_h = ProductionBatch.objects.create(
        production=jc_h,
        batch_number=f"B-SCH-{uid_h}",
        planned_quantity=800,
        status="INSPECTION_COMPLETE"
    )
    insp_h = Inspection.objects.create(
        batch=batch_h,
        accepted_quantity=800,
        rejected_quantity=0,
        status="COMPLETED"
    )

    for _ in range(32):
        create_packet_service(inspection=insp_h, units_in_packet=25, allocation_type="ORDER")

    line_h.refresh_from_db()
    evaluate_sales_order_line_reconciliation(line_h)
    line_h.refresh_from_db()
    assert line_h.cumulative_accepted_quantity == 800
    assert line_h.fulfilment_status == "SHORTAGE_PENDING_APPROVAL"

    # 1. Incomplete approval metadata checks:
    # 1a. Generic approved_by or single audit field must NOT activate shortage waiver
    line_h.is_shortage_waived = True
    line_h.approved_by = admin_user
    line_h.save()
    assert line_h.has_valid_shortage_waiver is False
    assert line_h.effective_fulfilment_target == 1000, "Generic approved_by must NOT activate shortage waiver"
    print(">> [Scenario H.1a Passed] Generic approved_by independently failed to activate waiver; effective target remains 1000.")

    # Reset test line flag
    line_h.is_shortage_waived = False
    line_h.save()

    # 1b. Missing customer approval reference must fail
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            customer_approval_ref="",
            reason="Valid reason",
        )
        assert False, "Should have rejected empty customer_approval_ref"
    except (ValidationError, DRFValidationError) as e:
        assert "Customer approval reference or documented evidence is mandatory" in str(e)
        print(">> [Scenario H.1b Passed] Missing customer approval reference rejected.")

    # 1c. Missing reason/notes must fail
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            customer_approval_ref=f"WAIVER-{uid_h}",
            reason="",
            notes="",
        )
        assert False, "Should have rejected empty reason/notes"
    except (ValidationError, DRFValidationError) as e:
        assert "Approval notes or documented business reason are mandatory" in str(e)
        print(">> [Scenario H.1c Passed] Missing reason/notes rejected.")

    # 1d. Invalid waived_quantity <= 0 must fail
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            customer_approval_ref=f"WAIVER-{uid_h}",
            reason="Shortage agreed",
            waived_quantity=0,
        )
        assert False, "Should have rejected waived_quantity=0"
    except (ValidationError, DRFValidationError) as e:
        assert "Waived quantity must be greater than zero" in str(e)
        print(">> [Scenario H.1d Passed] Non-positive waived quantity rejected.")

    # 1e. Waived quantity exceeding actual outstanding shortage (250 > 200) must fail
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            customer_approval_ref=f"WAIVER-{uid_h}",
            reason="Shortage agreed",
            waived_quantity=250,
        )
        assert False, "Should have rejected waived_quantity (250) exceeding shortage (200)"
    except (ValidationError, DRFValidationError) as e:
        assert "cannot exceed actual outstanding shortage" in str(e)
        print(">> [Scenario H.1e Passed] Waived quantity exceeding actual outstanding shortage rejected.")

    # 1f. Verify generic customer_approval_ref or approval_reason CANNOT activate has_valid_shortage_waiver
    line_h.is_shortage_waived = True
    line_h.waived_quantity = 200
    line_h.shortage_waiver_by = admin_user
    line_h.shortage_waiver_date = timezone.now()
    line_h.shortage_waiver_customer_ref = ""
    line_h.shortage_waiver_notes = ""
    line_h.customer_approval_ref = f"GENERIC-REF-{uid_h}"
    line_h.approval_reason = "Generic reason from Option A"
    line_h.save()
    assert line_h.has_valid_shortage_waiver is False, "Generic customer_approval_ref/approval_reason must NOT activate shortage waiver"
    # Clean up test line
    line_h.is_shortage_waived = False
    line_h.waived_quantity = None
    line_h.customer_approval_ref = ""
    line_h.approval_reason = ""
    line_h.save()
    print(">> [Scenario H.1f Passed] Generic Option A fields confirmed unable to activate shortage waiver.")

    # 2. Valid formal approval:
    waived_line = approve_order_line_shortage_waiver_service(
        sales_order_line_id=line_h.id,
        user=admin_user,
        waived_quantity=200,
        reason="Customer agreed to close order at 800 units due to fabric shortage",
        customer_approval_ref=f"WAIVER-PO-{uid_h}",
    )

    # Assert complete waiver evidence is stored explicitly
    assert waived_line.has_valid_shortage_waiver is True
    assert waived_line.waived_quantity == 200, f"Expected explicit waived_quantity 200, got {waived_line.waived_quantity}"
    assert waived_line.shortage_waiver_by == admin_user
    assert waived_line.shortage_waiver_customer_ref == f"WAIVER-PO-{uid_h}"
    assert waived_line.shortage_waiver_notes == "Customer agreed to close order at 800 units due to fabric shortage"
    assert waived_line.quantity == 1000, "Original quantity must remain immutable"
    assert waived_line.effective_fulfilment_target == 800, f"Expected effective target 800, got {waived_line.effective_fulfilment_target}"
    assert order_h.total_order_quantity == 800
    print(">> [Scenario H.2 Passed] Valid formal approval: 200 waived explicitly, effective target=800, original quantity=1000 immutable.")

    # 3. Repeated approval (idempotency check):
    waived_line_again = approve_order_line_shortage_waiver_service(
        sales_order_line_id=line_h.id,
        user=admin_user,
        waived_quantity=200,
        reason="Customer agreed to close order at 800 units due to fabric shortage",
        customer_approval_ref=f"WAIVER-PO-{uid_h}",
    )
    assert waived_line_again.waived_quantity == 200
    assert waived_line_again.effective_fulfilment_target == 800
    print(">> [Scenario H.3a Passed] Identical repeated approval call executed idempotently without error or corruption.")

    # 3b. Attempting to change/overwrite approved waiver evidence must be rejected:
    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            waived_quantity=100,  # Changed quantity
            reason="Customer agreed to close order at 800 units due to fabric shortage",
            customer_approval_ref=f"WAIVER-PO-{uid_h}",
        )
        assert False, "Should have rejected attempt to alter approved waived quantity"
    except (ValidationError, DRFValidationError) as e:
        assert "already has an approved shortage waiver" in str(e)
        assert "cannot be modified or overwritten" in str(e)
        print(">> [Scenario H.3b Passed] Attempt to alter approved waived quantity rejected; waiver not overwritten.")

    try:
        approve_order_line_shortage_waiver_service(
            sales_order_line_id=line_h.id,
            user=admin_user,
            waived_quantity=200,
            reason="Different reason",
            customer_approval_ref=f"DIFFERENT-REF-{uid_h}",
        )
        assert False, "Should have rejected attempt to alter customer reference"
    except (ValidationError, DRFValidationError) as e:
        assert "already has an approved shortage waiver" in str(e)
        assert "cannot be modified or overwritten" in str(e)
        print(">> [Scenario H.3c Passed] Attempt to alter customer reference rejected; waiver not overwritten.")

    # 4. Subsequent accepted production after waiver:
    # Suppose 50 more units are later produced/accepted under a recovery batch (bringing accepted to 850)
    batch_h_extra = ProductionBatch.objects.create(
        production=jc_h,
        batch_number=f"B-SCH-EXT-{uid_h}",
        planned_quantity=50,
        status="INSPECTION_COMPLETE"
    )
    insp_h_extra = Inspection.objects.create(
        batch=batch_h_extra,
        accepted_quantity=50,
        rejected_quantity=0,
        status="COMPLETED"
    )
    waived_line.refresh_from_db()
    evaluate_sales_order_line_reconciliation(waived_line)
    waived_line.refresh_from_db()

    assert waived_line.cumulative_accepted_quantity == 850
    # Crucial test: Customer's approved commercial target of 800 must NOT dynamically change to 850!
    assert waived_line.waived_quantity == 200, "Stored waived quantity must remain explicitly 200"
    assert waived_line.effective_fulfilment_target == 800, f"Expected target 800, got {waived_line.effective_fulfilment_target}"
    assert order_h.total_order_quantity == 800
    print(">> [Scenario H.4 Passed] Subsequent accepted production (800 -> 850) did NOT alter approved commercial target (800).")

    # 5. Before dispatching 800: assert line and SalesOrder are NOT fully dispatched
    assert waived_line.dispatched_quantity == 0
    assert waived_line.fulfilment_status == "SHORTAGE_WAIVED"
    assert waived_line.fulfilment_status != "FULFILLED"
    assert order_h.status == "CONFIRMED"
    assert order_h.status != "DISPATCHED"

    # 6. Dispatch 800 units
    dsp_h = Dispatch.objects.create(sales_order=order_h, status="PREPARED")
    item_h = DispatchItem.objects.create(dispatch=dsp_h, sales_order_line=waived_line, dispatched_quantity=800)
    dsp_h.status = "DISPATCHED"
    dsp_h.save()

    waived_line.refresh_from_db()
    order_h.refresh_from_db()

    # After dispatching 800, assert both reflect completion
    assert waived_line.dispatched_quantity == 800
    assert waived_line.fulfilled_quantity == 800
    assert waived_line.fulfilment_status == "FULFILLED"
    assert order_h.status == "DISPATCHED"

    # Assert invoiced quantity never exceeds actual dispatched quantity (800)
    invoice_h = generate_invoice_for_dispatch_service(dsp_h.id)
    assert invoice_h is not None
    total_invoiced_qty = sum(item.quantity for item in invoice_h.items.all())
    assert total_invoiced_qty == 800, f"Expected 800 invoiced, got {total_invoiced_qty}"
    assert total_invoiced_qty == waived_line.dispatched_quantity
    print(">> [Scenario H.5 Passed] Shortage waiver completed: 800 dispatched -> line & order complete; invoiced exactly 800.")

    print("\n" + "=" * 80)
    print("ALL LIFECYCLE TESTS (A THROUGH H) PASSED WITH 100% SUCCESS.")
    print("=" * 80)


if __name__ == "__main__":
    main()
