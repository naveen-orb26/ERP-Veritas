from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    PermissionsMixin,
)
from django.utils import timezone

from .managers import UserManager


class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom User model for ERP where email is used as the login field.
    Includes user roles for access control within the ERP.
    """

    # Hierarchy (highest first), approved by the owner 12 Dec 2026:
    #   admin   - full system access, including user management
    #   board   - all business data, statistics and company performance
    #   manager - operations plus decisions (approvals, prices, invoice drafts)
    #   staff   - data entry across operations; no prices, no analytics
    # Ranks and checks live in core/permissions.py.
    ROLE_CHOICES = [
        ("admin", "Admin"),
        ("board", "Board"),
        ("manager", "Manager"),
        ("staff", "Staff"),
    ]

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True, help_text="Shown in lists and approvals")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="staff")

    # Django-required fields
    is_staff = models.BooleanField(default=False)     # access to Django admin site
    is_active = models.BooleanField(default=True)     # can log in to the system
    date_joined = models.DateTimeField(default=timezone.now)

    # Connect custom manager
    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []  # prompts for only password when creating superusers

    def __str__(self):
        return self.email
