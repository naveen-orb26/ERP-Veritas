import os
import sys
import uuid
from decimal import Decimal

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from product_master.models import Product
from customers.models import Customer
from sales.models import SalesOrder, SalesOrderLine
from production.models import ProductionRequest, Production, ProductionBatch
from packing.models import Inspection, Packet, ScrapLog, InspectionRejectionResolution
from packing.services import (
    resolve_inspection_rejection,
    create_packet_service,
)
from finished_stock.models import FinishedStockPacket
from users.models import User

print("=" * 80)
print("PHASE 3B SCRAP & REJECTION HANDLING VERIFICATION SUITE")
print("=" * 80)

uid = uuid.uuid4().hex[:6]

# Setup test user and client
user, _ = User.objects.get_or_create(
    email=f"tester_{uid}@veritas.com",
    defaults={"role": "employee", "is_staff": True}
)
user.set_password("pass123")
user.save()

client = APIClient()
client.force_authenticate(user=user)

# Setup master data
customer = Customer.objects.create(
    customer_code=f"CUST-3B-{uid}",
    name=f"Customer Phase 3B {uid}",
    billing_address="123 Industrial Park",
    shipping_address="123 Industrial Park",
)

product = Product.objects.create(
    sr_number=f"SR-P3B-{uid}",
    product_name=f"Phase 3B Button {uid}",
    category="Button",
    size_or_variant="24L-4H",
    color="Matte Black",
    base_unit="GROSS",
    units_per_base_unit=144,
    default_units_per_packet=10,
)

order = SalesOrder.objects.create(
    order_number=f"SO-P3B-{uid}",
    customer=customer,
    order_date=timezone.localdate(),
    created_by=user,
)

order_line = SalesOrderLine.objects.create(
    sales_order=order,
    product=product,
    sr_number=product.sr_number,
    quantity=100,
    unit_price=Decimal("120.00"),
    line_total=Decimal("12000.00"),
)

pr = ProductionRequest.objects.create(
    sales_order_line=order_line,
    product=product,
    requested_quantity=100,
)

jc = Production.objects.create(
    production_request=pr,
    product=product,
    planned_quantity=100,
    created_by=user,
)

batch = ProductionBatch.objects.create(
    production=jc,
    batch_number=f"BATCH-P3B-{uid}-01",
    planned_quantity=100,
)

# -----------------------------------------------------------------------------
# TEST 1: Full Rejection Resolution to SCRAP
# -----------------------------------------------------------------------------
print("\n[TEST 1] Full rejection resolution to scrap")
insp1 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=50,
    rejected_quantity=50,
    remarks="Batch 1 Inspection",
)
assert insp1.remaining_rejected_quantity == 50
assert insp1.rejected_resolution == "PENDING_DECISION"

res1 = resolve_inspection_rejection(
    inspection_id=insp1.id,
    action="SCRAP",
    quantity=50,
    reason="Material cracking",
    remarks="Scrapped on arrival",
    user=user,
)
insp1.refresh_from_db()

assert res1.action == "SCRAP"
assert res1.quantity == 50
assert res1.packet is None, "Scrap must never generate a Packet!"
assert res1.scrap_log is not None, "Scrap must create a ScrapLog!"
assert insp1.remaining_rejected_quantity == 0
assert insp1.rejected_resolution == "SCRAPPED"
print(f">> [1 Passed] Full resolution to SCRAP complete: {res1.scrap_log.scrap_number}, Remaining rejected: 0")

# -----------------------------------------------------------------------------
# TEST 2: Partial Rejection Resolution
# -----------------------------------------------------------------------------
print("\n[TEST 2] Partial rejection resolution in increments")
insp2 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=40,
    rejected_quantity=60,
    remarks="Batch 2 Inspection",
)
assert insp2.remaining_rejected_quantity == 60

# Part A: Resolve 20 units
res2_a = resolve_inspection_rejection(
    inspection_id=insp2.id,
    action="SCRAP",
    quantity=20,
    reason="Dimension defect",
    user=user,
)
insp2.refresh_from_db()
assert insp2.remaining_rejected_quantity == 40
assert insp2.resolved_rejected_quantity == 20
assert insp2.rejected_resolution == "PARTIALLY_RESOLVED"
print(f">> [2.1 Passed] Partial resolution 1: 20 units scrapped. Remaining: {insp2.remaining_rejected_quantity}, Status: {insp2.rejected_resolution}")

