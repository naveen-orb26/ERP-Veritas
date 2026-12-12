"""
JSON renderer that removes money fields from API responses for users who may
not see prices (staff; see core.permissions.can_see_prices).

Applied globally via REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"], so every
endpoint and every nested object is covered without per-serializer changes.
Keys are matched exactly; quantities and GST percentages are not touched.
"""

from rest_framework.renderers import JSONRenderer

from core.permissions import can_see_prices


PRICE_FIELDS = frozenset({
    # sales order / order line
    "unit_price",
    "agreed_excess_unit_price",
    "line_total",
    "total_amount",
    "total_tax",
    "total_tax_amount",
    "taxable_amount",
    "tax_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "subtotal",
    "grand_total",
    # invoices / payments
    "rate",
    "amount",
    "amount_paid",
    "paid_amount",
    "balance_due",
    "outstanding_amount",
    # purchasing / raw materials
    "unit_cost",
    "total_purchase_value",
})


def strip_prices(data):
    if isinstance(data, dict):
        return {k: strip_prices(v) for k, v in data.items() if k not in PRICE_FIELDS}
    if isinstance(data, list):
        return [strip_prices(item) for item in data]
    return data


class RoleAwareJSONRenderer(JSONRenderer):

    def render(self, data, accepted_media_type=None, renderer_context=None):
        request = (renderer_context or {}).get("request")
        user = getattr(request, "user", None)
        if data is not None and user is not None and user.is_authenticated and not can_see_prices(user):
            data = strip_prices(data)
        return super().render(data, accepted_media_type, renderer_context)
