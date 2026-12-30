from datetime import datetime, time, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s

from .models import BookingPolicy, Purchase, Shift, Window


class ShiftInput(s.Serializer):
    start = s.DateTimeField()
    end = s.DateTimeField()
    minutes = s.ChoiceField(choices=[15, 30, 45, 60], default=30)
    total = s.IntegerField(min_value=1, max_value=100000)
    share = s.IntegerField(min_value=1, max_value=99)


def release_time(shop, day, first, policy):
    if shop.horizon == 1:
        return first - timedelta(minutes=policy.same_day_lead)
    date = day - timedelta(days=shop.horizon - 1)
    return timezone.make_aware(datetime.combine(date, time(shop.release_hour)))


def available(slot, shop, now, policy):
    day = timezone.localdate(slot.start)
    if day >= timezone.localdate(now) + timedelta(
        days=min(shop.horizon, policy.horizon_max)
    ):
        return False
    if not slot.shift_id:
        return policy.online_max is None
    shift = slot.shift
    return (
        not shift.closed
        and slot.release_at <= now
        and slot.end + timedelta(minutes=policy.grace) <= shift.end
        and policy.online_min is not None
        and policy.online_max is not None
        and policy.online_min <= shift.share <= policy.online_max
    )


def create_shift(shop, user, data, now):
    from .workflow import require

    form = ShiftInput(data=data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    policy = BookingPolicy.current()
    start, end = values["start"], values["end"]
    day = timezone.localdate(start)
    require(
        start > now
        and start < end
        and timezone.localdate(end - timedelta(microseconds=1)) == day,
        "زمان شیفت نامعتبر است",
    )
    require(shop.horizon <= policy.horizon_max, "افق رزرو خارج از بازه است")
    require(
        policy.online_min is not None
        and policy.online_max is not None
        and policy.online_min <= values["share"] <= policy.online_max,
        "محدوده سهم آنلاین را مدیریت سامانه تعیین می‌کند",
    )
    from .capacity import definition, install

    pools, capacity = definition(
        shop, data.get("pools", []), values["total"], values["share"]
    )
    require(capacity > 0, "ظرفیت آنلاین کافی نیست")
    require(
        not shop.shifts.filter(closed=None, start__lt=end, end__gt=start).exists(),
        "تداخل با شیفت دیگر",
    )
    require(
        not shop.windows.filter(start__lt=end, end__gt=start).exists(),
        "تداخل با نوبت‌های موجود",
    )
    shift = Shift.objects.create(business=shop, actor=user, **values)
    first = (
        shop.shifts.filter(start__date=day, closed=None).order_by("start").first().start
    )
    release = release_time(shop, day, first, policy)
    if shop.horizon == 1:
        shop.windows.filter(
            start__date=day, shift__closed=None, shift__isnull=False
        ).update(release_at=release)
    duration = timedelta(minutes=shift.minutes)
    slots = []
    while start + duration + timedelta(minutes=policy.grace) <= end:
        if start >= now + timedelta(minutes=shop.lead_minutes):
            slots.append(
                Window(
                    shift=shift,
                    business=shop,
                    start=start,
                    end=start + duration,
                    capacity=capacity,
                    release_at=release,
                )
            )
        start += duration
    require(slots, "هیچ بازه‌ای با مهلت مراجعه در شیفت جا نمی‌شود")
    Window.objects.bulk_create(slots)
    install(slots, pools)
    return len(slots)


def close_shift(shop, user, data, now):
    from .workflow import finish, release, require, restore

    shift = get_object_or_404(
        Shift.objects.select_for_update(),
        business=shop,
        pk=s.IntegerField(min_value=1).run_validation(data.get("id")),
        closed=None,
    )
    emergency = s.BooleanField().run_validation(data.get("emergency"))
    reason = s.CharField(max_length=500).run_validation(data.get("reason"))
    affected = list(
        Purchase.objects.select_for_update(of=("self",))
        .filter(window__shift=shift, state="reserved", deadline__gt=now)
        .order_by("pk")
    )
    require(
        data.get("affected") == len(affected),
        "تعداد نوبت‌ها تغییر کرده است. دوباره بررسی کنید",
    )
    if emergency:
        for item in affected:
            release(item)
            restore(item, bakery=True)
            item.counts_quota = False
            finish(item, user, "bakery_cancelled")
    shift.closed = now
    shift.closed_by = user
    shift.reason = reason
    shift.emergency = emergency
    shift.save()
    return len(affected)
