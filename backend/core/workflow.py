import hashlib
import json
import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import APIException, PermissionDenied

from .models import (
    Address,
    Batch,
    BookingPolicy,
    Business,
    CartLine,
    Event,
    Line,
    Membership,
    Notice,
    Product,
    Purchase,
    Window,
    Zone,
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
    Notice.objects.bulk_create([Notice(user_id=uid, event=event) for uid in recipients])


def reserve_window(
    user, business, window_id, amount, now, quantity, policy, exclude=None
):
    slot = get_object_or_404(
        Window.objects.select_for_update(), business=business, pk=window_id
    )
    require(
        now + timedelta(minutes=business.lead_minutes) <= slot.start,
        "مهلت رزرو تمام شده است",
    )
    require(slot.capacity - slot.used >= amount, "ظرفیت کافی نیست")
    existing = Purchase.objects.filter(customer=user, window__isnull=False).exclude(
        pk=exclude
    )
    require(
        existing.filter(state__in=["reserved", "arrived"], deadline__gt=now).count()
        < policy.active_limit,
        "سقف نوبت‌های فعال تکمیل است",
    )
    day = existing.filter(
        window__start__date=timezone.localdate(slot.start), counts_quota=True
    )
    require(day.count() < policy.daily_count, "سهمیه نوبت روزانه تکمیل است")
    used = day.exclude(state__in=["cancelled", "unresolved"]).aggregate(
        n=Sum("lines__quantity", default=0)
    )["n"]
    require(used + quantity <= policy.daily_loaves, "سهمیه تعداد نان روزانه کافی نیست")
    slot.used += amount
    slot.save(update_fields=["used"])
    return slot


@transaction.atomic
def checkout(user, data):
    User.objects.select_for_update().get(pk=user.pk)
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
    destination = area = ""
    fee = 0
    if "address" in data:
        require(not is_reservation, "رزرو فقط حضوری است")
        address = get_object_or_404(
            Address.objects.select_for_update(), user=user, pk=data["address"]
        )
        require(address.city == business.city, "خارج از محدوده ارسال")
        zone = (
            Zone.objects.select_for_update()
            .filter(business=business, area=address.area)
            .first()
        )
        require(zone, "خارج از محدوده ارسال")
        area, destination, fee = address.area, address.details, zone.fee
        total += fee
    require(total == data["total"], "مبلغ تغییر کرده است")
    now = timezone.now()
    slot = None
    deadline = now + timedelta(minutes=business.response_minutes)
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
        )
        deadline = slot.end + timedelta(minutes=policy.grace)
    item = Purchase.objects.create(
        customer=user,
        business=business,
        window=slot,
        state="reserved" if slot else "pending",
        deadline=deadline,
        total=total,
        area=area,
        destination=destination,
        fee=fee,
        request_id=data["request_id"],
        fingerprint=fingerprint,
    )
    for product in products:
        qty = amounts[product.pk]
        base = dict(
            purchase=item,
            product=product,
            price=product.price,
            name=product.name,
            units=product.units,
        )
        if slot:
            Line.objects.create(**base, quantity=qty)
            continue
        batches = (
            Batch.objects.select_for_update()
            .filter(
                product=product,
                baked__lte=now,
                fresh_until__gt=deadline,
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
        slot.used -= sum(line.quantity * line.units for line in item.lines.all())
        slot.save(update_fields=["used"])
    else:
        for line in item.lines.order_by("batch_id"):
            batch = Batch.objects.select_for_update().get(pk=line.batch_id)
            batch.available += line.quantity
            batch.save(update_fields=["available"])


def finish(item, actor, state, action=None):
    item.state = state
    item.version += 1
    item.failures = 0
    item.blocked_until = None
    item.save()
    record(item, actor, action or state)
    return item


def expire(item):
    if item.state == "pending":
        release(item)
        return finish(item, None, "expired")
    return finish(item, None, "unresolved")


@transaction.atomic
def transition(user, pk, data):
    User.objects.select_for_update().get(pk=user.pk)
    item = get_object_or_404(Purchase.objects.select_for_update(), pk=pk)
    customer = item.customer_id == user.pk
    shop = Business.objects.select_for_update().get(pk=item.business_id)
    if not customer and not (
        shop.approved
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
    require(data["version"] == item.version, "وضعیت تغییر کرده است")
    if customer:
        require(state in ("pending", "reserved"), "در این وضعیت امکان تغییر نیست")
        if action == "cancel":
            late = False
            if item.window_id:
                start = item.window.start
                cutoff = min(
                    start,
                    max(
                        start - timedelta(minutes=30),
                        item.created + timedelta(minutes=5),
                    ),
                )
                late = now > cutoff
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
            )
            release(item)
            item.window = target
            item.deadline = target.end + timedelta(minutes=policy.grace)
            item.changes += 1
            return finish(item, user, "reserved", "moved")
        raise PermissionDenied()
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
    if action in ("checkin", "deliver"):
        if action == "checkin":
            require(item.window.start <= now, "نوبت هنوز شروع نشده است")
        if not verify_handover(item, data.get("code", ""), now):
            return None
    return finish(item, user, target)
