"""
Raw-material stock engine: the only code that changes store quantities.

Every movement locks the inventory row (warehouse + material source),
changes RawMaterialInventory and writes one immutable StockLedger entry in
the same transaction, then re-evaluates the material's low-stock alert.
Quantities are always in the raw material's base unit; callers convert
first (raw_materials.units.convert).

Invariant (checked by `manage.py check_stock_integrity`):
    inventory.current_quantity == sum(ledger IN) - sum(ledger OUT)
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from raw_materials.models import RawMaterialInventory
from raw_materials.units import STOCK_PLACES

from .models import StockLedger

INWARD_TYPES = {"OPENING", "PURCHASE_IN", "MANUAL_RECEIPT", "ADJUSTMENT_IN", "PRODUCTION_RETURN"}
OUTWARD_TYPES = {"GRN_REVERSAL", "PRODUCTION_CONSUMPTION", "MANUAL_ISSUE", "ADJUSTMENT_OUT", "SCRAP", "SAMPLE_USAGE"}


def _qty(value):
    quantity = Decimal(str(value)).quantize(STOCK_PLACES, rounding=ROUND_HALF_UP)
    if quantity <= 0:
        raise ValidationError("Quantity must be greater than zero.")
    return quantity


def _check_location(warehouse, material_source):
    if not warehouse.is_active:
        raise ValidationError(f"Warehouse {warehouse.warehouse_code} is inactive.")
    if warehouse.warehouse_type != "RAW_MATERIAL":
        raise ValidationError(f"Warehouse {warehouse.warehouse_code} is not a raw material store.")
    if material_source is None:
        raise ValidationError("A material source is required for raw material stock.")


def _locked_row(warehouse, material_source):
    row, _ = RawMaterialInventory.objects.select_for_update().get_or_create(
        warehouse=warehouse,
        material_source=material_source,
        defaults={"current_quantity": Decimal("0"), "reserved_quantity": Decimal("0")},
    )
    return row


@transaction.atomic
def move_stock(
    *,
    warehouse,
    material_source,
    movement_type,
    quantity,
    user,
    reference_type="",
    reference_id=None,
    remarks="",
):
    """Apply one movement. Direction follows from the movement type."""
    if movement_type in INWARD_TYPES:
        direction = "IN"
    elif movement_type in OUTWARD_TYPES:
        direction = "OUT"
    else:
        raise ValidationError(f"Unknown stock movement type '{movement_type}'.")

    quantity = _qty(quantity)
    _check_location(warehouse, material_source)
    row = _locked_row(warehouse, material_source)
    unit = material_source.raw_material.base_unit

    if direction == "OUT":
        available = Decimal(row.current_quantity) - Decimal(row.reserved_quantity)
        if quantity > available:
            raise ValidationError(
                f"Not enough stock of {material_source.sm_code} in {warehouse.warehouse_code}: "
                f"{available.normalize()} {unit} available, {quantity.normalize()} {unit} requested."
            )
        row.current_quantity = Decimal(row.current_quantity) - quantity
    else:
        row.current_quantity = Decimal(row.current_quantity) + quantity

    row.last_movement_at = timezone.now()
    row.full_clean()
    row.save()

    entry = StockLedger.objects.create(
        warehouse=warehouse,
        material_source=material_source,
        movement_type=movement_type,
        direction=direction,
        quantity=quantity,
        reference_type=reference_type,
        reference_id=reference_id,
        remarks=remarks,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )

    from alerts.services import evaluate_low_stock
    from production.materials import evaluate_shortages

    note = f"{entry.get_movement_type_display()} {format(quantity.normalize(), 'f')} {unit}" + (
        f" ({remarks})" if remarks else ""
    )
    material = material_source.raw_material
    evaluate_low_stock(material, inward=direction == "IN", note=note, user=user)
    # Job card issue/return re-evaluates shortages itself once its own
    # issued quantity is updated; doing it here would flash a false alert.
    if reference_type != "JOB_CARD":
        evaluate_shortages(material, inward=direction == "IN", note=note if direction == "IN" else "", user=user)
    return entry


def raw_material_stock(raw_material):
    """Total available stock of a raw material across all stores and vendors."""
    rows = RawMaterialInventory.objects.filter(material_source__raw_material=raw_material)
    total = Decimal("0")
    for row in rows:
        total += Decimal(row.current_quantity) - Decimal(row.reserved_quantity)
    return total


def stock_lots(raw_material):
    """
    Rows holding stock of a raw material, oldest first (FIFO suggestion
    order: the row whose stock arrived earliest by its first inward entry).
    """
    rows = list(
        RawMaterialInventory.objects.select_related("warehouse", "material_source", "material_source__vendor")
        .filter(material_source__raw_material=raw_material, current_quantity__gt=0)
    )
    first_in = {}
    for row in rows:
        entry = (
            StockLedger.objects.filter(warehouse=row.warehouse, material_source=row.material_source, direction="IN")
            .order_by("movement_date", "id")
            .values_list("movement_date", flat=True)
            .first()
        )
        first_in[row.pk] = entry or row.created_at
    rows.sort(key=lambda r: (first_in[r.pk], r.pk))
    return [row for row in rows if Decimal(row.current_quantity) - Decimal(row.reserved_quantity) > 0]
