"""Reporting is analytics: board and admin only (see core/permissions.py)."""

from core.permissions import IsBoardOrAbove, IsManagerOrAbove

IsOwnerOrAdmin = IsBoardOrAbove

__all__ = ["IsOwnerOrAdmin", "IsBoardOrAbove", "IsManagerOrAbove"]
