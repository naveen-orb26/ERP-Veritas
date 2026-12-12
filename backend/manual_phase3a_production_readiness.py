import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

import uuid
from decimal import Decimal
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from production.models import ProductionRequest, Production, ProductionBatch
from packing.models import Inspection, Packet, ScrapLog, InspectionRejectionResolution
from finished_stock.models import FinishedStockPacket, StockReworkOperation
from dispatch.models import Dispatch, DispatchItem, DispatchPacket
from invoicing.models import SalesInvoice, SalesInvoiceItem
from dispatch.services import generate_invoice_for_dispatch_service, confirm_delivery_service
from packing.services import (
    create_packet_service,
    dispatch_packet_service,
    sync_packet_to_finished_stock,
    split_packet_service,
    allocate_stock_packet_to_order_service,
)

print("=" * 80)
print("PHASE 3A PRODUCTION-READINESS VERIFICATION SUITE")
print("=" * 80)

# Setup isolated test entities
user = User.objects.filter(role="admin").first()
if not user:
    user = User.objects.first()

customer = Customer.objects.first()
if not customer:
    customer = Customer.objects.create(customer_name="Test Customer Ltd", customer_code="CUST-TEST-01")

uid = uuid.uuid4().hex[:6].upper()
product = Product.objects.create(
    sr_number=f"SR-TEST-P3A-{uid}",
    product_name=f"Phase 3A Button {uid}",
    category="Button",
    size_or_variant="24L",
    color="Navy Blue",
    base_unit="GROSS",
    units_per_base_unit=144,
    default_units_per_packet=10,
)

order = SalesOrder.objects.create(
    order_number=f"SO-TEST-P3A-{uid}",
    customer=customer,
    order_date=timezone.now().date(),
    created_by=user,
)

order_line = SalesOrderLine.objects.create(
    sales_order=order,
    product=product,
    sr_number=product.sr_number,
    quantity=1000,
    unit_price=Decimal("150.00"),
    line_total=Decimal("150000.00"),
)

# Pack eligible units for order_line to test realistic factory dispatch workflows
pr_init = ProductionRequest.objects.create(sales_order_line=order_line, product=product, requested_quantity=1000)
jc_init = Production.objects.create(production_request=pr_init, product=product, planned_quantity=1000, created_by=user)
b_init = ProductionBatch.objects.create(production=jc_init, batch_number=f"B-INIT-{uid}", planned_quantity=1000)
insp_init = Inspection.objects.create(batch=b_init, accepted_quantity=1000, rejected_quantity=0)

create_packet_service(inspection=insp_init, units_in_packet=100, allocation_type="ORDER", quality_grade="FIRST_QUALITY", sales_order_line=order_line)
create_packet_service(inspection=insp_init, units_in_packet=200, allocation_type="ORDER", quality_grade="FIRST_QUALITY", sales_order_line=order_line)
create_packet_service(inspection=insp_init, units_in_packet=50, allocation_type="ORDER", quality_grade="FIRST_QUALITY", sales_order_line=order_line)

# -----------------------------------------------------------------------------
# TEST SECTION 1: Dispatch, Invoicing and Delivery Workflow
# -----------------------------------------------------------------------------
print("\n[SECTION 1] Testing Dispatch, Invoicing, and Delivery Workflow")

# 1.1 Verify PREPARED status cannot be invoiced
d_prep = Dispatch.objects.create(
    sales_order=order,
    status="PREPARED",
    remarks="Packing in progress",
)
d_prep_item = DispatchItem.objects.create(
    dispatch=d_prep,
    sales_order_line=order_line,
    dispatched_quantity=100,
)

# Model clean validation
inv_prep = SalesInvoice(
    invoice_number=f"INV-PREP-{uid}",
    customer=customer,
    sales_order=order,
    dispatch=d_prep,
)
try:
    inv_prep.full_clean()
    assert False, "PREPARED dispatch should have failed model full_clean() validation!"
except ValidationError as e:
    print(">> [1.1a Passed] Model clean() rejected invoice for PREPARED dispatch.")

# Service validation
try:
    generate_invoice_for_dispatch_service(d_prep.id)
    assert False, "generate_invoice_for_dispatch_service should reject PREPARED dispatch!"
except ValidationError as e:
    print(f">> [1.1b Passed] Service rejected invoice for PREPARED dispatch: {e}")

# 1.2 Transition PREPARED -> DISPATCHED and invoice immediately
d_prep.status = "DISPATCHED"
d_prep.save()
assert d_prep.status == "DISPATCHED"
print(">> [1.2a Passed] Dispatch transitioned PREPARED -> DISPATCHED.")

