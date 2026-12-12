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


def generate_invoice_for_dispatch_service(dispatch_id, remarks=""):
    """
    Generates a SalesInvoice from a Dispatch record.
    Enforces:
    - Dispatch must be in DISPATCHED or DELIVERED status (PREPARED is strictly blocked).
    - Invoices are derived from actual DispatchItem quantities.
    - Prevents double-invoicing: only items with uninvoiced_quantity > 0 are billed.
    - If all items already billed, raises ValidationError.
    """
    from django.db import transaction
    from django.core.exceptions import ValidationError
    from django.utils import timezone
    from dispatch.models import Dispatch
    from invoicing.models import SalesInvoice, SalesInvoiceItem

    with transaction.atomic():
        dispatch = Dispatch.objects.select_for_update().get(pk=dispatch_id)

        if not dispatch.is_eligible_for_invoice:
            raise ValidationError(
                f"Cannot generate invoice for dispatch in '{dispatch.status}' status. "
                f"Goods must be DISPATCHED before an invoice can be generated."
            )

        items_to_invoice = []
        for item in dispatch.items.select_related("sales_order_line", "sales_order_line__product").all():
            uninvoiced = item.uninvoiced_quantity
            if uninvoiced > 0:
                items_to_invoice.append((item, uninvoiced))

        if not items_to_invoice:
            raise ValidationError(
                f"Dispatch {dispatch.dispatch_number} has already been fully invoiced. "
                f"Zero uninvoiced quantities remain."
            )

        existing_count = SalesInvoice.objects.filter(dispatch=dispatch).count() + 1
        invoice_number = f"INV-{dispatch.dispatch_number}-{existing_count:02d}"

        invoice = SalesInvoice.objects.create(
            invoice_number=invoice_number,
            customer=dispatch.sales_order.customer,
            sales_order=dispatch.sales_order,
            dispatch=dispatch,
            invoice_date=timezone.localdate(),
            remarks=remarks,
        )

        total_amount = 0
        for item, qty in items_to_invoice:
            rate = item.sales_order_line.unit_price
            amount = qty * rate
            total_amount += amount
            SalesInvoiceItem.objects.create(
                invoice=invoice,
                dispatch_item=item,
                sales_order_line=item.sales_order_line,
                product=item.sales_order_line.product,
                quantity=qty,
                rate=rate,
                amount=amount,
            )

        invoice.total_amount = total_amount
        invoice.save(update_fields=["total_amount"])
        return invoice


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