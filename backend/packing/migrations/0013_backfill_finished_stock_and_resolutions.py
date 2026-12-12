from django.db import migrations


def backfill_finished_stock_and_resolutions(apps, schema_editor):
    Packet = apps.get_model("packing", "Packet")
    Inspection = apps.get_model("packing", "Inspection")
    ScrapLog = apps.get_model("packing", "ScrapLog")
    InspectionRejectionResolution = apps.get_model("packing", "InspectionRejectionResolution")
    FinishedStockPacket = apps.get_model("finished_stock", "FinishedStockPacket")

    # 1. Backfill FinishedStockPacket for all existing Packets
    for packet in Packet.objects.all():
        target_status = "CONSUMED" if packet.status == "DISPATCHED" else "IN_STOCK"
        stock_entry, created = FinishedStockPacket.objects.get_or_create(
            packet=packet,
            defaults={
                "status": target_status,
                "added_to_stock_date": packet.manufacture_date,
            }
        )
        if not created and stock_entry.status != target_status:
            stock_entry.status = target_status
            stock_entry.save(update_fields=["status"])

    # 2. Backfill InspectionRejectionResolution for historical ScrapLogs
    for scrap in ScrapLog.objects.filter(inspection__isnull=False):
        if not InspectionRejectionResolution.objects.filter(scrap_log=scrap).exists():
            InspectionRejectionResolution.objects.create(
                inspection=scrap.inspection,
                action="SCRAP",
                quantity=scrap.quantity,
                scrap_log=scrap,
                reason=scrap.reason,
                remarks=scrap.remarks,
                resolved_by=scrap.logged_by,
                created_at=scrap.created_at,
            )

    # 3. Identify and backfill any historical MOVE_TO_STOCK packets
    for packet in Packet.objects.filter(remarks__icontains="reclassified to stock"):
        packet.quality_grade = "SECONDS"
        packet.is_rejected_recovery = True
        packet.save(update_fields=["quality_grade", "is_rejected_recovery"])

        if packet.inspection and not InspectionRejectionResolution.objects.filter(packet=packet).exists():
            InspectionRejectionResolution.objects.create(
                inspection=packet.inspection,
                action="MOVE_TO_STOCK",
                quantity=packet.units_in_packet,
                packet=packet,
                reason=packet.remarks,
                remarks=packet.remarks,
                created_at=packet.created_at,
            )


def reverse_backfill(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("packing", "0012_packet_is_rejected_recovery_packet_quality_grade_and_more"),
        ("finished_stock", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            backfill_finished_stock_and_resolutions,
            reverse_code=reverse_backfill,
        ),
    ]
