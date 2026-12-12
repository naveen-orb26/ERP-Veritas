from django.db import transaction

from django.utils import timezone

from django.core.exceptions import ValidationError



from production.workflow import (

    update_job_card_status,

    update_production_request_status,

)





def complete_inspection_workflow(

    inspection

):

    batch = inspection.batch

    batch.status = "INSPECTION_COMPLETE"

    batch.save(update_fields=["status"])



    job_card = batch.production

    update_job_card_status(job_card)



    if job_card.production_request:

        update_production_request_status(job_card.production_request)

        if job_card.production_request.sales_order_line:

            from sales.services import evaluate_sales_order_line_reconciliation

            evaluate_sales_order_line_reconciliation(job_card.production_request.sales_order_line)





@transaction.atomic

def sync_packet_to_finished_stock(packet):

    """

    Enforces exactly one FinishedStockPacket for each eligible Packet.

    Keeps status synchronized atomically between Packet and FinishedStockPacket:

    - Packet DISPATCHED -> FinishedStockPacket CONSUMED

    - Packet ORDER allocation / RESERVED -> FinishedStockPacket RESERVED (physically on shelf, reserved for order)

    - Packet UNDER_REWORK -> FinishedStockPacket UNDER_REWORK

    - Packet STOCK allocation / UNRESERVED -> FinishedStockPacket IN_STOCK

    """

    from finished_stock.models import FinishedStockPacket



    if packet.status == "DISPATCHED":

        target_status = "CONSUMED"

    elif packet.reservation_status == "UNDER_REWORK":

        target_status = "UNDER_REWORK"

    elif packet.reservation_status == "RESERVED":

        target_status = "RESERVED"

    else:

        target_status = "IN_STOCK"



    stock_entry, created = FinishedStockPacket.objects.get_or_create(

        packet=packet,

        defaults={

            "status": target_status,

            "added_to_stock_date": packet.manufacture_date,

        }

    )



    if not created and stock_entry.status != target_status:

        stock_entry.status = target_status

        stock_entry.save(update_fields=["status"])



    return stock_entry





@transaction.atomic

def bulk_sync_packets_to_finished_stock(packet_ids, new_packet_status):

    """

    Synchronizes FinishedStockPacket status for bulk operations or QuerySet updates

    that bypass individual model save hooks.

    """

    from finished_stock.models import FinishedStockPacket



    target_status = "CONSUMED" if new_packet_status == "DISPATCHED" else "IN_STOCK"

    return FinishedStockPacket.objects.filter(

        packet_id__in=packet_ids

    ).update(status=target_status)





@transaction.atomic

def split_packet_service(*, source_packet_id, split_quantity, user=None, reason=""):

    """

    Splits a stock packet atomically into:

    1. Retained packet (source_packet with units_in_packet = original - split_quantity)

    2. Split child packet (new packet with units_in_packet = split_quantity, parent_packet=source_packet, is_split_packet=True)

    Preserves:

    - Quantity conservation: source.units + child.units == original.units

    - Synchronized FinishedStockPacket for both records

    - Source provenance

    """

    from packing.models import Packet

    from finished_stock.models import FinishedStockPacket



    source_packet = Packet.objects.select_for_update().get(pk=source_packet_id)



    if source_packet.status != "AVAILABLE":

        raise ValidationError(f"Cannot split packet in status '{source_packet.status}'. Only AVAILABLE packets can be split.")



    if source_packet.reservation_status not in ["UNRESERVED", "RESERVED"]:

        raise ValidationError(f"Cannot split packet in reservation status '{source_packet.reservation_status}'.")



    if split_quantity <= 0:

        raise ValidationError("Split quantity must be strictly greater than zero.")



    if split_quantity >= source_packet.units_in_packet:

        raise ValidationError(

            f"Split quantity ({split_quantity}) must be strictly less than packet quantity ({source_packet.units_in_packet}). "

            f"To use the entire packet, operate on the existing packet directly."

        )



    orig_units = source_packet.units_in_packet

    retained_units = orig_units - split_quantity



    source_packet.units_in_packet = retained_units

    source_packet.save(update_fields=["units_in_packet"])



    child_packet = Packet.objects.create(

        inspection=source_packet.inspection,

        packet_sequence=source_packet.packet_sequence,

        units_in_packet=split_quantity,

        is_partial_packet=True,

        is_split_packet=True,

        parent_packet=source_packet,

        manufacture_date=source_packet.manufacture_date,

        allocation_type=source_packet.allocation_type,

        quality_grade=source_packet.quality_grade,

        reservation_status=source_packet.reservation_status,

        sales_order_line=source_packet.sales_order_line,

        originating_sales_order_line=source_packet.originating_sales_order_line,

        originating_job_card=source_packet.originating_job_card,

        originating_batch=source_packet.originating_batch,

        remarks=f"Split from {source_packet.packet_number}. Reason: {reason or 'Partial allocation'}",

    )



    sync_packet_to_finished_stock(source_packet)

    sync_packet_to_finished_stock(child_packet)



    return source_packet, child_packet





