from decimal import Decimal
from datetime import date

from rest_framework.exceptions import ValidationError


def validate_payment(invoice, payment_amount, payment_date=None, customer=None):

    # --------------------------------------------------
    # Rule 1 — Amount must be positive
    # --------------------------------------------------

    if payment_amount is None or payment_amount <= 0:

        raise ValidationError(
            "Payment amount must be greater than zero."
        )

    # --------------------------------------------------
    # Rule 2 — Invoice status validation
    # --------------------------------------------------

    if invoice.status in ["CANCELLED"]:

        raise ValidationError(
            "Cannot record payment for cancelled invoice."
        )

    # --------------------------------------------------
    # Rule 3 — Customer match check
    # --------------------------------------------------

    if customer and invoice.customer_id != (customer.id if hasattr(customer, 'id') else customer):

        raise ValidationError(
            "Payment customer does not match the invoice customer."
        )

    # --------------------------------------------------
    # Rule 4 — Fully paid protection
    # --------------------------------------------------

    remaining_balance = invoice.balance_due

    if remaining_balance == Decimal("0.00") or invoice.status == "PAID":

        raise ValidationError(
            "Invoice is already fully paid."
        )

    # --------------------------------------------------
    # Rule 5 — Remaining balance check
    # --------------------------------------------------

    if payment_amount > remaining_balance:

        raise ValidationError(
            f"Payment exceeds remaining balance ({remaining_balance})."
        )

    # --------------------------------------------------
    # Rule 6 — Future date protection
    # --------------------------------------------------

    if payment_date:

        if payment_date > date.today():

            raise ValidationError(
                "Payment date cannot be in the future."
            )


# =====================================================
# TALLY INVOICE DRAFTS (P1-T1)
# =====================================================
#
# Tally is the system of record for invoices. The ERP builds drafts from
# actual dispatched quantities; a person keys each draft into Tally and
# records the Tally invoice reference back here.
#
# Rules:
# - Only DISPATCHED / DELIVERED dispatches can be drafted.
# - Rate comes from the Sales Order line. Units beyond the line's original
#   ordered quantity (customer-approved excess) use agreed_excess_unit_price.
# - GST comes from the Sales Order line (rate and CGST+SGST vs IGST split).
# - Quantity on a draft can only be reduced/redistributed within the
#   dispatched-but-uninvoiced quantity of each dispatch item.
# - Only DRAFT invoices can be adjusted or deleted.

from decimal import ROUND_HALF_UP

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone

from activity_log.utils import log_activity

TWO_PLACES = Decimal("0.01")


