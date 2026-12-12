from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from packing.models import Packet
from sales.models import SalesOrderLine
from finished_stock.models import FinishedStockPacket, FinishedStockMovement
from packing.services import split_packet_service, sync_packet_to_finished_stock


@transaction.atomic
def allocate_stock_packet_to_order_service(
    *,
    packet_id,
    sales_order_line_id,
    quantity=None,
    user=None,
    reason="",
    target_allocation_type="STOCK"
):
    """
    Allocates an unreserved finished-stock packet (full or partial) to a destination Sales Order Line.
    
    Invariants enforced:
    1. Packet must be in status 'AVAILABLE' and reservation_status 'UNRESERVED'.
    2. Product compatibility: packet.product must match destination line.product.
    3. Destination requirement: allocation quantity cannot exceed remaining uncommitted requirement
       (target - order_packed_quantity - existing allocated_stock_quantity).
    4. Partial allocation: uses split_packet_service to atomically conserve quantities.
    5. State after allocation:
       - Packet.status = AVAILABLE
       - Packet.allocation_type = STOCK (or target_allocation_type)
       - Packet.reservation_status = RESERVED
       - Packet.sales_order_line = destination SalesOrderLine
       - FinishedStockPacket.status = RESERVED
    6. Audit: creates exactly one FinishedStockMovement of type 'ALLOCATED_TO_ORDER'.
    7. Provenance: preserves original originating_sales_order_line, originating_job_card,
       originating_batch, and parent_packet lineage.
    8. Isolation: does not modify order_packed_quantity, does not trigger dispatch,
       and does not create any production requests or job cards.
    """
    try:
        packet = Packet.objects.select_for_update().get(pk=packet_id)
    except Packet.DoesNotExist:
        raise ValidationError(f"Packet #{packet_id} does not exist.")

    try:
        line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)
    except SalesOrderLine.DoesNotExist:
        raise ValidationError(f"SalesOrderLine #{sales_order_line_id} does not exist.")

    # Destination Sales Order & Line eligibility checks
    if line.sales_order.status in ["CANCELLED", "DELIVERED"]:
        raise ValidationError(
            f"Cannot allocate stock to Sales Order #{line.sales_order.id} with status '{line.sales_order.status}'."
        )

    if line.fulfilment_status in ["FULFILLED", "CANCELLED"]:
        raise ValidationError(
            f"Cannot allocate stock to Sales Order Line #{line.id} with fulfilment status '{line.fulfilment_status}'."
        )

    # 1. Status checks
    if packet.status != "AVAILABLE":
        raise ValidationError(
            f"Packet {packet.packet_number} is in status '{packet.status}'. Only AVAILABLE packets can be allocated."
        )

    if packet.reservation_status != "UNRESERVED":
        raise ValidationError(
            f"Packet {packet.packet_number} is already '{packet.reservation_status}'. Cannot allocate."
        )

    # 2. Product compatibility
    if packet.product.id != line.product.id:
        raise ValidationError(
            f"Product mismatch: Packet is for {packet.product.sr_number}, but Order Line requires {line.product.sr_number}."
        )

    # 3. Quantity validation
    if quantity is not None:
        if quantity <= 0:
            raise ValidationError("Allocation quantity must be greater than zero.")
        if quantity > packet.units_in_packet:
            raise ValidationError(
                f"Cannot allocate {quantity} units. Packet only contains {packet.units_in_packet} units."
            )
        alloc_qty = quantity
    else:
        alloc_qty = packet.units_in_packet

    # 4. Remaining requirement check against destination line
    target_qty = line.effective_fulfilment_target
    existing_packed = line.order_packed_quantity
    existing_allocated = line.allocated_stock_quantity
    committed = existing_packed + existing_allocated
    remaining_needed = max(0, target_qty - committed)

    if alloc_qty > remaining_needed:
        raise ValidationError(
            f"Cannot allocate {alloc_qty} units. Order line requires only {remaining_needed} more units "
            f"(Target: {target_qty}, already packed: {existing_packed}, already allocated: {existing_allocated})."
        )

    # 5. Handle partial allocation via split service
    if alloc_qty < packet.units_in_packet:
        retained_source, target_packet = split_packet_service(
            source_packet_id=packet.id,
            split_quantity=alloc_qty,
            user=user,
            reason=reason or f"Partial allocation to Order Line #{line.id}"
        )
    else:
        target_packet = packet
        retained_source = None

    # 6. Preserve immutable original manufacturing provenance
    if not target_packet.originating_sales_order_line:
        if target_packet.sales_order_line:
            target_packet.originating_sales_order_line = target_packet.sales_order_line
        elif target_packet.inspection and target_packet.inspection.sales_order_line:
            target_packet.originating_sales_order_line = target_packet.inspection.sales_order_line

    if not target_packet.originating_job_card and target_packet.inspection:
        target_packet.originating_job_card = getattr(target_packet.inspection, "job_card", None)

    if not target_packet.originating_batch and target_packet.inspection:
        target_packet.originating_batch = getattr(target_packet.inspection, "batch", None)

    # 7. Apply allocation state
    target_packet.status = "AVAILABLE"
    target_packet.allocation_type = target_allocation_type
    target_packet.reservation_status = "RESERVED"
    target_packet.sales_order_line = line
    target_packet.save(update_fields=[
        "status",
        "allocation_type",
        "reservation_status",
        "sales_order_line",
        "originating_sales_order_line",
        "originating_job_card",
        "originating_batch",
    ])

    # 8. Synchronize FinishedStockPacket
    stock_entry = sync_packet_to_finished_stock(target_packet)
    target_packet.stock_entry = stock_entry

    # 9. Log exactly one FinishedStockMovement
    FinishedStockMovement.objects.create(
        product=target_packet.product,
        packet=target_packet,
        created_by=user,
        movement_type="ALLOCATED_TO_ORDER",
        quantity=target_packet.units_in_packet,
        reference_id=line.id,
        remarks=reason or f"Allocated {target_packet.units_in_packet} units of packet {target_packet.packet_number} to Sales Order Line #{line.id}"
    )

    target_packet.retained_source = retained_source
    return target_packet




