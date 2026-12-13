"""
Job card materials: scaling, store issue/return and shortages.

* Lines are copied from the product's recipe when the job card is created
  (recipe_quantity = required_quantity, in the recipe unit).
* The operator changes ONE material by +/- quantity or +/- percent; every
  line is scaled by the same factor, keeping the recipe proportions.
* "From store" = required quantity converted to the raw material's stock
  unit. issued_quantity is kept in the stock unit.
* Issue takes stock out through the stock engine (FIFO suggestion, editable
  split across vendors/stores); return puts it back to the lot it came from.
* Shortage: active job cards are served from available stock oldest job
  card first; a line whose outstanding quantity is not covered gets a
  MATERIAL_SHORTAGE alert, which closes when an inward covers it (or the
  line no longer needs stock).
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum

from inventory.models import StockLedger
from inventory.stock import move_stock, raw_material_stock, stock_lots
from raw_materials.models import MaterialSource
from raw_materials.units import STOCK_PLACES, convert

from .models import JobCardMaterial, Production

ACTIVE_STATUSES = {"DRAFT", "READY", "IN_PROGRESS"}
ZERO = Decimal("0")


def _q(value):
    return Decimal(value).quantize(STOCK_PLACES, rounding=ROUND_HALF_UP)


def _fmt(value):
    return format(Decimal(value).normalize(), "f")


def stock_unit(line):
    return line.raw_material.base_unit


def required_in_stock_unit(line):
    """Raises ValidationError when the unit cannot be converted."""
    return convert(line.required_quantity, line.unit or stock_unit(line), stock_unit(line), line.raw_material)


def outstanding(line):
    """Quantity still to be issued, in the stock unit (never negative)."""
    try:
        return max(ZERO, required_in_stock_unit(line) - Decimal(line.issued_quantity))
    except ValidationError:
        return ZERO


def _active_lines(raw_material):
    return (
        JobCardMaterial.objects.select_related("production", "raw_material")
        .filter(raw_material=raw_material, production__status__in=ACTIVE_STATUSES)
        .order_by("production__created_at", "production_id", "id")
    )


def shortage_map(raw_material):
    """
    {line_id: (outstanding, covered, short)} for every active line of the
    material, serving available stock to the oldest job card first.
    """
    remaining = raw_material_stock(raw_material)
    result = {}
    for line in _active_lines(raw_material):
        need = outstanding(line)
        covered = min(need, max(remaining, ZERO))
        remaining -= need
        result[line.id] = (need, covered, need - covered)
    return result


def _shortage_key(line):
    return f"MATERIAL_SHORTAGE:job_card_material:{line.pk}"


def evaluate_shortages(raw_material, *, inward=False, note="", user=None):
    """Open/update/resolve the shortage alert of every line of this material."""
    from alerts.models import Alert
    from alerts.services import raise_alert, resolve_alert

    unit = raw_material.base_unit
    shorts = shortage_map(raw_material)
    for line in _active_lines(raw_material):
        need, covered, short = shorts.get(line.id, (ZERO, ZERO, ZERO))
        key = _shortage_key(line)
        job = line.production
        if short > 0:
            raise_alert(
                kind=Alert.KIND_MATERIAL_SHORTAGE,
                key=key,
                title=f"{job.job_card_number}: short of {raw_material.material_name} by {_fmt(short)} {unit}",
                message=(
                    f"Still to issue {_fmt(need)} {unit}; store can cover {_fmt(covered)} {unit} "
                    f"after earlier job cards. Reorder: MOQ {_fmt(raw_material.reorder_quantity or 0)} {unit}."
                ),
                severity="CRITICAL" if covered <= 0 else "WARNING",
                link=f"/production/job-cards/{job.pk}",
                data={"outstanding": str(need), "covered": str(covered), "short": str(short), "unit": unit},
                note=note,
                raw_material=raw_material,
                job_card_material=line,
            )
        elif need <= 0:
            resolve_alert(key, resolution=(f"{note}. " if note else "") + "Nothing left to issue for this line.", user=user)
        elif inward:
            resolve_alert(key, resolution=(f"{note}. " if note else "") + "Store stock now covers this line.", user=user)

    # Lines of job cards that are no longer active need no stock.
    stale = Alert.objects.filter(
        kind=Alert.KIND_MATERIAL_SHORTAGE, status=Alert.STATUS_OPEN, raw_material=raw_material
    ).exclude(job_card_material__production__status__in=ACTIVE_STATUSES)
    for alert in stale:
        resolve_alert(alert.key, resolution="Job card is no longer active.", user=user)


# ---------------------------------------------------------------------
# Read model for the job card screen
# ---------------------------------------------------------------------

def material_rows(job_card):
    rows = []
    cache = {}
    for line in job_card.materials.select_related("raw_material").order_by("id"):
        material = line.raw_material
        if material.pk not in cache:
            cache[material.pk] = (shortage_map(material), raw_material_stock(material))
        shorts, available = cache[material.pk]
        error = ""
        try:
            from_store = required_in_stock_unit(line)
        except ValidationError as exc:
            from_store, error = None, " ".join(exc.messages)
        need, covered, short = shorts.get(line.id, (outstanding(line), ZERO, ZERO))
        recipe = Decimal(line.recipe_quantity) if line.recipe_quantity is not None else None
        rows.append({
            "id": line.id,
            "raw_material": material.pk,
            "material_code": material.material_code,
            "material_name": material.material_name,
            "unit": line.unit or material.base_unit,
            "stock_unit": material.base_unit,
            "recipe_quantity": str(recipe) if recipe is not None else None,
            "required_quantity": str(line.required_quantity),
            "change_from_recipe_percent": (
                str(((Decimal(line.required_quantity) / recipe - 1) * 100).quantize(Decimal("0.01")))
                if recipe else None
            ),
            "from_store": str(from_store) if from_store is not None else None,
            "issued_quantity": str(line.issued_quantity),
            "to_issue": str(need),
            "available_in_store": str(available),
            "covered": str(covered),
            "short": str(short),
            "minimum_stock": str(material.minimum_quantity),
            "moq": str(material.reorder_quantity),
            "unit_error": error,
        })
    return rows


# ---------------------------------------------------------------------
# Scaling
# ---------------------------------------------------------------------

def _require_active(job_card):
    if job_card.status not in ACTIVE_STATUSES:
        raise ValidationError(f"Job card {job_card.job_card_number} is {job_card.status}; its materials are closed.")


def scale_factor(anchor, *, mode, value):
    current = Decimal(anchor.required_quantity)
    if current <= 0:
        raise ValidationError("The chosen material has no quantity to scale from.")
    value = Decimal(str(value))
    if mode == "quantity":
        new = current + value
    elif mode == "percent":
        new = current * (Decimal("1") + value / Decimal("100"))
    else:
        raise ValidationError("Mode must be 'quantity' or 'percent'.")
    if new <= 0:
        raise ValidationError(
            f"{anchor.raw_material.material_name} would become {_fmt(_q(new))} {anchor.unit}; it must stay above zero."
        )
    return new / current


@transaction.atomic
def scale_materials(job_card, *, anchor_id, mode, value, user, preview=False):
    """
    Change one material by +/- quantity (in its own unit) or +/- percent and
    scale every line by the same factor. With preview=True nothing is saved.
    """
    job_card = Production.objects.select_for_update().get(pk=job_card.pk)
    _require_active(job_card)
    lines = list(job_card.materials.select_for_update().select_related("raw_material").order_by("id"))
    anchor = next((line for line in lines if line.id == int(anchor_id)), None)
    if anchor is None:
        raise ValidationError("That material is not on this job card.")
    factor = scale_factor(anchor, mode=mode, value=value)

    changes = []
    for line in lines:
        new_required = _q(Decimal(line.required_quantity) * factor)
        if new_required <= 0:
            raise ValidationError(f"{line.raw_material.material_name} would round to zero; use a smaller change.")
        try:
            new_from_store = convert(new_required, line.unit or stock_unit(line), stock_unit(line), line.raw_material)
        except ValidationError as exc:
            raise ValidationError(f"{line.raw_material.material_name}: {' '.join(exc.messages)}")
        if new_from_store < Decimal(line.issued_quantity):
            raise ValidationError(
                f"{line.raw_material.material_name}: {_fmt(line.issued_quantity)} {stock_unit(line)} is already "
                f"issued, more than the new {_fmt(new_from_store)} {stock_unit(line)}. Return the excess to store first."
            )
        changes.append((line, Decimal(line.required_quantity), new_required, new_from_store))

    result = {
        "factor": str(factor.quantize(Decimal("0.000001"))),
        "percent": str(((factor - 1) * 100).quantize(Decimal("0.01"))),
        "lines": [
            {"id": line.id, "material_name": line.raw_material.material_name, "unit": line.unit,
             "stock_unit": stock_unit(line), "from": str(old), "to": str(new), "from_store": str(store)}
            for line, old, new, store in changes
        ],
    }
    if preview:
        transaction.set_rollback(True)
        return result

    for line, _old, new, _store in changes:
        line.required_quantity = new
        line.save(update_fields=["required_quantity"])

    from activity_log.utils import log_activity

    described = f"{'+' if Decimal(str(value)) >= 0 else ''}{_fmt(value)}{'%' if mode == 'percent' else ' ' + (anchor.unit or '')}"
    log_activity(
        user=user, action="UPDATE", module="JobCard", reference_id=job_card.pk,
        description=(
            f"Job card {job_card.job_card_number}: materials scaled by {result['percent']}% "
            f"({anchor.raw_material.material_name} {described}). "
            + "; ".join(f"{line.raw_material.material_name} {_fmt(old)} → {_fmt(new)} {line.unit}" for line, old, new, _ in changes)
        ),
    )
    for material in {line.raw_material for line in lines}:
        evaluate_shortages(material, note=f"{job_card.job_card_number} materials scaled", user=user)
        _refresh_low_stock(material, inward=False, user=user)
    return result


def _refresh_low_stock(material, *, inward, user):
    """The stock engine evaluated low stock before issued_quantity changed;
    refresh it so the job card demand in the message is current."""
    from alerts.services import evaluate_low_stock

    evaluate_low_stock(material, inward=inward, user=user)


# ---------------------------------------------------------------------
# Issue and return
# ---------------------------------------------------------------------

def issue_suggestion(job_card):
    """Per line: what is left to issue and a FIFO split across stock lots."""
    suggestion = []
    for line in job_card.materials.select_related("raw_material").order_by("id"):
        need = outstanding(line)
        lots = []
        left = need
        for row in stock_lots(line.raw_material):
            available = Decimal(row.current_quantity) - Decimal(row.reserved_quantity)
            take = min(left, available) if left > 0 else ZERO
            left -= take
            lots.append({
                "warehouse": row.warehouse_id,
                "warehouse_code": row.warehouse.warehouse_code,
                "material_source": row.material_source_id,
                "sm_code": row.material_source.sm_code,
                "vendor_name": row.material_source.vendor.vendor_name,
                "available": str(available),
                "suggested": str(take),
            })
        suggestion.append({
            "id": line.id,
            "material_name": line.raw_material.material_name,
            "stock_unit": stock_unit(line),
            "to_issue": str(need),
            "uncovered": str(max(ZERO, left)),
            "lots": lots,
        })
    return suggestion


def _issued_by_lot(job_card, line):
    """Net quantity issued to this job card per (warehouse, source) of the line's material."""
    entries = (
        StockLedger.objects.filter(
            reference_type="JOB_CARD", reference_id=job_card.pk,
            material_source__raw_material=line.raw_material,
        )
        .values("warehouse_id", "material_source_id")
        .annotate(
            out=Sum("quantity", filter=Q(direction="OUT")),
            back=Sum("quantity", filter=Q(direction="IN")),
        )
    )
    return {
        (row["warehouse_id"], row["material_source_id"]): (row["out"] or ZERO) - (row["back"] or ZERO)
        for row in entries
    }


