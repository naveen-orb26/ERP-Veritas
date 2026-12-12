from rest_framework.exceptions import ValidationError


def validate_sales_order(order_data, lines_data):

    # --------------------------------------------------
    # Rule 1 — At least one line required
    # --------------------------------------------------

    if not lines_data:

        raise ValidationError(
            "Sales order must contain at least one line."
        )

    # --------------------------------------------------
    # Rule 2 — Delivery date validation
    # --------------------------------------------------

    order_date = order_data.get("order_date")

    expected_delivery_date = order_data.get(
        "expected_delivery_date"
    )

    if (
        expected_delivery_date
        and order_date
        and expected_delivery_date < order_date
    ):

        raise ValidationError(
            "Expected delivery date cannot be earlier "
            "than order date."
        )

    # --------------------------------------------------
    # Rule 3 — Duplicate product prevention
    # --------------------------------------------------

    product_ids = []

    for line in lines_data:

        product = line.get("product")

        if not product:

            raise ValidationError(
                "Product is required for each line."
            )

        if product.id in product_ids:

            raise ValidationError(
                "Duplicate product lines are not allowed "
                "in the same order."
            )

        product_ids.append(product.id)

    # --------------------------------------------------
    # Rule 4 — Quantity validation
    # --------------------------------------------------

    for line in lines_data:

        quantity = line.get("quantity")

        if quantity is None or quantity <= 0:

            raise ValidationError(
                "Line quantity must be greater than zero."
            )

    # --------------------------------------------------
    # Rule 5 — Price validation
    # --------------------------------------------------

    for line in lines_data:

        unit_price = line.get("unit_price")

        if unit_price is None or unit_price < 0:

            raise ValidationError(
                "Unit price cannot be negative."
            )


from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError as DjangoValidationError


def evaluate_sales_order_line_reconciliation(line):
    """
    Evaluates cumulative accepted production, packing, and dispatch against agreed requirement.
    Enforces strict fulfilment lifecycle hierarchy:
    1. Fulfilled: All agreed fulfilment quantities have actually been dispatched (or shortage waived).
    2. Partial dispatch: Dispatched quantity > 0 but less than agreed target.
    3. If dispatched == 0:
       - If active planned production batches remain in progress:
         PARTIALLY_PRODUCED (if any accepted quantity or batches active) or PENDING_PRODUCTION.
       - If all production complete:
         a. If unresolved surplus exists (> 0): SURPLUS_PENDING_DECISION.
         b. If commercial excess was approved (Option A): keep APPROVED_EXCESS.
         c. If commercial surplus was retained as stock (Option B): keep SURPLUS_RETAINED_AS_STOCK.
         d. If shortage waived: keep SHORTAGE_WAIVED.
         e. If approved partial: keep APPROVED_PARTIAL.
         f. If shortage pending approval (accepted < agreed target): SHORTAGE_PENDING_APPROVAL.
         g. If order-allocated packed quantity >= agreed target: PACKING_COMPLETE.
         h. If cumulative accepted quantity >= agreed target: INSPECTION_COMPLETE.
         i. Else: PRODUCTION_COMPLETE.
    """
    target_qty = line.effective_fulfilment_target
    dispatched_qty = line.dispatched_quantity
    accepted_qty = line.cumulative_accepted_quantity
    order_packed = line.order_packed_quantity

    # 1. Commercial Fulfilment check (requires actual dispatch)
    if target_qty > 0 and dispatched_qty >= target_qty:
        if line.fulfilment_status != "FULFILLED":
            line.fulfilment_status = "FULFILLED"
            line.save(update_fields=["fulfilment_status"])
        return line.fulfilment_status

    if dispatched_qty > 0:
        if line.fulfilment_status != "PARTIALLY_DISPATCHED":
            line.fulfilment_status = "PARTIALLY_DISPATCHED"
            line.save(update_fields=["fulfilment_status"])
        return line.fulfilment_status

    # 2. Dispatched == 0: In-flight production checks
    if line.has_pending_production:
        target_status = "PARTIALLY_PRODUCED" if accepted_qty > 0 else "PENDING_PRODUCTION"
        if line.fulfilment_status != target_status:
            line.fulfilment_status = target_status
            line.save(update_fields=["fulfilment_status"])
        return line.fulfilment_status

    # 3. Dispatched == 0: All planned production batches are complete
    # 3a. New or existing unresolved commercial surplus
    if line.unresolved_surplus_quantity > 0:
        if line.fulfilment_status != "SURPLUS_PENDING_DECISION":
            line.fulfilment_status = "SURPLUS_PENDING_DECISION"
            line.save(update_fields=["fulfilment_status"])
        return line.fulfilment_status

    # 3b. Preserved commercial decision states before dispatch
    if line.fulfilment_status in [
        "APPROVED_EXCESS",
        "SURPLUS_RETAINED_AS_STOCK",
        "SHORTAGE_WAIVED",
        "APPROVED_PARTIAL",
    ]:
        return line.fulfilment_status

    # 3c. Cumulative accepted is less than target and not waived
    if accepted_qty < target_qty:
        if line.fulfilment_status != "SHORTAGE_PENDING_APPROVAL":
            line.fulfilment_status = "SHORTAGE_PENDING_APPROVAL"
            line.save(update_fields=["fulfilment_status"])
        return line.fulfilment_status

    # 3d. Accepted production meets or exceeds requirement (no unresolved surplus)
    if order_packed >= target_qty and target_qty > 0:
        new_status = "PACKING_COMPLETE"
    elif accepted_qty >= target_qty:
        new_status = "INSPECTION_COMPLETE"
    else:
        new_status = "PRODUCTION_COMPLETE"

    if line.fulfilment_status != new_status:
        line.fulfilment_status = new_status
        line.save(update_fields=["fulfilment_status"])

    return line.fulfilment_status


