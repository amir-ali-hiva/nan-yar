import hashlib
import json
import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import APIException, PermissionDenied

from .models import (
    Address,
    AttendanceCase,
    Batch,
    BookingPolicy,
    Business,
    CartLine,
    CourierGrant,
    Entitlement,
    Event,
    HandoverCase,
    Line,
    Membership,
    Notice,
    Product,
    Purchase,
    Shortfall,
    StockReview,
    Window,
    Work,
)


class Conflict(APIException):
    status_code = 409
    default_detail = "وضعیت تغییر کرده است. دوباره بررسی کنید"


def require(condition, detail):
    if not condition:
        raise Conflict(detail)


def code(item):
    # Dispatch changes the order version, but the code already shown at ready
    # must remain valid until handover. Moving a reservation rotates its code.
    key = f"{item.pk}/{item.request_id}/{item.changes}"
    return str(
        int(salted_hmac("handover", key, algorithm="sha256").hexdigest(), 16) % 1000000
    ).zfill(6)


def verify_handover(item, submitted, now):
    require(not item.blocked_until or item.blocked_until <= now, "کمی صبر کنید")
    if not secrets.compare_digest(code(item).encode(), submitted.encode()):
        item.failures += 1
        if item.failures >= 5:
            item.blocked_until = now + timedelta(minutes=5)
            item.failures = 0
        item.save(update_fields=["failures", "blocked_until"])
        return None
    return True


def record(item, user, action):
    event = Event.objects.create(
        actor=user, purchase=item, action=action, version=item.version
    )
    recipients = (
        [item.customer_id]
        if user != item.customer
        else list(
            item.business.members.filter(active=True).values_list("user_id", flat=True)
        )
    )
    if action in ("reserved", "moved"):
        recipients.append(item.customer_id)
    if user is None:
        recipients.extend(
            item.business.members.filter(active=True).values_list("user_id", flat=True)
        )
    Notice.objects.bulk_create(
        [Notice(user_id=uid, event=event) for uid in set(recipients)]
    )


def attendance_summary(user, now):
    policy = BookingPolicy.current()
    recent = Event.objects.filter(
        purchase__customer=user,
        purchase__window__isnull=False,
        action="late_cancel",
        at__gt=now - timedelta(days=policy.late_days),
        at__lte=now,
    ).count()
    confirmed = Purchase.objects.filter(
        customer=user, window__isnull=False, state="no_show"
    ).count()
    return dict(
        late=recent,
        days=policy.late_days,
        group=policy.late_group,
        equivalent=recent // policy.late_group,
        confirmed_all_time=confirmed,
    )


def cancellation_cutoff(item, start=None):
    start = start or item.window.start
    return min(
        start,
        max(
            start - timedelta(minutes=30),
            item.created + timedelta(minutes=item.correction_minutes),
        ),
    )


def bread_key(row):
    return (
        f"type-{row.bread_type_id}"
        if row.bread_type_id
        else f"product-{row.product_id if isinstance(row, Line) else row.pk}"
    )


def restore(item, bakery=False, appeal=False):
    if not item.entitlement_id:
        return
    credit = Entitlement.objects.select_for_update().get(pk=item.entitlement_id)
    today = timezone.localdate()
    if appeal or (bakery and not credit.quantities and today == credit.expires):
        credit.expires = max(credit.expires, today + timedelta(days=1))
    credit.consumed = False
    credit.save()


