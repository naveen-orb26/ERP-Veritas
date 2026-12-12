import os
import sys
import django
from decimal import Decimal

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.db import transaction, connection
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from sales.models import Customer, SalesOrder, SalesOrderLine
from product_master.models import Product
from production.models import ProductionRequest, Production, ProductionBatch, BatchStage
from packing.models import Inspection, Packet, InspectionRejectionResolution, ScrapLog
from finished_stock.models import FinishedStockPacket
from dispatch.models import Dispatch, DispatchItem, DispatchPacket
from packing.services import (
    create_packet_service,
    sync_packet_to_finished_stock,
    resolve_inspection_rejection,
    dispatch_packet_service,
)
from dispatch.services import validate_dispatch

User = get_user_model()

print("=" * 80)
print("PHASE 2.1 INTEGRATION & AUDIT VERIFICATION")
print("=" * 80)

# Setup Test User & Client
user, _ = User.objects.get_or_create(
    email="audit@example.com",
    defaults={"role": "admin"}
)
user.role = "admin"
if not user.check_password("testpass"):
    user.set_password("testpass")
user.save()

client = APIClient()
client.force_authenticate(user=user)

# -----------------------------------------------------------------------------
# CHECK 1: Migration 0012 & 0013 Historical Audit
# -----------------------------------------------------------------------------
print("\n[CHECK 1] Historical Data & Migration Audit (0012, 0013)")
total_packets = Packet.objects.count()
total_fsp = FinishedStockPacket.objects.count()
print(f"Total Packets in DB: {total_packets}")
print(f"Total FinishedStockPackets in DB: {total_fsp}")

assert total_packets == total_fsp, f"Mismatch: {total_packets} Packets vs {total_fsp} FinishedStockPackets!"

# Check for duplicates or orphans
packet_ids = set(Packet.objects.values_list("id", flat=True))
fsp_packet_ids = set(FinishedStockPacket.objects.values_list("packet_id", flat=True))

orphaned_fsp = fsp_packet_ids - packet_ids
unlinked_packets = packet_ids - fsp_packet_ids

print(f"Orphaned FinishedStockPackets: {len(orphaned_fsp)}")
print(f"Unlinked Packets: {len(unlinked_packets)}")
assert len(orphaned_fsp) == 0, f"Found orphaned FSP: {orphaned_fsp}"
assert len(unlinked_packets) == 0, f"Found unlinked Packets: {unlinked_packets}"

# Check allocation & status parity
mismatched_status = 0
for p in Packet.objects.select_related("stock_entry").all():
    if p.status == "DISPATCHED":
        expected_fsp_status = "CONSUMED"
    elif p.reservation_status == "UNDER_REWORK":
        expected_fsp_status = "UNDER_REWORK"
    elif p.reservation_status == "RESERVED":
        expected_fsp_status = "RESERVED"
    else:
        expected_fsp_status = "IN_STOCK"
    if p.stock_entry.status != expected_fsp_status:
        mismatched_status += 1
print(f"Packets with mismatched status to FinishedStockPacket: {mismatched_status}")
assert mismatched_status == 0, "Found status mismatches between Packet and FinishedStockPacket!"

# Check historical inspections and resolutions
inspections_count = Inspection.objects.count()
resolutions_count = InspectionRejectionResolution.objects.count()
print(f"Total Inspections in DB: {inspections_count}")
print(f"Total Rejection Resolutions in DB: {resolutions_count}")

# Verify all resolutions have quantity > 0
invalid_res_qty = InspectionRejectionResolution.objects.filter(quantity__lte=0).count()
print(f"Resolutions with quantity <= 0: {invalid_res_qty}")
assert invalid_res_qty == 0, "Found invalid resolutions with non-positive quantities!"

print(">> CHECK 1 PASSED: Historical database records intact, 1:1 parity strictly verified.")

# -----------------------------------------------------------------------------
# CHECK 2: Live API End-to-End Workflow Verification
# -----------------------------------------------------------------------------
print("\n[CHECK 2] Actual API Integration Testing (DRF Endpoints)")

