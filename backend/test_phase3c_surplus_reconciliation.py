"""
Phase 3C Verification Suite: Cumulative Order-Level Surplus Reconciliation and Lifecycle Verification.

Covers:
1. Exact fulfilment (no commercial surplus; inspection complete, not fulfilled until dispatched).
2. Single-batch surplus.
3. Multi-batch cumulative surplus.
4. Batch exceeding plan while another batch remains pending (no premature surplus).
5. Customer-approved excess (Option A) with customer approval reference and agreed target update.
6. Surplus retained as finished stock (Option B) with stock packets created and provenance intact.
7. Provenance verification across stock packets and finished stock inventory.
8. Duplicate allocation and over-packing prevention.
9. API endpoints, authorization, and validation.
10. Scenario A: Exact fulfilment (Order 1,000, Accepted 1,000 -> inspection complete, NOT fulfilled).
11. Scenario B: Partial dispatch (Order 1,000, Dispatched 600 -> PARTIALLY_DISPATCHED, NOT fulfilled).
12. Scenario C: Multiple dispatches (Dispatch 600 then 400 -> FULFILLED only after second dispatch).
13. Scenario D: Approved excess (Order 1,000, Approved 1,100 -> 0 unresolved surplus; dispatch 1,000 not fulfilled; dispatch 100 -> fulfilled).
14. Scenario E: Surplus retained as stock (Order 1,000, Accepted 1,100, 100 stock created -> 0 unresolved surplus, no duplicate stock creation).
15. Scenario F: New excess after earlier decision (Target 1,100, Accepted 1,200 -> new 100 unresolved surplus detected).
"""

import os
import sys
import uuid
from decimal import Decimal

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
import django
django.setup()

from django.utils import timezone
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from rest_framework import status

from sales.models import SalesOrder, SalesOrderLine
from sales.services import (
    evaluate_sales_order_line_reconciliation,
    approve_order_surplus_service,
    retain_order_surplus_as_stock_service,
)
from production.models import Production, ProductionBatch, ProductionRequest, Product
from packing.models import Inspection, Packet
from packing.services import create_packet_service
from finished_stock.models import FinishedStockPacket
from dispatch.models import Dispatch, DispatchItem
from customers.models import Customer

User = get_user_model()
admin_user, _ = User.objects.get_or_create(email="admin_p3c@veritas.com", defaults={"role": "admin", "is_staff": True})
admin_user.role = "admin"
admin_user.set_password("pass123")
admin_user.save()
client = APIClient()
client.force_authenticate(user=admin_user)

customer, _ = Customer.objects.get_or_create(customer_code="CUST-P3C-01", defaults={"name": "Surplus Audit Customer"})
product, _ = Product.objects.get_or_create(
    sr_number="SR-P3C-BTN-01",
    defaults={"product_name": "Surplus Audit Button 24L", "category": "Button", "default_units_per_packet": 25}
)

def create_order_setup(ordered_qty, unit_price="120.00"):
    uid = uuid.uuid4().hex[:6].upper()
    order = SalesOrder.objects.create(
        order_number=f"SO-P3C-{uid}",
        customer=customer,
        order_date=timezone.localdate(),
        status="CONFIRMED",
        created_by=admin_user,
    )
    line = SalesOrderLine.objects.create(
        sales_order=order,
        product=product,
        sr_number=product.sr_number,
        quantity=ordered_qty,
        unit_price=Decimal(unit_price),
        line_total=Decimal(unit_price) * ordered_qty,
    )
    req = ProductionRequest.objects.create(
        source_type="SALES_ORDER",
        sales_order_line=line,
        product=product,
        requested_quantity=ordered_qty,
    )
    jc = Production.objects.create(
        production_request=req,
        product=product,
        planned_quantity=ordered_qty,
        status="IN_PROGRESS",
        created_by=admin_user,
    )
    return order, line, req, jc, uid


print("=" * 80)
print("PHASE 3C CUMULATIVE SURPLUS RECONCILIATION & LIFECYCLE VERIFICATION SUITE")
print("=" * 80)

