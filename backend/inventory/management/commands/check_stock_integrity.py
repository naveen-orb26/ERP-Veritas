from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import Q, Sum

from inventory.models import StockLedger
from raw_materials.models import RawMaterialInventory


class Command(BaseCommand):
    help = "Verify every raw-material stock row equals its ledger (IN - OUT). Read-only."

    def handle(self, *args, **options):
        problems = 0
        for row in RawMaterialInventory.objects.select_related("warehouse", "material_source"):
            totals = StockLedger.objects.filter(warehouse=row.warehouse, material_source=row.material_source).aggregate(
                inward=Sum("quantity", filter=Q(direction="IN")), outward=Sum("quantity", filter=Q(direction="OUT"))
            )
            net = (totals["inward"] or Decimal("0")) - (totals["outward"] or Decimal("0"))
            ok = net == row.current_quantity and row.current_quantity >= 0 and row.reserved_quantity <= row.current_quantity
            if not ok:
                problems += 1
                self.stdout.write(self.style.ERROR(
                    f"{row.material_source.sm_code} @ {row.warehouse.warehouse_code}: "
                    f"stock {row.current_quantity}, ledger {net}, reserved {row.reserved_quantity}"
                ))
        if problems:
            self.stdout.write(self.style.ERROR(f"{problems} stock row(s) do not match the ledger."))
        else:
            self.stdout.write(self.style.SUCCESS("All stock rows match the ledger."))