# 2.1 Set up fresh test entities
customer, _ = Customer.objects.get_or_create(
    customer_code="CUST-AUDIT-01",
    defaults={"name": "Audit Customer"}
)

product, _ = Product.objects.get_or_create(
    sr_number="SR-AUDIT-BTN-01",
    defaults={
        "product_name": "Audit Button 24L",
        "category": "Button",
        "default_units_per_packet": 10,
    }
)

from django.utils import timezone
import uuid

uid = uuid.uuid4().hex[:6]

order = SalesOrder.objects.create(
    order_number=f"SO-AUDIT-{uid}",
    customer=customer,
    order_date=timezone.now().date(),
    status="CONFIRMED",
    created_by=user,
)

order_line = SalesOrderLine.objects.create(
    sales_order=order,
    product=product,
    sr_number="SR-AUDIT-BTN-01",
    quantity=100,
    unit_price=Decimal("150.00"),
    line_total=Decimal("15000.00"),
)

prod_req = ProductionRequest.objects.create(
    source_type="SALES_ORDER",
    sales_order_line=order_line,
    product=product,
    requested_quantity=100,
    status="APPROVED",
)

job_card = Production.objects.create(
    production_request=prod_req,
    product=product,
    planned_quantity=100,
    status="IN_PROGRESS",
    created_by=user,
)

batch = ProductionBatch.objects.create(
    production=job_card,
    batch_number=f"BATCH-AUDIT-{uid}",
    planned_quantity=100,
    status="PRODUCTION_COMPLETE",
)

# Inspection with Accepted=70, Rejected=30
inspection = Inspection.objects.create(
    batch=batch,
    accepted_quantity=70,
    rejected_quantity=30,
    status="COMPLETED",
    inspected_by=user,
)

print(f"Created Inspection {inspection.id}: Inspected=100, Accepted=70, Rejected=30")

# 2.2 API: Generate ORDER Packets (Pack 50 units out of 70 accepted)
res_gen_order = client.post(
    "/api/packets/generate/",
    {
        "inspection": inspection.id,
        "quantity_to_pack": 50,
        "pack_size": 25,
        "allocation_type": "ORDER",
    },
    format="json",
)
print(f"API POST /api/packets/generate/ (ORDER): HTTP {res_gen_order.status_code}")
assert res_gen_order.status_code == status.HTTP_201_CREATED, res_gen_order.data
order_packet_ids = res_gen_order.data.get("packet_ids", [])
order_packets_created = list(Packet.objects.filter(id__in=order_packet_ids))
print(f"Created {len(order_packets_created)} order packets:")
for p in order_packets_created:
    print(f"  - Packet {p.packet_number}: Qty={p.units_in_packet}, Grade={p.quality_grade}, Alloc={p.allocation_type}, Status={p.status}")
    assert p.quality_grade == "FIRST_QUALITY"
    assert p.allocation_type == "ORDER"
    assert p.status == "AVAILABLE"

# Verify 1:1 extension in FinishedStockPacket
for p in order_packets_created:
    fsp = FinishedStockPacket.objects.get(packet=p)
    assert fsp.status == "IN_STOCK"
    assert fsp.packet.quality_grade == "FIRST_QUALITY"
    assert fsp.packet.allocation_type == "ORDER"

# 2.3 API: Verify MOVE_TO_STOCK is rejected with 400 under Phase 3B rules
res_stock_resolve = client.post(
    f"/api/inspections/{inspection.id}/resolve-rejection/",
    {
        "action": "MOVE_TO_STOCK",
        "quantity": 10,
        "reason": "Minor color hue difference - acceptable for seconds stock",
        "remarks": "Recovery batch #1",
    },
    format="json",
)
print(f"API POST /api/inspections/{inspection.id}/resolve-rejection/ (MOVE_TO_STOCK 10): HTTP {res_stock_resolve.status_code}")
assert res_stock_resolve.status_code == status.HTTP_400_BAD_REQUEST, res_stock_resolve.data
assert "no longer permitted" in str(res_stock_resolve.data)