from packing.services import pack_reserved_stock_packet_service


from product_master.models import Product
from production.models import Production, ProductionRequest, ProductionBatch
from packing.models import Inspection, ScrapLog
from packing.services import create_packet_service, resolve_inspection_rejection
from finished_stock.models import StockReworkOperation


@transaction.atomic
def create_stock_rework_operation_service(
    *,
    packet_id,
    input_quantity,
    target_product_id=None,
    destination_sales_order_line_id=None,
    reason="",
    remarks="",
    user=None,
):
    """
    Creates a StockReworkOperation from an eligible finished stock packet.
    Supports full and partial packet rework via split_packet_service.
    Invariants:
    - Packet must be AVAILABLE, UNRESERVED, and allocation_type 'STOCK'.
    - FinishedStockPacket must be IN_STOCK.
    - Input quantity must be positive and <= packet.units_in_packet.
    - If partial: remainder retains original provenance and remains AVAILABLE/UNRESERVED (IN_STOCK).
    - Source rework portion transitions to UNDER_REWORK.
    - Creates rework ProductionRequest, Production Job Card (is_rework=True), Batch and Stages.
    - Creates exactly one FinishedStockMovement of type 'SENT_TO_REWORK'.
    - Does NOT consume source stock at creation.
    - Does NOT modify existing sales order requirements or dispatch status.
    """
    try:
        packet = Packet.objects.select_for_update().get(pk=packet_id)
    except Packet.DoesNotExist:
        raise ValidationError(f"Packet #{packet_id} does not exist.")

    # 1. Eligibility validation
    if packet.status != "AVAILABLE":
        raise ValidationError(
            f"Packet {packet.packet_number} is in status '{packet.status}'. Only AVAILABLE packets can enter rework."
        )

    if packet.reservation_status != "UNRESERVED":
        raise ValidationError(
            f"Packet {packet.packet_number} is '{packet.reservation_status}'. Only UNRESERVED packets can enter rework."
        )

    if packet.allocation_type != "STOCK":
        raise ValidationError(
            f"Packet {packet.packet_number} has allocation_type '{packet.allocation_type}'. Only 'STOCK' packets can enter rework."
        )

    stock_entry = getattr(packet, "stock_entry", None)
    if stock_entry is None:
        stock_entry = sync_packet_to_finished_stock(packet)

    if stock_entry.status != "IN_STOCK":
        raise ValidationError(
            f"Finished stock entry for packet {packet.packet_number} is in status '{stock_entry.status}'. Only 'IN_STOCK' items can enter rework."
        )

    # Check not already under rework
    if packet.rework_operations.filter(status__in=["INITIATED", "IN_PROGRESS", "REINSPECTION_PENDING"]).exists():
        raise ValidationError(
            f"Packet {packet.packet_number} is already associated with an active rework operation."
        )

    # 2. Quantity validation
    if input_quantity is None or input_quantity <= 0:
        raise ValidationError("Rework input quantity must be strictly greater than zero.")

    if input_quantity > packet.units_in_packet:
        raise ValidationError(
            f"Cannot rework {input_quantity} units. Packet only contains {packet.units_in_packet} units."
        )

    # 3. Product resolution
    if target_product_id:
        try:
            target_product = Product.objects.get(pk=target_product_id)
        except Product.DoesNotExist:
            raise ValidationError(f"Target Product #{target_product_id} does not exist.")
    else:
        target_product = packet.product

    # 4. Optional destination SalesOrderLine validation
    destination_line = None
    if destination_sales_order_line_id:
        try:
            destination_line = SalesOrderLine.objects.select_for_update().get(pk=destination_sales_order_line_id)
        except SalesOrderLine.DoesNotExist:
            raise ValidationError(f"Destination SalesOrderLine #{destination_sales_order_line_id} does not exist.")

        if destination_line.product_id != target_product.id:
            raise ValidationError(
                f"Product mismatch: Destination order line requires {destination_line.product.sr_number}, "
                f"but rework target product is {target_product.sr_number}."
            )

        if destination_line.sales_order.status in ["CANCELLED", "DELIVERED"]:
            raise ValidationError(
                f"Cannot assign rework to Sales Order #{destination_line.sales_order.id} with status '{destination_line.sales_order.status}'."
            )

        if destination_line.fulfilment_status in ["FULFILLED", "CANCELLED"]:
            raise ValidationError(
                f"Cannot assign rework to Sales Order Line #{destination_line.id} with status '{destination_line.fulfilment_status}'."
            )

    # 5. Handle partial vs full rework
    if input_quantity < packet.units_in_packet:
        retained_remainder, rework_packet = split_packet_service(
            source_packet_id=packet.id,
            split_quantity=input_quantity,
            user=user,
            reason=reason or "Partial split for rework",
        )
    else:
        retained_remainder = None
        rework_packet = packet

    # 6. Lock rework portion into UNDER_REWORK
    rework_packet.reservation_status = "UNDER_REWORK"
    rework_packet.save(update_fields=["reservation_status"])
    rework_packet.stock_entry = sync_packet_to_finished_stock(rework_packet)

    # 7. Create rework production hierarchy
    # Creator fallback
    creator = user
    if creator is None or not creator.is_authenticated:
        from users.models import User
        creator = User.objects.filter(is_superuser=True).first() or User.objects.first()

    pr = ProductionRequest.objects.create(
        source_type="REWORK",
        product=target_product,
        requested_quantity=input_quantity,
        sales_order_line=None,
        status="IN_PROGRESS",
    )

    job_card = Production.objects.create(
        production_request=pr,
        product=target_product,
        planned_quantity=input_quantity,
        status="IN_PROGRESS",
        is_rework=True,
        created_by=creator,
        remarks=reason or f"Rework Job Card for source packet {rework_packet.packet_number}",
    )

    batch = ProductionBatch.objects.create(
        production=job_card,
        planned_quantity=input_quantity,
        status="IN_PROGRESS",
    )

    # 8. Create StockReworkOperation
    rework_op = StockReworkOperation.objects.create(
        source_packet=rework_packet,
        input_quantity=input_quantity,
        target_product=target_product,
        destination_sales_order_line=destination_line,
        rework_job_card=job_card,
        status="INITIATED",
        reason=reason,
        remarks=remarks,
        created_by=user if (user and user.is_authenticated) else None,
    )

    # 9. Record audit movement: SENT_TO_REWORK
    FinishedStockMovement.objects.create(
        product=target_product,
        packet=rework_packet,
        created_by=user if (user and user.is_authenticated) else None,
        movement_type="SENT_TO_REWORK",
        quantity=input_quantity,
        reference_id=rework_op.id,
        remarks=reason or f"Sent to rework operation {rework_op.rework_number}",
    )

    rework_op.retained_remainder = retained_remainder
    return rework_op