def _money(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _is_interstate(line, customer):
    """
    Use the split the Sales Order line was priced with. Fall back to the
    customer's state only when the line carries no tax amounts (e.g. zero
    price), using the same rule as the sales order serializer.
    """
    if (line.igst_amount or 0) > 0:
        return True
    if (line.cgst_amount or 0) > 0 or (line.sgst_amount or 0) > 0:
        return False
    from core.services.company import get_company_state
    return (customer.state or "").strip().lower() != get_company_state().strip().lower()


def _make_item(invoice, dispatch_item, quantity, rate, is_excess):
    from invoicing.models import SalesInvoiceItem

    line = dispatch_item.sales_order_line
    gst_percentage = Decimal(line.gst_percentage or 0)
    taxable = _money(Decimal(quantity) * Decimal(rate))
    tax = _money(taxable * gst_percentage / Decimal("100"))

    cgst = sgst = igst = Decimal("0.00")
    if tax > 0:
        if _is_interstate(line, invoice.customer):
            igst = tax
        else:
            cgst = _money(tax / Decimal("2"))
            sgst = tax - cgst

    return SalesInvoiceItem.objects.create(
        invoice=invoice,
        dispatch_item=dispatch_item,
        sales_order_line=line,
        product=line.product,
        quantity=quantity,
        rate=rate,
        amount=taxable,
        hsn_code=(line.product.hsn_code or "") if line.product_id else "",
        gst_percentage=gst_percentage,
        cgst_amount=cgst,
        sgst_amount=sgst,
        igst_amount=igst,
        is_approved_excess=is_excess,
        remarks="Approved excess quantity at agreed excess rate" if is_excess else "",
    )


def _build_items(invoice, quantities):
    """
    quantities: list of (dispatch_item, quantity) with quantity > 0.
    Splits each quantity into an order-rate part and an approved-excess part
    based on how much of the line has already been billed on other invoices.
    """
    from invoicing.models import SalesInvoiceItem

    for dispatch_item, quantity in quantities:
        line = dispatch_item.sales_order_line
        billed_elsewhere = sum(
            SalesInvoiceItem.objects.filter(sales_order_line=line)
            .exclude(invoice=invoice)
            .values_list("quantity", flat=True)
        )
        billed_here = sum(
            SalesInvoiceItem.objects.filter(sales_order_line=line, invoice=invoice)
            .values_list("quantity", flat=True)
        )
        base_remaining = max(0, line.quantity - billed_elsewhere - billed_here)
        base_qty = min(quantity, base_remaining)
        excess_qty = quantity - base_qty

        base_rate = line.unit_price
        excess_rate = (
            line.agreed_excess_unit_price
            if line.agreed_excess_unit_price is not None
            else line.unit_price
        )

        if excess_qty > 0 and excess_rate == base_rate:
            # Same price: one item, no need to separate excess.
            _make_item(invoice, dispatch_item, quantity, base_rate, False)
            continue

        if base_qty > 0:
            _make_item(invoice, dispatch_item, base_qty, base_rate, False)
        if excess_qty > 0:
            _make_item(invoice, dispatch_item, excess_qty, excess_rate, True)


def _recalculate_totals(invoice):
    taxable = Decimal("0.00")
    tax = Decimal("0.00")
    for item in invoice.items.all():
        taxable += item.amount
        tax += item.tax_amount
    invoice.taxable_amount = _money(taxable)
    invoice.tax_amount = _money(tax)
    invoice.total_amount = _money(taxable + tax)
    invoice.save(update_fields=["taxable_amount", "tax_amount", "total_amount"])


def _next_draft_number(dispatch):
    from invoicing.models import SalesInvoice

    prefix = f"INV-{dispatch.dispatch_number}-"
    used = set(
        SalesInvoice.objects.filter(invoice_number__startswith=prefix)
        .values_list("invoice_number", flat=True)
    )
    sequence = 1
    while f"{prefix}{sequence:02d}" in used:
        sequence += 1
    return f"{prefix}{sequence:02d}"


def _items_summary(invoice):
    return ", ".join(
        f"{item.sales_order_line.sr_number if item.sales_order_line_id else item.product_id} x {item.quantity}"
        + (" (excess)" if item.is_approved_excess else "")
        for item in invoice.items.select_related("sales_order_line").all()
    )


@transaction.atomic
def generate_invoice_draft_for_dispatch(dispatch_id, *, user=None, remarks="", ip_address=None):
    """
    Creates an invoice draft for all dispatched-but-uninvoiced quantity of a dispatch.
    Raises django.core.exceptions.ValidationError on rule violations.
    """
    from dispatch.models import Dispatch
    from invoicing.models import SalesInvoice

    dispatch = Dispatch.objects.select_for_update().get(pk=dispatch_id)

    if not dispatch.is_eligible_for_invoice:
        raise DjangoValidationError(
            f"Cannot generate invoice for dispatch in '{dispatch.status}' status. "
            f"Goods must be DISPATCHED before an invoice can be generated."
        )

    quantities = []
    for item in dispatch.items.select_related(
        "sales_order_line", "sales_order_line__product"
    ).order_by("id"):
        uninvoiced = item.uninvoiced_quantity
        if uninvoiced > 0:
            quantities.append((item, uninvoiced))

    if not quantities:
        raise DjangoValidationError(
            f"Dispatch {dispatch.dispatch_number} has already been fully invoiced. "
            f"Zero uninvoiced quantities remain."
        )

    invoice = SalesInvoice.objects.create(
        invoice_number=_next_draft_number(dispatch),
        customer=dispatch.sales_order.customer,
        sales_order=dispatch.sales_order,
        dispatch=dispatch,
        invoice_date=timezone.localdate(),
        remarks=remarks or "",
        created_by=user if (user and user.is_authenticated) else None,
    )

    _build_items(invoice, quantities)
    _recalculate_totals(invoice)

    log_activity(
        user=user if (user and user.is_authenticated) else None,
        action="CREATE",
        module="SalesInvoice",
        reference_id=invoice.id,
        description=(
            f"Invoice draft {invoice.invoice_number} generated from dispatch "
            f"{dispatch.dispatch_number} ({_items_summary(invoice)}); total {invoice.total_amount}"
        ),
        ip_address=ip_address,
    )
    return invoice


def _lock_draft(invoice_id):
    from invoicing.models import SalesInvoice

    invoice = SalesInvoice.objects.select_for_update().get(pk=invoice_id)
    if invoice.draft_status != "DRAFT":
        raise DjangoValidationError(
            f"Invoice {invoice.invoice_number} has been posted to Tally "
            f"({invoice.tally_invoice_number}) and can no longer be changed."
        )
    return invoice


@transaction.atomic
def adjust_invoice_draft_quantities(invoice_id, items, *, user=None, ip_address=None):
    """
    items: [{"dispatch_item": <id>, "quantity": <int >= 0>}, ...]
    Dispatch items not listed keep their current quantity on this draft.
    Each quantity is capped by the dispatch item's dispatched quantity minus
    what other invoices already bill for it. Rates and GST are re-derived.
    """
    from dispatch.models import DispatchItem
    from invoicing.models import SalesInvoiceItem

    invoice = _lock_draft(invoice_id)

    if not invoice.dispatch_id:
        raise DjangoValidationError("Only dispatch-linked invoice drafts can be adjusted.")

    if not isinstance(items, list) or not items:
        raise DjangoValidationError("Provide at least one item quantity to adjust.")

    current = {}
    for inv_item in invoice.items.all():
        if inv_item.dispatch_item_id:
            current[inv_item.dispatch_item_id] = current.get(inv_item.dispatch_item_id, 0) + inv_item.quantity

    requested = {}
    for entry in items:
        if not isinstance(entry, dict):
            raise DjangoValidationError("Each item must be an object with dispatch_item and quantity.")
        try:
            dispatch_item_id = int(entry.get("dispatch_item"))
            quantity = int(entry.get("quantity"))
        except (TypeError, ValueError):
            raise DjangoValidationError("dispatch_item and quantity must be whole numbers.")
        if quantity < 0:
            raise DjangoValidationError("Quantity cannot be negative.")
        if dispatch_item_id in requested:
            raise DjangoValidationError(f"Dispatch item {dispatch_item_id} is listed more than once.")
        requested[dispatch_item_id] = quantity

    dispatch_items = {
        di.id: di
        for di in DispatchItem.objects.select_related(
            "sales_order_line", "sales_order_line__product"
        ).filter(dispatch_id=invoice.dispatch_id)
    }

    final = dict(current)
    for dispatch_item_id, quantity in requested.items():
        dispatch_item = dispatch_items.get(dispatch_item_id)
        if dispatch_item is None:
            raise DjangoValidationError(
                f"Dispatch item {dispatch_item_id} does not belong to dispatch "
                f"{invoice.dispatch.dispatch_number}."
            )
        billed_elsewhere = sum(
            SalesInvoiceItem.objects.filter(dispatch_item=dispatch_item)
            .exclude(invoice=invoice)
            .values_list("quantity", flat=True)
        )
        available = max(0, dispatch_item.dispatched_quantity - billed_elsewhere)
        if quantity > available:
            raise DjangoValidationError(
                f"Cannot bill {quantity} units of {dispatch_item.sales_order_line.sr_number}. "
                f"Only {available} dispatched units are not billed on other invoices."
            )
        final[dispatch_item_id] = quantity

    if sum(final.values()) <= 0:
        raise DjangoValidationError(
            "A draft must bill at least one unit. Delete the draft instead."
        )

    before = _items_summary(invoice)

    invoice.items.all().delete()
    _build_items(
        invoice,
        [(dispatch_items[di_id], qty) for di_id, qty in sorted(final.items()) if qty > 0],
    )
    _recalculate_totals(invoice)

    log_activity(
        user=user if (user and user.is_authenticated) else None,
        action="UPDATE",
        module="SalesInvoice",
        reference_id=invoice.id,
        description=(
            f"Invoice draft {invoice.invoice_number} quantities adjusted: "
            f"[{before}] -> [{_items_summary(invoice)}]; total {invoice.total_amount}"
        ),
        ip_address=ip_address,
    )
    return invoice


@transaction.atomic
def mark_invoice_posted_to_tally(
    invoice_id, *, tally_invoice_number, tally_invoice_date, user=None, ip_address=None
):
    """
    Records that the draft was keyed into Tally. Calling it again on a posted
    invoice corrects the Tally reference (logged as an update).
    """
    from datetime import date as date_cls
    from invoicing.models import SalesInvoice

    invoice = SalesInvoice.objects.select_for_update().get(pk=invoice_id)

    number = str(tally_invoice_number or "").strip()
    if not number:
        raise DjangoValidationError("Tally invoice number is required.")
    if len(number) > 50:
        raise DjangoValidationError("Tally invoice number cannot exceed 50 characters.")

    if not tally_invoice_date:
        raise DjangoValidationError("Tally invoice date is required.")
    if isinstance(tally_invoice_date, str):
        try:
            tally_invoice_date = date_cls.fromisoformat(tally_invoice_date)
        except ValueError:
            raise DjangoValidationError("Tally invoice date must be in YYYY-MM-DD format.")
    if tally_invoice_date > timezone.localdate():
        raise DjangoValidationError("Tally invoice date cannot be in the future.")

    actor = user if (user and user.is_authenticated) else None

    if invoice.draft_status == "POSTED_TO_TALLY":
        if (
            invoice.tally_invoice_number == number
            and invoice.tally_invoice_date == tally_invoice_date
        ):
            return invoice
        old = f"{invoice.tally_invoice_number} / {invoice.tally_invoice_date}"
        invoice.tally_invoice_number = number
        invoice.tally_invoice_date = tally_invoice_date
        invoice.save(update_fields=["tally_invoice_number", "tally_invoice_date"])
        log_activity(
            user=actor,
            action="UPDATE",
            module="SalesInvoice",
            reference_id=invoice.id,
            description=(
                f"Tally reference corrected for {invoice.invoice_number}: "
                f"{old} -> {number} / {tally_invoice_date}"
            ),
            ip_address=ip_address,
        )
        return invoice

    invoice.draft_status = "POSTED_TO_TALLY"
    invoice.tally_invoice_number = number
    invoice.tally_invoice_date = tally_invoice_date
    invoice.posted_to_tally_at = timezone.now()
    invoice.posted_to_tally_by = actor
    invoice.save(
        update_fields=[
            "draft_status",
            "tally_invoice_number",
            "tally_invoice_date",
            "posted_to_tally_at",
            "posted_to_tally_by",
        ]
    )
    log_activity(
        user=actor,
        action="STATUS_CHANGE",
        module="SalesInvoice",
        reference_id=invoice.id,
        description=(
            f"Invoice draft {invoice.invoice_number} entered in Tally as "
            f"{number} dated {tally_invoice_date}; total {invoice.total_amount}"
        ),
        ip_address=ip_address,
    )
    return invoice


@transaction.atomic
def delete_invoice_draft(invoice_id, *, user=None, ip_address=None):
    """Deletes a DRAFT invoice so its quantities become uninvoiced again."""
    invoice = _lock_draft(invoice_id)

    if invoice.payments.exists():
        raise DjangoValidationError(
            f"Invoice {invoice.invoice_number} has payments recorded and cannot be deleted."
        )

    number = invoice.invoice_number
    invoice_pk = invoice.id
    summary = _items_summary(invoice)
    dispatch_number = invoice.dispatch.dispatch_number if invoice.dispatch_id else "-"
    invoice.delete()

    log_activity(
        user=user if (user and user.is_authenticated) else None,
        action="DELETE",
        module="SalesInvoice",
        reference_id=invoice_pk,
        description=(
            f"Invoice draft {number} (dispatch {dispatch_number}) deleted; "
            f"released quantities [{summary}]"
        ),
        ip_address=ip_address,
    )
