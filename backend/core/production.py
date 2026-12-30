from datetime import timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s

from .models import ProductionSlot, Work
from .workflow import require


class SlotInput(s.Serializer):
    start = s.DateTimeField()
    end = s.DateTimeField()
    capacity = s.IntegerField(min_value=1, max_value=100000)


def create_slot(shop, data):
    form = SlotInput(data=data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    start, end = values["start"], values["end"]
    require(start < end and end > timezone.now(), "زمان کار نامعتبر است")
    require(
        not shop.production_slots.filter(start__lt=end, end__gt=start).exists(),
        "تداخل با زمان کار دیگر",
    )
    ProductionSlot.objects.create(business=shop, **values)


def minutes(product, quantity, shop):
    first = (
        product.first_minutes
        if product.first_minutes is not None
        else shop.prepare_minutes
    )
    return (
        first + ((quantity - 1) // product.batch_size) * product.extra_minutes
        if product.batch_size
        else first
    )


def schedule(shop, products, amounts, slot_id, transport, now):
    # The caller locks the business before inspecting any resource calendar.
    made = [p for p in products if p.made_to_order]
    openings = shop.production_slots.filter(end__gt=now).order_by("start")
    opening = openings.first()
    scheduled = shop.production_slots.exists()
    serving = opening and opening.start <= now
    require(
        not scheduled or serving or (shop.preorder and slot_id and opening),
        "فروشگاه در حال حاضر بسته است",
    )
    deadline = (opening.start if scheduled and not serving else now) + timedelta(
        minutes=shop.response_minutes
    )
    if not slot_id:
        require(not made, "زمان تولید را انتخاب کنید")
        prep = max(minutes(p, amounts[p.pk], shop) for p in products)
        promised = deadline + timedelta(minutes=prep + transport)
        require(
            not scheduled or promised <= opening.end,
            "فرصت کافی تا پایان کار وجود ندارد",
        )
        return deadline, deadline, promised, []
    require(shop.preorder, "پیش‌سفارش فعال نیست")
    slot = get_object_or_404(
        ProductionSlot.objects.select_for_update(),
        pk=slot_id,
        business=shop,
        end__gt=now,
    )
    total = sum(amounts[p.pk] for p in made)
    require(slot.capacity - slot.used >= total, "ظرفیت تولید کافی نیست")
    latest = slot.end - timedelta(minutes=shop.buffer_minutes + transport)
    ready = [p for p in products if not p.made_to_order]
    starts = []
    if ready:
        prep = max(minutes(p, amounts[p.pk], shop) for p in ready)
        start = latest - timedelta(minutes=prep)
        require(start >= max(deadline, slot.start), "زمان آماده‌سازی این بازه کافی نیست")
        starts.append(start)
    planned = []
    resource_end = {}
    for product in sorted(made, key=lambda p: (p.fresh_minutes or 0, p.pk)):
        qty = amounts[product.pk]
        duration = timedelta(minutes=minutes(product, qty, shop))
        require(
            duration > timedelta() and product.fresh_minutes,
            "مدت پخت و تازگی را تنظیم کنید",
        )
        resource = product.resource or "default"
        end = resource_end.get(resource, latest)
        busy = Work.objects.filter(
            slot=slot, resource=resource, released=False
        ).order_by("-start")
        for prior in busy:
            if prior.end > end - duration and prior.start < end:
                end = prior.start
        start = end - duration
        require(start >= max(deadline, slot.start), "ظرفیت زمانی کافی نیست")
        require(
            end + timedelta(minutes=product.fresh_minutes) > slot.end,
            "زمان دریافت از مهلت تازگی می‌گذرد",
        )
        resource_end[resource] = start
        planned.append(
            Work(
                slot=slot,
                product=product,
                resource=resource,
                quantity=qty,
                start=start,
                end=end,
                fresh_minutes=product.fresh_minutes,
            )
        )
    slot.used += total
    slot.save(update_fields=["used"])
    return deadline, min(starts + [w.start for w in planned]), slot.end, planned


def release_work(item):
    for work in item.work.filter(released=False, actual_start=None).order_by("pk"):
        if item.state != "pending" and work.start <= timezone.now():
            continue
        slot = ProductionSlot.objects.select_for_update().get(pk=work.slot_id)
        slot.used -= work.quantity
        slot.save(update_fields=["used"])
        work.released = True
        work.save(update_fields=["released"])


def stage(item, pk, now):
    work = get_object_or_404(
        Work.objects.select_for_update(), purchase=item, pk=pk, released=False
    )
    require(
        item.state in ("accepted", "preparing") and not work.actual_start,
        "مرحله قابل شروع نیست",
    )
    require(now >= work.slot.start, "شیفت هنوز آغاز نشده است")
    require(
        not Work.objects.filter(
            slot__business=item.business,
            resource=work.resource,
            actual_start__isnull=False,
            actual_end=None,
            released=False,
            purchase__state="preparing",
        ).exists(),
        "منبع در حال استفاده است",
    )
    work.actual_start = now
    work.save(update_fields=["actual_start"])