@transaction.atomic
def record_rework_process_loss_service(
    *,
    rework_operation_id,
    loss_quantity,
    reason="",
    weight_kg=None,
    user=None,
):
    """
    Records process loss for a rework operation before QC inspection.
    Invariants:
    - Operation must be in INITIATED or IN_PROGRESS status.
    - Reinspection must not yet be created.
    - 0 <= loss_quantity <= input_quantity.
    - Output quantity = input_quantity - loss_quantity.
    - Updates batch.actual_quantity = output_quantity for Step 2 inspection compatibility.
    - Creates ScrapLog for process loss (with inspection=None).
    """
    try:
        rework_op = StockReworkOperation.objects.select_for_update().get(pk=rework_operation_id)
    except StockReworkOperation.DoesNotExist:
        raise ValidationError(f"StockReworkOperation #{rework_operation_id} does not exist.")

    if rework_op.status != "INITIATED":
        raise ValidationError(
            f"Cannot record process loss for rework operation {rework_op.rework_number} with status '{rework_op.status}'."
        )

    if rework_op.reinspection is not None:
        raise ValidationError(
            f"Cannot record process loss: QC reinspection has already been created for {rework_op.rework_number}."
        )

    if loss_quantity is None or loss_quantity < 0:
        raise ValidationError("Process loss quantity cannot be negative.")

    if loss_quantity > rework_op.input_quantity:
        raise ValidationError(
            f"Process loss ({loss_quantity}) cannot exceed rework input quantity ({rework_op.input_quantity})."
        )

    if weight_kg is not None and weight_kg < 0:
        raise ValidationError("Physical weight in kg cannot be negative.")

    output_quantity = rework_op.input_quantity - loss_quantity

    rework_op.loss_quantity = loss_quantity
    rework_op.output_quantity = output_quantity
    rework_op.status = "REINSPECTION_PENDING"
    rework_op.save(update_fields=["loss_quantity", "output_quantity", "status"])

    # Update ProductionBatch actual_quantity (Step 2 inspection requirement)
    job_card = rework_op.rework_job_card
    batch = job_card.batches.first() if job_card else None
    if batch:
        batch.actual_quantity = output_quantity
        batch.save(update_fields=["actual_quantity"])

    # Create ScrapLog for process loss if loss > 0
    if loss_quantity > 0:
        ScrapLog.objects.create(
            inspection=None,
            batch=batch,
            production_request=job_card.production_request if job_card else None,
            job_card=job_card,
            product=rework_op.target_product,
            product_code_snapshot=rework_op.target_product.sr_number,
            job_card_number_snapshot=job_card.job_card_number if job_card else "",
            batch_number_snapshot=batch.batch_number if batch else "",
            quantity=loss_quantity,
            unit_of_measurement=getattr(rework_op.target_product, "base_unit", "GROSS") or "GROSS",
            weight_kg=weight_kg,
            reason=reason or f"Process loss during rework {rework_op.rework_number}",
            logged_by=user if (user and user.is_authenticated) else None,
        )

    return rework_op


