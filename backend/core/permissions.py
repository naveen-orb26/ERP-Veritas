"""
Role hierarchy and API access control (P2-A, approved by the owner 12 Dec 2026).

    admin (4) > board (3) > manager (2) > staff (1)

- staff:   data entry across operations (production, inspection, packing,
           stock handling, dispatch, goods receipt). Reads master data and
           orders without prices. No analytics, no invoice drafts.
- manager: everything staff does, plus decisions: masters, sales orders and
           prices, order approvals, surplus/shortage decisions, production
           requests/job cards, stock allocation and rework, PO and GRN
           approval, Tally invoice drafts.
- board:   everything a manager can do, plus statistics, analytics and
           company performance.
- admin:   everything, including user management.

A higher role always includes everything a lower role can do.

Usage on a view:

    permission_classes = [RoleAccess]
    read_role = "staff"          # GET/HEAD/OPTIONS (default "staff")
    write_role = "manager"       # other methods (default "staff")
    action_roles = {"confirm": "manager", "mark_in_production": "staff"}

`action_roles` overrides both defaults for a named viewset action.
"""

from rest_framework.permissions import BasePermission


SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

ROLE_RANK = {
    "staff": 1,
    "manager": 2,
    "board": 3,
    "admin": 4,
}


def role_rank(user):
    if not user or not user.is_authenticated:
        return 0
    return ROLE_RANK.get(getattr(user, "role", None), 0)


def has_role(user, minimum_role):
    """True when the user's role is at or above `minimum_role`."""
    return role_rank(user) >= ROLE_RANK[minimum_role]


def can_see_prices(user):
    """Prices, amounts and money values are hidden from staff."""
    return has_role(user, "manager")


class RoleAccess(BasePermission):
    """Minimum role per HTTP method / viewset action, configured on the view."""

    message = "Your role does not have access to this action."

    def required_role(self, request, view):
        action = getattr(view, "action", None)
        overrides = getattr(view, "action_roles", None) or {}
        if action in overrides:
            return overrides[action]
        if request.method in SAFE_METHODS:
            return getattr(view, "read_role", "staff")
        return getattr(view, "write_role", "staff")

    def has_permission(self, request, view):
        return has_role(request.user, self.required_role(request, view))


# --------------------------------------------------
# Fixed minimum-role classes
# --------------------------------------------------

class MinimumRole(BasePermission):

    minimum_role = "admin"
    message = "Your role does not have access to this action."

    def has_permission(self, request, view):
        return has_role(request.user, self.minimum_role)


class IsStaff(MinimumRole):
    minimum_role = "staff"


class IsManagerOrAbove(MinimumRole):
    minimum_role = "manager"


class IsBoardOrAbove(MinimumRole):
    """Analytics, statistics and company performance."""
    minimum_role = "board"


class IsAdmin(MinimumRole):
    minimum_role = "admin"


# Names used by existing code, mapped onto the hierarchy.
IsEmployee = IsStaff
IsManager = IsManagerOrAbove
ManagerOrAbove = IsManagerOrAbove
IsOwner = IsBoardOrAbove
FinancialAccess = IsBoardOrAbove