def shortfall(item, user, data):
    delivered = data.get("delivered", {})
    lines = list(item.lines.all())
    require(
        data.get("reason") and set(delivered) == {str(l.pk) for l in lines},
        "علت و تعداد تحویل هر نان لازم است",
    )
    missing = {}
    total = 0
    for line in lines:
        n = delivered[str(line.pk)]
        require(0 <= n <= line.quantity, "تعداد نامعتبر است")
        line.delivered = n
        total += line.price * n
        if n < line.quantity:
            key = bread_key(line)
            missing[key] = missing.get(key, 0) + line.quantity - n
    require(missing, "کسری ثبت نشده است")
    Line.objects.bulk_update(lines, ["delivered"])
    Shortfall.objects.create(purchase=item, seller=user, reason=data["reason"])
    item.total = total
    if not sum(delivered.values()):
        item.counts_quota = False
        restore(item, bakery=True)
        release(item)
        return finish(item, user, "bakery_cancelled")
    if not item.entitlement_id or not item.entitlement.quantities:
        Entitlement.objects.create(
            original=item,
            expires=timezone.localdate(item.window.start),
            quantities=missing,
        )
    return finish(item, user, "completed")


def reserve_window(
    user,
    business,
    window_id,
    amount,
    now,
    quantity,
    policy,
    exclude=None,
    credit=None,
    selection=None,
):
    slot = get_object_or_404(
        Window.objects.select_for_update(), business=business, pk=window_id
    )
    require(
        now + timedelta(minutes=business.lead_minutes) <= slot.start,
        "مهلت رزرو تمام شده است",
    )
    from .shifts import available

    require(available(slot, business, now, policy), "این بازه هنوز قابل رزرو نیست")
    require(slot.capacity - slot.used >= amount, "ظرفیت کافی نیست")
    existing = Purchase.objects.filter(customer=user, window__isnull=False).exclude(
        pk=exclude
    )
    require(
        existing.filter(state__in=["reserved", "arrived"], deadline__gt=now).count()
        < policy.active_limit,
        "سقف نوبت‌های فعال تکمیل است",
    )
    date = timezone.localdate(slot.start)
    day = existing.filter(window__start__date=date)
    ordinary = day.filter(counts_quota=True, entitlement=None).count()
    if credit:
        require(
            date <= credit.expires and date >= timezone.localdate(credit.issued),
            "تاریخ خارج از اعتبار است",
        )
        if credit.quantities:
            if exclude:
                require(
                    date
                    == timezone.localdate(
                        Purchase.objects.get(pk=exclude).window.start
                    ),
                    "تغییر روز جبران مجاز نیست",
                )
            else:
                chosen = {}
                for product, n in selection:
                    key = bread_key(product)
                    chosen[key] = chosen.get(key, 0) + n
                require(
                    all(n <= credit.quantities.get(k, 0) for k, n in chosen.items()),
                    "نوع یا تعداد جبران مجاز نیست",
                )
                credit.quantities = chosen
        elif not exclude:
            first = (
                Entitlement.objects.filter(
                    original__customer=user,
                    consumed=False,
                    expires__gte=date,
                    quantities={},
                )
                .order_by("expires", "pk")
                .first()
            )
            require(
                ordinary >= policy.daily_count and first == credit,
                "ابتدا سهمیه عادی یا اعتبار نزدیک‌تر را انتخاب کنید",
            )
        credit.consumed = True
        credit.save()
    else:
        require(ordinary < policy.daily_count, "سهمیه نوبت روزانه تکمیل است")
    counted = Line.objects.filter(
        purchase__in=day.filter(state__in=["reserved", "arrived", "completed"])
    )
    used = counted.aggregate(n=Sum(Coalesce("delivered", "quantity"), default=0))["n"]
    if selection:
        for product, n in selection:
            kind = product.bread_type
            if kind and kind.daily_limit is not None:
                prior = counted.filter(bread_type=kind).aggregate(
                    n=Sum(Coalesce("delivered", "quantity"), default=0)
                )["n"]
                require(
                    prior + sum(q for p, q in selection if p.bread_type_id == kind.pk)
                    <= kind.daily_limit,
                    "سقف روزانه نوع نان تکمیل است",
                )
    require(used + quantity <= policy.daily_loaves, "سهمیه تعداد نان روزانه کافی نیست")
    from .capacity import allocate

    allocate(slot, selection)
    slot.used += amount
    slot.save(update_fields=["used"])
    return slot