@transaction.atomic
def approve_order_surplus_service(
    *,
    sales_order_line_id,
    customer_approval_ref,
    user,
    customer_approval_notes="",
    approved_excess_quantity=None,
    agreed_excess_unit_price=None,
    approval_reason="",
):
    """
    Option A — Customer Accepts Commercial Excess:
    - Verifies commercial surplus exists and planned production is complete.
    - Preserves immutable original order line quantity.
    - Records customer approval reference, approving user, timestamp, notes and reason.
    - Updates agreed fulfilment quantity to include accepted surplus.
    - Applies contracted unit price by default or approved price override.
    - Sets fulfilment_status to APPROVED_EXCESS.
    - Allows accepted excess units to be allocated as ORDER packets for this Sales Order.
    - Does NOT create general stock for those excess units.
    """
    from sales.models import SalesOrderLine

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)

    if not customer_approval_ref or not str(customer_approval_ref).strip():
        raise ValidationError("Customer approval reference is mandatory for approving commercial excess.")

    if line.has_pending_production:
        raise ValidationError(
            "Commercial surplus cannot be evaluated or approved while active production batches remain in progress."
        )

    if line.unresolved_surplus_quantity <= 0:
        raise ValidationError(
            f"Sales Order Line {line} has no unresolved commercial surplus to approve."
        )

    current_target = line.agreed_fulfilment_quantity or line.quantity
    approved_qty = approved_excess_quantity if approved_excess_quantity is not None else line.cumulative_accepted_quantity
    if approved_qty <= current_target:
        raise ValidationError(
            f"Approved excess target ({approved_qty}) must be greater than current target ({current_target})."
        )
    if approved_qty > line.cumulative_accepted_quantity:
        raise ValidationError(
            f"Approved excess target ({approved_qty}) cannot exceed cumulative accepted production ({line.cumulative_accepted_quantity})."
        )

    unit_price = Decimal(str(agreed_excess_unit_price)) if agreed_excess_unit_price is not None else line.unit_price
    if unit_price < 0:
        raise ValidationError("Agreed excess unit price cannot be negative.")

    # Preserve original quantity unchanged!
    line.agreed_fulfilment_quantity = approved_qty
    line.agreed_excess_unit_price = unit_price
    line.customer_approval_ref = str(customer_approval_ref).strip()
    line.customer_approval_notes = customer_approval_notes or ""
    line.approved_by = user
    line.approved_at = timezone.now()
    line.approval_reason = approval_reason or "Customer accepted excess production"
    line.fulfilment_status = "APPROVED_EXCESS"
    line.save(
        update_fields=[
            "agreed_fulfilment_quantity",
            "agreed_excess_unit_price",
            "customer_approval_ref",
            "customer_approval_notes",
            "approved_by",
            "approved_at",
            "approval_reason",
            "fulfilment_status",
        ]
    )

    return line


