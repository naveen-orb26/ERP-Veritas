from django.db import migrations


def backfill_phase3a_data(apps, schema_editor):
    SalesOrderLine = apps.get_model("sales", "SalesOrderLine")
    ScrapLog = apps.get_model("packing", "ScrapLog")
    Packet = apps.get_model("packing", "Packet")
    FinishedStockPacket = apps.get_model("finished_stock", "FinishedStockPacket")
    Dispatch = apps.get_model("dispatch", "Dispatch")

    # 1. Backfill SalesOrderLine agreed_fulfilment_quantity
    for line in SalesOrderLine.objects.all():
        if line.agreed_fulfilment_quantity is None:
            line.agreed_fulfilment_quantity = line.quantity
            line.save(update_fields=["agreed_fulfilment_quantity"])

    # 2. Backfill ScrapLog snapshots & UOM
    for scrap in ScrapLog.objects.all():
        updated_fields = []
        if not scrap.scrap_number:
            scrap.scrap_number = f"SCRAP-{scrap.id:05d}"
            updated_fields.append("scrap_number")
        if scrap.created_at and not scrap.scrap_date:
            scrap.scrap_date = scrap.created_at.date()
            updated_fields.append("scrap_date")
        if scrap.product:
            if not scrap.product_code_snapshot:
                scrap.product_code_snapshot = scrap.product.sr_number
                updated_fields.append("product_code_snapshot")
            if not scrap.unit_of_measurement:
                scrap.unit_of_measurement = scrap.product.base_unit
                updated_fields.append("unit_of_measurement")
        if scrap.batch:
            if not scrap.batch_number_snapshot:
                scrap.batch_number_snapshot = scrap.batch.batch_number
                updated_fields.append("batch_number_snapshot")
            if scrap.batch.production:
                if not scrap.job_card:
                    scrap.job_card = scrap.batch.production
                    updated_fields.append("job_card")
                if not scrap.job_card_number_snapshot:
                    scrap.job_card_number_snapshot = scrap.batch.production.job_card_number
                    updated_fields.append("job_card_number_snapshot")
                if not scrap.production_request and scrap.batch.production.production_request:
                    scrap.production_request = scrap.batch.production.production_request
                    updated_fields.append("production_request")
        if updated_fields:
            scrap.save(update_fields=updated_fields)

    # 3. Backfill Packet provenance & reservation status
    for pkt in Packet.objects.all():
        updated_pkt_fields = []
        if pkt.allocation_type == "ORDER" and pkt.sales_order_line:
            if not pkt.originating_sales_order_line:
                pkt.originating_sales_order_line = pkt.sales_order_line
                updated_pkt_fields.append("originating_sales_order_line")
            if pkt.status == "AVAILABLE" and pkt.reservation_status == "UNRESERVED":
                pkt.reservation_status = "RESERVED"
                updated_pkt_fields.append("reservation_status")
        if pkt.inspection and pkt.inspection.batch:
            if not pkt.originating_batch:
                pkt.originating_batch = pkt.inspection.batch
                updated_pkt_fields.append("originating_batch")
            if pkt.inspection.batch.production and not pkt.originating_job_card:
                pkt.originating_job_card = pkt.inspection.batch.production
                updated_pkt_fields.append("originating_job_card")
        if updated_pkt_fields:
            pkt.save(update_fields=updated_pkt_fields)

    # 4. Synchronize FinishedStockPacket status with reservation
    for fsp in FinishedStockPacket.objects.select_related("packet").all():
        if fsp.packet:
            desired_status = fsp.status
            if fsp.packet.status == "DISPATCHED":
                desired_status = "CONSUMED"
            elif fsp.packet.allocation_type == "ORDER" and fsp.packet.status == "AVAILABLE":
                desired_status = "RESERVED"
            elif fsp.packet.allocation_type == "STOCK" and fsp.packet.status == "AVAILABLE":
                desired_status = "IN_STOCK"
            if fsp.status != desired_status:
                fsp.status = desired_status
                fsp.save(update_fields=["status"])

    # 5. Ensure Dispatch status
    Dispatch.objects.filter(status__isnull=True).update(status="DISPATCHED")
    Dispatch.objects.filter(status="").update(status="DISPATCHED")


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("packing", "0014_inspection_is_reinspection_and_more"),
        ("sales", "0006_salesorderline_agreed_excess_unit_price_and_more"),
        ("finished_stock", "0003_alter_finishedstockpacket_status_and_more"),
        ("dispatch", "0005_dispatch_delivered_date_dispatch_delivery_notes_and_more"),
        ("production", "0016_production_is_rework_production_is_shortage_recovery_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_phase3a_data, reverse_noop),
    ]