# Create a SECONDS packet directly to test SECONDS dispatch restriction (on a standalone inspection)
dummy_insp = Inspection.objects.create(
    batch=batch,
    accepted_quantity=10,
    rejected_quantity=0,
    status="COMPLETED",
    inspected_by=user,
)
seconds_stock_packet = create_packet_service(
    inspection=dummy_insp,
    units_in_packet=10,
    allocation_type="STOCK",
    quality_grade="SECONDS",
    remarks="Standalone seconds packet for dispatch guard test",
)

# Under Phase 3B rules, resolve 10 units to SCRAP
res_scrap_10 = client.post(
    f"/api/inspections/{inspection.id}/resolve-rejection/",
    {
        "action": "SCRAP",
        "quantity": 10,
        "reason": "Minor color hue difference - logged as scrap",
        "remarks": "Recovery scrap #1",
    },
    format="json",
)
assert res_scrap_10.status_code == status.HTTP_200_OK, res_scrap_10.data

# 2.4 API: Partial Rejection Resolution (Resolve 15 units to SCRAP)
res_scrap_resolve = client.post(
    f"/api/inspections/{inspection.id}/resolve-rejection/",
    {
        "action": "SCRAP",
        "quantity": 15,
        "reason": "Cracked resin trims",
        "remarks": "Discarded to bin",
    },
    format="json",
)
print(f"API POST /api/inspections/{inspection.id}/resolve-rejection/ (SCRAP 15): HTTP {res_scrap_resolve.status_code}")
assert res_scrap_resolve.status_code == status.HTTP_200_OK, res_scrap_resolve.data

# 2.5 API: Retrieve Inspection Detail and verify resolution history
res_insp_detail = client.get(f"/api/inspections/{inspection.id}/")
print(f"API GET /api/inspections/{inspection.id}/: HTTP {res_insp_detail.status_code}")
assert res_insp_detail.status_code == status.HTTP_200_OK
insp_data = res_insp_detail.data
insp_summary = insp_data["inspection_summary"]
packet_summary = insp_data["packet_summary"]

print("Inspection Detail Response Data:")
print(f"  - Accepted Qty: {insp_summary['accepted_quantity']}")
print(f"  - Accepted Packed Qty: {packet_summary['accepted_packed_quantity']}")
print(f"  - Remaining to Pack (Accepted): {packet_summary['remaining_to_pack']}")
print(f"  - Rejected Qty: {insp_summary['rejected_quantity']}")
print(f"  - Resolved Rejected Qty: {insp_summary['resolved_rejected_quantity']}")
print(f"  - Remaining Rejected Qty: {insp_summary['remaining_rejected_quantity']}")
print(f"  - Resolution History Items: {len(insp_summary['rejection_resolutions'])}")

assert packet_summary["accepted_packed_quantity"] == 70
assert packet_summary["remaining_to_pack"] == 0
assert insp_summary["resolved_rejected_quantity"] == 25  # 10 stock + 15 scrap
assert insp_summary["remaining_rejected_quantity"] == 5  # 30 rejected - 25 resolved
assert len(insp_summary["rejection_resolutions"]) == 2

# 2.6 API: Attempt to over-resolve rejected quantity (try resolving 10 when only 5 remaining)
res_over_resolve = client.post(
    f"/api/inspections/{inspection.id}/resolve-rejection/",
    {
        "action": "SCRAP",
        "quantity": 10,
        "reason": "Excess test",
    },
    format="json",
)
print(f"API POST Over-resolve (10 > remaining 5): HTTP {res_over_resolve.status_code}")
assert res_over_resolve.status_code == status.HTTP_400_BAD_REQUEST
print(f"  - Correctly rejected with error: {res_over_resolve.data}")

# 2.7 API: Dispatch Validation & Execution
first_order_packet = order_packets_created[0]

# Other Sales Order Line for wrong-order test
order_line_2 = SalesOrderLine.objects.create(
    sales_order=order,
    product=product,
    sr_number="SR-AUDIT-BTN-01",
    quantity=50,
    unit_price=Decimal("150.00"),
    line_total=Decimal("7500.00"),
)