# Invoicing DISPATCHED shipment (even though delivery is pending)
invoice_1 = generate_invoice_for_dispatch_service(d_prep.id, remarks="First partial invoice")
assert invoice_1.status == "UNPAID"
assert invoice_1.total_amount == Decimal("15000.00")  # 100 * 150.00
assert invoice_1.items.count() == 1
inv_item = invoice_1.items.first()
assert inv_item.quantity == 100
assert inv_item.dispatch_item == d_prep_item
print(">> [1.2b Passed] DISPATCHED dispatch invoiced successfully with pending delivery.")

# 1.3 Duplicate invoice prevention on fully invoiced dispatch
try:
    generate_invoice_for_dispatch_service(d_prep.id)
    assert False, "Should reject second invoice when dispatch is already fully billed!"
except ValidationError as e:
    print(f">> [1.3 Passed] Duplicate invoice cleanly blocked: {e}")

# 1.4 Invalid transition rejection
try:
    d_prep.status = "PREPARED"
    d_prep.save()
    assert False, "Should reject transition from DISPATCHED back to PREPARED!"
except ValidationError as e:
    print(f">> [1.4 Passed] Invalid backward transition rejected: {e}")
    d_prep.refresh_from_db()

# 1.5 Independent Delivery Confirmation
confirm_delivery_service(
    d_prep.id,
    delivered_date=timezone.localdate(),
    delivery_proof_ref=f"POD-REF-{uid}",
    notes="Delivered to dock warehouse",
)
d_prep.refresh_from_db()
assert d_prep.status == "DELIVERED"
assert d_prep.delivery_proof_ref == f"POD-REF-{uid}"
# Confirm delivery did NOT duplicate or alter existing invoice
assert SalesInvoice.objects.filter(dispatch=d_prep).count() == 1
assert invoice_1.total_amount == Decimal("15000.00")
print(">> [1.5 Passed] Delivery confirmation recorded independently without invoice duplication.")

# 1.6 Partial Dispatches and Multiple Partial Invoices
d_partial_2 = Dispatch.objects.create(
    sales_order=order,
    status="DISPATCHED",
    remarks="Second partial shipment",
)
d_item_2 = DispatchItem.objects.create(
    dispatch=d_partial_2,
    sales_order_line=order_line,
    dispatched_quantity=200,
)
invoice_2 = generate_invoice_for_dispatch_service(d_partial_2.id)
assert invoice_2.total_amount == Decimal("30000.00")  # 200 * 150.00
total_invoiced_qty = sum(
    it.quantity for it in SalesInvoiceItem.objects.filter(sales_order_line=order_line)
)
assert total_invoiced_qty == 300  # 100 + 200
print(f">> [1.6 Passed] Multiple partial dispatches invoiced accurately (Total invoiced: {total_invoiced_qty}).")

# 1.7 Prevent invoice quantity exceeding dispatched quantity
d_partial_3 = Dispatch.objects.create(sales_order=order, status="DISPATCHED")
d_item_3 = DispatchItem.objects.create(
    dispatch=d_partial_3,
    sales_order_line=order_line,
    dispatched_quantity=50,
)
bad_invoice = SalesInvoice.objects.create(
    invoice_number=f"INV-OVERBILL-{uid}",
    customer=customer,
    sales_order=order,
    dispatch=d_partial_3,
)
bad_item = SalesInvoiceItem(
    invoice=bad_invoice,
    dispatch_item=d_item_3,
    sales_order_line=order_line,
    product=product,
    quantity=100,  # 100 > 50 dispatched!
    rate=Decimal("150.00"),
    amount=Decimal("15000.00"),
)
try:
    bad_item.save()
    assert False, "Should have rejected invoice quantity exceeding dispatched quantity!"
except ValidationError as e:
    print(f">> [1.7 Passed] Over-invoicing strictly blocked by model validation: {e}")
    bad_invoice.delete()

# -----------------------------------------------------------------------------
# TEST SECTION 2: Packet and Finished Stock Lifecycle
# -----------------------------------------------------------------------------
print("\n[SECTION 2] Testing Packet and Finished Stock Lifecycle & Splitting")

