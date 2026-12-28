from core.models import Purchase, Session
from core.workflow import expire
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        now = timezone.now()
        due = Purchase.objects.filter(
            state__in=["pending", "reserved"], deadline__lte=now
        )
        for pk in list(due.values_list("pk", flat=True)[:500]):
            with transaction.atomic():
                item = due.select_for_update().filter(pk=pk).first()
                if item:
                    expire(item)
        Session.objects.filter(expires__lte=now).delete()