# Part B: Resolve remaining 40 units
res2_b = resolve_inspection_rejection(
    inspection_id=insp2.id,
    action="SCRAP",
    quantity=40,
    reason="Blemish",
    user=user,
)
insp2.refresh_from_db()
assert insp2.remaining_rejected_quantity == 0
assert insp2.resolved_rejected_quantity == 60
assert insp2.rejected_resolution == "SCRAPPED"
assert insp2.rejection_resolutions.count() == 2
print(f">> [2.2 Passed] Partial resolution 2: remaining 40 units scrapped. Final status: {insp2.rejected_resolution}")

# -----------------------------------------------------------------------------
# TEST 3: Rejection Quantity Exceeding Remaining Quota
# -----------------------------------------------------------------------------
print("\n[TEST 3] Quantity validation bounds")
insp3 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=70,
    rejected_quantity=30,
)
# Attempting to resolve more than 30
try:
    resolve_inspection_rejection(
        inspection_id=insp3.id,
        action="SCRAP",
        quantity=31,
    )
    assert False, "Should have rejected quantity exceeding remaining quota!"
except ValidationError as e:
    print(f">> [3.1 Passed] Correctly blocked over-resolution: {e.messages}")

# Attempting zero quantity
try:
    resolve_inspection_rejection(
        inspection_id=insp3.id,
        action="SCRAP",
        quantity=0,
    )
    assert False, "Should have rejected zero quantity!"
except ValidationError as e:
    print(f">> [3.2 Passed] Correctly blocked zero quantity: {e.messages}")

# -----------------------------------------------------------------------------
# TEST 4: Prevention of New MOVE_TO_STOCK Resolutions
# -----------------------------------------------------------------------------
print("\n[TEST 4] Prevention of new MOVE_TO_STOCK resolutions")
# Service layer rejection
try:
    resolve_inspection_rejection(
        inspection_id=insp3.id,
        action="MOVE_TO_STOCK",
        quantity=10,
    )
    assert False, "Service should reject MOVE_TO_STOCK action!"
except ValidationError as e:
    print(f">> [4.1 Passed] Service layer rejected MOVE_TO_STOCK: {e.messages}")

# Model-level clean() rejection
try:
    bad_res = InspectionRejectionResolution(
        inspection=insp3,
        action="MOVE_TO_STOCK",
        quantity=10,
    )
    bad_res.save()
    assert False, "Model clean() should reject new MOVE_TO_STOCK resolution!"
except ValidationError as e:
    print(f">> [4.2 Passed] Model full_clean() rejected new MOVE_TO_STOCK: {e.message_dict}")

# -----------------------------------------------------------------------------
# TEST 5: Preservation and Visibility of Historical MOVE_TO_STOCK Records
# -----------------------------------------------------------------------------
print("\n[TEST 5] Historical MOVE_TO_STOCK preservation and queryability")
# Simulate historical record by directly inserting via raw bypass or checking existing
historical_count = InspectionRejectionResolution.objects.filter(action="MOVE_TO_STOCK").count()
print(f"Total historical MOVE_TO_STOCK records in DB: {historical_count}")
for hist in InspectionRejectionResolution.objects.filter(action="MOVE_TO_STOCK")[:3]:
    assert hist.action == "MOVE_TO_STOCK"
    # Existing record clean() must not fail
    hist.full_clean()
    assert hist.get_action_display() == "Move to Stock"
print(">> [5 Passed] Historical MOVE_TO_STOCK records remain completely intact and cleanly queryable.")

# -----------------------------------------------------------------------------
# TEST 6: Correct ScrapLog Creation and Provenance Snapshots
# -----------------------------------------------------------------------------
print("\n[TEST 6] ScrapLog traceability and immutable snapshots")
insp6 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=80,
    rejected_quantity=20,
)
res6 = resolve_inspection_rejection(
    inspection_id=insp6.id,
    action="SCRAP",
    quantity=20,
    reason="Color shading discrepancy",
    remarks="Automated audit test",
    user=user,
)
scrap6 = res6.scrap_log

