from django.core.management.base import BaseCommand

from raw_materials.models import RawMaterial


class Command(BaseCommand):
    help = "Re-evaluate every alert condition (low stock; later stages add more). Safe to run any time."

    def handle(self, *args, **options):
        from alerts.services import evaluate_low_stock
        from production.materials import evaluate_shortages

        opened = 0
        for material in RawMaterial.objects.all():
            alert = evaluate_low_stock(material, master_change=True, note="Periodic check")
            if alert is not None and alert.status == "OPEN":
                opened += 1
            evaluate_shortages(material)
        from alerts.models import Alert

        shortages = Alert.objects.filter(kind=Alert.KIND_MATERIAL_SHORTAGE, status=Alert.STATUS_OPEN).count()
        self.stdout.write(self.style.SUCCESS(f"Low-stock alerts open: {opened}; job card shortages open: {shortages}"))
