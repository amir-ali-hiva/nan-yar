from datetime import timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s

from .models import BookingPolicy, ProductionSlot, Work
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
    policy = BookingPolicy.current()
    deadline = (opening.start if scheduled and not serving else now) + timedelta(
        minutes=policy.response_for(shop)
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
    latest = slot.end - timedelta(minutes=policy.buffer_for(shop) + transport)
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
        require(
            not product.bread_type or product.bread_type.permits(product.fresh_minutes),
            "مهلت تازگی محصول را بررسی کنید",
        )
        resource = product.resource or "default"
        end = resource_end.get(resource, latest)
        busy = Work.objects.filter(
            slot=slot, resource=resource, released=False
        ).order_by("-start")
        for prior in busy:
            require(
                not (prior.actual_start and not prior.actual_end and prior.end <= now)
                and not prior.at_risk,
                "ظرفیت منبع تا رفع تأخیر مشخص نیست",
            )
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
                original_resource=resource,
                alternatives=[v for v in product.alternatives if v != resource],
                original_start=start,
                original_end=end,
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
        if (
            item.state != "pending"
            and (work.original_start or work.start) <= timezone.now()
        ):
            continue
        slot = ProductionSlot.objects.select_for_update().get(pk=work.slot_id)
        slot.used -= work.quantity
        slot.save(update_fields=["used"])
        work.released = True
        work.save(update_fields=["released"])


def replan(slot, resource, now):
    # The caller locks the business before starting or finishing any stage.
    jobs = list(
        Work.objects.select_for_update(of=("self",))
        .select_related("purchase")
        .filter(
            slot=slot,
            resource=resource,
            released=False,
            actual_end=None,
            purchase__state__in=["pending", "accepted", "preparing"],
        )
        .order_by("start", "pk")
    )
    cursor = now
    for job in jobs:
        if job.actual_start:
            cursor = max(cursor, job.actual_start + (job.end - job.start))
    for job in jobs:
        if job.actual_start:
            continue
        duration = job.end - job.start
        start = max(job.start, cursor)
        end = start + duration
        limit = job.purchase.promised_at - timedelta(
            minutes=job.purchase.transport_minutes
        )
        if end > limit:
            if not job.at_risk and job.purchase.state != "pending":
                from .models import Event, Notice

                event = Event.objects.create(
                    purchase=job.purchase, action="production_risk"
                )
                Notice.objects.create(user_id=job.purchase.customer_id, event=event)
            job.at_risk = True
            job.save(update_fields=["at_risk"])
        elif start != job.start or job.at_risk:
            if not job.original_start:
                job.original_start, job.original_end = job.start, job.end
                job.original_resource = job.resource
            job.start, job.end = start, end
            job.at_risk = False
            job.save()
        cursor = end


def stage(item, pk, now, resource=None):
    work = get_object_or_404(
        Work.objects.select_for_update(),
        purchase=item,
        pk=pk,
        released=False,
        awaiting_consent=False,
    )
    require(
        item.state in ("accepted", "preparing") and not work.actual_start,
        "مرحله قابل شروع نیست",
    )
    old = work.resource
    if resource and resource != old:
        require(resource in work.alternatives, "منبع جایگزین مجاز نیست")
        end = now + (work.end - work.start)
        require(
            end + timedelta(minutes=item.transport_minutes) <= item.promised_at
            and not Work.objects.filter(
                slot=work.slot,
                resource=resource,
                released=False,
                start__lt=end,
                end__gt=now,
            ).exists(),
            "زمان جایگزین کافی نیست",
        )
        work.resource = resource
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
    duration = work.end - work.start
    if not work.original_start:
        work.original_start, work.original_end = work.start, work.end
        work.original_resource = old
    if resource and resource != old:
        work.start, work.end = now, now + duration
    work.actual_start = now
    work.at_risk = (
        now + (work.end - work.start) + timedelta(minutes=item.transport_minutes)
        > item.promised_at
    )
    work.save()
    replan(work.slot, work.resource, now)
    if old != work.resource:
        replan(work.slot, old, now)