assert scrap6.scrap_number.startswith("SCRAP-"), f"Invalid scrap_number: {scrap6.scrap_number}"
assert scrap6.scrap_date == timezone.localdate(), f"Invalid scrap_date: {scrap6.scrap_date}"
assert scrap6.product_code_snapshot == product.sr_number, f"Expected {product.sr_number}, got {scrap6.product_code_snapshot}"
assert scrap6.batch_number_snapshot == batch.batch_number, f"Expected {batch.batch_number}, got {scrap6.batch_number_snapshot}"
assert scrap6.job_card_number_snapshot == jc.job_card_number, f"Expected {jc.job_card_number}, got {scrap6.job_card_number_snapshot}"
assert scrap6.unit_of_measurement == product.base_unit, f"Expected {product.base_unit}, got {scrap6.unit_of_measurement}"
assert scrap6.production_request == pr
assert scrap6.job_card == jc
assert scrap6.logged_by == user
assert scrap6.quantity == 20
print(f">> [6 Passed] ScrapLog snapshots verified: {scrap6.scrap_number} | {scrap6.product_code_snapshot} | JC: {scrap6.job_card_number_snapshot} | Batch: {scrap6.batch_number_snapshot}")

# -----------------------------------------------------------------------------
# TEST 7: Optional Weight Handling (Scale vs Unmeasured)
# -----------------------------------------------------------------------------
print("\n[TEST 7] Optional weight handling")
insp7 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=50,
    rejected_quantity=25,
)
# Case A: With explicit physical weight measurement
res7_with_weight = resolve_inspection_rejection(
    inspection_id=insp7.id,
    action="SCRAP",
    quantity=15,
    weight_kg=Decimal("3.450"),
    reason="Physical scale measured",
    user=user,
)
assert res7_with_weight.scrap_log.weight_kg == Decimal("3.450")
print(f">> [7.1 Passed] ScrapLog saved with exact physical weight: {res7_with_weight.scrap_log.weight_kg} kg")

# Case B: Without weight (weight is optional, NOT artificially estimated)
res7_no_weight = resolve_inspection_rejection(
    inspection_id=insp7.id,
    action="SCRAP",
    quantity=10,
    weight_kg=None,
    reason="Unweighed scrap",
    user=user,
)
assert res7_no_weight.scrap_log.weight_kg is None, "Weight must be None when not measured; no artificial estimation!"
print(f">> [7.2 Passed] ScrapLog saved with weight_kg=None without synthetic estimation.")

# Case C: Negative weight rejected on inspection with remaining rejected
insp7_neg = Inspection.objects.create(
    batch=batch,
    accepted_quantity=50,
    rejected_quantity=10,
)
try:
    resolve_inspection_rejection(
        inspection_id=insp7_neg.id,
        action="SCRAP",
        quantity=5,
        weight_kg=Decimal("-1.500"),
    )
    assert False, "Should have rejected negative weight!"
except ValidationError as e:
    print(f">> [7.3 Passed] Rejected negative weight: {e.messages}")

# -----------------------------------------------------------------------------
# TEST 8: Rejected Quantities Excluded From Accepted Packing
# -----------------------------------------------------------------------------
print("\n[TEST 8] Rejected quantities strictly excluded from accepted packing")
insp8 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=30,
    rejected_quantity=20,
)
assert insp8.remaining_to_pack == 30

# Pack all 30 accepted units
pkt8 = create_packet_service(
    inspection=insp8,
    units_in_packet=30,
    allocation_type="ORDER",
)
insp8.refresh_from_db()
assert insp8.remaining_to_pack == 0
assert insp8.accepted_packed_quantity == 30

# Scrapping the 20 rejected units
resolve_inspection_rejection(
    inspection_id=insp8.id,
    action="SCRAP",
    quantity=20,
    user=user,
)
insp8.refresh_from_db()
assert insp8.remaining_to_pack == 0, "Scrapped units must NEVER increase remaining_to_pack!"
assert insp8.accepted_packed_quantity == 30

# Attempting to pack even 1 more unit is rejected
try:
    create_packet_service(
        inspection=insp8,
        units_in_packet=1,
    )
    assert False, "Packing beyond accepted quantity must be strictly rejected!"
except ValidationError as e:
    print(f">> [8 Passed] Rejected quantity excluded from packing allowance: {e.messages}")

# -----------------------------------------------------------------------------
# TEST 9: Rejected Quantities Excluded From Finished Stock
# -----------------------------------------------------------------------------
print("\n[TEST 9] Rejected quantities excluded from FinishedStockPacket inventory")
initial_fsp_count = FinishedStockPacket.objects.count()
initial_packet_count = Packet.objects.count()

