"""
Opening, updating and resolving alerts. Callers describe the current
condition; these functions keep exactly one OPEN alert per condition.
"""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Alert, AlertEvent


def _fmt(value):
    value = Decimal(value)
    text = format(value.normalize(), "f")
    return text


@transaction.atomic
def raise_alert(*, kind, key, title, message="", severity="WARNING", link="", data=None, note="", **targets):
    """Open the alert for `key`, or update the open one. Returns (alert, created)."""
    alert = Alert.objects.select_for_update().filter(key=key, status=Alert.STATUS_OPEN).first()
    created = alert is None
    if created:
        try:
            with transaction.atomic():
                alert = Alert.objects.create(
                    kind=kind, key=key, title=title, message=message, severity=severity,
                    link=link, data=data or {}, **targets,
                )
        except IntegrityError:  # opened concurrently
            alert = Alert.objects.select_for_update().get(key=key, status=Alert.STATUS_OPEN)
            created = False
        else:
            AlertEvent.objects.create(alert=alert, text=f"Opened: {message}" + (f" — {note}" if note else ""))
            return alert, True

    changed = (alert.title, alert.message, alert.severity) != (title, message, severity)
    alert.title, alert.message, alert.severity, alert.link = title, message, severity, link
    alert.data = data or {}
    alert.save()
    if note or changed:
        AlertEvent.objects.create(alert=alert, text=(note + ". " if note else "") + message)
    return alert, False


@transaction.atomic
def resolve_alert(key, *, resolution, user=None):
    alert = Alert.objects.select_for_update().filter(key=key, status=Alert.STATUS_OPEN).first()
    if alert is None:
        return None
    alert.status = Alert.STATUS_RESOLVED
    alert.resolved_at = timezone.now()
    alert.resolved_by = user if getattr(user, "is_authenticated", False) else None
    alert.resolution = resolution
    alert.save()
    AlertEvent.objects.create(alert=alert, text=f"Resolved: {resolution}")
    return alert


def note_alert(key, text):
    alert = Alert.objects.filter(key=key, status=Alert.STATUS_OPEN).first()
    if alert is not None:
        AlertEvent.objects.create(alert=alert, text=text)
    return alert


# ---------------------------------------------------------------------
# Low stock (raw material below its minimum stock)
# ---------------------------------------------------------------------

def low_stock_key(raw_material):
    return f"LOW_STOCK:raw_material:{raw_material.pk}"


def evaluate_low_stock(raw_material, *, inward=False, master_change=False, note="", user=None):
    """
    Open/update the alert while total available stock <= minimum stock.
    Resolve it only when a stock inward (or a master change such as a lower
    minimum or deactivation) leaves the material above its minimum.
    """
    from inventory.stock import raw_material_stock

    key = low_stock_key(raw_material)
    unit = raw_material.base_unit
    available = raw_material_stock(raw_material)
    minimum = Decimal(raw_material.minimum_quantity or 0)
    moq = Decimal(raw_material.reorder_quantity or 0)

    if raw_material.is_active and available <= minimum:
        out = available <= 0
        shortfall = minimum - available
        title = (
            f"{raw_material.material_name} ({raw_material.material_code}) is out of stock"
            if out else
            f"{raw_material.material_name} ({raw_material.material_code}) is below minimum stock"
        )
        # Open job cards still waiting for this material.
        from production.materials import shortage_map
        demand = sum((need for need, _c, _s in shortage_map(raw_material).values()), Decimal("0"))
        # Enough to cover job cards and get back to the minimum, never below MOQ.
        needed = demand + minimum - available
        suggested = max(needed, moq) if needed > 0 else moq
        message = (
            f"Available {_fmt(available)} {unit}; minimum stock {_fmt(minimum)} {unit}"
            + (f"; short of minimum by {_fmt(shortfall)} {unit}" if shortfall > 0 else "")
            + (f"; open job cards still need {_fmt(demand)} {unit}" if demand > 0 else "")
            + (f". Suggested order: {_fmt(suggested)} {unit}" if suggested > 0 else "")
            + (f" (MOQ {_fmt(moq)} {unit})." if moq > 0 else ".")
        )
        return raise_alert(
            kind=Alert.KIND_LOW_STOCK,
            key=key,
            title=title,
            message=message,
            severity="CRITICAL" if out else "WARNING",
            link=f"/raw-materials/{raw_material.pk}",
            data={"available": str(available), "minimum": str(minimum), "moq": str(moq), "unit": unit,
                  "job_card_demand": str(demand), "suggested_order": str(suggested)},
            note=note,
            raw_material=raw_material,
        )[0]

    if inward or master_change:
        if not raw_material.is_active:
            reason = "Raw material deactivated"
        else:
            reason = f"Stock is {_fmt(available)} {unit}, above the minimum of {_fmt(minimum)} {unit}"
        return resolve_alert(key, resolution=(f"{note}. " if note else "") + reason, user=user)
    return None
