from django.core.exceptions import ValidationError

from .models import CompanyProfile


def get_company_profile():
    profile = CompanyProfile.current()
    if profile is None:
        raise ValidationError("The company profile is not set up. An admin must complete it under Settings → Company.")
    return profile


def get_company_state():
    state = (get_company_profile().state or "").strip()
    if not state:
        raise ValidationError("The company state is not set. An admin must complete it under Settings → Company.")
    return state