# ------------------------------------------------------------------------------
# TEST 1: Exact Fulfilment Lifecycle (Order 1000, Accepted 1000)
# ------------------------------------------------------------------------------
print("\n[TEST 1] Exact fulfilment (cumulative accepted equals ordered quantity)")
_, line1, _, jc1, uid1 = create_order_setup(1000)
b1 = ProductionBatch.objects.create(production=jc1, batch_number=f"B1-1-{uid1}", planned_quantity=1000, status="INSPECTION_COMPLETE")
insp1 = Inspection.objects.create(batch=b1, accepted_quantity=1000, rejected_quantity=0, status="COMPLETED")

line1.refresh_from_db()
evaluate_sales_order_line_reconciliation(line1)
line1.refresh_from_db()

assert line1.cumulative_accepted_quantity == 1000
assert line1.has_pending_production is False
assert line1.commercial_surplus_quantity == 0
assert line1.unresolved_surplus_quantity == 0
assert line1.surplus_pending_decision is False
# Must be INSPECTION_COMPLETE, NOT FULFILLED!
assert line1.fulfilment_status == "INSPECTION_COMPLETE"
print(">> [1 Passed] Exact production/inspection reaching 1000/1000 marks INSPECTION_COMPLETE (NOT commercially fulfilled before dispatch).")

# ------------------------------------------------------------------------------
# TEST 2: Single-Batch Surplus
# ------------------------------------------------------------------------------
print("\n[TEST 2] Single-batch surplus (ordered 1000, accepted 1150 in one batch)")
_, line2, _, jc2, uid2 = create_order_setup(1000)
b2 = ProductionBatch.objects.create(production=jc2, batch_number=f"B1-2-{uid2}", planned_quantity=1000, status="INSPECTION_COMPLETE")
insp2 = Inspection.objects.create(batch=b2, accepted_quantity=1150, rejected_quantity=0, status="COMPLETED")

line2.refresh_from_db()
evaluate_sales_order_line_reconciliation(line2)
line2.refresh_from_db()

assert line2.cumulative_accepted_quantity == 1150
assert line2.has_pending_production is False
assert line2.commercial_surplus_quantity == 150
assert line2.unresolved_surplus_quantity == 150
assert line2.surplus_pending_decision is True
assert line2.fulfilment_status == "SURPLUS_PENDING_DECISION"
print(f">> [2 Passed] Single batch surplus calculated: {line2.commercial_surplus_quantity} units gross. Status: SURPLUS_PENDING_DECISION")