@transaction.atomic
def checkout(user, data):
    # Serialize account changes without blocking foreign keys from other actors'
    # notices while they hold the same business lock.
    User.objects.select_for_update(no_key=True).get(pk=user.pk)
    fingerprint = hashlib.sha256(
        json.dumps(data, sort_keys=True, default=str).encode()
    ).hexdigest()
    old = Purchase.objects.filter(customer=user, request_id=data["request_id"]).first()
    if old:
        require(old.fingerprint == fingerprint, "شناسه درخواست تکراری است")
        return old
    business = get_object_or_404(
        Business.objects.select_for_update(),
        pk=data["business"],
        approved=True,
        paused=False,
    )
    if business.members.filter(user=user, active=True).exists():
        raise PermissionDenied("خرید از کسب‌وکار خود مجاز نیست")
    is_reservation = business.kind == "subsidized"
    require(is_reservation == bool(data.get("window")), "نوع خرید نامعتبر است")
    amounts = {row["product"]: row["quantity"] for row in data["items"]}
    require(len(amounts) == len(data["items"]), "محصول تکراری است")
    products = list(
        Product.objects.select_for_update()
        .filter(business=business, pk__in=amounts, active=True)
        .order_by("pk")
    )
    require(len(products) == len(amounts), "محصول در دسترس نیست")
    total = sum(p.price * amounts[p.pk] for p in products)
    require(
        is_reservation or total >= business.minimum, "مبلغ کالا کمتر از حداقل سفارش است"
    )
    destination = area = ""
    fee = transport = 0
    if "address" in data:
        require(not is_reservation, "رزرو فقط حضوری است")
        address = get_object_or_404(
            Address.objects.select_for_update(), user=user, pk=data["address"]
        )
        from .location import quote

        coverage = quote(business, address)
        require(coverage, "خارج از محدوده ارسال")
        fee, transport, distance_km = coverage
        area, destination = address.area, address.details
        total += fee
    else:
        require(
            business.pickup_enabled and not business.pickup_suspended,
            "دریافت حضوری غیرفعال است",
        )
    delivery = "address" in data
    require(total == data["total"], "مبلغ تغییر کرده است")
    now = timezone.now()
    slot = None
    credit = None
    if "entitlement" in data:
        require(is_reservation, "اعتبار مخصوص نوبت است")
        credit = get_object_or_404(
            Entitlement.objects.select_for_update(),
            original__customer=user,
            pk=data["entitlement"],
            consumed=False,
        )
    planned = []
    promised = cutoff = None
    if not is_reservation:
        from .production import schedule

        deadline, cutoff, promised, planned = schedule(
            business, products, amounts, data.get("production_slot"), transport, now
        )
    else:
        require(not data.get("production_slot"), "شناسه زمان نامعتبر است")
    if is_reservation:
        policy = BookingPolicy.current()
        require(sum(amounts.values()) <= policy.per_order, "تعداد بیش از سقف رزرو است")
        slot = reserve_window(
            user,
            business,
            data["window"],
            sum(p.units * amounts[p.pk] for p in products),
            now,
            sum(amounts.values()),
            policy,
            credit=credit,
            selection=[(p, amounts[p.pk]) for p in products],
        )
        deadline = slot.end + timedelta(minutes=policy.grace)
    if "expected_start" in data:
        require(
            cutoff == data["expected_start"],
            "زمان تولید تغییر کرده است. دوباره بررسی کنید",
        )
    item = Purchase.objects.create(
        customer=user,
        business=business,
        window=slot,
        period=business.period,
        entitlement=credit,
        state="reserved" if slot else "pending",
        deadline=deadline,
        correction_minutes=policy.correction_minutes if slot else 0,
        original_cutoff=cutoff,
        promised_at=promised,
        transport_minutes=transport,
        total=total,
        area=area,
        destination=destination,
        destination_city=address.city if delivery else "",
        destination_point=[address.latitude, address.longitude]
        if delivery and address.latitude is not None
        else [],
        distance_km=distance_km if delivery else None,
        instructions=address.instructions if delivery else "",
        fee=fee,
        request_id=data["request_id"],
        fingerprint=fingerprint,
    )
    for work in planned:
        work.purchase = item
    Work.objects.bulk_create(planned)
    for product in products:
        qty = amounts[product.pk]
        base = dict(
            purchase=item,
            product=product,
            bread_type=product.bread_type,
            ingredients=product.ingredients,
            allergens=product.allergens,
            price=product.price,
            name=product.name,
            units=product.units,
        )
        if slot or product.made_to_order:
            Line.objects.create(
                **base,
                quantity=qty,
                work=next(
                    (job for job in planned if job.product_id == product.pk), None
                ),
            )
            continue
        batches = (
            Batch.objects.select_for_update()
            .filter(
                product=product,
                baked__lte=now,
                fresh_until__gt=promised,
                available__gt=0,
            )
            .order_by("fresh_until", "pk")
        )
        for batch in batches:
            take = min(qty, batch.available)
            batch.available -= take
            batch.save(update_fields=["available"])
            Line.objects.create(**base, quantity=take, batch=batch)
            qty -= take
            if not qty:
                break
        require(not qty, "موجودی کافی نیست")
    record(item, user, item.state)
    if not slot:
        for product_id, quantity in amounts.items():
            CartLine.objects.filter(
                customer=user, product_id=product_id, quantity=quantity
            ).delete()
    return item