@transaction.atomic
def issue_materials(job_card, *, lines, user):
    """
    lines: [{"job_card_material": id, "allocations": [{"warehouse": id,
    "material_source": id, "quantity": "1.5"}]}]   (quantities in stock unit)
    """
    from inventory.models import Warehouse

    job_card = Production.objects.select_for_update().get(pk=job_card.pk)
    _require_active(job_card)
    if not lines:
        raise ValidationError("Nothing to issue.")
    touched = set()
    summary = []
    for item in lines:
        line = (
            JobCardMaterial.objects.select_for_update().select_related("raw_material")
            .filter(pk=item.get("job_card_material"), production=job_card).first()
        )
        if line is None:
            raise ValidationError("A material is not on this job card.")
        required_in_stock_unit(line)  # unit must convert before issuing
        allocations = [a for a in item.get("allocations") or [] if Decimal(str(a.get("quantity") or 0)) > 0]
        total = sum((_q(Decimal(str(a["quantity"]))) for a in allocations), ZERO)
        if total <= 0:
            continue
        need = outstanding(line)
        if total > need:
            raise ValidationError(
                f"{line.raw_material.material_name}: issuing {_fmt(total)} {stock_unit(line)} but only "
                f"{_fmt(need)} {stock_unit(line)} is left to issue. Scale the job card first if more is needed."
            )
        for allocation in allocations:
            source = MaterialSource.objects.filter(pk=allocation.get("material_source")).select_related("raw_material").first()
            warehouse = Warehouse.objects.filter(pk=allocation.get("warehouse")).first()
            if source is None or warehouse is None:
                raise ValidationError("Choose the store and material source for every quantity.")
            if source.raw_material_id != line.raw_material_id:
                raise ValidationError(f"{source.sm_code} is not {line.raw_material.material_name}.")
            move_stock(
                warehouse=warehouse, material_source=source, movement_type="PRODUCTION_CONSUMPTION",
                quantity=allocation["quantity"], user=user, reference_type="JOB_CARD",
                reference_id=job_card.pk, remarks=f"Issued to {job_card.job_card_number}",
            )
        line.issued_quantity = Decimal(line.issued_quantity) + total
        line.save(update_fields=["issued_quantity"])
        touched.add(line.raw_material)
        summary.append(f"{line.raw_material.material_name} {_fmt(total)} {stock_unit(line)}")
    if not summary:
        raise ValidationError("Enter a quantity to issue.")

    from activity_log.utils import log_activity

    log_activity(user=user, action="UPDATE", module="JobCard", reference_id=job_card.pk,
                 description=f"Job card {job_card.job_card_number}: issued from store: " + "; ".join(summary) + ".")
    for material in touched:
        evaluate_shortages(material, note=f"Issued to {job_card.job_card_number}", user=user)
        _refresh_low_stock(material, inward=False, user=user)
    return summary