@transaction.atomic
def complete_rework_qc_and_generate_stock_service(
    *,
    rework_operation_id,
    accepted_quantity,
    rejected_quantity,
    inspection_remarks="",
    units_per_packet=None,
    user=None,
):
    """
    Submits QC inspection for rework output, resolves any rejections to SCRAP,
    generates accepted output finished stock packets with preserved provenance,
    and atomically consumes the source rework packet.
    Invariants:
    - Operation must not be COMPLETED or CANCELLED.
    - Process-loss accounting must be complete (batch.actual_quantity must be set).
    - accepted_quantity + rejected_quantity == output_quantity.
    - input_quantity == loss_quantity + accepted_quantity + rejected_quantity.
    - QC rejections resolved to SCRAP only via resolve_inspection_rejection().
    - Accepted output creates new packets preserving original provenance and rework lineage.
    - Output packets are allocation_type 'STOCK' (not ORDER, not dispatched).
    - Source FinishedStockPacket transitions to CONSUMED only upon full successful completion.
    - Source Packet.status is NEVER set to DISPATCHED.
    - Creates exactly one FinishedStockMovement of type 'REWORK_CONSUMED'.
    """
    try:
        rework_op = StockReworkOperation.objects.select_for_update().get(pk=rework_operation_id)
    except StockReworkOperation.DoesNotExist:
        raise ValidationError(f"StockReworkOperation #{rework_operation_id} does not exist.")

    if rework_op.status != "REINSPECTION_PENDING":
        if rework_op.status == "INITIATED":
            raise ValidationError(
                f"Cannot complete QC for rework operation {rework_op.rework_number}: "
                f"Process-loss accounting must be completed before inspection is permitted."
            )
        raise ValidationError(
            f"Cannot complete QC for rework operation {rework_op.rework_number} with status '{rework_op.status}'."
        )

    job_card = rework_op.rework_job_card
    batch = job_card.batches.first() if job_card else None
    if not batch:
        raise ValidationError(f"Rework operation {rework_op.rework_number} has no associated batch.")

    if batch.actual_quantity is None:
        raise ValidationError(
            "Process-loss accounting must be completed before inspection is permitted for rework batch (actual_quantity is not set)."
        )

    if accepted_quantity is None or accepted_quantity < 0:
        raise ValidationError("QC accepted quantity cannot be negative.")

    if rejected_quantity is None or rejected_quantity < 0:
        raise ValidationError("QC rejected quantity cannot be negative.")

    qc_total = accepted_quantity + rejected_quantity
    if qc_total != rework_op.output_quantity:
        raise ValidationError(
            f"Sum of accepted ({accepted_quantity}) and rejected ({rejected_quantity}) units ({qc_total}) "
            f"must equal actual output submitted for QC ({rework_op.output_quantity})."
        )

    # Invariant conservation check: input == loss + accepted + rejected
    total_accounted = rework_op.loss_quantity + accepted_quantity + rejected_quantity
    if total_accounted != rework_op.input_quantity:
        raise ValidationError(
            f"Quantity conservation violation: input ({rework_op.input_quantity}) != "
            f"loss ({rework_op.loss_quantity}) + accepted ({accepted_quantity}) + rejected ({rejected_quantity})."
        )

    # 1. Create rework Inspection
    inspection = Inspection(
        batch=batch,
        accepted_quantity=accepted_quantity,
        rejected_quantity=rejected_quantity,
        is_reinspection=True,
        inspected_by=user if (user and user.is_authenticated) else None,
        remarks=inspection_remarks or f"Rework QC inspection for {rework_op.rework_number}",
        status="COMPLETED",
    )
    inspection.full_clean()
    inspection.save()

    rework_op.reinspection = inspection

    # 2. Resolve QC rejections to SCRAP only (Phase 3B rule)
    if rejected_quantity > 0:
        resolve_inspection_rejection(
            inspection_id=inspection.id,
            action="SCRAP",
            quantity=rejected_quantity,
            reason=f"QC rejection during rework {rework_op.rework_number}",
            user=user if (user and user.is_authenticated) else None,
        )

    # 3. Generate accepted output packets
    source_packet = rework_op.source_packet
    dest_line = rework_op.destination_sales_order_line

    if accepted_quantity > 0:
        target_product = rework_op.target_product
        upp = units_per_packet or target_product.default_units_per_packet or accepted_quantity
        if upp <= 0:
            upp = accepted_quantity

        rem = accepted_quantity
        # Preserve destination context: if destination_sales_order_line was provided,
        # assign it as destination context with reservation_status='RESERVED', allocation_type='STOCK'.
        # This keeps it in allocated_stock_quantity without marking it as order_packed_quantity or fulfilled!
        alloc_type = "STOCK"
        res_status = "RESERVED" if dest_line else "UNRESERVED"
        line_dest = dest_line if dest_line else None

        while rem > 0:
            pkt_qty = min(rem, upp)
            create_packet_service(
                inspection=inspection,
                units_in_packet=pkt_qty,
                allocation_type=alloc_type,
                sales_order_line=line_dest,
                reservation_status=res_status,
                originating_sales_order_line=source_packet.originating_sales_order_line,
                originating_job_card=source_packet.originating_job_card,
                originating_batch=source_packet.originating_batch,
                quality_grade="FIRST_QUALITY",
                is_partial_packet=(pkt_qty < upp),
                remarks=f"Reworked output from {rework_op.rework_number}",
            )
            rem -= pkt_qty

    # 4. Source stock consumption:
    # Only now, after all output packets and scrap entries succeed, consume the source FinishedStockPacket.
    FinishedStockPacket.objects.filter(packet_id=source_packet.id).update(status="CONSUMED")

    # Source Packet.status is PRESERVED (NEVER set to DISPATCHED)
    # Record audit movement: REWORK_CONSUMED
    FinishedStockMovement.objects.create(
        product=rework_op.target_product,
        packet=source_packet,
        created_by=user if (user and user.is_authenticated) else None,
        movement_type="REWORK_CONSUMED",
        quantity=rework_op.input_quantity,
        reference_id=rework_op.id,
        remarks=f"Source packet consumed by completed rework {rework_op.rework_number}",
    )

    # 5. Transition operation, batch, and job card status
    rework_op.status = "COMPLETED"
    rework_op.save(update_fields=["status", "reinspection"])

    batch.status = "COMPLETED"
    batch.save(update_fields=["status"])

    job_card.status = "PRODUCTION_COMPLETE"
    job_card.save(update_fields=["status"])

    return rework_op