def release(item):
    if item.window_id:
        slot = Window.objects.select_for_update().get(pk=item.window_id)
        from .capacity import allocate

        lines = list(item.lines.all())
        allocate(slot, [(line, line.quantity) for line in lines], -1)
        slot.used -= sum(line.quantity * line.units for line in lines)
        slot.save(update_fields=["used"])
    else:
        from .production import release_work

        release_work(item)
        for line in item.lines.filter(batch__isnull=False).order_by("batch_id"):
            batch = Batch.objects.select_for_update().get(pk=line.batch_id)
            batch.available += line.quantity
            batch.save(update_fields=["available"])


def finish(item, actor, state, action=None):
    if item.state != state:
        item.failures = 0
        item.blocked_until = None
    if state in ("completed", "cancelled", "unconfirmed"):
        CourierGrant.objects.filter(purchase=item, revoked=False).update(revoked=True)
    if (
        state in ("completed", "bakery_cancelled")
        and item.state != "unconfirmed"
        and item.state != "disputed_delivery"
    ):
        item.period = Business.objects.get(pk=item.business_id).period
    item.state = state
    item.version += 1
    item.save()
    record(item, actor, action or state)
    return item


def expire(item):
    if item.state == "pending":
        release(item)
        return finish(item, None, "expired")
    return finish(item, None, "unresolved")


def unconfirmed(item, reason, actor=None, courier=None):
    require(
        (item.state == "ready" and not item.destination) or item.state == "dispatched",
        "امکان ثبت این گزارش نیست",
    )
    require(
        reason and not item.cancel_requested_at,
        "علت الزامی است و درخواست لغو نباید باز باشد",
    )
    flag_quality(item, timezone.now())
    HandoverCase.objects.create(
        purchase=item, reporter=actor, courier=courier, reason=reason
    )
    return finish(item, actor, "unconfirmed")


def flag_quality(item, now):
    if item.quality_flagged_at or not (
        item.lines.filter(batch__fresh_until__lte=now).exists()
        or any(
            w.actual_end + timedelta(minutes=w.fresh_minutes) <= now
            for w in item.work.filter(actual_end__isnull=False)
        )
    ):
        return False
    item.quality_flagged_at = now
    item.save(update_fields=["quality_flagged_at"])
    event = Event.objects.create(purchase=item, action="quality_issue")
    recipients = set(
        item.business.members.filter(active=True).values_list("user_id", flat=True)
    )
    recipients.add(item.customer_id)
    Notice.objects.bulk_create([Notice(event=event, user_id=uid) for uid in recipients])
    return True


