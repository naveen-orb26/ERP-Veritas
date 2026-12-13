"""
A job card that is completed or cancelled no longer needs stock: close its
open shortage alerts. Kept here so the (frozen) production code is untouched.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender="production.Production")
def close_shortages_of_inactive_job_card(sender, instance, **kwargs):
    from production.materials import ACTIVE_STATUSES

    if instance.status in ACTIVE_STATUSES:
        return
    from alerts.models import Alert
    from alerts.services import resolve_alert

    for alert in Alert.objects.filter(
        kind=Alert.KIND_MATERIAL_SHORTAGE, status=Alert.STATUS_OPEN, job_card_material__production=instance
    ):
        resolve_alert(alert.key, resolution=f"Job card {instance.job_card_number} is {instance.get_status_display()}.")
