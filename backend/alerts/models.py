"""
Alerts shown in the notification centre. An alert stays OPEN until the
condition is cleared by the event that clears it (for low stock: a stock
inward that lifts the material above its minimum). At most one OPEN alert
exists per condition (`key`); later events update it instead of adding
duplicates, and its history is kept in `events`.
"""

from django.conf import settings
from django.db import models


class Alert(models.Model):

    KIND_LOW_STOCK = "LOW_STOCK"
    KIND_MATERIAL_SHORTAGE = "MATERIAL_SHORTAGE"
    KIND_PAYMENT_DUE = "PAYMENT_DUE"
    KIND_PAYMENT_OVERDUE = "PAYMENT_OVERDUE"
    KIND_APPROVAL_PENDING = "APPROVAL_PENDING"
    KIND_CHOICES = [
        (KIND_LOW_STOCK, "Low stock"),
        (KIND_MATERIAL_SHORTAGE, "Job card material shortage"),
        (KIND_PAYMENT_DUE, "Payment due"),
        (KIND_PAYMENT_OVERDUE, "Payment overdue"),
        (KIND_APPROVAL_PENDING, "Approval pending"),
    ]
    # Kinds that carry money: manager and above only.
    FINANCIAL_KINDS = {KIND_PAYMENT_DUE, KIND_PAYMENT_OVERDUE}
    # Owner/admin approvals (company profile changes): board and admin only.
    BOARD_KINDS = {KIND_APPROVAL_PENDING}

    SEVERITY_CHOICES = [("WARNING", "Warning"), ("CRITICAL", "Critical")]
    STATUS_OPEN = "OPEN"
    STATUS_RESOLVED = "RESOLVED"
    STATUS_CHOICES = [(STATUS_OPEN, "Open"), (STATUS_RESOLVED, "Resolved")]

    kind = models.CharField(max_length=30, choices=KIND_CHOICES)
    key = models.CharField(max_length=120, help_text="Identifies the condition, e.g. LOW_STOCK:raw_material:5")
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default="WARNING")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_OPEN)

    title = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    link = models.CharField(max_length=255, blank=True, help_text="Frontend path of the record")
    data = models.JSONField(default=dict, blank=True)

    raw_material = models.ForeignKey(
        "raw_materials.RawMaterial", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )
    job_card_material = models.ForeignKey(
        "production.JobCardMaterial", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )
    invoice = models.ForeignKey(
        "invoicing.SalesInvoice", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )

    opened_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolution = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        indexes = [models.Index(fields=["status", "kind"]), models.Index(fields=["key"])]
        constraints = [
            models.UniqueConstraint(
                fields=["key"], condition=models.Q(status="OPEN"), name="one_open_alert_per_condition"
            )
        ]

    def __str__(self):
        return f"{self.get_kind_display()} | {self.title} | {self.status}"


class AlertEvent(models.Model):
    """What happened to an alert while it was open (opened, worsened, inward, resolved)."""

    alert = models.ForeignKey(Alert, on_delete=models.CASCADE, related_name="events")
    at = models.DateTimeField(auto_now_add=True)
    text = models.TextField()

    class Meta:
        ordering = ["at", "id"]
