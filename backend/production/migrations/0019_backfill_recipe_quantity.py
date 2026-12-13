"""Existing job card materials were copied from the recipe unscaled."""

from django.db import migrations
from django.db.models import F


def backfill(apps, schema_editor):
    JobCardMaterial = apps.get_model("production", "JobCardMaterial")
    JobCardMaterial.objects.filter(recipe_quantity__isnull=True).update(recipe_quantity=F("required_quantity"))


class Migration(migrations.Migration):

    dependencies = [("production", "0018_jobcardmaterial_recipe_quantity")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
