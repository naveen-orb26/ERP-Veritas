"""
Goods receipt (GRN) lifecycle: DRAFT -> APPROVED -> CANCELLED.

Approval is the stock inward: each line is converted to the raw material's
base unit and added to the store through the stock engine (matching the
material source code and warehouse), the purchase order's received and
pending quantities and status are updated, and low-stock alerts for those
materials are re-evaluated (an inward above minimum resolves them).
Cancelling an approved GRN reverses all of that, and is refused if the
received stock has already been used.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from inventory.stock import move_stock
from raw_materials.units import convert

from .models import GRN

RECEIVABLE_PO_STATUSES = {"APPROVED", "PARTIALLY_RECEIVED"}


def line_base_quantity(line):
    """The line's received quantity in the raw material's stock unit."""
    material = line.material_source.raw_material
    return convert(line.received_quantity, line.received_unit or material.base_unit, material.base_unit, material)


def _po_line_for(purchase_order, grn_line):
    return purchase_order.lines.select_for_update().filter(material_source=grn_line.material_source).first()


def _refresh_po_status(purchase_order):
    lines = list(purchase_order.lines.all())
    any_received = any(line.received_quantity > 0 for line in lines)
    all_received = bool(lines) and all(line.pending_quantity <= 0 for line in lines)
    if all_received:
        purchase_order.status = "RECEIVED"
    elif any_received:
        purchase_order.status = "PARTIALLY_RECEIVED"
    else:
        purchase_order.status = "APPROVED"
    purchase_order.save(update_fields=["status", "updated_at"])


def _po_quantity(po_line, grn_line):
    """GRN quantity expressed in the PO line's unit."""
    material = grn_line.material_source.raw_material
    po_unit = po_line.unit or material.base_unit
    return convert(grn_line.received_quantity, grn_line.received_unit or material.base_unit, po_unit, material)


@transaction.atomic
def approve_grn(grn, user):
    grn = GRN.objects.select_for_update().get(pk=grn.pk)
    if grn.status != "DRAFT":
        raise ValidationError("Only draft GRNs can be approved.")
    lines = list(grn.lines.select_related("material_source__raw_material", "warehouse"))
    if not lines:
        raise ValidationError("A GRN needs at least one line before approval.")

    po = grn.purchase_order
    if po is not None:
        po = type(po).objects.select_for_update().get(pk=po.pk)
        if po.status not in RECEIVABLE_PO_STATUSES:
            raise ValidationError(f"Purchase order {po.po_number} is {po.status}; goods cannot be received against it.")
        for line in lines:
            po_line = _po_line_for(po, line)
            if po_line is None:
                raise ValidationError(f"{line.material_source.sm_code} is not on purchase order {po.po_number}.")
            quantity = _po_quantity(po_line, line)
            if quantity > po_line.pending_quantity:
                raise ValidationError(
                    f"{line.material_source.sm_code}: receiving {quantity.normalize()} {po_line.unit} but only "
                    f"{Decimal(po_line.pending_quantity).normalize()} is still pending on {po.po_number}."
                )
            po_line.received_quantity = Decimal(po_line.received_quantity) + quantity
            po_line.pending_quantity = max(Decimal("0"), Decimal(po_line.ordered_quantity) - po_line.received_quantity)
            po_line.save()

    for line in lines:
        move_stock(
            warehouse=line.warehouse,
            material_source=line.material_source,
            movement_type="PURCHASE_IN",
            quantity=line_base_quantity(line),
            user=user,
            reference_type="GRN",
            reference_id=grn.id,
            remarks=f"GRN {grn.grn_number}",
        )

    if po is not None:
        _refresh_po_status(po)

    grn.status = "APPROVED"
    grn.save(update_fields=["status", "updated_at"])
    return grn


@transaction.atomic
def cancel_grn(grn, user):
    grn = GRN.objects.select_for_update().get(pk=grn.pk)
    if grn.status == "DRAFT":
        grn.status = "CANCELLED"
        grn.save(update_fields=["status", "updated_at"])
        return grn
    if grn.status != "APPROVED":
        raise ValidationError("This GRN is already cancelled.")

    lines = list(grn.lines.select_related("material_source__raw_material", "warehouse"))
    for line in lines:
        # Refused with a clear message if the stock was already used.
        move_stock(
            warehouse=line.warehouse,
            material_source=line.material_source,
            movement_type="GRN_REVERSAL",
            quantity=line_base_quantity(line),
            user=user,
            reference_type="GRN_REVERSAL",
            reference_id=grn.id,
            remarks=f"GRN {grn.grn_number} cancelled",
        )

    po = grn.purchase_order
    if po is not None:
        po = type(po).objects.select_for_update().get(pk=po.pk)
        for line in lines:
            po_line = _po_line_for(po, line)
            if po_line is None:
                continue
            quantity = _po_quantity(po_line, line)
            po_line.received_quantity = max(Decimal("0"), Decimal(po_line.received_quantity) - quantity)
            po_line.pending_quantity = max(Decimal("0"), Decimal(po_line.ordered_quantity) - po_line.received_quantity)
            po_line.save()
        if po.status not in {"CANCELLED", "CLOSED"}:
            _refresh_po_status(po)

    grn.status = "CANCELLED"
    grn.save(update_fields=["status", "updated_at"])
    return grn


# Kept for any old import paths; both now go through the stock engine.
def apply_grn_inventory(grn, user=None):
    return approve_grn(grn, user)


def reverse_grn_inventory(grn, user=None):
    return cancel_grn(grn, user)
