"""
Board/admin analytics (P2-C). Every number is derived from transactional
records; nothing is stored or mocked here.

Definitions (kept in one place so the screen and tests agree):

* Orders booked     sales order lines of orders that are not DRAFT or
                    CANCELLED, by order date. Value = line_total (before GST).
* Dispatched units  dispatch items of dispatches that left the factory
                    (DISPATCHED / DELIVERED), by dispatch date.
* Invoiced value    invoice drafts by draft date, taxable value (before GST).
* Inspection        accepted / rejected quantities by inspection date.
                    Rejection rate = rejected / (accepted + rejected).
* Open backlog      for every line of an active order: effective fulfilment
                    target - dispatched units, valued at the order rate, and
                    the agreed excess rate for units beyond the original
                    ordered quantity. Late = order's expected delivery date
                    is before today.
* Receivables       Tally invoices not marked paid (total incl. GST).
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

ZERO = Decimal("0")
SHIPPED = ("DISPATCHED", "DELIVERED")
INACTIVE_ORDER = ("DRAFT", "CANCELLED")
CLOSED_ORDER = ("DRAFT", "CANCELLED", "CLOSED")
RANGES = ("30d", "90d", "12m", "fy")


# ---------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------

def _add_months(day, months):
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _shift_year(day, years):
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 Feb
        return day.replace(year=day.year + years, day=28)


def resolve_period(range_key, today=None):
    """(start, end, granularity, label, previous_start, previous_end, compare_label)."""
    from company.models import CompanyProfile

    today = today or timezone.localdate()
    range_key = range_key if range_key in RANGES else "30d"
    if range_key == "30d":
        start, granularity, label = today - timedelta(days=29), "day", "Last 30 days"
    elif range_key == "90d":
        start, granularity, label = today - timedelta(days=89), "week", "Last 90 days"
    elif range_key == "12m":
        start, granularity, label = _add_months(today.replace(day=1), -11), "month", "Last 12 months"
    else:
        profile = CompanyProfile.objects.filter(pk=1).first()
        first_month = profile.financial_year_start_month if profile else 1
        year = today.year if today.month >= first_month else today.year - 1
        start = date(year, first_month, 1)
        granularity = "month"
        label = f"Financial year {year}-{str(year + 1)[-2:]} to date"

    if range_key == "fy":
        previous = (_shift_year(start, -1), _shift_year(today, -1))
        compare = "vs same period last year"
    else:
        length = (today - start).days + 1
        previous = (start - timedelta(days=length), start - timedelta(days=1))
        compare = {"30d": "vs previous 30 days", "90d": "vs previous 90 days", "12m": "vs previous 12 months"}[range_key]
    return {
        "key": range_key, "start": start, "end": today, "granularity": granularity, "label": label,
        "previous_start": previous[0], "previous_end": previous[1], "compare_label": compare,
    }


def _bucket_starts(start, end, granularity):
    if granularity == "day":
        cursor = start
        step = lambda d: d + timedelta(days=1)  # noqa: E731
    elif granularity == "week":
        cursor = start - timedelta(days=start.weekday())
        step = lambda d: d + timedelta(days=7)  # noqa: E731
    else:
        cursor = start.replace(day=1)
        step = lambda d: _add_months(d, 1)  # noqa: E731
    buckets = []
    while cursor <= end:
        buckets.append(cursor)
        cursor = step(cursor)
    return buckets


def _bucket_of(day, granularity):
    if granularity == "day":
        return day
    if granularity == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def _series(queryset, date_field, value_expr, granularity):
    """Totals per bucket. Grouped by the date itself in SQL (portable across
    SQLite/PostgreSQL), then folded into day/week/month buckets."""
    totals = defaultdict(lambda: 0)
    rows = queryset.values(day=F(date_field)).annotate(total=value_expr).order_by()
    for row in rows:
        if row["day"] is not None:
            totals[_bucket_of(row["day"], granularity)] += row["total"] or 0
    return totals


# ---------------------------------------------------------------------
# Base querysets
# ---------------------------------------------------------------------

def _booked_lines(start, end):
    from sales.models import SalesOrderLine

    return SalesOrderLine.objects.filter(
        sales_order__order_date__range=(start, end)
    ).exclude(sales_order__status__in=INACTIVE_ORDER)


def _shipped_items(start, end):
    from dispatch.models import DispatchItem

    return DispatchItem.objects.filter(dispatch__status__in=SHIPPED, dispatch__dispatch_date__range=(start, end))


def _inspections(start, end):
    from packing.models import Inspection

    return Inspection.objects.filter(inspection_date__range=(start, end))


def _invoices(start, end):
    from invoicing.models import SalesInvoice

    return SalesInvoice.objects.filter(invoice_date__range=(start, end))


def _period_totals(start, end):
    booked = _booked_lines(start, end).aggregate(
        value=Sum("line_total"), units=Sum("quantity"), orders=Count("sales_order", distinct=True)
    )
    shipped = _shipped_items(start, end).aggregate(
        units=Sum("dispatched_quantity"), dispatches=Count("dispatch", distinct=True)
    )
    inspected = _inspections(start, end).aggregate(accepted=Sum("accepted_quantity"), rejected=Sum("rejected_quantity"))
    invoiced = _invoices(start, end).aggregate(value=Sum("taxable_amount"), drafts=Count("id"))
    accepted, rejected = inspected["accepted"] or 0, inspected["rejected"] or 0
    return {
        "orders_value": booked["value"] or ZERO,
        "orders_units": booked["units"] or 0,
        "orders_count": booked["orders"] or 0,
        "dispatched_units": shipped["units"] or 0,
        "dispatch_count": shipped["dispatches"] or 0,
        "invoiced_value": invoiced["value"] or ZERO,
        "invoice_count": invoiced["drafts"] or 0,
        "accepted_units": accepted,
        "rejected_units": rejected,
        "rejection_rate": (Decimal(rejected) * 100 / Decimal(accepted + rejected)).quantize(Decimal("0.01"))
        if accepted + rejected else None,
    }


# ---------------------------------------------------------------------
# Snapshot (as of now, independent of the period)
# ---------------------------------------------------------------------

def _line_remaining_value(line, dispatched):
    """Value of what is still to be dispatched: order rate up to the original
    quantity, agreed excess rate beyond it (Option A)."""
    target = line.effective_fulfilment_target
    base_units = max(0, min(target, line.quantity) - dispatched)
    excess_units = max(0, target - max(dispatched, line.quantity))
    excess_rate = line.agreed_excess_unit_price if line.agreed_excess_unit_price is not None else line.unit_price
    return base_units * line.unit_price + excess_units * excess_rate


def open_backlog(today=None, limit=10):
    from dispatch.models import DispatchItem
    from sales.models import SalesOrderLine

    today = today or timezone.localdate()
    lines = (
        SalesOrderLine.objects.exclude(sales_order__status__in=CLOSED_ORDER)
        .select_related("sales_order", "sales_order__customer", "product")
    )
    shipped = dict(
        DispatchItem.objects.filter(dispatch__status__in=SHIPPED, sales_order_line__in=lines)
        .values("sales_order_line").annotate(units=Sum("dispatched_quantity"))
        .values_list("sales_order_line", "units")
    )
    rows = []
    for line in lines:
        dispatched = shipped.get(line.id, 0)
        target = line.effective_fulfilment_target
        remaining = max(0, target - dispatched)
        if remaining <= 0:
            continue
        due = line.sales_order.expected_delivery_date
        rows.append({
            "line": line.id,
            "sales_order": line.sales_order_id,
            "order_number": line.sales_order.order_number,
            "customer": line.sales_order.customer.name,
            "product": f"{line.product.sr_number} {line.product.product_name}".strip(),
            "target": target,
            "dispatched": dispatched,
            "remaining": remaining,
            "remaining_value": _line_remaining_value(line, dispatched),
            "due_date": due,
            "days_late": (today - due).days if due and due < today else 0,
        })
    rows.sort(key=lambda r: (r["due_date"] is None, r["due_date"] or date.max, r["order_number"]))
    late = [r for r in rows if r["days_late"] > 0]
    return {
        "lines": len(rows),
        "units": sum(r["remaining"] for r in rows),
        "value": sum((r["remaining_value"] for r in rows), ZERO),
        "late_lines": len(late),
        "late_units": sum(r["remaining"] for r in late),
        "oldest": rows[:limit],
    }


def snapshot(today=None):
    from alerts.models import Alert
    from finished_stock.models import FinishedStockPacket
    from invoicing.models import SalesInvoice
    from production.models import Production, ProductionBatch

    today = today or timezone.localdate()
    stock = FinishedStockPacket.objects.filter(status__in=("IN_STOCK", "RESERVED")).values("status").annotate(
        units=Sum("packet__units_in_packet")
    )
    stock_units = {row["status"]: row["units"] or 0 for row in stock}
    unpaid = SalesInvoice.objects.filter(draft_status="POSTED_TO_TALLY").exclude(status="PAID")
    receivables = unpaid.aggregate(
        total=Sum("total_amount"), count=Count("id"),
        overdue=Sum("total_amount", filter=Q(due_date__lt=today)),
        overdue_count=Count("id", filter=Q(due_date__lt=today)),
    )
    alerts = dict(Alert.objects.filter(status="OPEN").values("kind").annotate(n=Count("id")).values_list("kind", "n"))
    job_cards = dict(Production.objects.values("status").annotate(n=Count("id")).values_list("status", "n"))
    batches = dict(ProductionBatch.objects.values("status").annotate(n=Count("id")).values_list("status", "n"))
    active_job_cards = Production.objects.filter(status__in=("DRAFT", "READY", "IN_PROGRESS"))
    return {
        "backlog": open_backlog(today),
        "finished_stock": {"in_stock": stock_units.get("IN_STOCK", 0), "reserved": stock_units.get("RESERVED", 0)},
        "receivables": {
            "unpaid_total": receivables["total"] or ZERO,
            "unpaid_count": receivables["count"] or 0,
            "overdue_total": receivables["overdue"] or ZERO,
            "overdue_count": receivables["overdue_count"] or 0,
        },
        "drafts_to_enter": SalesInvoice.objects.filter(draft_status="DRAFT").count(),
        "alerts": {
            "low_stock": alerts.get("LOW_STOCK", 0),
            "material_shortage": alerts.get("MATERIAL_SHORTAGE", 0),
            "payment_overdue": alerts.get("PAYMENT_OVERDUE", 0),
        },
        "production": {
            "active_job_cards": active_job_cards.count(),
            "active_planned_units": active_job_cards.aggregate(u=Sum("planned_quantity"))["u"] or 0,
            "job_cards_by_status": job_cards,
            "batches_by_status": batches,
        },
    }


# ---------------------------------------------------------------------
# Breakdowns for the period
# ---------------------------------------------------------------------

def _top_customers(start, end, limit=8):
    booked = (
        _booked_lines(start, end)
        .values(customer_id=F("sales_order__customer_id"), customer=F("sales_order__customer__name"))
        .annotate(value=Sum("line_total"), units=Sum("quantity"), orders=Count("sales_order", distinct=True))
    )
    shipped = dict(
        _shipped_items(start, end).values("dispatch__sales_order__customer_id")
        .annotate(units=Sum("dispatched_quantity")).values_list("dispatch__sales_order__customer_id", "units")
    )
    rows = [{**row, "dispatched": shipped.get(row["customer_id"], 0)} for row in booked]
    rows.sort(key=lambda r: r["value"] or 0, reverse=True)
    return rows[:limit]


def _top_products(start, end, limit=8):
    product = "batch__production__product"
    ordered = {
        row["product_id"]: row for row in _booked_lines(start, end)
        .values("product_id", sr=F("product__sr_number"), name=F("product__product_name"))
        .annotate(units=Sum("quantity"), value=Sum("line_total"))
    }
    inspected = {
        row["product_id"]: row for row in _inspections(start, end)
        .values(product_id=F(f"{product}_id"), sr=F(f"{product}__sr_number"), name=F(f"{product}__product_name"))
        .annotate(accepted=Sum("accepted_quantity"), rejected=Sum("rejected_quantity"))
    }
    rows = []
    for pid in set(ordered) | set(inspected):
        o, i = ordered.get(pid, {}), inspected.get(pid, {})
        accepted, rejected = i.get("accepted") or 0, i.get("rejected") or 0
        rows.append({
            "product_id": pid,
            "sr_number": o.get("sr") or i.get("sr"),
            "name": o.get("name") or i.get("name"),
            "ordered_units": o.get("units") or 0,
            "ordered_value": o.get("value") or ZERO,
            "accepted": accepted,
            "rejected": rejected,
            "rejection_rate": (Decimal(rejected) * 100 / Decimal(accepted + rejected)).quantize(Decimal("0.01"))
            if accepted + rejected else None,
        })
    rows.sort(key=lambda r: (r["ordered_units"], r["accepted"] + r["rejected"]), reverse=True)
    return rows[:limit]


def _stock_by_product(limit=8):
    from finished_stock.models import FinishedStockPacket

    product = "packet__inspection__batch__production__product"
    rows = (
        FinishedStockPacket.objects.filter(status__in=("IN_STOCK", "RESERVED"))
        .values(product_id=F(f"{product}_id"), sr_number=F(f"{product}__sr_number"), name=F(f"{product}__product_name"))
        .annotate(
            in_stock=Coalesce(Sum("packet__units_in_packet", filter=Q(status="IN_STOCK")), 0),
            reserved=Coalesce(Sum("packet__units_in_packet", filter=Q(status="RESERVED")), 0),
            packets=Count("id"),
        )
    )
    rows = sorted(rows, key=lambda r: r["in_stock"] + r["reserved"], reverse=True)
    return rows[:limit]


def _time_series(period):
    start, end, granularity = period["start"], period["end"], period["granularity"]
    ordered = _series(_booked_lines(start, end), "sales_order__order_date", Sum("quantity"), granularity)
    shipped = _series(_shipped_items(start, end), "dispatch__dispatch_date", Sum("dispatched_quantity"), granularity)
    accepted = _series(_inspections(start, end), "inspection_date", Sum("accepted_quantity"), granularity)
    rejected = _series(_inspections(start, end), "inspection_date", Sum("rejected_quantity"), granularity)
    invoiced = _series(_invoices(start, end), "invoice_date", Sum("taxable_amount"), granularity)
    return [
        {
            "bucket": bucket,
            "ordered_units": ordered.get(bucket, 0),
            "dispatched_units": shipped.get(bucket, 0),
            "accepted_units": accepted.get(bucket, 0),
            "rejected_units": rejected.get(bucket, 0),
            "invoiced_value": invoiced.get(bucket, 0) or ZERO,
        }
        for bucket in _bucket_starts(start, end, granularity)
    ]


def build_analytics(range_key="30d", today=None):
    period = resolve_period(range_key, today)
    current = _period_totals(period["start"], period["end"])
    previous = _period_totals(period["previous_start"], period["previous_end"])
    return {
        "period": period,
        "totals": current,
        "previous": previous,
        "series": _time_series(period),
        "top_customers": _top_customers(period["start"], period["end"]),
        "top_products": _top_products(period["start"], period["end"]),
        "stock_by_product": _stock_by_product(),
        "snapshot": snapshot(period["end"]),
    }