@transaction.atomic

def allocate_stock_packet_to_order_service(*, packet_id, sales_order_line_id, quantity=None, user=None, reason="", target_allocation_type="STOCK"):

    """

    Allocates an unreserved stock packet to a Sales Order Line.

    Delegates to the canonical finished_stock service implementation.

    """

    from finished_stock.services import allocate_stock_packet_to_order_service as _allocate

    return _allocate(

        packet_id=packet_id,

        sales_order_line_id=sales_order_line_id,

        quantity=quantity,

        user=user,

        reason=reason,

        target_allocation_type=target_allocation_type

    )





@transaction.atomic

def create_packet_service(
    *,
    inspection,
    units_in_packet,
    allocation_type=None,
    sales_order_line=None,
    reservation_status="UNRESERVED",
    originating_sales_order_line=None,
    originating_job_card=None,
    originating_batch=None,
    quality_grade="FIRST_QUALITY",
    is_rejected_recovery=False,
    is_partial_packet=False,
    remarks="",
    manufacture_date=None,
):
    """
    Transactional service for creating packets.
    Enforces accepted-quantity bounds for standard production,
    ensures atomic creation of Packet and its 1:1 FinishedStockPacket extension 
    """
    from packing.models import Packet, Inspection

    # Strong in-transaction check
    fresh_inspection = Inspection.objects.select_for_update().get(pk=inspection.pk)

    if units_in_packet is None or units_in_packet <= 0:
        raise ValidationError("Packet units must be greater than zero.")

    if not is_rejected_recovery and allocation_type != "STOCK":
        remaining = fresh_inspection.remaining_to_pack
        if units_in_packet > remaining:
            raise ValidationError(
                f"Cannot pack {units_in_packet} units. Only {remaining} units remain eligible for packing in this inspection."
            )

    if allocation_type is None:
        req = fresh_inspection.production_request
        if req and req.source_type == "SALES_ORDER":
            allocation_type = "ORDER"
            sales_order_line = req.sales_order_line
        elif req and req.source_type == "PROJECTION":
            allocation_type = "PROJECTION"
            sales_order_line = req.sales_order_line
        else:
            allocation_type = "STOCK"

    # Always capture original source provenance from inspection (unless explicitly supplied, e.g. for rework output)
    if originating_sales_order_line is not None:
        orig_line = originating_sales_order_line
    else:
        orig_line = sales_order_line or (fresh_inspection.production_request.sales_order_line if fresh_inspection.production_request else None)

    if originating_job_card is not None:
        orig_jc = originating_job_card
    else:
        orig_jc = fresh_inspection.job_card

    if originating_batch is not None:
        orig_batch = originating_batch
    else:
        orig_batch = fresh_inspection.batch

    packet_kwargs = {
        "inspection": fresh_inspection,
        "units_in_packet": units_in_packet,
        "allocation_type": allocation_type,
        "sales_order_line": sales_order_line,
        "reservation_status": reservation_status,
        "originating_sales_order_line": orig_line,
        "originating_job_card": orig_jc,
        "originating_batch": orig_batch,
        "quality_grade": quality_grade,
        "is_rejected_recovery": is_rejected_recovery,
        "is_partial_packet": is_partial_packet,
        "remarks": remarks,
    }

    if manufacture_date:
        packet_kwargs["manufacture_date"] = manufacture_date

    packet = Packet(**packet_kwargs)
    packet.full_clean()
    packet.save()

    # Explicitly ensure 1:1 FinishedStockPacket is in sync
    sync_packet_to_finished_stock(packet)

    return packet