@transaction.atomic
def retain_order_surplus_as_stock_service(
    *,
    sales_order_line_id,
    user,
    approval_reason="",
    customer_approval_ref="",
    customer_approval_notes="",
    units_per_packet=None,
):
    """
    Option B — Retain Commercial Excess as Finished Stock:
    - Verifies commercial surplus exists and planned production is complete.
    - Preserves the original SalesOrderLine quantity and agreed fulfilment quantity unchanged.
    - Allocates only the required quantity to the originating Sales Order.
    - Sets fulfilment_status to SURPLUS_RETAINED_AS_STOCK.
    - Creates stock packets for the accepted surplus from available inspection units.
    - Preserves originating Sales Order, Job Card, Batch, Inspection and product provenance.
    - Ensures created stock packets are unreserved and physically available in finished stock.
    """
    from sales.models import SalesOrderLine
    from packing.models import Inspection, Packet
    from packing.services import create_packet_service

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)

    if line.has_pending_production:
        raise ValidationError(
            "Commercial surplus cannot be resolved while active production batches remain in progress."
        )

    surplus_qty = line.unresolved_surplus_quantity
    if surplus_qty <= 0:
        raise ValidationError(
            f"Sales Order Line {line} has no unresolved commercial surplus to retain as stock."
        )

    # Preserve original quantity and agreed target completely unchanged!
    line.fulfilment_status = "SURPLUS_RETAINED_AS_STOCK"
    line.approved_by = user
    line.approved_at = timezone.now()
    line.approval_reason = approval_reason or "Surplus retained as finished stock"
    if customer_approval_ref:
        line.customer_approval_ref = str(customer_approval_ref).strip()
    if customer_approval_notes:
        line.customer_approval_notes = customer_approval_notes
    line.save(
        update_fields=[
            "fulfilment_status",
            "approved_by",
            "approved_at",
            "approval_reason",
            "customer_approval_ref",
            "customer_approval_notes",
        ]
    )

    # Create stock packets for the accepted surplus
    inspections = (
        Inspection.objects
        .filter(batch__production__production_request__sales_order_line=line)
        .select_for_update()
        .order_by("id")
    )

    remaining_surplus_to_pack = surplus_qty
    packets_created = []

    for insp in inspections:
        unpacked = insp.remaining_to_pack
        if unpacked <= 0:
            continue

        pack_qty = min(unpacked, remaining_surplus_to_pack)
        product_upp = line.product.default_units_per_packet if line.product else 10
        upp = units_per_packet or product_upp or pack_qty

        while pack_qty > 0:
            chunk = min(upp, pack_qty)
            pkt = create_packet_service(
                inspection=insp,
                units_in_packet=chunk,
                allocation_type="STOCK",
                quality_grade="FIRST_QUALITY",
                is_partial_packet=(chunk < upp),
                remarks=f"Surplus retained as stock from {line.sales_order.order_number}",
            )
            packets_created.append(pkt)
            pack_qty -= chunk
            remaining_surplus_to_pack -= chunk

        if remaining_surplus_to_pack <= 0:
            break

    return line, packets_created