def timeout_cancel(item, now):
    if item.cancel_requested_at and now >= item.cancel_requested_at + timedelta(
        minutes=BookingPolicy.current().cancel_response_minutes
    ):
        item.cancel_requested_at = None
        return finish(item, None, item.state, "cancel_timeout")


def cancel_accepted(item, user, state="cancelled"):
    from .production import release_work

    release_work(item)
    if (
        item.lines.filter(batch__isnull=False).exists()
        or item.work.filter(released=False).exists()
    ):
        StockReview.objects.create(purchase=item)
    item.cancel_requested_at = None
    return finish(item, user, state)


@transaction.atomic
def transition(user, pk, data):
    User.objects.select_for_update(no_key=True).get(pk=user.pk)
    shop_id = get_object_or_404(Purchase.objects.only("business_id"), pk=pk).business_id
    shop = Business.objects.select_for_update().get(pk=shop_id)
    item = get_object_or_404(Purchase.objects.select_for_update(), pk=pk, business=shop)
    customer = item.customer_id == user.pk
    if not customer and not (
        shop.approved
        and item.period == shop.period
        and Membership.objects.select_for_update()
        .filter(business=shop, user=user, active=True)
        .exists()
    ):
        raise PermissionDenied()
    now = timezone.now()
    state = item.state
    action = data["action"]
    if state in ("pending", "reserved") and item.deadline <= now:
        return expire(item)
    from .timing import propose_time, resolve_time

    timing = item.timings.filter(resolved=None).first()
    if timing and now >= timing.expires:
        return resolve_time(item, timing, None, "expired", now)
    if timeout_cancel(item, now):
        return item
    require(data["version"] == item.version, "وضعیت تغییر کرده است")
    if timing:
        require(
            customer and action in ("accept_time", "decline_time", "cancel"),
            "پیشنهاد زمان در انتظار پاسخ مشتری است",
        )
        return resolve_time(
            item,
            timing,
            user,
            "accepted" if action == "accept_time" else "declined",
            now,
        )
    if not customer and action in ("timing_proposed", "arrival_update", "delay_cancel"):
        return propose_time(item, user, data, now)
    if (
        customer
        and state == "unconfirmed"
        and action in ("confirm_delivery", "dispute_delivery")
    ):
        case = HandoverCase.objects.select_for_update().get(purchase=item)
        if action == "confirm_delivery":
            case.resolved = now
            case.save()
            return finish(item, user, "completed")
        case.escalated = case.escalated or now
        case.disputed = now
        case.save()
        return finish(item, user, "disputed_delivery")
    if not customer and action == "unconfirmed":
        return unconfirmed(item, data.get("reason"), actor=user)
    from .amendments import propose, resolve

    if not customer and action == "amend":
        return propose(item, user, data, now)
    change = getattr(item, "amendment", None)
    if change and not change.resolved:
        if now >= change.expires:
            return resolve(item, None, "expired")
        if customer and action in ("accept_change", "reject_change", "cancel"):
            return resolve(
                item,
                user,
                "accepted" if action == "accept_change" else "rejected",
                data.get("removed", []),
            )
        require(
            action in ("prepare", "ready", "start_work", "end_work"),
            "اصلاح سفارش در انتظار پاسخ مشتری است",
        )
    if not item.destination and state in ("accepted", "preparing", "ready"):
        if not customer and action == "change_pickup":
            require(
                shop.kind == "home"
                and not shop.pickup_suspended
                and shop.pickup_enabled,
                "تغییر نشانی ممکن نیست",
            )
            require(
                shop.members.filter(
                    user=user, role__in=["owner", "manager"], active=True
                ).exists(),
                "دسترسی ندارید",
            )
            proposed = shop.separate_pickup or shop.pickup
            require(
                proposed
                and proposed != item.agreed_pickup
                and not item.proposed_pickup,
                "نشانی جدید لازم است",
            )
            item.proposed_pickup = proposed
            return finish(item, user, state, action)
        if customer and action in ("accept_pickup", "decline_pickup"):
            require(
                item.proposed_pickup and not shop.pickup_suspended,
                "درخواست تغییر یافت نشد",
            )
            if action == "accept_pickup":
                item.agreed_pickup = item.proposed_pickup
            item.proposed_pickup = ""
            return finish(item, user, state, action)
    if state == "arrived" and not customer and action == "shortfall":
        return shortfall(item, user, data)
    if state == "unresolved" and not customer and action == "report_absence":
        require(data.get("reason"), "علت گزارش لازم است")
        AttendanceCase.objects.create(
            purchase=item, reporter=user, reason=data["reason"]
        )
        return finish(item, user, "reported")
    if state in ("reported", "referred") and customer and action == "appeal":
        require(data.get("reason"), "شرح اعتراض لازم است")
        case = item.attendance
        deadline = appeal_deadline(case)
        require(not deadline or now < deadline, "مهلت اعتراض تمام شده است")
        case.escalated = case.escalated or now
        case.appealed = now
        case.explanation = data["reason"]
        case.save()
        return finish(item, user, "appealed")
    if customer and action == "cancel" and state in ("accepted", "preparing", "ready"):
        if item.original_cutoff and now < item.original_cutoff:
            return cancel_accepted(item, user)
        require(not item.cancel_requested_at, "درخواست لغو در انتظار پاسخ است")
        item.cancel_requested_at = now
        return finish(item, user, state, "cancel_requested")
    if customer:
        require(state in ("pending", "reserved"), "در این وضعیت امکان تغییر نیست")
        if action == "cancel":
            late = False
            if item.window_id:
                late = now > cancellation_cutoff(item)
                if not late:
                    restore(item)
            item.counts_quota = late
            release(item)
            return finish(
                item, user, "cancelled", "late_cancel" if late else "cancelled"
            )
        if action == "move" and state == "reserved":
            policy = BookingPolicy.current()
            require(
                not shop.paused
                and shop.approved
                and item.changes < policy.moves
                and item.window.start >= now + timedelta(minutes=30),
                "تغییر نوبت ممکن نیست",
            )
            require(
                data.get("window") and item.window_id != data["window"],
                "بازه دیگری انتخاب کنید",
            )
            size = sum(line.quantity * line.units for line in item.lines.all())
            target = reserve_window(
                user,
                shop,
                data["window"],
                size,
                now,
                sum(l.quantity for l in item.lines.all()),
                policy,
                item.pk,
                credit=item.entitlement,
                selection=[(l, l.quantity) for l in item.lines.all()],
            )
            if "expected_late" in data:
                require(
                    data["expected_late"]
                    == (now > cancellation_cutoff(item, target.start)),
                    "مهلت لغو تغییر کرد. دوباره زمان را بررسی کنید",
                )
            release(item)
            item.window = target
            item.deadline = target.end + timedelta(minutes=policy.grace)
            item.changes += 1
            return finish(item, user, "reserved", "moved")
        raise PermissionDenied()
    if action in ("start_work", "end_work"):
        from .production import replan, stage

        require(data.get("work"), "مرحله لازم است")
        if action == "start_work":
            stage(item, data["work"], now, data.get("resource"))
        else:
            require(state == "preparing", "مرحله فعال نیست")
            work = get_object_or_404(
                Work,
                purchase=item,
                pk=data["work"],
                actual_start__isnull=False,
                actual_end=None,
            )
            work.actual_end = now
            work.at_risk = False
            work.save(update_fields=["actual_end", "at_risk"])
            replan(work.slot, work.resource, now)
        return finish(item, user, "preparing", action)
    if action == "prepare":
        require(
            not item.work.filter(released=False).exists(),
            "ابتدا مرحله تولید را ثبت کنید",
        )
    if action == "ready":
        require(
            not item.work.filter(released=False, actual_end=None).exists(),
            "پخت تمام نشده است",
        )
    if action in ("approve_cancel", "deny_cancel"):
        require(item.cancel_requested_at, "درخواست لغو یافت نشد")
        if action == "approve_cancel":
            return cancel_accepted(item, user)
        item.cancel_requested_at = None
        return finish(item, user, state, "cancel_denied")
    if action in ("dispatch", "deliver"):
        require(not item.cancel_requested_at, "ابتدا درخواست لغو را بررسی کنید")
    if state == "pending" and action == "reject":
        release(item)
        return finish(item, user, "rejected")
    states = {
        ("pending", "accept"): "accepted",
        ("accepted", "prepare"): "preparing",
        ("preparing", "ready"): "ready",
        ("ready", "deliver"): "completed",
        ("ready", "dispatch"): "dispatched",
        ("dispatched", "deliver"): "completed",
        ("reserved", "checkin"): "arrived",
        ("arrived", "complete"): "completed",
    }
    target = states.get((state, action))
    if action == "dispatch":
        require(item.destination, "این سفارش حضوری است")
    if action == "deliver" and item.destination:
        require(state == "dispatched", "ابتدا ارسال را ثبت کنید")
    require(target, "عملیات در این وضعیت مجاز نیست")
    if action == "complete":
        item.lines.update(delivered=F("quantity"))
    if action == "accept" and not item.destination:
        require(
            shop.pickup_enabled and not shop.pickup_suspended,
            "دریافت حضوری غیرفعال است",
        )
        item.agreed_pickup = shop.separate_pickup or shop.pickup
    if not item.window_id and action in (
        "accept",
        "prepare",
        "ready",
        "dispatch",
        "deliver",
    ):
        flag_quality(item, now)
    if action in ("checkin", "deliver"):
        if action == "checkin":
            require(item.window.start <= now, "نوبت هنوز شروع نشده است")
        if not verify_handover(item, data.get("code", ""), now):
            return None
    return finish(item, user, target)


