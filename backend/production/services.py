from datetime import date

from rest_framework.exceptions import ValidationError


def validate_production(
    sales_line,
    production_quantity,
    production_date=None,
    batch_number=None,
):

    # --------------------------------------------------
    # Rule 1 — Quantity must be positive
    # --------------------------------------------------

    if production_quantity <= 0:

        raise ValidationError(
            "Production quantity must be greater than zero."
        )

    # --------------------------------------------------
    # Rule 2 — Order status validation
    # --------------------------------------------------

    order = sales_line.sales_order

    if order.status in ["CANCELLED", "CLOSED"]:

        raise ValidationError(
            "Cannot produce for cancelled or closed orders."
        )

    if order.status not in ["CONFIRMED", "IN_PROGRESS", "PARTIAL"]:

        raise ValidationError(
            "Order must be confirmed before production."
        )

    # --------------------------------------------------
    # Rule 3 — Remaining order quantity
    # --------------------------------------------------

    remaining_order_qty = (
        sales_line.quantity
        - sales_line.produced_quantity
    )

    if production_quantity > remaining_order_qty:

        raise ValidationError(
            f"Production exceeds remaining order quantity "
            f"({remaining_order_qty})."
        )

    # --------------------------------------------------
    # Rule 4 — Future date protection
    # --------------------------------------------------

    if production_date:

        if production_date > date.today():

            raise ValidationError(
                "Production date cannot be in the future."
            )
        

from production.models import (
    JobCardMaterial,
)

from recipes.models import (
    Recipe,
)

def create_job_card_materials(
    production
):

    product = production.product

    development_sample = (
        product.development_sample
    )

    recipe = getattr(
        development_sample,
        "recipe",
        None
    )

    if not recipe:
        return

    for item in recipe.items.all():

        JobCardMaterial.objects.create(

            production=production,

            raw_material=
                item.raw_material,

            required_quantity=
                item.quantity,

            unit=item.unit
        )

from django.db import transaction
from django.utils import timezone


@transaction.atomic
def create_shortage_recovery_job_card_service(
    *,
    sales_order_line_id,
    user,
    planned_quantity=None,
    parent_job_card_id=None,
    remarks="",
):
    """
    Phase 3D — Creates a linked shortage-recovery Job Card for outstanding unproduced quantity:
    - Validates that the sales order line is confirmed and not cancelled or closed.
    - Strictly rejects if shortage has already been formally waived.
    - Strictly rejects if active production batches remain in progress (unless production was closed).
    - Evaluates genuine outstanding_unproduced_quantity (accounting for accepted, in-flight, and existing shortage JCs).
    - Prevents duplicate shortage-recovery Job Cards.
    - Bounds-checks requested planned_quantity <= outstanding_unproduced_quantity.
    - Links Job Card to original SalesOrderLine, ProductionRequest, and parent Job Card.
    - Sets is_shortage_recovery=True.
    - Generates default materials/recipe.
    - Updates order line fulfilment status (transitions back to in-flight production).
    """
    from sales.models import SalesOrderLine
    from production.models import Production, ProductionRequest

    line = SalesOrderLine.objects.select_for_update().get(pk=sales_order_line_id)
    order = line.sales_order

    if order.status in ["CANCELLED", "CLOSED"]:
        raise ValidationError(f"Cannot create shortage recovery for {order.status.lower()} orders.")

    if line.has_valid_shortage_waiver:
        raise ValidationError(
            f"Cannot create shortage recovery Job Card: Shortage for Sales Order Line {line} "
            f"was already formally waived (agreed target: {line.effective_fulfilment_target})."
        )

    if line.has_pending_production:
        raise ValidationError(
            "Cannot schedule shortage recovery while active production batches remain in progress. "
            "Wait for batches to finish or explicitly close production."
        )

    outstanding_qty = line.outstanding_unproduced_quantity
    if outstanding_qty <= 0:
        raise ValidationError(
            f"Sales Order Line {line} has no outstanding unproduced shortage (outstanding: {outstanding_qty}). "
            f"Existing production or active shortage recovery already accounts for the required target."
        )

    if planned_quantity is None:
        planned_quantity = outstanding_qty
    else:
        try:
            planned_quantity = int(planned_quantity)
        except (ValueError, TypeError):
            raise ValidationError("Planned quantity must be a valid positive integer.")

    if planned_quantity <= 0:
        raise ValidationError("Shortage recovery planned quantity must be greater than zero.")

    if planned_quantity > outstanding_qty:
        raise ValidationError(
            f"Requested shortage recovery quantity ({planned_quantity}) cannot exceed "
            f"outstanding unproduced shortage ({outstanding_qty})."
        )

    # Resolve parent Job Card
    parent_jc = None
    if parent_job_card_id:
        try:
            parent_jc = Production.objects.get(pk=parent_job_card_id)
            if parent_jc.production_request.sales_order_line_id != line.id:
                raise ValidationError("Specified parent Job Card does not belong to this Sales Order Line.")
        except Production.DoesNotExist:
            raise ValidationError(f"Parent Job Card {parent_job_card_id} not found.")
    else:
        parent_jc = (
            Production.objects
            .filter(production_request__sales_order_line=line)
            .order_by("-id")
            .first()
        )

    # Resolve or link to existing ProductionRequest
    pr = (
        ProductionRequest.objects
        .filter(sales_order_line=line)
        .order_by("id")
        .first()
    )
    if not pr:
        pr = ProductionRequest.objects.create(
            sales_order_line=line,
            product=line.product,
            source_type="SALES_ORDER",
            requested_quantity=line.effective_fulfilment_target,
            status="IN_PROGRESS",
            remarks="Auto-created ProductionRequest for shortage recovery",
        )

    recovery_remarks = (
        remarks
        or f"Shortage recovery for {order.order_number} line {line.sr_number or line.id}"
        + (f" (Parent: {parent_jc.job_card_number})" if parent_jc else "")
    )

    job_card = Production.objects.create(
        production_request=pr,
        product=line.product,
        planned_quantity=planned_quantity,
        is_shortage_recovery=True,
        parent_job_card=parent_jc,
        status="READY",
        created_by=user,
        remarks=recovery_remarks,
    )

    create_job_card_materials(job_card)

    from sales.services import evaluate_sales_order_line_reconciliation
    evaluate_sales_order_line_reconciliation(line)
    line.sales_order.update_status_based_on_fulfillment()

    return job_card