@transaction.atomic
def approve_order_line_shortage_waiver_service(
    *,
    sales_order_line_id,
    user,
    waived_quantity=None,
    reason="",
    notes="",
    customer_approval_ref="",
):
    """
    Formally approves a commercial shortage waiver for an order line:
    - Validates complete waiver-specific evidence: customer reference, approving user, reason/notes, and positive waived quantity.
    - Preserves immutable original quantity and agreed_fulfilment_quantity.
    - Stores waived_quantity explicitly in the database.
    - Rejects any waived_quantity exceeding actual outstanding shortage at approval time.
    - Permits idempotent identical repeated approvals.
    - Rejects any attempt to modify or overwrite an already approved waiver.
    - Populates only dedicated shortage waiver fields; keeps Option A/B commercial audit fields isolated.
    - Updates fulfilment_status to SHORTAGE_WAIVED (or FULFILLED if already dispatched to effective target).
    - Re-evaluates line reconciliation and order fulfillment status.
    - Does NOT create dispatched or invoiced quantities.
    """
    from sales.models import SalesOrderLine

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)

    if line.has_pending_production:
        raise ValidationError("Cannot waive shortage while active production batches remain in progress.")

    # Validate complete waiver-specific evidence first
    cust_ref = str(customer_approval_ref or "").strip()
    if not cust_ref:
        raise ValidationError("Customer approval reference or documented evidence is mandatory to formally approve shortage waiver.")

    waiver_notes = str(reason or notes or "").strip()
    if not waiver_notes:
        raise ValidationError("Approval notes or documented business reason are mandatory for shortage waiver.")

    if not user or not user.is_authenticated:
        raise ValidationError("An authenticated approving user is mandatory for shortage waiver.")

    # Idempotent repeated approval & overwrite protection:
    # If the line already has a valid approved shortage waiver:
    if line.has_valid_shortage_waiver:
        is_identical = (
            (waived_quantity is None or line.waived_quantity == waived_quantity)
            and line.shortage_waiver_customer_ref == cust_ref
            and line.shortage_waiver_notes == waiver_notes
        )
        if is_identical:
            return line
        raise ValidationError(
            f"Sales Order Line {line} already has an approved shortage waiver ({line.waived_quantity} units, "
            f"ref: '{line.shortage_waiver_customer_ref}'). An approved waiver cannot be modified or overwritten."
        )

    base_target = line.agreed_fulfilment_quantity or line.quantity
    actual_shortage = max(0, base_target - line.cumulative_accepted_quantity)

    if actual_shortage <= 0:
        raise ValidationError(f"Sales Order Line {line} has no outstanding shortage to waive.")

    # Determine and validate waived quantity explicitly against actual outstanding shortage
    if waived_quantity is None:
        waived_quantity = actual_shortage

    if waived_quantity <= 0:
        raise ValidationError("Waived quantity must be greater than zero.")

    if waived_quantity > actual_shortage:
        raise ValidationError(
            f"Waived quantity ({waived_quantity}) cannot exceed actual outstanding shortage ({actual_shortage})."
        )

    now = timezone.now()
    line.is_shortage_waived = True
    line.waived_quantity = waived_quantity
    line.shortage_waiver_by = user
    line.shortage_waiver_date = now
    line.shortage_waiver_customer_ref = cust_ref
    line.shortage_waiver_notes = waiver_notes

    effective_target = base_target - waived_quantity

    # Determine status based on actual dispatch against effective target
    if line.dispatched_quantity >= effective_target and effective_target > 0:
        line.fulfilment_status = "FULFILLED"
    elif line.dispatched_quantity > 0:
        line.fulfilment_status = "PARTIALLY_DISPATCHED"
    else:
        line.fulfilment_status = "SHORTAGE_WAIVED"

    # Save only dedicated shortage waiver fields; keep Option A/B audit fields completely separate
    line.save(
        update_fields=[
            "is_shortage_waived",
            "waived_quantity",
            "shortage_waiver_by",
            "shortage_waiver_date",
            "shortage_waiver_customer_ref",
            "shortage_waiver_notes",
            "fulfilment_status",
        ]
    )

    evaluate_sales_order_line_reconciliation(line)
    line.sales_order.update_status_based_on_fulfillment()
    return line

