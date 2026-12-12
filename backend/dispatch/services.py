from django.db.models import Sum


def validate_dispatch(sales_line, dispatch_quantity):

    # --------------------------------------------------
    # Rule 1 — Quantity must be positive
    # --------------------------------------------------

    if dispatch_quantity <= 0:
        raise Exception(
            "Dispatch quantity must be greater than zero."
        )

    # --------------------------------------------------
    # Rule 2 — Order status check
    # --------------------------------------------------

    order = sales_line.sales_order

    if order.status in ["CANCELLED", "CLOSED"]:
        raise Exception(
            "Cannot dispatch for cancelled or closed orders."
        )

    # --------------------------------------------------
    # Rule 3 — Remaining order quantity
    # --------------------------------------------------

    target_order_qty = sales_line.effective_fulfilment_target
    remaining_order_qty = (
        target_order_qty
        - sales_line.fulfilled_quantity
    )

    if dispatch_quantity > remaining_order_qty:
        raise Exception(
            f"Dispatch exceeds remaining order quantity "
            f"({remaining_order_qty})."
        )

    # --------------------------------------------------
    # Rule 4 — Available eligible packed quantity
    # Enforces:
    # - Packet status is AVAILABLE
    # - Quality grade is FIRST_QUALITY (SECONDS cannot be dispatched for standard orders)
    # - Allocation type is ORDER
    # - Packet belongs to this exact Sales Order Line
    # - Packet has not already been assigned to an existing dispatch
    # --------------------------------------------------
    from packing.models import Packet

    available_units = (
        Packet.objects.filter(
            sales_order_line=sales_line,
            status="AVAILABLE",
            allocation_type="ORDER",
            quality_grade="FIRST_QUALITY",
            dispatch_entries__isnull=True
        )
        .aggregate(
            total=Sum("units_in_packet")
        )
        .get("total")
        or 0
    )

    if dispatch_quantity > available_units:
        raise Exception(
            f"Not enough eligible packed stock available for this order line. "
            f"Available first-quality units: {available_units}"
        )


def generate_invoice_for_dispatch_service(dispatch_id, remarks="", user=None, ip_address=None):
    """
    Generates an invoice draft (for manual entry into Tally) from a Dispatch.
    Kept for existing callers; the logic lives in invoicing.services:
    - Dispatch must be DISPATCHED or DELIVERED (PREPARED is blocked).
    - Quantities come from actual uninvoiced dispatched quantities.
    - Rate and GST come from the Sales Order line.
    - Raises django.core.exceptions.ValidationError when nothing is left to invoice.
    """
    from invoicing.services import generate_invoice_draft_for_dispatch

    return generate_invoice_draft_for_dispatch(
        dispatch_id,
        user=user,
        remarks=remarks,
        ip_address=ip_address,
    )


def confirm_delivery_service(dispatch_id, delivered_date=None, delivery_proof_ref="", notes=""):
    """
    Records customer receipt confirmation for a dispatched shipment.
    Does NOT modify or duplicate existing invoices.
    """
    from django.db import transaction
    from django.core.exceptions import ValidationError
    from django.utils import timezone
    from dispatch.models import Dispatch

    with transaction.atomic():
        dispatch = Dispatch.objects.select_for_update().get(pk=dispatch_id)
        if dispatch.status == "PREPARED":
            raise ValidationError("Cannot mark delivery for a dispatch that has not yet been DISPATCHED.")

        dispatch.status = "DELIVERED"
        dispatch.delivered_date = delivered_date or timezone.localdate()
        if delivery_proof_ref:
            dispatch.delivery_proof_ref = delivery_proof_ref
        if notes:
            dispatch.delivery_notes = notes
        dispatch.save()
        return dispatch