# Dummy inspection for packet creation
pr = ProductionRequest.objects.create(
    sales_order_line=order_line,
    product=product,
    requested_quantity=1000,
)
jc = Production.objects.create(
    production_request=pr,
    product=product,
    planned_quantity=1000,
    created_by=user,
)
batch = ProductionBatch.objects.create(
    production=jc,
    batch_number=f"BATCH-{uid}-01",
    planned_quantity=500,
)
insp = Inspection.objects.create(
    batch=batch,
    accepted_quantity=500,
    rejected_quantity=0,
)

# 2.1 Newly created STOCK packet remains AVAILABLE and UNRESERVED
stock_pkt = create_packet_service(
    inspection=insp,
    units_in_packet=100,
    allocation_type="STOCK",
    quality_grade="FIRST_QUALITY",
)
assert stock_pkt.status == "AVAILABLE"
assert stock_pkt.reservation_status == "UNRESERVED"
assert stock_pkt.stock_entry.status == "IN_STOCK"
print(">> [2.1 Passed] New STOCK packet is AVAILABLE, UNRESERVED, and IN_STOCK.")

# 2.2 Allocating stock to an order reserves it without consuming it
order_2 = SalesOrder.objects.create(order_number=f"SO-DEST-{uid}", customer=customer, order_date=timezone.now().date(), created_by=user)
order_line_2 = SalesOrderLine.objects.create(sales_order=order_2, product=product, sr_number=product.sr_number, quantity=100, unit_price=Decimal("160.00"), line_total=Decimal("16000.00"))

allocated_pkt = allocate_stock_packet_to_order_service(
    packet_id=stock_pkt.id,
    sales_order_line_id=order_line_2.id,
)
allocated_pkt.refresh_from_db()
assert allocated_pkt.status == "AVAILABLE"  # Physically still in warehouse!
assert allocated_pkt.reservation_status == "RESERVED"  # Reserved for order
assert allocated_pkt.allocation_type == "STOCK"  # Phase 3E: allocated stock remains STOCK until physically packed
assert allocated_pkt.sales_order_line == order_line_2
assert allocated_pkt.stock_entry.status == "RESERVED"  # NOT CONSUMED!
print(">> [2.2 Passed] Allocated packet is RESERVED on shelf, NOT physically consumed.")

# 2.3 Reserved stock cannot be allocated to another order
try:
    allocate_stock_packet_to_order_service(packet_id=allocated_pkt.id, sales_order_line_id=order_line.id)
    assert False, "Should reject allocating already reserved packet!"
except ValidationError as e:
    print(f">> [2.3 Passed] Double-allocation blocked: {e}")

# Transition reserved packet to ORDER allocation (simulating Step 4 packing) so dispatch can pack and bill
allocated_pkt.allocation_type = "ORDER"
allocated_pkt.save(update_fields=["allocation_type"])

# 2.4 Dispatching reserved packet updates physical status to DISPATCHED / CONSUMED
d_dest = Dispatch.objects.create(sales_order=order_2, status="DISPATCHED")
d_dest_item = DispatchItem.objects.create(dispatch=d_dest, sales_order_line=order_line_2, dispatched_quantity=100)
allocated_pkt.refresh_from_db()
assert allocated_pkt.status == "DISPATCHED"
assert allocated_pkt.stock_entry.status == "CONSUMED"
print(">> [2.4 Passed] Physical status correctly updated to DISPATCHED / CONSUMED upon actual dispatch.")

# 2.5 Dispatched packet cannot be dispatched again
try:
    dispatch_packet_service(packet=allocated_pkt, dispatch_item=d_dest_item)
    assert False, "Should reject dispatching already dispatched packet!"
except ValidationError as e:
    print(f">> [2.5 Passed] Re-dispatch of already dispatched packet blocked: {e}")

# 2.6 Atomic Packet Splitting & Quantity Conservation
stock_pkt_split = create_packet_service(
    inspection=insp,
    units_in_packet=100,
    allocation_type="STOCK",
    quality_grade="FIRST_QUALITY",
)
retained, child = split_packet_service(
    source_packet_id=stock_pkt_split.id,
    split_quantity=40,
    reason="Move 40 units to rework",
)
retained.refresh_from_db()
child.refresh_from_db()
assert retained.units_in_packet == 60
assert child.units_in_packet == 40
assert retained.units_in_packet + child.units_in_packet == 100  # Conservation
assert child.parent_packet == retained
assert child.is_split_packet is True
assert child.stock_entry.status == "IN_STOCK"
assert retained.stock_entry.status == "IN_STOCK"
print(">> [2.6 Passed] Packet split atomically: 100 -> 60 retained + 40 child. Total conserved.")

