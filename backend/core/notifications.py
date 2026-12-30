from datetime import timedelta

from django.db import transaction
from django.db.models import F

from .models import BookingPolicy, Delivery, Event, Notice, Purchase, Work

CRITICAL = {
    "reported",
    "bakery_cancelled",
    "amend",
    "correct",
    "timing_proposed",
    "unconfirmed",
}


def reminders_due(now):
    policy = BookingPolicy.current()
    bookings = Purchase.objects.filter(
        state="reserved",
        window__start__gt=now,
        window__start__lte=now + timedelta(minutes=policy.reservation_reminder),
    ).exclude(reminder_window=F("window_id"), reminder_window__isnull=False)
    for pk in bookings.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            item = bookings.select_for_update(of=("self",)).filter(pk=pk).first()
            if item:
                event = Event.objects.create(purchase=item, action="pickup_reminder")
                Notice.objects.create(user_id=item.customer_id, event=event)
                item.reminder_window = item.window_id
                item.save(update_fields=["reminder_window"])
    jobs = Work.objects.filter(
        awaiting_consent=False,
        released=False,
        actual_start=None,
        flagged=False,
        purchase__state__in=["accepted", "preparing"],
        start__lte=now + timedelta(minutes=policy.work_reminder),
    )
    for pk, order_id in jobs.values_list("pk", "purchase_id").iterator():
        with transaction.atomic():
            item = Purchase.objects.select_for_update().get(pk=order_id)
            job = jobs.select_for_update(of=("self",)).filter(pk=pk).first()
            if not job or (job.reminded and job.start > now):
                continue
            late = job.start <= now
            event = Event.objects.create(
                purchase=item, action="work_unconfirmed" if late else "work_reminder"
            )
            recipients = set(
                item.business.members.filter(active=True).values_list(
                    "user_id", flat=True
                )
            )
            if late:
                recipients.add(item.customer_id)
                job.flagged = True
            job.reminded = True
            job.save(update_fields=["flagged", "reminded"])
            Notice.objects.bulk_create(
                [Notice(event=event, user_id=uid) for uid in recipients]
            )


def enqueue(now):
    while True:
        with transaction.atomic():
            batch = list(
                Notice.objects.select_for_update(of=("self",))
                .filter(queued=False)
                .select_related("event")
                .order_by("pk")[:500]
            )
            if not batch:
                return
            deliveries = []
            for note in batch:
                channels = (
                    ["push", "sms"] if note.event.action in CRITICAL else ["push"]
                )
                deliveries.extend(
                    Delivery(notice=note, channel=channel, due=now)
                    for channel in channels
                )
            Delivery.objects.bulk_create(deliveries)
            Notice.objects.filter(pk__in=[n.pk for n in batch]).update(queued=True)


def drain(now, send):
    due = Delivery.objects.filter(status="pending", due__lte=now)
    for pk in due.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            row = due.select_for_update().filter(pk=pk).first()
            if not row:
                continue
            note = row.notice
            order = note.event.purchase
            row.attempts += 1
            if (
                note.user_id != order.customer_id
                and not order.business.members.filter(
                    user_id=note.user_id,
                    active=True,
                    business__approved=True,
                    business__period=order.period,
                ).exists()
            ):
                row.status = "revoked"
            else:
                try:
                    send(row.pk, row.channel, note.user_id, note.event.action)
                except OSError:
                    row.due = now + timedelta(
                        seconds=min(3600, 2 ** min(12, row.attempts))
                    )
                else:
                    row.status = "simulated"
            if row.status != "pending":
                row.finished = now
            row.save()