@transaction.atomic
def return_materials(job_card, *, lines, user):
    """
    lines: [{"job_card_material": id, "warehouse": id, "material_source": id,
    "quantity": "0.5"}] — back to a lot this job card was issued from.
    """
    from inventory.models import Warehouse

    job_card = Production.objects.select_for_update().get(pk=job_card.pk)
    if not lines:
        raise ValidationError("Nothing to return.")
    touched = set()
    summary = []
    for item in lines:
        quantity = _q(Decimal(str(item.get("quantity") or 0)))
        if quantity <= 0:
            continue
        line = (
            JobCardMaterial.objects.select_for_update().select_related("raw_material")
            .filter(pk=item.get("job_card_material"), production=job_card).first()
        )
        if line is None:
            raise ValidationError("A material is not on this job card.")
        if quantity > Decimal(line.issued_quantity):
            raise ValidationError(
                f"{line.raw_material.material_name}: only {_fmt(line.issued_quantity)} {stock_unit(line)} was issued."
            )
        lot = (int(item.get("warehouse") or 0), int(item.get("material_source") or 0))
        from_lot = _issued_by_lot(job_card, line).get(lot, ZERO)
        if quantity > from_lot:
            raise ValidationError(
                f"{line.raw_material.material_name}: {_fmt(from_lot)} {stock_unit(line)} was issued from that "
                "store and source; return it to where it came from."
            )
        move_stock(
            warehouse=Warehouse.objects.get(pk=lot[0]), material_source=MaterialSource.objects.get(pk=lot[1]),
            movement_type="PRODUCTION_RETURN", quantity=quantity, user=user, reference_type="JOB_CARD",
            reference_id=job_card.pk, remarks=f"Returned from {job_card.job_card_number}",
        )
        line.issued_quantity = Decimal(line.issued_quantity) - quantity
        line.save(update_fields=["issued_quantity"])
        touched.add(line.raw_material)
        summary.append(f"{line.raw_material.material_name} {_fmt(quantity)} {stock_unit(line)}")
    if not summary:
        raise ValidationError("Enter a quantity to return.")

    from activity_log.utils import log_activity

    log_activity(user=user, action="UPDATE", module="JobCard", reference_id=job_card.pk,
                 description=f"Job card {job_card.job_card_number}: returned to store: " + "; ".join(summary) + ".")
    for material in touched:
        evaluate_shortages(material, inward=True, note=f"Returned from {job_card.job_card_number}", user=user)
        _refresh_low_stock(material, inward=True, user=user)
    return summary


def issued_lots(job_card):
    """For the return form: where each line's issued stock came from."""
    result = []
    for line in job_card.materials.select_related("raw_material").order_by("id"):
        for (warehouse_id, source_id), qty in _issued_by_lot(job_card, line).items():
            if qty > 0:
                source = MaterialSource.objects.select_related("vendor").get(pk=source_id)
                from inventory.models import Warehouse
                result.append({
                    "job_card_material": line.id, "material_name": line.raw_material.material_name,
                    "stock_unit": stock_unit(line), "warehouse": warehouse_id,
                    "warehouse_code": Warehouse.objects.get(pk=warehouse_id).warehouse_code,
                    "material_source": source_id, "sm_code": source.sm_code, "quantity": str(qty),
                })
    return result
