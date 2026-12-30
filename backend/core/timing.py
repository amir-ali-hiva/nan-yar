from datetime import timedelta

from django.db import transaction

from .models import BookingPolicy, Event, Notice, Purchase, TimingChange
from .workflow import cancel_accepted, finish, flag_quality, require


def resolve_time(order, change, user, outcome, now):
    change.outcome = outcome
    change.resolved = now
    change.save(update_fields=["outcome", "resolved"])
    if outcome == "accepted":
        order.promised_at = change.proposed
        return finish(order, user, order.state, "time_accepted")
    result = cancel_accepted(order, user, "delay_cancelled")
    if user:
        Notice.objects.get_or_create(
            user=order.customer, event=order.events.get(version=order.version)
        )
    return result


def propose_time(order, user, data, now):
    action = data["action"]
    require(
        data.get("reason") and order.promised_at and not order.window_id,
        "علت و زمان تعهد لازم است",
    )
    eta = action == "arrival_update"
    require(
        order.state == "dispatched"
        if eta
        else order.state in ("accepted", "preparing", "ready"),
        "مرحله سفارش معتبر نیست",
    )
    require(
        not order.cancel_requested_at
        and not (hasattr(order, "amendment") and not order.amendment.resolved),
        "ابتدا درخواست باز را بررسی کنید",
    )
    policy = BookingPolicy.current()
    if action == "delay_cancel":
        Event.objects.create(purchase=order, actor=user, action="delay_reported")
        TimingChange.objects.create(
            purchase=order,
            actor=user,
            original=order.promised_at,
            proposed=order.promised_at,
            reason=data["reason"],
            outcome="cancelled",
            resolved=now,
        )
        return cancel_accepted(order, user, "delay_cancelled")
    require(data.get("delay_minutes"), "زمان تأخیر لازم است")
    proposed = max(order.promised_at, now) + timedelta(minutes=data["delay_minutes"])
    expires = None
    if not eta:
        require(
            order.timings.count() < policy.timing_limit, "تعداد پیشنهادها تکمیل است"
        )
        require(
            not order.work.filter(released=False, actual_end=None).exists(),
            "پخت تمام نشده است",
        )
        require(
            not order.lines.filter(batch__fresh_until__lte=proposed).exists()
            and all(
                w.actual_end + timedelta(minutes=w.fresh_minutes) > proposed
                for w in order.work.filter(released=False)
            ),
            "زمان جدید از مهلت تازگی می‌گذرد",
        )
        if order.business.production_slots.exists():
            require(
                order.business.production_slots.filter(
                    start__lte=proposed, end__gte=proposed
                ).exists(),
                "خارج از ساعت کاری است",
            )
        expires = now + timedelta(minutes=policy.timing_minutes)
        require(
            expires <= proposed - timedelta(minutes=order.transport_minutes),
            "زمان کافی برای ارسال نیست",
        )
    else:
        flag_quality(order, now)
    TimingChange.objects.create(
        purchase=order,
        actor=user,
        original=order.promised_at,
        proposed=proposed,
        expires=expires,
        reason=data["reason"],
        resolved=now if eta else None,
        outcome="eta" if eta else "",
    )
    return finish(order, user, order.state, action)


def expire_times(now):
    for pk in (
        TimingChange.objects.filter(resolved=None, expires__lte=now)
        .values_list("purchase_id", flat=True)
        .iterator()
    ):
        with transaction.atomic():
            order = Purchase.objects.select_for_update().get(pk=pk)
            change = order.timings.filter(resolved=None, expires__lte=now).first()
            if change:
                resolve_time(order, change, None, "expired", now)
