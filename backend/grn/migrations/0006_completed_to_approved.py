from django.db import migrations


def forward(apps, schema_editor):
    GRN = apps.get_model("grn", "GRN")
    GRN.objects.filter(status="COMPLETED").update(status="APPROVED")


class Migration(migrations.Migration):

    dependencies = [("grn", "0005_alter_grn_status")]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
