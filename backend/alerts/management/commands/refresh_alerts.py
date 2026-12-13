from django.core.management.base import BaseCommand

from raw_materials.models import RawMaterial


class Command(BaseCommand):
    help = "Re-evaluate every alert condition (low stock; later stages add more). Safe to run any time."

    def handle(self, *args, **options):
        from alerts.services import evaluate_low_stock

        opened = 0
        for material in RawMaterial.objects.all():
            alert = evaluate_low_stock(material, master_change=True, note="Periodic check")
            if alert is not None and alert.status == "OPEN":
                opened += 1
        self.stdout.write(self.style.SUCCESS(f"Low-stock alerts open: {opened}"))
