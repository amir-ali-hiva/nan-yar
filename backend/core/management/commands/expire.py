from datetime import timedelta

from core.amendments import sweep
from core.models import (
    Challenge,
    Event,
    HandoverCase,
    Notice,
    Purchase,
    Session,
    StockReview,
)
from core.payments import expire_corrections, refer_due_refunds
from core.workflow import expire, flag_quality, process_attendance, timeout_cancel
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        now = timezone.now()
        from core.timing import expire_times
        expire_times(now)
        sweep(now)
        process_attendance(now)
        expire_corrections(now)
        refer_due_refunds(now)
        due = Purchase.objects.filter(
            state__in=["pending", "reserved"], deadline__lte=now
        )
        for pk in (
            due.order_by("pk").values_list("pk", flat=True).iterator(chunk_size=500)
        ):
            with transaction.atomic():
                item = due.select_for_update().filter(pk=pk).first()
                if item:
                    expire(item)
        active = Purchase.objects.filter(
            state__in=["accepted", "preparing", "ready", "dispatched"]
        )
        due_ids = (
            active.filter(
                Q(lines__batch__fresh_until__lte=now)
                | Q(work__actual_end__isnull=False),
                quality_flagged_at=None,
            )
            .values_list("pk", flat=True)
            .distinct()
        )
        pending = active.filter(cancel_requested_at__isnull=False).values_list(
            "pk", flat=True
        )
        for pk in due_ids.union(pending).iterator():
            with transaction.atomic():
                item = active.select_for_update().filter(pk=pk).first()
                if item:
                    timeout_cancel(item, now)
                    flag_quality(item, now)
        reminders = StockReview.objects.filter(
            resolved=None, reminded=False, opened__lte=now - timedelta(minutes=30)
        )
        for pk in reminders.values_list("pk", flat=True).iterator():
            with transaction.atomic():
                review = reminders.select_for_update().filter(pk=pk).first()
                if review:
                    event = Event.objects.create(
                        purchase=review.purchase, action="stock_reminder"
                    )
                    Notice.objects.bulk_create(
                        [
                            Notice(event=event, user_id=uid)
                            for uid in review.purchase.business.members.filter(
                                active=True
                            ).values_list("user_id", flat=True)
                        ]
                    )
                    review.reminded = True
                    review.save(update_fields=["reminded"])
        for pk in (
            HandoverCase.objects.filter(
                escalated=None, resolved=None, opened__lte=now - timedelta(hours=24)
            )
            .values_list("purchase_id", flat=True)
            .iterator()
        ):
            with transaction.atomic():
                item = Purchase.objects.select_for_update().get(pk=pk)
                if HandoverCase.objects.filter(
                    purchase=item, resolved=None, escalated=None
                ).update(escalated=now):
                    Event.objects.create(purchase=item, action="handover_escalated")
        from core.notifications import enqueue, reminders_due
        reminders_due(now)
        enqueue(now)
        Challenge.objects.filter(sent__lte=now - timedelta(minutes=2)).delete()
        Session.objects.filter(expires__lte=now).delete()