dispatch_obj = Dispatch.objects.create(
    dispatch_number=f"DISP-AUDIT-{uid}",
    sales_order=order,
)

dispatch_item = DispatchItem.objects.create(
    dispatch=dispatch_obj,
    sales_order_line=order_line,
    dispatched_quantity=first_order_packet.units_in_packet,
)

# Test 2.7a: Dispatch eligible FIRST_QUALITY order packet
disp_packet_obj = DispatchPacket.objects.get(
    dispatch_item=dispatch_item,
    packet=first_order_packet,
)
print(f"Dispatched Order Packet {first_order_packet.packet_number}:")
first_order_packet.refresh_from_db()
fsp_first = FinishedStockPacket.objects.get(packet=first_order_packet)
print(f"  - Packet Status: {first_order_packet.status}")
print(f"  - FinishedStockPacket Status: {fsp_first.status}")
assert first_order_packet.status == "DISPATCHED"
assert fsp_first.status == "CONSUMED"

# Test 2.7b: Attempt to dispatch SECONDS packet against standard order line
dp_sec = DispatchPacket(
    dispatch_item=dispatch_item,
    packet=seconds_stock_packet,
)
try:
    dp_sec.clean()
    assert False, "Should have rejected SECONDS packet dispatch!"
except ValidationError as e:
    print(f"Correctly blocked SECONDS packet dispatch: {e.messages}")
    assert any("FIRST_QUALITY" in m for m in e.messages)

# Test 2.7c: Attempt to dispatch STOCK packet against order line
stock_req = ProductionRequest.objects.create(
    source_type="STOCK",
    product=product,
    requested_quantity=50,
    status="APPROVED",
)
stock_job_card = Production.objects.create(
    production_request=stock_req,
    product=product,
    planned_quantity=50,
    status="IN_PROGRESS",
    created_by=user,
)
stock_batch = ProductionBatch.objects.create(
    production=stock_job_card,
    batch_number=f"BATCH-STK-{uid}",
    planned_quantity=50,
    status="PRODUCTION_COMPLETE",
)
stock_inspection = Inspection.objects.create(
    batch=stock_batch,
    accepted_quantity=50,
    rejected_quantity=0,
    status="COMPLETED",
    inspected_by=user,
)
stock_fq_packet = create_packet_service(
    inspection=stock_inspection,
    units_in_packet=10,
    allocation_type="STOCK",
    quality_grade="FIRST_QUALITY",
)
dp_stock = DispatchPacket(
    dispatch_item=dispatch_item,
    packet=stock_fq_packet,
)
try:
    dp_stock.clean()
    assert False, "Should have rejected STOCK-allocated packet dispatch!"
except ValidationError as e:
    print(f"Correctly blocked STOCK packet dispatch: {e.messages}")
    assert any("Only ORDER-allocated packets" in m for m in e.messages)

# Test 2.7d: Attempt to dispatch packet belonging to a different order line
second_order_packet = order_packets_created[1]
dispatch_item_diff = DispatchItem(
    dispatch=dispatch_obj,
    sales_order_line=order_line_2,  # Different order line
    dispatched_quantity=10,
)
dp_diff = DispatchPacket(
    dispatch_item=dispatch_item_diff,
    packet=second_order_packet,
)
try:
    dp_diff.clean()
    assert False, "Should have rejected different order line packet dispatch!"
except ValidationError as e:
    print(f"Correctly blocked different order line packet dispatch: {e.messages}")
    assert any("Packet belongs to order line" in m for m in e.messages)

print(">> CHECK 2 PASSED: All live DRF endpoints, constraints, and dispatch rules strictly validated.")

# -----------------------------------------------------------------------------
# CHECK 3: Quantity Reconciliation Across Models
# -----------------------------------------------------------------------------
print("\n[CHECK 3] Quantity Reconciliation Verification")