# 2.7 Invalid packet splits rejected
try:
    split_packet_service(source_packet_id=retained.id, split_quantity=60)  # split >= total
    assert False, "Should reject split equal to packet size!"
except ValidationError as e:
    print(f">> [2.7a Passed] Invalid split >= total rejected: {e}")

try:
    split_packet_service(source_packet_id=retained.id, split_quantity=0)
    assert False, "Should reject split <= 0!"
except ValidationError as e:
    print(f">> [2.7b Passed] Invalid split <= 0 rejected: {e}")

# -----------------------------------------------------------------------------
# TEST SECTION 3: Quantity and Commercial Reconciliation at SalesOrderLine Level
# -----------------------------------------------------------------------------
print("\n[SECTION 3] Testing Quantity and Commercial Reconciliation")

# CASE A: Exact Fulfilment across Multiple Batches
# Order: 1,000. Batch 1: 550. Batch 2: 450.
uid_a = uuid.uuid4().hex[:6].upper()
order_a = SalesOrder.objects.create(order_number=f"SO-CASE-A-{uid_a}", customer=customer, order_date=timezone.now().date(), created_by=user)
line_a = SalesOrderLine.objects.create(sales_order=order_a, product=product, sr_number=product.sr_number, quantity=1000, unit_price=Decimal("100.00"), line_total=Decimal("100000.00"))
pr_a = ProductionRequest.objects.create(sales_order_line=line_a, product=product, requested_quantity=1000)
jc_a = Production.objects.create(production_request=pr_a, product=product, planned_quantity=1000, created_by=user)

