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
