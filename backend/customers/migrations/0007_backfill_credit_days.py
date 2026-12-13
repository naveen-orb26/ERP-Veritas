import re

from django.db import migrations


def parse_credit_days(text):
    """'45', '30 days', 'Net 30' -> days; 'Advance'/'Immediate'/'On delivery' -> 0;
    anything else stays empty (to be set in the customer master)."""
    text = (text or "").strip().lower()
    if not text:
        return None
    if any(word in text for word in ("advance", "immediate", "on delivery", "cash", "cod")):
        return 0
    numbers = re.findall(r"\d+", text)
    if len(numbers) == 1:
        return int(numbers[0])
    return None


def forwards(apps, schema_editor):
    Customer = apps.get_model("customers", "Customer")
    for customer in Customer.objects.filter(credit_days__isnull=True):
        days = parse_credit_days(customer.credit_terms)
        if days is not None:
            customer.credit_days = days
            customer.save(update_fields=["credit_days"])


class Migration(migrations.Migration):
    dependencies = [("customers", "0006_customer_credit_days")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
