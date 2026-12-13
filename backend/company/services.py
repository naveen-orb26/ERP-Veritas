from django.core.exceptions import ValidationError

from .models import CompanyProfile


def get_company_profile():
    profile = CompanyProfile.current()
    if profile is None:
        raise ValidationError("The company profile is not set up. The owner and admin must complete it under Settings → Company.")
    return profile


def get_company_state():
    state = (get_company_profile().state or "").strip()
    if not state:
        raise ValidationError("The company state is not set. An admin must complete it under Settings → Company.")
    return state


# ---------------------------------------------------------------------
# Owner + admin approval of company profile changes
# ---------------------------------------------------------------------

APPROVER_ROLES = ("board", "admin")
_ROLE_NAMES = {"board": "owner (board)", "admin": "admin"}


def _other_role(role):
    return "admin" if role == "board" else "board"


def _alert_key():
    return "APPROVAL_PENDING:company_profile"


def _log(user, action, change, description):
    from activity_log.utils import log_activity

    log_activity(user=user, action=action, module="CompanyProfile", reference_id=change.pk, description=description)


def _diff_text(changes, previous):
    return "; ".join(f"{field}: {previous.get(field) or '—'} → {value or '—'}" for field, value in changes.items())


def _json(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def propose_company_change(*, user, data, reason=""):
    """Validate the proposed values and open a change awaiting the other role."""
    from django.db import transaction

    from alerts.models import Alert
    from alerts.services import raise_alert

    from .models import CompanyProfile, CompanyProfileChange
    from .serializers import CompanyProfileSerializer

    if getattr(user, "role", None) not in APPROVER_ROLES:
        raise ValidationError("Only the owner (board) or an admin can propose company profile changes.")
    with transaction.atomic():
        if CompanyProfileChange.objects.select_for_update().filter(status=CompanyProfileChange.STATUS_PENDING).exists():
            raise ValidationError("A company profile change is already waiting for approval. Approve, reject or cancel it first.")
        profile = CompanyProfile.current() or CompanyProfile(state="")
        serializer = CompanyProfileSerializer(profile, data=data, partial=True)
        if not serializer.is_valid():
            raise ValidationError(serializer.errors)
        changes, previous = {}, {}
        for field, value in serializer.validated_data.items():
            old = getattr(profile, field, None)
            if _json(value) != _json(old):
                changes[field], previous[field] = _json(value), _json(old)
        if not changes:
            raise ValidationError("Nothing changed.")
        change = CompanyProfileChange.objects.create(
            changes=changes, previous=previous, reason=(reason or "").strip()[:255],
            proposed_by=user, proposed_by_role=user.role,
        )
    approver = _ROLE_NAMES[_other_role(user.role)]
    raise_alert(
        kind=Alert.KIND_APPROVAL_PENDING, key=_alert_key(),
        title=f"Company profile change waiting for the {approver}",
        message=f"Proposed by {user.email}: {_diff_text(changes, previous)}",
        link="/settings/company",
    )
    _log(user, "CREATE", change, f"Proposed company profile change #{change.pk} (needs the {approver}): {_diff_text(changes, previous)}")
    return change


def _decide(change_id, user, status, note):
    from django.db import transaction
    from django.utils import timezone

    from .models import CompanyProfileChange

    with transaction.atomic():
        change = CompanyProfileChange.objects.select_for_update().select_related("proposed_by").get(pk=change_id)
        if change.status != CompanyProfileChange.STATUS_PENDING:
            raise ValidationError(f"This change is already {change.get_status_display().lower()}.")
        if status == CompanyProfileChange.STATUS_CANCELLED:
            if change.proposed_by_id != user.pk:
                raise ValidationError("Only the person who proposed a change can cancel it.")
        else:
            needed = _other_role(change.proposed_by_role)
            if change.proposed_by_id == user.pk:
                raise ValidationError("You proposed this change: the other login must approve or reject it.")
            if getattr(user, "role", None) != needed:
                raise ValidationError(f"This change needs the {_ROLE_NAMES[needed]} to approve or reject it.")
        change.status = status
        change.decided_by = user
        change.decided_at = timezone.now()
        change.decision_note = (note or "").strip()[:255]
        change.save()
        return change


def approve_company_change(change_id, *, user, note=""):
    """The other role agrees: re-validate and apply the change to the profile."""
    from django.db import transaction

    from alerts.services import resolve_alert

    from .models import CompanyProfile, CompanyProfileChange
    from .serializers import CompanyProfileSerializer

    with transaction.atomic():
        change = _decide(change_id, user, CompanyProfileChange.STATUS_APPROVED, note)
        profile = CompanyProfile.current()
        serializer = CompanyProfileSerializer(profile, data=change.changes, partial=profile is not None)
        if not serializer.is_valid():
            raise ValidationError(serializer.errors)
        serializer.save(updated_by=user)
    resolve_alert(_alert_key(), resolution=f"Approved by {user.email}.", user=user)
    from invoicing.services import refresh_payment_alerts

    refresh_payment_alerts()  # the reminder window may have changed
    _log(user, "APPROVE", change, f"Approved company profile change #{change.pk} proposed by {change.proposed_by.email}: "
                                  f"{_diff_text(change.changes, change.previous)}")
    return change


def reject_company_change(change_id, *, user, note=""):
    from alerts.services import resolve_alert

    from .models import CompanyProfileChange

    change = _decide(change_id, user, CompanyProfileChange.STATUS_REJECTED, note)
    resolve_alert(_alert_key(), resolution=f"Rejected by {user.email}.", user=user)
    _log(user, "STATUS_CHANGE", change, f"Rejected company profile change #{change.pk}" + (f": {change.decision_note}" if change.decision_note else ""))
    return change


def cancel_company_change(change_id, *, user):
    from alerts.services import resolve_alert

    from .models import CompanyProfileChange

    change = _decide(change_id, user, CompanyProfileChange.STATUS_CANCELLED, "")
    resolve_alert(_alert_key(), resolution=f"Cancelled by {user.email}.", user=user)
    _log(user, "CANCEL", change, f"Cancelled company profile change #{change.pk}")
    return change


# ---------------------------------------------------------------------
# Setup checklist (board and admin)
# ---------------------------------------------------------------------

REQUIRED_PROFILE_FIELDS = {
    "legal_name": "Legal name",
    "gstin": "GSTIN",
    "pan_number": "PAN",
    "state": "State",
    "state_code": "GST state code",
    "billing_address": "Billing address",
    "shipping_address": "Delivery address",
}


def setup_status():
    """What still has to be entered before the ERP is used for real."""
    from customers.models import Customer
    from raw_materials.models import RawMaterial
    from users.models import User

    from .models import CompanyProfile, CompanyProfileChange

    profile = CompanyProfile.current()
    missing = [label for field, label in REQUIRED_PROFILE_FIELDS.items() if not (getattr(profile, field, "") or "").strip()]
    active_roles = set(User.objects.filter(is_active=True, role__in=APPROVER_ROLES).values_list("role", flat=True))
    no_minimum = list(
        RawMaterial.objects.filter(is_active=True, minimum_quantity__lte=0).order_by("material_name")
        .values_list("material_name", flat=True)
    )
    no_credit = list(
        Customer.objects.filter(is_active=True, credit_days__isnull=True).order_by("name").values_list("name", flat=True)
    )
    pending = CompanyProfileChange.objects.filter(status=CompanyProfileChange.STATUS_PENDING).select_related("proposed_by").first()

    items = [
        {
            "key": "approvers",
            "title": "An owner (board) login and an admin login",
            "done": {"board", "admin"} <= active_roles,
            "detail": "Company profile changes need both."
            if {"board", "admin"} <= active_roles
            else "Missing: " + ", ".join(r for r in ("board", "admin") if r not in active_roles) + ". Create it under Users.",
            "link": "/users",
        },
        {
            "key": "company_profile",
            "title": "Company profile",
            "done": not missing,
            "detail": "Complete." if not missing else "Missing: " + ", ".join(missing) + ".",
            "link": "/settings/company",
        },
        {
            "key": "raw_material_minimums",
            "title": "Raw material minimum stock",
            "done": not no_minimum,
            "detail": "Every active material has a minimum stock."
            if not no_minimum
            else f"{len(no_minimum)} with minimum stock 0 (alerted only when out of stock): " + ", ".join(no_minimum[:5])
            + ("…" if len(no_minimum) > 5 else ""),
            "link": "/raw-materials",
        },
        {
            "key": "customer_credit_days",
            "title": "Customer credit days",
            "done": not no_credit,
            "detail": "Every active customer has credit days."
            if not no_credit
            else f"{len(no_credit)} without credit days (no due dates or reminders): " + ", ".join(no_credit[:5])
            + ("…" if len(no_credit) > 5 else ""),
            "link": "/customers",
        },
    ]
    return {
        "complete": all(item["done"] for item in items),
        "items": items,
        "pending_company_change": (
            {"id": pending.pk, "proposed_by": pending.proposed_by.email, "proposed_by_role": pending.proposed_by_role}
            if pending else None
        ),
    }