@transaction.atomic
def resolve_inspection_rejection(

    *,

    inspection_id,

    action,

    quantity=None,

    reason="",

    remarks="",

    user=None,

    weight_kg=None,

):

    """

    Transactional service for resolving rejected inspection stock.

    Supports partial and full rejection resolution.

    Under Phase 3B rules:

    - All newly resolved inspection rejection quantities must go directly to SCRAP.

    - New MOVE_TO_STOCK resolutions are strictly forbidden.

    - Accurately tracks remaining rejected quantity.

    - Creates an immutable ScrapLog record with product/batch/job card snapshots.

    - Physical weight is optional and not estimated artificially.

    - Prevents duplicate resolution beyond remaining quota.

    - Does NOT create packets, does not touch FinishedStockPacket inventory,

      and does not alter accepted packing quantities.

    """

    from packing.models import Inspection, ScrapLog, InspectionRejectionResolution



    inspection = Inspection.objects.select_for_update().get(pk=inspection_id)

    total_rejected = inspection.rejected_quantity or 0



    if total_rejected <= 0:

        raise ValidationError("This inspection has no rejected quantity to resolve.")



    remaining_rejected = inspection.remaining_rejected_quantity

    if remaining_rejected <= 0:

        raise ValidationError(

            f"All {total_rejected} rejected units for this inspection have already been resolved."

        )



    if quantity is None:

        quantity = remaining_rejected



    if quantity <= 0:

        raise ValidationError("Resolution quantity must be greater than zero.")



    if quantity > remaining_rejected:

        raise ValidationError(

            f"Cannot resolve {quantity} units. Only {remaining_rejected} rejected units remain to be resolved."

        )



    # Mandatory Phase 3B rule: All new resolutions must be SCRAP

    if action != "SCRAP":

        if action == "MOVE_TO_STOCK":

            raise ValidationError(

                "MOVE_TO_STOCK is no longer permitted for newly resolved rejections. "

                "All newly rejected material must be resolved as SCRAP."

            )

        raise ValidationError(f"Invalid action '{action}'. Only 'SCRAP' is permitted.")



    if weight_kg is not None and weight_kg < 0:

        raise ValidationError("Physical weight in kg cannot be negative.")



    batch = inspection.batch

    production = batch.production if batch else None

    product = production.product if production else inspection.product

    production_request = production.production_request if production else None



    scrap_log = ScrapLog.objects.create(

        inspection=inspection,

        batch=batch,

        job_card=production,

        production_request=production_request,

        product=product,

        quantity=quantity,

        weight_kg=weight_kg,

        reason=reason,

        remarks=remarks,

        logged_by=user if user and user.is_authenticated else None,

    )



    resolution = InspectionRejectionResolution.objects.create(

        inspection=inspection,

        action="SCRAP",

        quantity=quantity,

        packet=None,

        scrap_log=scrap_log,

        reason=reason,

        remarks=remarks,

        resolved_by=user if user and user.is_authenticated else None,

    )



    # Re-evaluate remaining rejected quantity to determine overall status

    new_remaining = inspection.remaining_rejected_quantity

    if new_remaining == 0:

        all_actions = set(inspection.rejection_resolutions.values_list("action", flat=True))

        if all_actions == {"SCRAP"}:

            inspection.rejected_resolution = "SCRAPPED"

        elif all_actions == {"MOVE_TO_STOCK"}:

            inspection.rejected_resolution = "MOVED_TO_STOCK"

        else:

            inspection.rejected_resolution = "RESOLVED"

    else:

        inspection.rejected_resolution = "PARTIALLY_RESOLVED"



    inspection.rejected_resolution_date = timezone.now()

    if remarks or reason:

        inspection.rejected_resolution_notes = remarks or reason



    inspection.save(

        update_fields=[

            "rejected_resolution",

            "rejected_resolution_date",

            "rejected_resolution_notes",

        ]

    )



    return resolution



    return resolution





