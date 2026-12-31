from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s

from .models import (
    Amendment,
    Batch,
    BookingPolicy,
    Event,
    Line,
    Notice,
    Product,
    ProductionSlot,
    Purchase,
    Work,
)
from .workflow import cancel_accepted, finish, require


class Change(s.Serializer):
    line = s.IntegerField(min_value=1)
    keep = s.IntegerField(min_value=0)
    substitute = s.IntegerField(min_value=1, required=False)


def propose(order, user, data, now):
    require(
        order.state in ("accepted", "preparing", "ready")
        and not hasattr(order, "amendment")
        and not order.cancel_requested_at,
        "امکان پیشنهاد اصلاح نیست",
    )
    require(data.get("reason") and data.get("changes"), "علت و اقلام لازم است")
    form = Change(data=data["changes"], many=True)
    form.is_valid(raise_exception=True)
    changes = {r["line"]: r for r in form.validated_data}
    lines = list(order.lines.select_related("product", "batch"))
    require(
        len(changes) == len(form.validated_data)
        and changes.keys() <= {l.pk for l in lines},
        "اقلام تکراری یا نامعتبر است",
    )
    expires = now + timedelta(minutes=BookingPolicy.current().amendment_minutes)
    if order.promised_at:
        expires = min(
            expires, order.promised_at - timedelta(minutes=order.transport_minutes)
        )
    original = []
    proposed = []
    for line in lines:
        original.append(
            dict(
                line=line.pk,
                name=line.name,
                quantity=line.quantity,
                price=line.price,
                ingredients=line.ingredients,
                allergens=line.allergens,
            )
        )
        change = changes.get(line.pk)
        if not change:
            if line.batch_id:
                expires = min(expires, line.batch.fresh_until)
            continue
        keep = change["keep"]
        require(
            line.batch_id and keep < line.quantity, "کاهش باید برای موجودی آماده باشد"
        )
        if keep:
            expires = min(expires, line.batch.fresh_until)
        entry = dict(line=line.pk, keep=keep)
        if "substitute" in change:
            p = get_object_or_404(
                Product.objects.select_for_update(),
                business=order.business,
                active=True,
                pk=change["substitute"],
            )
            require(
                p.pk != line.product_id and p.price <= line.price,
                "جایگزین نباید گران‌تر باشد",
            )
            qty = line.quantity - keep
            if p.made_to_order:
                from .production import schedule

                slot = order.business.production_slots.filter(
                    end=order.promised_at
                ).first()
                require(slot, "بازه تولید سازگار با زمان تحویل نیست")
                _, start, _, planned = schedule(
                    order.business,
                    [p],
                    {p.pk: qty},
                    slot.pk,
                    order.transport_minutes,
                    now,
                )
                expires = min(expires, start)
                job = planned[0]
                job.purchase = order
                job.awaiting_consent = True
                job.save()
                hold = {"work": job.pk, "batch": None}
            else:
                batch = (
                    Batch.objects.select_for_update()
                    .filter(
                        product=p,
                        baked__lte=now,
                        fresh_until__gt=order.promised_at or expires,
                        available__gte=qty,
                    )
                    .order_by("fresh_until", "pk")
                    .first()
                )
                require(batch, "موجودی جایگزین کافی نیست")
                batch.available -= qty
                batch.save(update_fields=["available"])
                hold = {"batch": batch.pk}
            entry["substitute"] = dict(
                product=p.pk,
                name=p.name,
                price=p.price,
                ingredients=p.ingredients,
                allergens=p.allergens,
                quantity=qty,
                **hold,
            )
        proposed.append(entry)
    require(expires > now, "زمان کافی برای اصلاح وجود ندارد")
    Amendment.objects.create(
        purchase=order,
        actor=user,
        reason=data["reason"],
        proposed=proposed,
        original=original,
        expires=expires,
    )
    return finish(order, user, order.state, "amend")


def resolve(order, user, outcome, removed=()):
    amendment = order.amendment
    require(not amendment.resolved, "درخواست قبلاً بررسی شده است")
    choices = {c["line"]: c for c in amendment.proposed}
    require(
        set(removed) <= {key for key, v in choices.items() if "substitute" in v},
        "جایگزین نامعتبر است",
    )
    total = order.fee
    remaining = 0
    needs_production = False
    for line in list(order.lines.all()):
        choice = choices.get(line.pk)
        if choice:
            keep = choice["keep"]
            alt = choice.get("substitute")
            if alt:
                accepted = outcome == "accepted" and line.pk not in removed
                if "work" in alt:
                    work = Work.objects.select_for_update().get(
                        pk=alt["work"],
                        purchase=order,
                        awaiting_consent=True,
                        released=False,
                    )
                    if accepted:
                        require(not work.at_risk, "زمان تولید جایگزین کافی نیست")
                        needs_production = True
                    else:
                        slot = ProductionSlot.objects.select_for_update().get(
                            pk=work.slot_id
                        )
                        slot.used -= work.quantity
                        slot.save(update_fields=["used"])
                        work.released = True
                    work.awaiting_consent = False
                    work.save(update_fields=["released", "awaiting_consent"])
                if accepted:
                    Line.objects.create(
                        purchase=order,
                        batch_id=alt["batch"],
                        work_id=alt.get("work"),
                        product_id=alt["product"],
                        name=alt["name"],
                        ingredients=alt["ingredients"],
                        allergens=alt["allergens"],
                        price=alt["price"],
                        quantity=alt["quantity"],
                        units=1,
                    )
                    total += alt["quantity"] * alt["price"]
                    remaining += alt["quantity"]
                elif alt["batch"] is not None:
                    batch = Batch.objects.select_for_update().get(pk=alt["batch"])
                    batch.available += alt["quantity"]
                    batch.save(update_fields=["available"])
            line.quantity = keep
            if keep:
                line.save(update_fields=["quantity"])
            else:
                line.delete()
        total += line.quantity * line.price
        remaining += line.quantity
    amendment.removed = list(removed)
    amendment.outcome = outcome if remaining else "empty"
    amendment.resolved = timezone.now()
    amendment.save()
    if outcome == "accepted" and remaining:
        order.total = total
        state = (
            "preparing" if needs_production and order.state == "ready" else order.state
        )
        return finish(order, user, state, "amend_accepted")
    return cancel_accepted(order, user, "stock_shortfall")


def sweep(now):
    for pk in (
        Amendment.objects.filter(resolved=None)
        .values_list("purchase_id", flat=True)
        .iterator()
    ):
        with transaction.atomic():
            order = Purchase.objects.select_for_update().get(pk=pk)
            change = order.amendment
            if change.resolved:
                continue
            if now >= change.expires:
                resolve(order, None, "expired")
            elif (
                not change.reminded
                and change.expires - change.created > timedelta(minutes=5)
                and change.expires - now <= timedelta(minutes=5)
            ):
                change.reminded = True
                change.save(update_fields=["reminded"])
                event = Event.objects.create(purchase=order, action="amend_reminder")
                Notice.objects.create(event=event, user=order.customer)