b1_a = ProductionBatch.objects.create(production=jc_a, batch_number=f"B1-A-{uid_a}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp1_a = Inspection.objects.create(batch=b1_a, accepted_quantity=550, rejected_quantity=0)

b2_a = ProductionBatch.objects.create(production=jc_a, batch_number=f"B2-A-{uid_a}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp2_a = Inspection.objects.create(batch=b2_a, accepted_quantity=450, rejected_quantity=0)

assert line_a.cumulative_accepted_quantity == 1000
assert line_a.has_pending_production is False
assert line_a.commercial_surplus_quantity == 0
assert line_a.commercial_shortage_quantity == 0
print(">> [Case A Passed] Exact fulfilment (550 + 450 = 1,000) yielded 0 surplus, 0 shortage.")

# CASE D: Multi-Batch Variance (Batch 1 yields 550, Batch 2 is still pending)
uid_d = uuid.uuid4().hex[:6].upper()
order_d = SalesOrder.objects.create(order_number=f"SO-CASE-D-{uid_d}", customer=customer, order_date=timezone.now().date(), created_by=user)
line_d = SalesOrderLine.objects.create(sales_order=order_d, product=product, sr_number=product.sr_number, quantity=1000, unit_price=Decimal("100.00"), line_total=Decimal("100000.00"))
pr_d = ProductionRequest.objects.create(sales_order_line=line_d, product=product, requested_quantity=1000)
jc_d = Production.objects.create(production_request=pr_d, product=product, planned_quantity=1000, created_by=user)

b1_d = ProductionBatch.objects.create(production=jc_d, batch_number=f"B1-D-{uid_d}", planned_quantity=500, status="INSPECTION_COMPLETE")
insp1_d = Inspection.objects.create(batch=b1_d, accepted_quantity=550, rejected_quantity=0)

b2_d = ProductionBatch.objects.create(production=jc_d, batch_number=f"B2-D-{uid_d}", planned_quantity=500, status="IN_PROGRESS")  # Pending!

assert line_d.cumulative_accepted_quantity == 550
assert line_d.has_pending_production is True
# Crucial: Commercial surplus must NOT be triggered while Batch 2 is in flight!
assert line_d.commercial_surplus_quantity == 0
print(">> [Case D Passed] Batch 1 exceeding plan (550/500) did NOT trigger premature commercial surplus while Batch 2 is pending.")

# CASE B: Cumulative Surplus (Total Accepted = 1,100)
b2_d.status = "INSPECTION_COMPLETE"
b2_d.save()
insp2_d = Inspection.objects.create(batch=b2_d, accepted_quantity=550, rejected_quantity=0)

line_d.refresh_from_db()
assert line_d.cumulative_accepted_quantity == 1100
assert line_d.has_pending_production is False
assert line_d.commercial_surplus_quantity == 100
print(f">> [Case B Passed] Completed order line yielded exact commercial surplus: {line_d.commercial_surplus_quantity} gross.")

# Customer acceptance of excess
line_d.agreed_fulfilment_quantity = 1100
line_d.fulfilment_status = "APPROVED_EXCESS"
line_d.customer_approval_ref = f"AMEND-PO-{uid_d}"
line_d.save()
assert line_d.quantity == 1000  # Original quantity preserved immutable!
assert line_d.agreed_fulfilment_quantity == 1100
print(">> [Case B Approval Passed] Original quantity (1,000) preserved while agreed target updated to 1,100.")

# CASE C: Shortage (Total Accepted = 920, Deficit = 80)
uid_c = uuid.uuid4().hex[:6].upper()
order_c = SalesOrder.objects.create(order_number=f"SO-CASE-C-{uid_c}", customer=customer, order_date=timezone.now().date(), created_by=user)
line_c = SalesOrderLine.objects.create(sales_order=order_c, product=product, sr_number=product.sr_number, quantity=1000, unit_price=Decimal("100.00"), line_total=Decimal("100000.00"))
pr_c = ProductionRequest.objects.create(sales_order_line=line_c, product=product, requested_quantity=1000)
jc_c = Production.objects.create(production_request=pr_c, product=product, planned_quantity=1000, created_by=user)

b1_c = ProductionBatch.objects.create(production=jc_c, batch_number=f"B1-C-{uid_c}", planned_quantity=1000, status="INSPECTION_COMPLETE")
insp1_c = Inspection.objects.create(batch=b1_c, accepted_quantity=920, rejected_quantity=80)

assert line_c.cumulative_accepted_quantity == 920
assert line_c.has_pending_production is False
assert line_c.commercial_shortage_quantity == 80
assert line_c.outstanding_unproduced_quantity == 80
print(f">> [Case C Passed] Cumulative shortage detected: {line_c.commercial_shortage_quantity} gross.")

# Shortage Job Card creation accounting for active production (Anti-duplication)
shortage_jc = Production.objects.create(
    production_request=pr_c,
    parent_job_card=jc_c,
    product=product,
    planned_quantity=line_c.outstanding_unproduced_quantity,  # 80
    is_shortage_recovery=True,
    created_by=user,
)
shortage_batch = ProductionBatch.objects.create(
    production=shortage_jc,
    batch_number=f"B-SHORTAGE-{uid_c}",
    planned_quantity=80,
    status="IN_PROGRESS",
)
line_c.refresh_from_db()
# Now that 80 is scheduled in an active batch, outstanding unproduced quantity becomes 0 (preventing duplicate Job Cards!)
assert line_c.active_planned_production_quantity == 80
assert line_c.outstanding_unproduced_quantity == 0
print(">> [Case C Anti-Duplication Passed] Active shortage batch prevented duplicate Job Card scheduling (Outstanding: 0).")

# -----------------------------------------------------------------------------
# TEST SECTION 4: ScrapLog & Audit Resilience
# -----------------------------------------------------------------------------
print("\n[SECTION 4] Testing ScrapLog Audit Resilience & Deletion Safety")

scrap = ScrapLog.objects.create(
    inspection=insp1_c,
    batch=b1_c,
    product=product,
    quantity=80,
    unit_of_measurement="GROSS",
    weight_kg=Decimal("12.450"),
    reason="Surface flaws and dye discoloration",
    logged_by=user,
)
assert scrap.scrap_number.startswith("SCRAP-")
assert scrap.product_code_snapshot == product.sr_number
assert scrap.unit_of_measurement == "GROSS"
assert scrap.weight_kg == Decimal("12.450")
assert scrap.batch_number_snapshot == b1_c.batch_number
assert scrap.job_card == jc_c
print(f">> [4.1 Passed] ScrapLog populated with immutable snapshots and physical weight: {scrap.scrap_number}")

# Deletion safety test: Deleting inspection does NOT cascade delete ScrapLog!
scrap_id = scrap.id
insp1_c.delete()
scrap.refresh_from_db()
assert scrap.id == scrap_id
assert scrap.inspection is None  # SET_NULL worked
assert scrap.product_code_snapshot == product.sr_number  # Snapshot preserved
assert scrap.batch_number_snapshot == b1_c.batch_number  # Snapshot preserved
print(">> [4.2 Passed] Inspection deletion safely set inspection=NULL; ScrapLog audit record preserved intact.")

print("\n" + "=" * 80)
print("ALL PHASE 3A PRODUCTION-READINESS VERIFICATIONS PASSED WITH 100% SUCCESS.")
print("=" * 80)