order_line.refresh_from_db()
print(f"SalesOrderLine ID={order_line.id}:")
print(f"  - Ordered Quantity: {order_line.quantity}")
print(f"  - Legacy packed_quantity field: {order_line.packed_quantity}")
print(f"  - cumulative_packed_quantity property: {order_line.cumulative_packed_quantity}")
print(f"  - available_packed_quantity property: {order_line.available_packed_quantity}")
print(f"  - dispatched_quantity property: {order_line.dispatched_quantity}")
print(f"  - remaining_to_pack property: {order_line.remaining_to_pack}")

assert order_line.cumulative_packed_quantity == 70
assert order_line.available_packed_quantity == 60  # 70 packed - 10 dispatched
assert order_line.dispatched_quantity == 10
assert order_line.remaining_to_pack == 30  # 100 ordered - 70 cumulative packed

inspection.refresh_from_db()
print(f"Inspection ID={inspection.id}:")
print(f"  - Accepted Quantity: {inspection.accepted_quantity}")
print(f"  - Accepted Packed Quantity: {inspection.accepted_packed_quantity}")
print(f"  - Remaining to Pack (Accepted): {inspection.remaining_to_pack}")
print(f"  - Rejected Quantity: {inspection.rejected_quantity}")
print(f"  - Resolved Rejected Quantity: {inspection.resolved_rejected_quantity}")
print(f"  - Remaining Rejected Quantity: {inspection.remaining_rejected_quantity}")

assert inspection.accepted_packed_quantity == 70
assert inspection.remaining_to_pack == 0
assert inspection.resolved_rejected_quantity == 25
assert inspection.remaining_rejected_quantity == 5

# Reconcile equation: accepted_packed + remaining_to_pack == accepted_quantity
assert inspection.accepted_packed_quantity + inspection.remaining_to_pack == inspection.accepted_quantity

# Reconcile equation: resolved_rejected + remaining_rejected == rejected_quantity
assert inspection.resolved_rejected_quantity + inspection.remaining_rejected_quantity == inspection.rejected_quantity

print(">> CHECK 3 PASSED: Quantity equations strictly hold across all models.")

# -----------------------------------------------------------------------------
# CHECK 4: Concurrency & SQLite Transaction Safety Audit
# -----------------------------------------------------------------------------
print("\n[CHECK 4] Concurrency & SQLite Transaction Safety Review")
import threading

def concurrent_deduct_attempt(attempt_id, results):
    try:
        with transaction.atomic():
            fresh_insp = Inspection.objects.get(id=inspection.id)
            if fresh_insp.remaining_rejected_quantity >= 5:
                # Attempt to resolve the remaining 5
                resolve_inspection_rejection(
                    inspection_id=fresh_insp.id,
                    action="SCRAP",
                    quantity=5,
                    reason=f"Concurrent thread {attempt_id}",
                    user=user,
                )
                results[attempt_id] = "SUCCESS"
            else:
                results[attempt_id] = "INSUFFICIENT_QTY"
    except Exception as e:
        results[attempt_id] = f"ERROR: {e}"

# Test 2 simultaneous threads attempting to claim the final 5 remaining rejected units
thread_results = {}
t1 = threading.Thread(target=concurrent_deduct_attempt, args=(1, thread_results))
t2 = threading.Thread(target=concurrent_deduct_attempt, args=(2, thread_results))

t1.start()
t2.start()
t1.join()
t2.join()

print(f"Concurrent Claim Results on final remaining 5 units: {thread_results}")
successes = sum(1 for v in thread_results.values() if v == "SUCCESS")
print(f"Successful Claims: {successes} (Must be exactly 1)")
assert successes == 1, f"Expected exactly 1 claim, got {successes}!"

inspection.refresh_from_db()
print(f"After Concurrent Test: Remaining Rejected Quantity = {inspection.remaining_rejected_quantity}")
assert inspection.remaining_rejected_quantity == 0

print(">> CHECK 4 PASSED: Concurrency check prevented double-allocation.")
print("\nALL PHASE 2.1 INTEGRATION CHECKS COMPLETED SUCCESSFULLY.")
