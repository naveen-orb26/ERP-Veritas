from django.contrib import admin
from .models import SalesOrder, SalesOrderLine


class SalesOrderLineInline(admin.TabularInline):
    model = SalesOrderLine
    extra = 0
    fields = [
        "product",
        "quantity",
        "agreed_fulfilment_quantity",
        "fulfilment_status",
        "unit_price",
        "agreed_excess_unit_price",
        "line_total",
    ]
    readonly_fields = ["line_total"]


@admin.register(SalesOrder)
class SalesOrderAdmin(admin.ModelAdmin):
    list_display = [
        "order_number",
        "customer",
        "order_date",
        "status",
        "total_amount",
        "created_by",
    ]
    list_filter = ["status", "order_date"]
    search_fields = ["order_number", "customer__name"]
    inlines = [SalesOrderLineInline]


@admin.register(SalesOrderLine)
class SalesOrderLineAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "sales_order",
        "product",
        "quantity",
        "agreed_fulfilment_quantity",
        "fulfilment_status",
        "customer_approval_ref",
        "approved_by",
        "approved_at",
    ]
    list_filter = ["fulfilment_status"]
    search_fields = ["sales_order__order_number", "product__product_name", "customer_approval_ref"]
