from core.permissions import RoleAccess
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone

from rest_framework import mixins, status as http_status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from activity_log.utils import log_activity
from core.permissions import ManagerOrAbove

from .models import Payment, SalesInvoice
from .serializers import (
    AdjustInvoiceQuantitiesSerializer,
    MarkInvoicePaymentSerializer,
    MarkPostedToTallySerializer,
    PaymentSerializer,
    SalesInvoiceSerializer,
)
from .services import (
    adjust_invoice_draft_quantities,
    delete_invoice_draft,
    mark_invoice_payment,
    mark_invoice_posted_to_tally,
    validate_payment,
)


def _django_error_response(exc):
    messages = getattr(exc, "messages", None) or [str(exc)]
    return Response({"detail": " ".join(messages)}, status=http_status.HTTP_400_BAD_REQUEST)


# =====================================================
# SALES INVOICE (TALLY INVOICE DRAFTS)
# =====================================================

class SalesInvoiceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """
    Invoice drafts for manual entry into Tally.
    Drafts are created via POST /api/dispatch/{id}/generate-invoice/.
    Generic create/update is intentionally not exposed.

    Filters: ?dispatch=, ?sales_order=, ?customer=, ?draft_status=
    """

    permission_classes = [RoleAccess]
    read_role = "manager"
    write_role = "manager"

    serializer_class = SalesInvoiceSerializer

    def get_queryset(self):
        queryset = (
            SalesInvoice.objects
            .select_related(
                "customer",
                "dispatch",
                "sales_order",
                "created_by",
                "posted_to_tally_by",
            )
            .prefetch_related("items", "items__product", "payments")
            .order_by("-id")
        )

        params = self.request.query_params
        for param in ("dispatch", "sales_order", "customer"):
            value = params.get(param)
            if value:
                if not value.isdigit():
                    raise ValidationError({param: "Must be a numeric id."})
                queryset = queryset.filter(**{f"{param}_id": int(value)})

        draft_status = params.get("draft_status")
        if draft_status:
            valid = {choice for choice, _ in SalesInvoice.DRAFT_STATUS_CHOICES}
            if draft_status not in valid:
                raise ValidationError({"draft_status": f"Must be one of {sorted(valid)}."})
            queryset = queryset.filter(draft_status=draft_status)
        payment_status = params.get("payment_status")
        if payment_status:
            if payment_status not in {"PAID", "UNPAID"}:
                raise ValidationError({"payment_status": "Must be PAID or UNPAID."})
            queryset = (
                queryset.filter(status="PAID") if payment_status == "PAID"
                else queryset.exclude(status="PAID")
            )
        if params.get("overdue") in {"1", "true"}:
            queryset = queryset.filter(
                draft_status="POSTED_TO_TALLY", due_date__lt=timezone.localdate()
            ).exclude(status="PAID")
        # Register order: drafts still to be keyed into Tally first.
        return queryset.order_by("draft_status", "-id")

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """Counts and totals for the register, with the same filters as the list."""
        from django.db.models import Count, Q, Sum

        today = timezone.localdate()
        posted_unpaid = Q(draft_status="POSTED_TO_TALLY") & ~Q(status="PAID")
        totals = self.get_queryset().order_by().aggregate(
            drafts=Count("id", filter=Q(draft_status="DRAFT")),
            drafts_total=Sum("total_amount", filter=Q(draft_status="DRAFT")),
            unpaid=Count("id", filter=posted_unpaid),
            unpaid_total=Sum("total_amount", filter=posted_unpaid),
            overdue=Count("id", filter=posted_unpaid & Q(due_date__lt=today)),
            overdue_total=Sum("total_amount", filter=posted_unpaid & Q(due_date__lt=today)),
            paid=Count("id", filter=Q(status="PAID")),
            paid_total=Sum("total_amount", filter=Q(status="PAID")),
            no_due_date=Count("id", filter=posted_unpaid & Q(due_date__isnull=True)),
        )
        return Response({key: (str(value) if value is not None else "0") for key, value in totals.items()})

    @action(detail=True, methods=["post"], url_path="mark-payment")
    def mark_payment(self, request, pk=None):
        invoice = self.get_object()
        payload = MarkInvoicePaymentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            invoice = mark_invoice_payment(
                invoice.id,
                paid=data["paid"],
                paid_on=data.get("paid_on"),
                remarks=data.get("remarks", ""),
                user=request.user,
                ip_address=request.META.get("REMOTE_ADDR"),
            )
        except DjangoValidationError as exc:
            return _django_error_response(exc)
        return Response(SalesInvoiceSerializer(self.get_queryset().get(pk=invoice.pk)).data)

    def destroy(self, request, *args, **kwargs):
        invoice = self.get_object()
        try:
            delete_invoice_draft(
                invoice.id,
                user=request.user,
                ip_address=request.META.get("REMOTE_ADDR"),
            )
        except DjangoValidationError as exc:
            return _django_error_response(exc)
        return Response(status=http_status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="adjust-quantities")
    def adjust_quantities(self, request, pk=None):
        invoice = self.get_object()
        payload = AdjustInvoiceQuantitiesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            invoice = adjust_invoice_draft_quantities(
                invoice.id,
                [dict(item) for item in payload.validated_data["items"]],
                user=request.user,
                ip_address=request.META.get("REMOTE_ADDR"),
            )
        except DjangoValidationError as exc:
            return _django_error_response(exc)
        return Response(SalesInvoiceSerializer(self.get_queryset().get(pk=invoice.pk)).data)

    @action(detail=True, methods=["post"], url_path="mark-posted")
    def mark_posted(self, request, pk=None):
        invoice = self.get_object()
        payload = MarkPostedToTallySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            invoice = mark_invoice_posted_to_tally(
                invoice.id,
                tally_invoice_number=payload.validated_data["tally_invoice_number"],
                tally_invoice_date=payload.validated_data["tally_invoice_date"],
                user=request.user,
                ip_address=request.META.get("REMOTE_ADDR"),
            )
        except DjangoValidationError as exc:
            return _django_error_response(exc)
        return Response(SalesInvoiceSerializer(self.get_queryset().get(pk=invoice.pk)).data)