@transaction.atomic
def cancel_stock_rework_operation_service(
    *,
    rework_operation_id,
    reason="",
    user=None,
):
    """
    Cancels an eligible rework operation before any shop-floor execution,
    process loss, or QC inspection has occurred.
    Invariants:
    - Operation must be in INITIATED status.
    - Process loss must be zero.
    - Output quantity must be zero.
    - No reinspection or QC results.
    - No batch stages completed or in progress.
    - Restores source stock portion to UNRESERVED and IN_STOCK.
    - Records FinishedStockMovement of type 'REWORK_CANCELLED'.
    - Preserves operation audit record (does not delete).
    """
    try:
        rework_op = StockReworkOperation.objects.select_for_update().get(pk=rework_operation_id)
    except StockReworkOperation.DoesNotExist:
        raise ValidationError(f"StockReworkOperation #{rework_operation_id} does not exist.")

    if rework_op.status != "INITIATED":
        raise ValidationError(
            f"Cannot cancel rework operation {rework_op.rework_number} with status '{rework_op.status}'. "
            f"Only INITIATED rework operations can be cancelled."
        )

    if rework_op.loss_quantity > 0:
        raise ValidationError(
            f"Cannot cancel rework operation {rework_op.rework_number}: Process loss ({rework_op.loss_quantity}) has already been recorded."
        )

    if rework_op.reinspection is not None:
        raise ValidationError(
            f"Cannot cancel rework operation {rework_op.rework_number}: QC reinspection already exists."
        )

    # Check batch stage execution
    job_card = rework_op.rework_job_card
    batch = job_card.batches.first() if job_card else None
    if batch:
        executed_stages = batch.stages.filter(status__in=["IN_PROGRESS", "COMPLETED"]).count()
        if executed_stages > 0:
            raise ValidationError(
                f"Cannot cancel rework operation {rework_op.rework_number}: {executed_stages} batch stage(s) have already started or completed."
            )

    # 1. Release source packet reservation
    source_packet = rework_op.source_packet
    source_packet.reservation_status = "UNRESERVED"
    source_packet.save(update_fields=["reservation_status"])
    sync_packet_to_finished_stock(source_packet)

    # 2. Cancel operation, job card, and batch
    rework_op.status = "CANCELLED"
    rework_op.remarks = f"{rework_op.remarks}\nCancelled: {reason}".strip()
    rework_op.save(update_fields=["status", "remarks"])

    if job_card:
        job_card.status = "CANCELLED"
        job_card.save(update_fields=["status"])

    if batch:
        batch.status = "CANCELLED"
        batch.save(update_fields=["status"])

    # 3. Log audit movement: REWORK_CANCELLED
    FinishedStockMovement.objects.create(
        product=rework_op.target_product,
        packet=source_packet,
        created_by=user if (user and user.is_authenticated) else None,
        movement_type="REWORK_CANCELLED",
        quantity=rework_op.input_quantity,
        reference_id=rework_op.id,
        remarks=reason or f"Rework cancelled for {rework_op.rework_number}",
    )

    return rework_op


