from datetime import timedelta

from django.db import migrations


def forwards(apps, schema_editor):
    SalesInvoice = apps.get_model("invoicing", "SalesInvoice")
    for invoice in SalesInvoice.objects.filter(draft_status="POSTED_TO_TALLY", tally_invoice_date__isnull=False):
        days = invoice.customer.credit_days
        if days is None:
            continue
        invoice.credit_days = days
        invoice.due_date = invoice.tally_invoice_date + timedelta(days=days)
        invoice.save(update_fields=["credit_days", "due_date"])


class Migration(migrations.Migration):
    dependencies = [
        ("invoicing", "0005_salesinvoice_credit_days_salesinvoice_paid_on_and_more"),
        ("customers", "0007_backfill_credit_days"),
    ]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
