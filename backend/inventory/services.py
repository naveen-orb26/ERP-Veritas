"""
Compatibility wrappers. All raw-material stock changes go through
inventory.stock.move_stock, which updates the store row and the ledger
together (the old post_stock_movement wrote only the ledger).
"""

from django.db import transaction

from .stock import move_stock


@transaction.atomic
def post_stock_movement(*, warehouse, material_source, movement_type, direction, quantity, created_by,
                        reference_type="", reference_id=None, remarks=""):
    entry = move_stock(
        warehouse=warehouse, material_source=material_source, movement_type=movement_type,
        quantity=quantity, user=created_by, reference_type=reference_type,
        reference_id=reference_id, remarks=remarks,
    )
    if entry.direction != direction:
        raise ValueError(f"{movement_type} is an {entry.direction} movement, not {direction}.")
    return entry


def manual_stock_receipt(*, warehouse, material_source, quantity, created_by, remarks=""):
    return move_stock(warehouse=warehouse, material_source=material_source, movement_type="MANUAL_RECEIPT",
                      quantity=quantity, user=created_by, remarks=remarks)


def manual_stock_issue(*, warehouse, material_source, quantity, created_by, remarks=""):
    return move_stock(warehouse=warehouse, material_source=material_source, movement_type="MANUAL_ISSUE",
                      quantity=quantity, user=created_by, remarks=remarks)