def get_rework_lineage_service(rework_operation_id):
    """
    Returns complete manufacturing provenance and rework lineage for a rework operation.
    """
    try:
        rework_op = StockReworkOperation.objects.select_related(
            "source_packet",
            "target_product",
            "destination_sales_order_line",
            "rework_job_card",
            "reinspection",
            "created_by",
        ).get(pk=rework_operation_id)
    except StockReworkOperation.DoesNotExist:
        raise ValidationError(f"StockReworkOperation #{rework_operation_id} does not exist.")

    source_packet = rework_op.source_packet
    batch = rework_op.rework_job_card.batches.first() if rework_op.rework_job_card else None

    # Generated output packets
    output_packets = []
    if rework_op.reinspection:
        for p in rework_op.reinspection.packets.all():
            output_packets.append({
                "id": p.id,
                "packet_number": p.packet_number,
                "units_in_packet": p.units_in_packet,
                "status": p.status,
                "allocation_type": p.allocation_type,
                "reservation_status": p.reservation_status,
                "originating_sales_order_line_id": p.originating_sales_order_line_id,
                "originating_job_card_id": p.originating_job_card_id,
                "originating_batch_id": p.originating_batch_id,
            })

    # Scrap logs
    scrap_logs = []
    if batch:
        for s in batch.scrap_logs.all():
            scrap_logs.append({
                "id": s.id,
                "scrap_number": s.scrap_number,
                "quantity": s.quantity,
                "weight_kg": str(s.weight_kg) if s.weight_kg is not None else None,
                "reason": s.reason,
                "inspection_id": s.inspection_id,
            })

    # Finished stock movements
    movements = []
    for m in FinishedStockMovement.objects.filter(reference_id=rework_op.id):
        movements.append({
            "id": m.id,
            "movement_type": m.movement_type,
            "quantity": m.quantity,
            "packet_id": m.packet_id,
            "remarks": m.remarks,
            "date": str(m.date),
        })

    return {
        "rework_operation": {
            "id": rework_op.id,
            "rework_number": rework_op.rework_number,
            "status": rework_op.status,
            "input_quantity": rework_op.input_quantity,
            "loss_quantity": rework_op.loss_quantity,
            "output_quantity": rework_op.output_quantity,
            "reason": rework_op.reason,
            "target_product_id": rework_op.target_product_id,
            "target_product_name": rework_op.target_product.product_name,
            "destination_sales_order_line_id": rework_op.destination_sales_order_line_id,
        },
        "source_packet": {
            "id": source_packet.id,
            "packet_number": source_packet.packet_number,
            "units_in_packet": source_packet.units_in_packet,
            "status": source_packet.status,
            "reservation_status": source_packet.reservation_status,
            "originating_sales_order_line_id": source_packet.originating_sales_order_line_id,
            "originating_job_card_id": source_packet.originating_job_card_id,
            "originating_batch_id": source_packet.originating_batch_id,
            "finished_stock_status": getattr(source_packet.stock_entry, "status", None),
        },
        "rework_job_card": {
            "id": rework_op.rework_job_card_id,
            "job_card_number": rework_op.rework_job_card.job_card_number if rework_op.rework_job_card else None,
            "is_rework": rework_op.rework_job_card.is_rework if rework_op.rework_job_card else None,
            "status": rework_op.rework_job_card.status if rework_op.rework_job_card else None,
            "batch_id": batch.id if batch else None,
            "batch_number": batch.batch_number if batch else None,
            "batch_actual_quantity": batch.actual_quantity if batch else None,
        },
        "reinspection": {
            "id": rework_op.reinspection_id,
            "accepted_quantity": rework_op.reinspection.accepted_quantity if rework_op.reinspection else None,
            "rejected_quantity": rework_op.reinspection.rejected_quantity if rework_op.reinspection else None,
            "is_reinspection": rework_op.reinspection.is_reinspection if rework_op.reinspection else None,
        } if rework_op.reinspection else None,
        "output_packets": output_packets,
        "scrap_logs": scrap_logs,
        "movements": movements,
    }
