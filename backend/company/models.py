"""
Company master: the one place the ERP reads the company's own identity
(state for GST split, GSTIN, default PO addresses). Nothing about the
company is hardcoded elsewhere.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class CompanyProfile(models.Model):

    SINGLETON_ID = 1

    legal_name = models.CharField(max_length=255, blank=True)
    trade_name = models.CharField(max_length=255, blank=True)
    gstin = models.CharField(max_length=15, blank=True)
    pan_number = models.CharField(max_length=10, blank=True)
    state = models.CharField(
        max_length=100,
        help_text="Company state; decides CGST+SGST (same state) vs IGST.",
    )
    state_code = models.CharField(max_length=2, blank=True, help_text="GST state code, e.g. 29")
    billing_address = models.TextField(blank=True, help_text="Default billing address on purchase orders")
    shipping_address = models.TextField(blank=True, help_text="Default delivery address on purchase orders")
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)

    financial_year_start_month = models.PositiveSmallIntegerField(
        default=4,
        help_text="Month the financial year starts (1-12); used by analytics",
    )
    payment_reminder_days = models.PositiveIntegerField(
        default=7,
        help_text="Remind this many days before an invoice falls due",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "Company profile"

    def save(self, *args, **kwargs):
        self.pk = self.SINGLETON_ID
        self.state = (self.state or "").strip()
        self.gstin = (self.gstin or "").strip().upper()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("The company profile cannot be deleted.")

    @classmethod
    def current(cls):
        return cls.objects.filter(pk=cls.SINGLETON_ID).first()

    def __str__(self):
        return self.legal_name or self.trade_name or "Company profile"


class CompanyProfileChange(models.Model):
    """
    A proposed change to the company profile. The owner (board) and the admin
    must both agree: one proposes from their own login, a user with the other
    role approves or rejects it from theirs. Only approved changes reach the
    profile.
    """

    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_REJECTED = "REJECTED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending approval"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    changes = models.JSONField(help_text="Field → new value (validated when proposed and again when approved)")
    previous = models.JSONField(help_text="Field → value at the time of the proposal")
    reason = models.CharField(max_length=255, blank=True)
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    proposed_by_role = models.CharField(max_length=20)
    proposed_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-proposed_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["status"], condition=models.Q(status="PENDING"), name="one_pending_company_change"
            )
        ]

    def __str__(self):
        return f"Company profile change #{self.pk} ({self.status})"