# ------------------------------------------------------------------------------
# TEST 3: Multi-Batch Cumulative Surplus
# ------------------------------------------------------------------------------
print("\n[TEST 3] Multi-batch cumulative surplus (Batch 1: 600, Batch 2: 550 = 1150 total)")
_, line3, _, jc3, uid3 = create_order_setup(1000)
b3_1 = ProductionBatch.objects.create(production=jc3, batch_number=f"B1-3-{uid3}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp3_1 = Inspection.objects.create(batch=b3_1, accepted_quantity=600, rejected_quantity=0, status="COMPLETED")

b3_2 = ProductionBatch.objects.create(production=jc3, batch_number=f"B2-3-{uid3}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp3_2 = Inspection.objects.create(batch=b3_2, accepted_quantity=550, rejected_quantity=0, status="COMPLETED")

line3.refresh_from_db()
evaluate_sales_order_line_reconciliation(line3)
line3.refresh_from_db()

assert line3.cumulative_accepted_quantity == 1150
assert line3.has_pending_production is False
assert line3.commercial_surplus_quantity == 150
assert line3.surplus_pending_decision is True
print(">> [3 Passed] Multi-batch aggregation (600 + 550 = 1150) yielded 150 cumulative surplus.")

# ------------------------------------------------------------------------------
# TEST 4: Batch Exceeding Plan While Another Batch Remains Pending
# ------------------------------------------------------------------------------
print("\n[TEST 4] Batch 1 exceeding plan (600/500) while Batch 2 is still in progress")
_, line4, _, jc4, uid4 = create_order_setup(1000)
b4_1 = ProductionBatch.objects.create(production=jc4, batch_number=f"B1-4-{uid4}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp4_1 = Inspection.objects.create(batch=b4_1, accepted_quantity=600, rejected_quantity=0, status="COMPLETED")

b4_2 = ProductionBatch.objects.create(production=jc4, batch_number=f"B2-4-{uid4}", planned_quantity=500, status="IN_PROGRESS")

line4.refresh_from_db()
evaluate_sales_order_line_reconciliation(line4)
line4.refresh_from_db()

assert line4.has_pending_production is True
assert line4.commercial_surplus_quantity == 0
assert line4.unresolved_surplus_quantity == 0
assert line4.surplus_pending_decision is False
assert line4.fulfilment_status == "PARTIALLY_PRODUCED"
print(">> [4 Passed] Crucial safeguard confirmed: Surplus is NOT triggered while Batch 2 is in flight.")

# ------------------------------------------------------------------------------
# TEST 5: Option A — Customer Accepts Commercial Excess
# ------------------------------------------------------------------------------
print("\n[TEST 5] Option A: Customer accepts commercial excess")
_, line5, _, jc5, uid5 = create_order_setup(1000, unit_price="150.00")
b5 = ProductionBatch.objects.create(production=jc5, batch_number=f"B1-5-{uid5}", planned_quantity=1000, status="INSPECTION_COMPLETE")
insp5 = Inspection.objects.create(batch=b5, accepted_quantity=1100, rejected_quantity=0, status="COMPLETED")

line5.refresh_from_db()
evaluate_sales_order_line_reconciliation(line5)

# Attempt approval without reference should fail
try:
    approve_order_surplus_service(
        sales_order_line_id=line5.id,
        customer_approval_ref="",
        user=admin_user,
    )
    assert False, "Should have rejected empty customer_approval_ref"
except Exception as e:
    assert "Customer approval reference is mandatory" in str(e)
    print(">> [5.1 Passed] Blocked Option A without customer approval reference.")

# Approve excess
updated_line5 = approve_order_surplus_service(
    sales_order_line_id=line5.id,
    customer_approval_ref=f"PO-AMEND-{uid5}",
    customer_approval_notes="Customer accepted all 100 extra units with 5% discount",
    agreed_excess_unit_price=Decimal("142.50"),
    approval_reason="Agreed over-delivery",
    user=admin_user,
)

assert updated_line5.quantity == 1000  # Original immutable!
assert updated_line5.agreed_fulfilment_quantity == 1100
assert updated_line5.agreed_excess_unit_price == Decimal("142.50")
assert updated_line5.customer_approval_ref == f"PO-AMEND-{uid5}"
assert updated_line5.approved_by == admin_user
assert updated_line5.fulfilment_status == "APPROVED_EXCESS"
assert updated_line5.unresolved_surplus_quantity == 0
assert updated_line5.surplus_pending_decision is False
print(f">> [5.2 Passed] Option A approved: Agreed target updated from 1000 to {updated_line5.agreed_fulfilment_quantity} at INR {updated_line5.agreed_excess_unit_price}.")

# ------------------------------------------------------------------------------
# TEST 6: Option B — Retain Surplus as Finished Stock
# ------------------------------------------------------------------------------
print("\n[TEST 6] Option B: Customer declines excess; retain as finished stock")
_, line6, _, jc6, uid6 = create_order_setup(1000)
b6 = ProductionBatch.objects.create(production=jc6, batch_number=f"B1-6-{uid6}", planned_quantity=1000, status="INSPECTION_COMPLETE")
insp6 = Inspection.objects.create(batch=b6, accepted_quantity=1100, rejected_quantity=0, status="COMPLETED")

line6.refresh_from_db()
evaluate_sales_order_line_reconciliation(line6)

# Pack unambiguous 1000 units first as ORDER packets
for _ in range(40):
    create_packet_service(inspection=insp6, units_in_packet=25, allocation_type="ORDER")

insp6.refresh_from_db()
assert insp6.accepted_packed_quantity == 1000
assert insp6.remaining_to_pack == 100

# Execute Option B
updated_line6, stock_packets = retain_order_surplus_as_stock_service(
    sales_order_line_id=line6.id,
    user=admin_user,
    approval_reason="Customer strictly requires 1000 units; excess retained as stock",
    units_per_packet=25,
)

assert updated_line6.quantity == 1000
assert updated_line6.agreed_fulfilment_quantity == 1000
assert updated_line6.fulfilment_status == "SURPLUS_RETAINED_AS_STOCK"
assert len(stock_packets) == 4  # 100 units / 25 per packet = 4 stock packets
assert updated_line6.unresolved_surplus_quantity == 0
print(f">> [6 Passed] Option B executed: Created {len(stock_packets)} STOCK packets for 100 surplus units. Order target preserved at 1000. Unresolved surplus: 0.")

# ------------------------------------------------------------------------------
# TEST 7: Provenance Verification on Surplus Stock Packets
# ------------------------------------------------------------------------------
print("\n[TEST 7] Provenance verification on created surplus stock packets")
for pkt in stock_packets:
    assert pkt.allocation_type == "STOCK"
    assert pkt.quality_grade == "FIRST_QUALITY"
    assert pkt.reservation_status == "UNRESERVED"
    assert pkt.originating_sales_order_line == line6
    assert pkt.originating_job_card == jc6
    assert pkt.originating_batch == b6
    assert pkt.inspection == insp6
    assert pkt.sales_order_line is None  # Unreserved for any general stock use

    # Verify 1:1 FinishedStockPacket synchronization
    fsp = FinishedStockPacket.objects.get(packet=pkt)
    assert fsp.status == "IN_STOCK"
print(">> [7 Passed] Full provenance verified: originating order, job card, batch, inspection, and UNRESERVED IN_STOCK status.")

# ------------------------------------------------------------------------------
# TEST 8: Prevention of ORDER Over-Packing Beyond Agreed Requirement
# ------------------------------------------------------------------------------
print("\n[TEST 8] Prevention of ORDER over-packing beyond agreed requirement")
# Try creating an ORDER packet for line6 when all 1000 units are already packed
try:
    dummy_insp = Inspection.objects.create(batch=b6, accepted_quantity=25, rejected_quantity=0, status="COMPLETED")
    create_packet_service(
        inspection=dummy_insp,
        units_in_packet=25,
        allocation_type="ORDER",
        sales_order_line=line6,
    )
    assert False, "Should have blocked creating ORDER packet beyond agreed target"
except ValidationError as e:
    assert "Agreed fulfilment target is 1000" in str(e) or "Only 0 units remain" in str(e)
    print(">> [8 Passed] Model clean() strictly blocked creating ORDER packets beyond agreed fulfilment requirement.")

# ------------------------------------------------------------------------------
# TEST 9: API Validation and Authorization
# ------------------------------------------------------------------------------
print("\n[TEST 9] API endpoints, validation, and authorization")
_, line9, _, jc9, uid9 = create_order_setup(500)
b9 = ProductionBatch.objects.create(production=jc9, batch_number=f"B1-9-{uid9}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp9 = Inspection.objects.create(batch=b9, accepted_quantity=600, rejected_quantity=0, status="COMPLETED")

# 9.1 Unauthenticated request blocked
anon_client = APIClient()
res_anon = anon_client.get(f"/api/sales-order-lines/{line9.id}/reconciliation/")
assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED
print(">> [9.1 Passed] Unauthenticated reconciliation request blocked with HTTP 401.")

# 9.2 GET reconciliation
res_rec = client.get(f"/api/sales-order-lines/{line9.id}/reconciliation/")
assert res_rec.status_code == status.HTTP_200_OK
rec_data = res_rec.data
assert rec_data["ordered_quantity"] == 500
assert rec_data["cumulative_accepted_quantity"] == 600
assert rec_data["commercial_surplus_quantity"] == 100
assert rec_data["surplus_pending_decision"] is True
assert rec_data["available_actions"] == ["APPROVE_EXCESS", "RETAIN_AS_STOCK"]
print(f">> [9.2 Passed] GET /api/sales-order-lines/{line9.id}/reconciliation/ returned accurate metrics: Surplus = {rec_data['commercial_surplus_quantity']}")

# 9.3 POST resolve-surplus without decision
res_bad = client.post(f"/api/sales-order-lines/{line9.id}/resolve-surplus/", {}, format="json")
assert res_bad.status_code == status.HTTP_400_BAD_REQUEST

# 9.4 POST resolve-surplus Option A via API
res_opt_a = client.post(
    f"/api/sales-order-lines/{line9.id}/resolve-surplus/",
    {
        "decision": "APPROVE_EXCESS",
        "customer_approval_ref": f"API-PO-{uid9}",
        "customer_approval_notes": "Approved via DRF API endpoint",
        "agreed_excess_unit_price": "115.00",
    },
    format="json",
)
assert res_opt_a.status_code == status.HTTP_200_OK
assert res_opt_a.data["order_line"]["agreed_fulfilment_quantity"] == 600
assert res_opt_a.data["order_line"]["fulfilment_status"] == "APPROVED_EXCESS"
print(">> [9.3 Passed] POST /resolve-surplus (APPROVE_EXCESS) successfully executed via API.")

# ==============================================================================
# SECTION 3: DEDICATED VERIFICATION OF SCENARIOS A THROUGH F
# ==============================================================================
print("\n" + "=" * 80)
print("SECTION 3: ISOLATED VERIFICATION OF SCENARIOS A THROUGH F")
print("=" * 80)

# ------------------------------------------------------------------------------
# SCENARIO A: Exact fulfilment
# Order: 1,000, Accepted: 1,000
# Result: inspection complete, no surplus, but NOT fulfilled until 1,000 are dispatched.
# ------------------------------------------------------------------------------
print("\n[SCENARIO A] Exact Fulfilment")
order_a, line_a, _, jc_a, uid_a = create_order_setup(1000)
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

line_a.refresh_from_db()
evaluate_sales_order_line_reconciliation(line_a)
line_a.refresh_from_db()

assert line_a.cumulative_accepted_quantity == 1000
assert line_a.commercial_surplus_quantity == 0
assert line_a.unresolved_surplus_quantity == 0
assert line_a.surplus_pending_decision is False
assert line_a.fulfilment_status == "INSPECTION_COMPLETE"
assert line_a.fulfilment_status != "FULFILLED"
assert line_a.dispatched_quantity == 0
print(">> [Scenario A Passed] 1000 ordered, 1000 accepted -> INSPECTION_COMPLETE, 0 surplus, NOT fulfilled.")

# ------------------------------------------------------------------------------
# SCENARIO B: Partial dispatch
# Order/agreed target: 1,000, Accepted: 1,000, Packed: 1,000, Dispatched: 600
# Result: 600 dispatched, 400 outstanding, line NOT fulfilled (PARTIALLY_DISPATCHED).
# ------------------------------------------------------------------------------
print("\n[SCENARIO B] Partial Dispatch")
order_b, line_b, _, jc_b, uid_b = create_order_setup(1000)
batch_b = ProductionBatch.objects.create(
    production=jc_b,
    batch_number=f"B-SCB-{uid_b}",
    planned_quantity=1000,
    status="INSPECTION_COMPLETE"
)
insp_b = Inspection.objects.create(
    batch=batch_b,
    accepted_quantity=1000,
    rejected_quantity=0,
    status="COMPLETED"
)

# Pack all 1000 units (40 packets of 25)
for _ in range(40):
    create_packet_service(inspection=insp_b, units_in_packet=25, allocation_type="ORDER")

line_b.refresh_from_db()
evaluate_sales_order_line_reconciliation(line_b)
line_b.refresh_from_db()
assert line_b.order_packed_quantity == 1000
assert line_b.fulfilment_status == "PACKING_COMPLETE"

# Dispatch 600 units
dsp_b = Dispatch.objects.create(
    sales_order=order_b,
    status="PREPARED",
)
item_b = DispatchItem.objects.create(
    dispatch=dsp_b,
    sales_order_line=line_b,
    dispatched_quantity=600,
)
dsp_b.status = "DISPATCHED"
dsp_b.save()

line_b.refresh_from_db()
order_b.refresh_from_db()
assert line_b.dispatched_quantity == 600
assert line_b.fulfilled_quantity == 600
assert line_b.remaining_to_dispatch == 400
assert line_b.fulfilment_status == "PARTIALLY_DISPATCHED"
assert line_b.fulfilment_status != "FULFILLED"
assert order_b.status == "PARTIALLY_DISPATCHED"
print(f">> [Scenario B Passed] 600 dispatched, 400 outstanding -> PARTIALLY_DISPATCHED, NOT fulfilled.")

# ------------------------------------------------------------------------------
# SCENARIO C: Multiple dispatches
# First dispatch: 600, Second dispatch: 400
# Result: line becomes FULFILLED only after the second dispatch is recorded.
# ------------------------------------------------------------------------------
print("\n[SCENARIO C] Multiple Dispatches")
order_c, line_c, _, jc_c, uid_c = create_order_setup(1000)
batch_c = ProductionBatch.objects.create(
    production=jc_c,
    batch_number=f"B-SCC-{uid_c}",
    planned_quantity=1000,
    status="INSPECTION_COMPLETE"
)
insp_c = Inspection.objects.create(
    batch=batch_c,
    accepted_quantity=1000,
    rejected_quantity=0,
    status="COMPLETED"
)

# Pack all 1000 units (40 packets of 25)
for _ in range(40):
    create_packet_service(inspection=insp_c, units_in_packet=25, allocation_type="ORDER")

# First dispatch: 600 units
dsp_c1 = Dispatch.objects.create(sales_order=order_c, status="PREPARED")
item_c1 = DispatchItem.objects.create(dispatch=dsp_c1, sales_order_line=line_c, dispatched_quantity=600)
dsp_c1.status = "DISPATCHED"
dsp_c1.save()

line_c.refresh_from_db()
assert line_c.dispatched_quantity == 600
assert line_c.remaining_to_dispatch == 400
assert line_c.fulfilment_status == "PARTIALLY_DISPATCHED"
assert line_c.fulfilment_status != "FULFILLED"
print(">> [Scenario C Step 1] 600 dispatched -> line is PARTIALLY_DISPATCHED (not fulfilled).")

# Second dispatch: 400 units
dsp_c2 = Dispatch.objects.create(sales_order=order_c, status="PREPARED")
item_c2 = DispatchItem.objects.create(dispatch=dsp_c2, sales_order_line=line_c, dispatched_quantity=400)
dsp_c2.status = "DISPATCHED"
dsp_c2.save()

line_c.refresh_from_db()
order_c.refresh_from_db()
assert line_c.dispatched_quantity == 1000
assert line_c.fulfilled_quantity == 1000
assert line_c.remaining_to_dispatch == 0
assert line_c.fulfilment_status == "FULFILLED"
assert order_c.status == "DISPATCHED"
print(">> [Scenario C Passed] Second dispatch of 400 completed -> line successfully transitioned to FULFILLED.")

# ------------------------------------------------------------------------------
# SCENARIO D: Approved excess
# Original order: 1,000, Accepted: 1,100
# Customer approves excess. Agreed target: 1,100
# Result: zero unresolved surplus; no repeated commercial prompt.
# After dispatching 1,000, the line is not fulfilled.
# After dispatching the remaining 100, the line becomes fulfilled.
# ------------------------------------------------------------------------------
print("\n[SCENARIO D] Approved Excess")
order_d, line_d, _, jc_d, uid_d = create_order_setup(1000)
batch_d = ProductionBatch.objects.create(
    production=jc_d,
    batch_number=f"B-SCD-{uid_d}",
    planned_quantity=1000,
    status="INSPECTION_COMPLETE"
)
insp_d = Inspection.objects.create(
    batch=batch_d,
    accepted_quantity=1100,
    rejected_quantity=0,
    status="COMPLETED"
)

line_d.refresh_from_db()
evaluate_sales_order_line_reconciliation(line_d)
line_d.refresh_from_db()
assert line_d.unresolved_surplus_quantity == 100
assert line_d.fulfilment_status == "SURPLUS_PENDING_DECISION"

# Customer approves excess
line_d = approve_order_surplus_service(
    sales_order_line_id=line_d.id,
    customer_approval_ref=f"PO-EXP-{uid_d}",
    customer_approval_notes="Customer accepted all 100 extra units",
    user=admin_user,
)

assert line_d.quantity == 1000  # Original immutable!
assert line_d.agreed_fulfilment_quantity == 1100
assert line_d.unresolved_surplus_quantity == 0
assert line_d.surplus_pending_decision is False
assert line_d.fulfilment_status == "APPROVED_EXCESS"

# Repeated reconciliation must NOT prompt again
evaluate_sales_order_line_reconciliation(line_d)
line_d.refresh_from_db()
assert line_d.unresolved_surplus_quantity == 0
assert line_d.surplus_pending_decision is False
assert line_d.fulfilment_status == "APPROVED_EXCESS"
print(">> [Scenario D Step 1] Customer approved 1100 units -> 0 unresolved surplus, no repeated prompt.")

# Pack all 1100 units (44 packets of 25)
for _ in range(44):
    create_packet_service(inspection=insp_d, units_in_packet=25, allocation_type="ORDER")

line_d.refresh_from_db()
assert line_d.order_packed_quantity == 1100

# Dispatch 1000 units
dsp_d1 = Dispatch.objects.create(sales_order=order_d, status="PREPARED")
item_d1 = DispatchItem.objects.create(dispatch=dsp_d1, sales_order_line=line_d, dispatched_quantity=1000)
dsp_d1.status = "DISPATCHED"
dsp_d1.save()

line_d.refresh_from_db()
assert line_d.dispatched_quantity == 1000
assert line_d.remaining_to_dispatch == 100
assert line_d.fulfilment_status == "PARTIALLY_DISPATCHED"
assert line_d.fulfilment_status != "FULFILLED"
print(">> [Scenario D Step 2] Dispatched 1000 / 1100 agreed -> PARTIALLY_DISPATCHED (not fulfilled).")

# Dispatch remaining 100 units
dsp_d2 = Dispatch.objects.create(sales_order=order_d, status="PREPARED")
item_d2 = DispatchItem.objects.create(dispatch=dsp_d2, sales_order_line=line_d, dispatched_quantity=100)
dsp_d2.status = "DISPATCHED"
dsp_d2.save()

line_d.refresh_from_db()
assert line_d.dispatched_quantity == 1100
assert line_d.remaining_to_dispatch == 0
assert line_d.fulfilment_status == "FULFILLED"
print(">> [Scenario D Passed] Dispatched remaining 100 units -> line successfully transitioned to FULFILLED.")

# ------------------------------------------------------------------------------
# SCENARIO E: Surplus retained as stock
# Original order: 1,000, Accepted: 1,100
# Customer does not accept excess.
# Order allocation: 1,000, Stock allocation: 100
# Result: zero unresolved surplus after the stock decision; exactly 100 gross stock created, with no duplicate stock creation on repeated reconciliation.
# ------------------------------------------------------------------------------
print("\n[SCENARIO E] Surplus Retained as Stock")
order_e, line_e, _, jc_e, uid_e = create_order_setup(1000)
batch_e = ProductionBatch.objects.create(
    production=jc_e,
    batch_number=f"B-SCE-{uid_e}",
    planned_quantity=1000,
    status="INSPECTION_COMPLETE"
)
insp_e = Inspection.objects.create(
    batch=batch_e,
    accepted_quantity=1100,
    rejected_quantity=0,
    status="COMPLETED"
)

# Pack 1000 units as ORDER packets
for _ in range(40):
    create_packet_service(inspection=insp_e, units_in_packet=25, allocation_type="ORDER")

line_e.refresh_from_db()
evaluate_sales_order_line_reconciliation(line_e)
line_e.refresh_from_db()
assert line_e.unresolved_surplus_quantity == 100
assert line_e.surplus_pending_decision is True

# Customer declines excess -> Retain surplus as stock (Option B)
line_e, stock_pkts_e = retain_order_surplus_as_stock_service(
    sales_order_line_id=line_e.id,
    user=admin_user,
    approval_reason="Customer strictly takes 1000 units only",
    units_per_packet=25,
)

assert line_e.quantity == 1000
assert line_d.agreed_fulfilment_quantity == 1100  # from previous test
assert line_e.agreed_fulfilment_quantity == 1000
assert line_e.fulfilment_status == "SURPLUS_RETAINED_AS_STOCK"
assert len(stock_pkts_e) == 4  # 4 packets * 25 = 100 units
assert line_e.stock_surplus_packed_quantity == 100
assert line_e.unresolved_surplus_quantity == 0
assert line_e.surplus_pending_decision is False

# Re-evaluating reconciliation must NOT offer duplicate stock creation or show surplus
evaluate_sales_order_line_reconciliation(line_e)
line_e.refresh_from_db()
assert line_e.unresolved_surplus_quantity == 0
assert line_e.surplus_pending_decision is False

# Attempting to call retain_order_surplus_as_stock_service a second time must fail
try:
    retain_order_surplus_as_stock_service(
        sales_order_line_id=line_e.id,
        user=admin_user,
    )
    assert False, "Should have blocked duplicate stock retention call"
except Exception as e:
    assert "no unresolved commercial surplus to retain as stock" in str(e)
    print(">> [Scenario E Step 1] Blocked second call to retain surplus as stock.")

# Confirm exactly 4 stock packets exist for this line
actual_stock_pkts = Packet.objects.filter(originating_sales_order_line=line_e, allocation_type="STOCK")
assert actual_stock_pkts.count() == 4
assert sum(p.units_in_packet for p in actual_stock_pkts) == 100
print(">> [Scenario E Passed] Exactly 100 stock units created; 0 unresolved surplus; duplicate creation strictly prevented.")

# ------------------------------------------------------------------------------
# SCENARIO F: New excess after an earlier decision
# Original order: 1,000, Previously approved target: 1,100
# Further accepted quantity increases cumulative accepted production to 1,200.
# Result: the additional 100 beyond the approved target must be identified as a new unresolved surplus.
# ------------------------------------------------------------------------------
print("\n[SCENARIO F] New Excess After Earlier Decision")
order_f, line_f, req_f, jc_f, uid_f = create_order_setup(1000)

# Batch 1: 1100 produced and approved
batch_f1 = ProductionBatch.objects.create(
    production=jc_f,
    batch_number=f"B1-SCF-{uid_f}",
    planned_quantity=1000,
    status="INSPECTION_COMPLETE"
)
insp_f1 = Inspection.objects.create(
    batch=batch_f1,
    accepted_quantity=1100,
    rejected_quantity=0,
    status="COMPLETED"
)

line_f.refresh_from_db()
evaluate_sales_order_line_reconciliation(line_f)
approve_order_surplus_service(
    sales_order_line_id=line_f.id,
    customer_approval_ref=f"PO-SCF1-{uid_f}",
    user=admin_user,
)

line_f.refresh_from_db()
assert line_f.agreed_fulfilment_quantity == 1100
assert line_f.unresolved_surplus_quantity == 0
assert line_f.surplus_pending_decision is False

# Later, Batch 2 under a continuation job card produces 100 more units, bringing cumulative accepted to 1,200
jc_f2 = Production.objects.create(
    production_request=req_f,
    product=product,
    planned_quantity=100,
    status="COMPLETED",
    created_by=admin_user,
)
batch_f2 = ProductionBatch.objects.create(
    production=jc_f2,
    batch_number=f"B2-SCF-{uid_f}",
    planned_quantity=100,
    status="INSPECTION_COMPLETE"
)
insp_f2 = Inspection.objects.create(
    batch=batch_f2,
    accepted_quantity=100,
    rejected_quantity=0,
    status="COMPLETED"
)

line_f.refresh_from_db()
assert line_f.cumulative_accepted_quantity == 1200
assert line_f.has_pending_production is False

# The additional 100 beyond approved target (1,100) must be identified as new unresolved surplus
evaluate_sales_order_line_reconciliation(line_f)
line_f.refresh_from_db()

assert line_f.commercial_surplus_quantity == 200  # Total historical beyond original 1000
assert line_f.unresolved_surplus_quantity == 100  # 1200 accepted - 1100 approved target = 100 new surplus
assert line_f.surplus_pending_decision is True
assert line_f.fulfilment_status == "SURPLUS_PENDING_DECISION"
print(f">> [Scenario F Passed] Additional 100 accepted beyond approved target (1100 -> 1200) identified as new unresolved surplus: {line_f.unresolved_surplus_quantity} units.")

print("\n" + "=" * 80)
print("ALL TESTS AND SCENARIOS (A THROUGH F) PASSED WITH 100% SUCCESS.")
print("=" * 80)