@transaction.atomic
def close_order_line_production_service(
    *,
    sales_order_line_id,
    user,
    reason="",
):
    """
    Phase 3D Corrective — Explicitly closes in-flight production for an order line:
    1. Locks SalesOrderLine with select_for_update.
    2. Identifies all associated original ProductionBatches that are still operational
       (PLANNED, READY, IN_PROGRESS) or awaiting inspection (not yet inspected/completed/cancelled).
    3. Freezes them (is_frozen=True, frozen_at=now, frozen_by=user, frozen_reason=reason).
    4. Records closure metadata and affected batch numbers on SalesOrderLine.
    5. Preserves all existing batch, stage, material consumption and inspection history intact.
    6. Re-evaluates reconciliation so the resulting shortage balance triggers SHORTAGE_PENDING_APPROVAL.
    """
    from sales.models import SalesOrderLine
    from production.models import ProductionBatch

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)

    closure_reason = str(reason or "").strip() or "Closed by management"
    now = timezone.now()

    batches_to_freeze_ids = (
        ProductionBatch.objects
        .filter(
            production__production_request__sales_order_line=line,
            production__is_shortage_recovery=False,
            inspections__isnull=True,
        )
        .exclude(status="CANCELLED")
        .exclude(is_frozen=True)
        .values_list("id", flat=True)
    )

    batches_to_freeze = (
        ProductionBatch.objects
        .filter(id__in=list(batches_to_freeze_ids))
        .select_for_update()
    )

    frozen_batch_numbers = []
    for b in batches_to_freeze:
        b.is_frozen = True
        b.frozen_at = now
        b.frozen_by = user
        b.frozen_reason = closure_reason
        b.save(update_fields=["is_frozen", "frozen_at", "frozen_by", "frozen_reason"])
        frozen_batch_numbers.append(b.batch_number)

    line.is_production_closed = True
    line.production_closed_by = user
    line.production_closed_at = now
    line.production_closed_reason = closure_reason

    if frozen_batch_numbers:
        existing = [x.strip() for x in (line.closed_batches_summary or "").split(",") if x.strip()]
        combined = list(dict.fromkeys(existing + frozen_batch_numbers))
        line.closed_batches_summary = ", ".join(combined)

    line.save(
        update_fields=[
            "is_production_closed",
            "production_closed_by",
            "production_closed_at",
            "production_closed_reason",
            "closed_batches_summary",
        ]
    )

    evaluate_sales_order_line_reconciliation(line)
    line.sales_order.update_status_based_on_fulfillment()
    return line


@transaction.atomic
def reopen_order_line_production_service(
    *,
    sales_order_line_id,
    user,
    reason="",
):
    """
    Phase 3D Corrective — Explicitly reopens a previously closed SalesOrderLine:
    - Strictly validates that no shortage recovery Job Card has been created.
    - Strictly validates that no shortage waiver has been approved.
    - Unfreezes the frozen batches, recording unfreeze audit metadata.
    - Resets is_production_closed=False.
    - Re-evaluates reconciliation.
    """
    from sales.models import SalesOrderLine
    from production.models import Production, ProductionBatch

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)

    if not line.is_production_closed:
        return line

    has_recovery_jc = Production.objects.filter(
        production_request__sales_order_line=line,
        is_shortage_recovery=True,
    ).exclude(status="CANCELLED").exists()

    if has_recovery_jc:
        raise ValidationError(
            f"Cannot reopen production for Sales Order Line {line}: A shortage recovery Job Card "
            "has already been scheduled. Reopening original batches would cause overlapping production."
        )

    if line.has_valid_shortage_waiver:
        raise ValidationError(
            f"Cannot reopen production for Sales Order Line {line}: Commercial shortage was already formally waived."
        )

    frozen_batches = ProductionBatch.objects.filter(
        production__production_request__sales_order_line=line,
        is_frozen=True,
    ).select_for_update()

    reopen_reason = str(reason or "").strip() or "Reopened by management"

    for b in frozen_batches:
        b.is_frozen = False
        b.frozen_reason = f"Unfrozen: {reopen_reason}"
        b.save(update_fields=["is_frozen", "frozen_reason"])

    line.is_production_closed = False
    line.production_closed_reason = f"Reopened: {reopen_reason}"
    line.save(update_fields=[
        "is_production_closed",
        "production_closed_reason",
    ])

    evaluate_sales_order_line_reconciliation(line)
    line.sales_order.update_status_based_on_fulfillment()
    return line


# Re-export Phase 3D service
from production.services import create_shortage_recovery_job_card_service