@transaction.atomic

def dispatch_packet_service(packet, dispatch_item):

    """

    Atomically validates and transitions a Packet and its FinishedStockPacket to DISPATCHED/CONSUMED.

    Uses conditional update to guarantee SQLite concurrency safety.

    """

    from packing.models import Packet

    from finished_stock.models import FinishedStockPacket



    if packet.status != "AVAILABLE":

        raise ValidationError("Packet is not available for dispatch.")



    if packet.quality_grade != "FIRST_QUALITY":

        raise ValidationError(

            f"Cannot dispatch {packet.get_quality_grade_display()} packet for standard sales orders. Only FIRST_QUALITY is eligible."

        )



    if packet.allocation_type != "ORDER":

        raise ValidationError("Only ORDER-allocated packets can be dispatched for sales orders.")



    if packet.sales_order_line_id != dispatch_item.sales_order_line_id:

        raise ValidationError(

            f"Packet belongs to order line {packet.sales_order_line_id}, but requested dispatch line is {dispatch_item.sales_order_line_id}."

        )



    # Atomic conditional update

    rows_updated = Packet.objects.filter(

        pk=packet.pk,

        status="AVAILABLE"

    ).update(status="DISPATCHED")



    if rows_updated == 0:

        raise ValidationError("Concurrent conflict: Packet was already dispatched by another transaction.")



    FinishedStockPacket.objects.filter(

        packet_id=packet.pk

    ).update(status="CONSUMED")







@transaction.atomic