# =====================================================
# PAYMENT
# =====================================================

class PaymentViewSet(viewsets.ModelViewSet):

    permission_classes = [RoleAccess]
    read_role = "manager"
    write_role = "manager"

    queryset = Payment.objects.all().order_by("-id")

    serializer_class = PaymentSerializer


    # -----------------------------
    # PAYMENT CREATE
    # -----------------------------

    def perform_create(self, serializer):

        with transaction.atomic():

            invoice_ref = serializer.validated_data.get(
                "sales_invoice"
            )

            # Concurrency protection: row-level lock where supported
            invoice = SalesInvoice.objects.select_for_update().get(pk=invoice_ref.pk)

            amount = serializer.validated_data.get(
                "amount_paid"
            )

            payment_date = serializer.validated_data.get(
                "payment_date"
            )

            customer = serializer.validated_data.get(
                "customer"
            )

            # -----------------------------
            # VALIDATION
            # -----------------------------

            validate_payment(
                invoice=invoice,
                payment_amount=amount,
                payment_date=payment_date,
                customer=customer,
            )

            payment = serializer.save(sales_invoice=invoice)

            invoice.update_payment_status()

            log_activity(
                user=self.request.user,
                action="CREATE",
                module="Payment",
                reference_id=payment.id,
                description=(
                    f"Payment of {amount} recorded "
                    f"for Invoice {invoice.id}"
                ),
                ip_address=self.request.META.get(
                    "REMOTE_ADDR"
                ),
            )


    # -----------------------------
    # PAYMENT UPDATE
    # -----------------------------

    def perform_update(self, serializer):

        with transaction.atomic():

            payment = self.get_object()

            invoice = SalesInvoice.objects.select_for_update().get(pk=payment.sales_invoice_id)

            new_amount = serializer.validated_data.get(
                "amount_paid",
                payment.amount_paid
            )

            payment_date = serializer.validated_data.get(
                "payment_date",
                payment.payment_date
            )

            customer = serializer.validated_data.get(
                "customer",
                payment.customer
            )

            # Temporary balance adjustment for updating existing payment
            net_additional = new_amount - payment.amount_paid
            if net_additional > invoice.balance_due:
                raise ValidationError(
                    f"Updated payment exceeds remaining invoice balance ({invoice.balance_due})."
                )

            payment = serializer.save()

            invoice.update_payment_status()

            log_activity(
                user=self.request.user,
                action="UPDATE",
                module="Payment",
                reference_id=payment.id,
                description=(
                    f"Payment updated for "
                    f"Invoice {invoice.id}"
                ),
                ip_address=self.request.META.get(
                    "REMOTE_ADDR"
                ),
            )


    # -----------------------------
    # PAYMENT DELETE
    # -----------------------------

    def perform_destroy(self, instance):

        with transaction.atomic():

            invoice = instance.sales_invoice

            payment_id = instance.id

            instance.delete()

            invoice.update_payment_status()

            log_activity(
                user=self.request.user,
                action="DELETE",
                module="Payment",
                reference_id=payment_id,
                description=(
                    f"Payment deleted for "
                    f"Invoice {invoice.id}"
                ),
                ip_address=self.request.META.get(
                    "REMOTE_ADDR"
                ),
            )