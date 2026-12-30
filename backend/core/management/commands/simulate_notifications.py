from core.notifications import drain, enqueue
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help="Simulate queued push and critical SMS locally without delivery acknowledgments."

    def handle(self,*args,**kwargs):
        if not settings.LOCAL:
            raise CommandError("Local environment only")
        now=timezone.now()
        enqueue(now)
        def simulate(key,channel,user_id,action):
            self.stdout.write(f"SIMULATED {key} {channel} {action}")
        drain(now,simulate)
