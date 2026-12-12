from django.contrib import admin
from .models import Inspection, Packet, ScrapLog, InspectionRejectionResolution


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "batch",
        "accepted_quantity",
        "rejected_quantity",
        "rejected_resolution",
        "status",
        "inspection_date",
    )
    list_filter = ("status", "rejected_resolution", "inspection_date")
    search_fields = ("batch__batch_number",)


@admin.register(Packet)
class PacketAdmin(admin.ModelAdmin):
    list_display = ("id", "packet_number", "units_in_packet", "status", "quality_grade", "allocation_type")
    list_filter = ("status", "quality_grade", "allocation_type")
    search_fields = ("packet_number",)


@admin.register(ScrapLog)
class ScrapLogAdmin(admin.ModelAdmin):
    list_display = (
        "scrap_number",
        "scrap_date",
        "product_code_snapshot",
        "job_card_number_snapshot",
        "batch_number_snapshot",
        "quantity",
        "unit_of_measurement",
        "weight_kg",
        "reason",
        "created_at",
        "logged_by",
    )
    list_filter = ("scrap_date", "created_at")
    search_fields = (
        "scrap_number",
        "product_code_snapshot",
        "job_card_number_snapshot",
        "batch_number_snapshot",
        "reason",
    )


@admin.register(InspectionRejectionResolution)
class InspectionRejectionResolutionAdmin(admin.ModelAdmin):
    list_display = ("id", "inspection", "action", "quantity", "scrap_log", "packet", "reason", "created_at", "resolved_by")
    list_filter = ("action", "created_at")
    search_fields = ("inspection__id", "reason", "scrap_log__scrap_number", "packet__packet_number")