def pack_reserved_stock_packet_service(

    *,

    packet_id,

    sales_order_line_id=None,

    quantity=None,

    user=None,

    reason="",

):

    """

    Physically packs a previously allocated and reserved finished-stock packet (full or partial)

    against its assigned SalesOrderLine.



    Invariants enforced:

    1. Packet must be in status 'AVAILABLE'.

    2. Packet must have allocation_type == 'STOCK'. If already 'ORDER', raises ValidationError.

    3. Packet must have reservation_status == 'RESERVED'.

    4. Packet must be assigned to the destination SalesOrderLine.

    5. Product compatibility: packet.product must match line.product.

    6. Destination order & line eligibility: order not CANCELLED/DELIVERED; line not FULFILLED/CANCELLED.

    7. Quantity validation: 0 < quantity <= packet.units_in_packet.

    8. Cannot exceed destination line's outstanding required packing quantity (target - order_packed_quantity).

    9. Partial packing: splits packet via split_packet_service, preserving quantities and provenance.

    10. State after packing:

        - Packet.allocation_type = 'ORDER'

        - Packet.reservation_status = 'RESERVED'

        - Packet.status = 'AVAILABLE'

        - Packet.sales_order_line = line

        - FinishedStockPacket.status = 'RESERVED'

    11. Audit: creates exactly one FinishedStockMovement of type 'STOCK_OUT'.

    12. Line reconciliation: updates order_packed_quantity, reduces allocated_stock_quantity,

        and transitions fulfilment_status to PACKING_COMPLETE if fully packed.

    """

    from packing.models import Packet

    from finished_stock.models import FinishedStockMovement

    from sales.models import SalesOrderLine



    try:

        packet = Packet.objects.select_for_update().get(pk=packet_id)

    except Packet.DoesNotExist:

        raise ValidationError(f"Packet #{packet_id} does not exist.")



    # Invariant checks:

    # 1. Packet status

    if packet.status != "AVAILABLE":

        raise ValidationError(

            f"Packet {packet.packet_number} is in status '{packet.status}'. Only AVAILABLE packets can be packed."

        )



    # 2. Allocation type (cannot already be ORDER)

    if packet.allocation_type != "STOCK":

        if packet.allocation_type == "ORDER":

            raise ValidationError(

                f"Packet {packet.packet_number} has already been packed for an order (allocation_type is 'ORDER')."

            )

        raise ValidationError(

            f"Cannot pack packet with allocation_type '{packet.allocation_type}'. Only 'STOCK' packets can be packed."

        )



    # 3. Reservation status

    if packet.reservation_status != "RESERVED":

        raise ValidationError(

            f"Packet {packet.packet_number} is '{packet.reservation_status}'. Only RESERVED packets can be packed."

        )



    # Determine and lock destination SalesOrderLine

    target_line_id = sales_order_line_id if sales_order_line_id is not None else packet.sales_order_line_id

    if not target_line_id:

        raise ValidationError(f"Packet {packet.packet_number} is not assigned to any Sales Order Line.")



    try:

        line = SalesOrderLine.objects.select_for_update().get(pk=target_line_id)

    except SalesOrderLine.DoesNotExist:

        raise ValidationError(f"SalesOrderLine #{target_line_id} does not exist.")



    # 4. Destination line assignment

    if packet.sales_order_line_id != line.id:

        raise ValidationError(

            f"Packet {packet.packet_number} is reserved for SalesOrderLine #{packet.sales_order_line_id}, "

            f"not destination SalesOrderLine #{line.id}."

        )



    # 5. Product compatibility

    if packet.product.id != line.product.id:

        raise ValidationError(

            f"Product mismatch: Packet is for {packet.product.sr_number}, but Order Line requires {line.product.sr_number}."

        )



    # 6. Destination order and line eligibility

    if line.sales_order.status in ["CANCELLED", "DELIVERED"]:

        raise ValidationError(

            f"Cannot pack stock for Sales Order #{line.sales_order.id} with status '{line.sales_order.status}'."

        )



    if line.fulfilment_status in ["FULFILLED", "CANCELLED"]:

        raise ValidationError(

            f"Cannot pack stock for Sales Order Line #{line.id} with fulfilment status '{line.fulfilment_status}'."

        )



    # 7. Quantity bounds validation

    if quantity is not None:

        if quantity <= 0:

            raise ValidationError("Packed quantity must be strictly greater than zero.")

        if quantity > packet.units_in_packet:

            raise ValidationError(

                f"Cannot pack {quantity} units. Reserved packet only contains {packet.units_in_packet} units."

            )

        pack_qty = quantity

    else:

        pack_qty = packet.units_in_packet



    # 8. Outstanding order requirement check

    target_qty = line.effective_fulfilment_target

    already_packed = line.order_packed_quantity

    remaining_needed = max(0, target_qty - already_packed)



    if pack_qty > remaining_needed:

        raise ValidationError(

            f"Cannot pack {pack_qty} units. Order line requires only {remaining_needed} more packed units "

            f"(Target: {target_qty}, already packed: {already_packed})."

        )



    # 9. Handle partial vs full packing

    if pack_qty < packet.units_in_packet:

        retained_source, packet_to_pack = split_packet_service(

            source_packet_id=packet.id,

            split_quantity=pack_qty,

            user=user,

            reason=reason or f"Partial packing for Order Line #{line.id}"

        )

    else:

        retained_source = None

        packet_to_pack = packet



    # 10. Transition packet_to_pack to ORDER

    packet_to_pack.allocation_type = "ORDER"

    packet_to_pack.reservation_status = "RESERVED"

    packet_to_pack.sales_order_line = line

    packet_to_pack.save(update_fields=[

        "allocation_type",

        "reservation_status",

        "sales_order_line"

    ])



    # 11. Synchronize FinishedStockPacket

    stock_entry = sync_packet_to_finished_stock(packet_to_pack)

    packet_to_pack.stock_entry = stock_entry



    # 12. Record audit movement: STOCK_OUT

    FinishedStockMovement.objects.create(

        product=packet_to_pack.product,

        packet=packet_to_pack,

        created_by=user,

        movement_type="STOCK_OUT",

        quantity=packet_to_pack.units_in_packet,

        reference_id=line.id,

        remarks=reason or f"Physically packed {packet_to_pack.units_in_packet} units from reserved stock for Sales Order Line #{line.id}"

    )



    # 13. Update SalesOrderLine fulfilment status if fully packed

    line.refresh_from_db()

    if line.order_packed_quantity >= target_qty and target_qty > 0:

        if line.fulfilment_status not in ["PARTIALLY_DISPATCHED", "FULFILLED"]:

            line.fulfilment_status = "PACKING_COMPLETE"

            line.save(update_fields=["fulfilment_status"])



    packet_to_pack.retained_source = retained_source

    return packet_to_pack