def appeal_deadline(case):
    seen = (
        Notice.objects.filter(
            event__purchase=case.purchase,
            event__action="reported",
            user=case.purchase.customer,
        )
        .values_list("viewed_at", flat=True)
        .first()
    )
    if seen and seen < case.reported + timedelta(
        hours=BookingPolicy.current().unseen_hours
    ):
        return seen + timedelta(hours=BookingPolicy.current().appeal_hours)


def process_attendance(now):
    for pk in (
        Purchase.objects.filter(state="reported")
        .values_list("pk", flat=True)
        .iterator()
    ):
        with transaction.atomic():
            item = (
                Purchase.objects.select_for_update()
                .filter(pk=pk, state="reported")
                .first()
            )
            if not item:
                continue
            case = item.attendance
            deadline = appeal_deadline(case)
            if deadline and deadline <= now:
                case.resolved = now
                case.save()
                finish(item, None, "no_show")
            elif not deadline and now >= case.reported + timedelta(
                hours=BookingPolicy.current().unseen_hours
            ):
                case.escalated = now
                case.save()
                finish(item, None, "referred")


@transaction.atomic
def decide_attendance(pk, reviewer, upheld):
    item = Purchase.objects.select_for_update().get(pk=pk)
    case = AttendanceCase.objects.select_for_update().get(purchase=item)
    if case.resolved or not case.escalated or not case.decision.strip():
        return False
    if upheld:
        item.counts_quota = False
        today = timezone.localdate()
        if item.entitlement_id:
            restore(item, appeal=today > timezone.localdate(item.window.start))
        elif today > timezone.localdate(item.window.start):
            Entitlement.objects.create(
                original=item,
                expires=today + timedelta(days=BookingPolicy.current().credit_days),
            )
    case.resolved = timezone.now()
    case.reviewer = reviewer
    case.save()
    finish(item, reviewer, "excused" if upheld else "no_show")
    return True
