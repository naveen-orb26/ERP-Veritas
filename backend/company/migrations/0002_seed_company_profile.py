"""
Create the company profile with the state the ERP has used so far
(previously hardcoded in core/services/company.py). Every other field is
left for an admin to fill in under Settings → Company.
"""

from django.db import migrations


def seed(apps, schema_editor):
    CompanyProfile = apps.get_model("company", "CompanyProfile")
    if not CompanyProfile.objects.filter(pk=1).exists():
        CompanyProfile.objects.create(pk=1, state="Karnataka")


class Migration(migrations.Migration):

    dependencies = [("company", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