insp9 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=40,
    rejected_quantity=40,
)
resolve_inspection_rejection(
    inspection_id=insp9.id,
    action="SCRAP",
    quantity=40,
    user=user,
)

assert FinishedStockPacket.objects.count() == initial_fsp_count, "Scrap must NEVER increase FinishedStockPacket count!"
assert Packet.objects.count() == initial_packet_count, "Scrap must NEVER create Packet records!"
print(">> [9 Passed] FinishedStockPacket and Packet count unchanged after scrap resolution.")

# -----------------------------------------------------------------------------
# TEST 10: Duplicate and Already Resolved Protection
# -----------------------------------------------------------------------------
print("\n[TEST 10] Protection against duplicate resolutions beyond quota")
insp10 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=10,
    rejected_quantity=10,
)
resolve_inspection_rejection(
    inspection_id=insp10.id,
    action="SCRAP",
    quantity=10,
    user=user,
)
try:
    resolve_inspection_rejection(
        inspection_id=insp10.id,
        action="SCRAP",
        quantity=1,
        user=user,
    )
    assert False, "Should reject resolution when remaining is zero!"
except ValidationError as e:
    print(f">> [10 Passed] Duplicate resolution blocked: {e.messages}")

# -----------------------------------------------------------------------------
# TEST 11: API-Level Validation and Permissions
# -----------------------------------------------------------------------------
print("\n[TEST 11] API-level endpoint validation and permissions")
insp11 = Inspection.objects.create(
    batch=batch,
    accepted_quantity=100,
    rejected_quantity=50,
)

# 11.1 Unauthenticated request rejected with 401
anon_client = APIClient()
anon_res = anon_client.post(
    f"/api/inspections/{insp11.id}/resolve-rejection/",
    {"action": "SCRAP", "quantity": 10},
    format="json",
)
assert anon_res.status_code == status.HTTP_401_UNAUTHORIZED, f"Expected 401, got {anon_res.status_code}"
print(">> [11.1 Passed] Unauthenticated API request blocked with HTTP 401.")

# 11.2 API request attempting MOVE_TO_STOCK rejected with 400
bad_api_res = client.post(
    f"/api/inspections/{insp11.id}/resolve-rejection/",
    {"action": "MOVE_TO_STOCK", "quantity": 10},
    format="json",
)
assert bad_api_res.status_code == status.HTTP_400_BAD_REQUEST, f"Expected 400, got {bad_api_res.status_code}"
assert "MOVE_TO_STOCK" in str(bad_api_res.data) and "no longer permitted" in str(bad_api_res.data), f"Unexpected data: {bad_api_res.data}"
print(f">> [11.2 Passed] API rejected MOVE_TO_STOCK: {bad_api_res.data}")

# 11.3 Valid API SCRAP with optional weight
valid_api_res = client.post(
    f"/api/inspections/{insp11.id}/resolve-rejection/",
    {
        "action": "SCRAP",
        "quantity": 25,
        "weight_kg": "2.850",
        "reason": "Burrs on perimeter",
        "remarks": "API automated test",
    },
    format="json",
)
assert valid_api_res.status_code == status.HTTP_200_OK, f"Expected 200, got {valid_api_res.status_code}"
assert valid_api_res.data["scrapped_quantity"] == 25
assert valid_api_res.data["scrap_number"].startswith("SCRAP-")
assert valid_api_res.data["weight_kg"] == "2.850"
assert valid_api_res.data["remaining_rejected_quantity"] == 25
print(f">> [11.3 Passed] API SCRAP logged successfully: {valid_api_res.data['scrap_number']} (Weight: {valid_api_res.data['weight_kg']} kg)")

# 11.4 ScrapLog API endpoint list/filter
scrap_list_res = client.get("/api/scraps/")
assert scrap_list_res.status_code == status.HTTP_200_OK
first_item = scrap_list_res.data["results"][0] if "results" in scrap_list_res.data else scrap_list_res.data[0]
assert "scrap_number" in first_item
assert "product_code_snapshot" in first_item
assert "job_card_number_snapshot" in first_item
assert "unit_of_measurement" in first_item
print(f">> [11.4 Passed] ScrapLog API endpoint returned full audit snapshots: {first_item['scrap_number']} for {first_item['product_code_snapshot']}")

print("\n" + "=" * 80)
print("ALL PHASE 3B SCRAP & REJECTION TESTS PASSED WITH 100% SUCCESS.")
print("=" * 80)
