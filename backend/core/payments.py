from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Adjustment,
    AdjustmentDispute,
    BookingPolicy,
    Correction,
    Dispute,
    Event,
    Membership,
    Notice,
    Purchase,
    Receipt,
    Refund,
    RefundReview,
)
from .workflow import require


class Collection(s.Serializer):
    method = s.ChoiceField(choices=Receipt.METHODS)
    amount = s.IntegerField(min_value=1, max_value=10**11)


class Objection(s.Serializer):
    reason = s.ChoiceField(choices=["amount", "duplicate", "other"])
    explanation = s.CharField(max_length=1000)


def effective(receipt):
    return receipt.amount + sum(
        a.delta for a in Adjustment.objects.filter(correction__receipt=receipt)
    )


def notify(receipt, actor, action):
    item = receipt.purchase
    event = Event.objects.create(purchase=item, actor=actor, action=action)
    staff = item.business.members.filter(
        active=True, role__in=["owner", "manager"]
    ).exclude(user_id=item.customer_id)
    Notice.objects.bulk_create(
        [
            Notice(event=event, user_id=uid)
            for uid in staff.values_list("user_id", flat=True)
        ]
    )
    return Notice.objects.create(event=event, user_id=item.customer_id)


def apply_change(change, actor):
    change.status = "approved"
    change.resolved = timezone.now()
    change.save()
    Adjustment.objects.create(correction=change, delta=change.proposed - change.before)
    notify(change.receipt, actor, "corrected")


def escalate(change, now):
    if change.status != "customer":
        return False
    policy = BookingPolicy.current()
    seen = change.notice.viewed_at
    limit = change.opened + timedelta(hours=policy.unseen_hours)
    if not seen or seen >= limit:
        due = limit
    else:
        due = seen + timedelta(hours=policy.correction_hours)
        if (
            not change.reminded
            and seen + timedelta(hours=policy.correction_reminder_hours) <= now < due
        ):
            notify(change.receipt, None, "correction_reminder")
            change.reminded = True
            change.save(update_fields=["reminded"])
    if now < due:
        return False
    change.status = "support"
    change.save()
    notify(change.receipt, None, "correction_review")
    return True


def expire_corrections(now):
    for pk in (
        Correction.objects.filter(status="customer")
        .values_list("pk", flat=True)
        .iterator()
    ):
        with transaction.atomic():
            change = Correction.objects.select_for_update().get(pk=pk)
            escalate(change, now)


@transaction.atomic
def support_decide(pk, actor, approve):
    ref = Correction.objects.get(pk=pk)
    Receipt.objects.select_for_update().get(pk=ref.receipt_id)
    change = Correction.objects.select_for_update().get(pk=pk)
    if (
        change.status != "support"
        or not change.decision.strip()
        or actor.pk == change.requester_id
        or (change.courier_id and actor.username == change.courier.phone)
    ):
        return False
    change.support = actor
    if approve:
        apply_change(change, actor)
    else:
        change.status = "rejected"
        change.resolved = timezone.now()
        change.save()
        notify(change.receipt, actor, "correction_rejected")
    return True


def refer_refund(refund, actor, reason):
    case, created = RefundReview.objects.get_or_create(
        refund=refund, resolved=None, defaults=dict(actor=actor, reason=reason)
    )
    if created:
        notify(refund.receipt, actor, "refund_review")
    return case


def overdue(refund, now):
    if (
        refund.status == "requested"
        and now >= refund.created + timedelta(hours=48)
        and not refund.reviews.exists()
    ):
        refer_refund(refund, None, "مهلت پاسخ فروشنده پایان یافت")
        return True
    return False


def refer_due_refunds(now):
    due = Refund.objects.filter(
        status="requested", created__lte=now - timedelta(hours=48), reviews__isnull=True
    )
    for pk in due.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            overdue(Refund.objects.select_for_update().get(pk=pk), now)


def negotiate(receipt, user, role, customer, action, data, now):
    if not customer and role not in ("owner", "manager"):
        raise PermissionDenied()
    if action == "request_refund":
        if not customer:
            raise PermissionDenied()
        key = s.UUIDField().run_validation(data.get("request_id"))
        amount = s.IntegerField(min_value=1, max_value=10**11).run_validation(
            data.get("amount")
        )
        reason = s.CharField(max_length=500).run_validation(data.get("reason"))
        prior = Refund.objects.filter(request_id=key).first()
        if prior:
            require(
                prior.receipt_id == receipt.pk
                and prior.requested == amount
                and prior.reason == reason
                and prior.reporter_id == user.pk,
                "شناسه تکراری است",
            )
            return
        require(
            amount + sum(r.amount for r in receipt.refunds.all()) <= effective(receipt),
            "مجموع بازپرداخت بیش از مبلغ وصول است",
        )
        Refund.objects.create(
            receipt=receipt,
            reporter=user,
            amount=amount,
            requested=amount,
            reason=reason,
            request_id=key,
            status="requested",
        )
    else:
        pk = s.IntegerField(min_value=1).run_validation(data.get("id"))
        refund = get_object_or_404(
            Refund.objects.select_for_update(), receipt=receipt, pk=pk
        )
        if overdue(refund, now):
            return
        if action == "escalate_refund":
            require(refund.status != "confirmed", "بازپرداخت تأیید شده است")
            reason = s.CharField(max_length=500).run_validation(data.get("reason"))
            refer_refund(refund, user, reason)
            return
        require(
            not refund.reviews.filter(resolved=None).exists(),
            "در انتظار بررسی پشتیبانی",
        )
        if (
            action in ("accept_refund", "offer_refund")
            and not customer
            and refund.status == "requested"
        ):
            refund.responded = now
            if action == "offer_refund":
                amount = s.IntegerField(min_value=1).run_validation(data.get("amount"))
                require(amount < refund.requested, "پیشنهاد باید کمتر از درخواست باشد")
                refund.offered = amount
                refund.status = "offered"
            else:
                refund.agreed = now
                refund.status = "pending"
        elif action == "accept_offer" and customer and refund.status == "offered":
            refund.amount = refund.offered
            refund.agreed = now
            refund.status = "pending"
        else:
            raise PermissionDenied()
        require(
            refund.amount + sum(r.amount for r in receipt.refunds.exclude(pk=pk))
            <= effective(receipt)
            or refund.status == "offered",
            "مبلغ وصول تغییر کرده است",
        )
        refund.save()
    notify(receipt, user, action)


def finance(item, user, action, data):
    customer = user.pk == item.customer_id
    role = None
    if not customer:
        member = get_object_or_404(
            Membership.objects.select_for_update(),
            business=item.business,
            user=user,
            active=True,
            business__approved=True,
        )
        role = member.role
    receipt = get_object_or_404(Receipt.objects.select_for_update(), purchase=item)
    now = timezone.now()
    if action in (
        "request_refund",
        "accept_refund",
        "offer_refund",
        "accept_offer",
        "escalate_refund",
    ):
        negotiate(receipt, user, role, customer, action, data, now)
        return receipt
    if action in ("correct", "refund"):
        if customer:
            raise PermissionDenied()
        amount = s.IntegerField(
            min_value=int(action == "refund"), max_value=10**11
        ).run_validation(data.get("amount"))
        reason = s.CharField(max_length=500).run_validation(data.get("reason"))
        current = effective(receipt)
        if action == "correct":
            require(
                amount != current
                and not receipt.corrections.filter(resolved=None).exists(),
                "مبلغ تکراری یا درخواست باز است",
            )
            change = Correction.objects.create(
                receipt=receipt,
                requester=user,
                before=current,
                proposed=amount,
                reason=reason,
                status="customer" if role in ("owner", "manager") else "seller",
            )
            change.notice = notify(receipt, user, "correct")
            change.save(update_fields=["notice"])
        else:
            if role not in ("owner", "manager"):
                raise PermissionDenied()
            key = s.UUIDField().run_validation(data.get("request_id"))
            prior = Refund.objects.filter(request_id=key).first()
            if prior:
                require(
                    prior.receipt_id == receipt.pk
                    and prior.requested is None
                    and prior.reporter_id == user.pk
                    and prior.amount == amount
                    and prior.reason == reason,
                    "شناسه تکراری است",
                )
                return receipt
            require(
                amount + sum(r.amount for r in receipt.refunds.all()) <= current,
                "مجموع بازپرداخت بیش از مبلغ وصول است",
            )
            Refund.objects.create(
                receipt=receipt,
                reporter=user,
                amount=amount,
                reason=reason,
                request_id=key,
            )
            notify(receipt, user, action)
        return receipt
    pk = s.IntegerField(min_value=1).run_validation(data.get("id"))
    if action in ("approve_correction", "reject_correction"):
        change = get_object_or_404(
            Correction.objects.select_for_update(), receipt=receipt, pk=pk
        )
        if escalate(change, now):
            return receipt
        if (
            change.requester_id == user.pk
            or (change.courier_id and change.courier.phone == user.username)
            or not (
                (customer and change.status == "customer")
                or (role in ("owner", "manager") and change.status == "seller")
            )
        ):
            raise PermissionDenied()
        change.reviewer = user
        contested = (
            Dispute.objects.filter(receipt=receipt, resolved=None).exists()
            or AdjustmentDispute.objects.filter(
                adjustment__correction__receipt=receipt, resolved=None
            ).exists()
        )
        if action == "approve_correction" and not contested:
            apply_change(change, user)
        else:
            change.status = "support" if customer or contested else "rejected"
            if change.status == "rejected":
                change.resolved = now
            change.save()
            notify(receipt, user, action)
    elif action == "dispute_adjustment":
        if not customer:
            raise PermissionDenied()
        adjustment = get_object_or_404(Adjustment, correction__receipt=receipt, pk=pk)
        require(
            not hasattr(adjustment, "dispute")
            and timezone.localdate()
            <= timezone.localdate(adjustment.issued)
            + timedelta(days=BookingPolicy.current().dispute_days),
            "مهلت اعتراض تمام شده یا اعتراض ثبت شده است",
        )
        objection = Objection(data=data)
        objection.is_valid(raise_exception=True)
        AdjustmentDispute.objects.create(
            adjustment=adjustment, **objection.validated_data
        )
        notify(receipt, user, action)
    else:
        refund = get_object_or_404(
            Refund.objects.select_for_update(), receipt=receipt, pk=pk
        )
        require(
            not refund.reviews.filter(resolved=None).exists(),
            "در انتظار بررسی پشتیبانی",
        )
        if (
            action == "report_refund"
            and role in ("owner", "manager")
            and refund.status == "pending"
        ):
            refund.status = "reported"
            refund.reported = now
        elif (
            action in ("confirm_refund", "dispute_refund")
            and customer
            and refund.status in ("reported", "disputed")
        ):
            refund.status = "confirmed" if action == "confirm_refund" else "disputed"
            refund.answered = now
            if action == "dispute_refund":
                refer_refund(refund, user, "اعتراض به بازپرداخت گزارش‌شده")
        else:
            raise PermissionDenied()
        refund.save()
        notify(receipt, user, action)
    return receipt


def receipt_view(receipt):
    dispute = getattr(receipt, "dispute", None)
    changes = sorted(receipt.corrections.all(), key=lambda c: c.pk)
    return dict(
        original=receipt.amount,
        amount=receipt.amount
        + sum(c.adjustment.delta for c in changes if hasattr(c, "adjustment")),
        corrections=[
            dict(
                id=c.pk,
                before=c.before,
                courier_request=bool(c.courier_id),
                amount=c.proposed,
                status=c.status,
                opened=c.opened,
                reason=c.reason,
                adjustment=c.adjustment.pk if hasattr(c, "adjustment") else None,
                issued=c.adjustment.issued if hasattr(c, "adjustment") else None,
                disputed=hasattr(c, "adjustment") and hasattr(c.adjustment, "dispute"),
            )
            for c in changes
        ],
        refunds=[
            {
                **{
                    k: getattr(r, k)
                    for k in (
                        "id",
                        "amount",
                        "reason",
                        "status",
                        "reported",
                        "answered",
                        "requested",
                        "offered",
                        "agreed",
                        "responded",
                    )
                },
                "respond_by": r.created + timedelta(hours=48)
                if r.status == "requested"
                else None,
                "review": any(not case.resolved for case in r.reviews.all()),
                "decisions": [
                    case.decision for case in r.reviews.all() if case.resolved
                ],
            }
            for r in receipt.refunds.all()
        ],
        method=receipt.method,
        issued=receipt.issued,
        confirmed=bool(receipt.confirmed_at)
        and not any(hasattr(c, "adjustment") for c in changes),
        original_confirmed=bool(receipt.confirmed_at),
        disputed=bool(dispute),
        resolution=dispute.decision if dispute and dispute.resolved else None,
    )


class Payments(APIView):
    @transaction.atomic
    def post(self, request, pk, action):
        item = get_object_or_404(
            Purchase.objects.select_for_update(), pk=pk, window__isnull=True
        )
        customer = item.customer_id == request.user.pk
        if not customer and item.period != item.business.period:
            raise PermissionDenied()
        if action in (
            "correct",
            "approve_correction",
            "reject_correction",
            "dispute_adjustment",
            "refund",
            "request_refund",
            "accept_refund",
            "offer_refund",
            "accept_offer",
            "escalate_refund",
            "report_refund",
            "confirm_refund",
            "dispute_refund",
        ):
            return Response(
                receipt_view(finance(item, request.user, action, request.data))
            )
        if action == "collect":
            if (
                customer
                or not Membership.objects.select_for_update()
                .filter(
                    user=request.user,
                    business=item.business,
                    active=True,
                    business__approved=True,
                )
                .exists()
            ):
                raise PermissionDenied()
            require(
                item.state
                in (
                    "ready",
                    "dispatched",
                    "completed",
                    "unconfirmed",
                    "disputed_delivery",
                ),
                "هنوز امکان ثبت وجه نیست",
            )
            require(not hasattr(item, "receipt"), "رسید قبلاً ثبت شده است")
            data = Collection(data=request.data)
            data.is_valid(raise_exception=True)
            receipt = Receipt.objects.create(
                purchase=item, collector=request.user, **data.validated_data
            )
        else:
            if not customer:
                raise PermissionDenied()
            receipt = get_object_or_404(
                Receipt.objects.select_for_update(), purchase=item
            )
            require(not hasattr(receipt, "dispute"), "اعتراض قبلاً ثبت شده است")
            if action == "confirm":
                require(
                    not Adjustment.objects.filter(correction__receipt=receipt).exists(),
                    "رسید اصلاح شده است",
                )
                require(not receipt.confirmed_at, "قبلاً تأیید شده است")
                receipt.confirmed_at = timezone.now()
                receipt.save(update_fields=["confirmed_at"])
            elif action == "dispute":
                require(
                    timezone.localdate()
                    <= timezone.localdate(receipt.issued)
                    + timedelta(days=BookingPolicy.current().dispute_days),
                    "مهلت عادی اعتراض تمام شده است",
                )
                data = Objection(data=request.data)
                data.is_valid(raise_exception=True)
                Dispute.objects.create(receipt=receipt, **data.validated_data)
            else:
                return Response(status=404)
        # Payment events have their own stream. Do not change a live handover code.
        from .models import Event, Notice

        event = Event.objects.create(
            purchase=item, actor=request.user, action=action, version=None
        )
        recipients = (
            [item.customer_id]
            if not customer
            else list(
                item.business.members.filter(
                    active=True, role__in=["owner", "manager"]
                ).values_list("user_id", flat=True)
            )
        )
        Notice.objects.bulk_create(
            [Notice(event=event, user_id=uid) for uid in recipients]
        )
        return Response(receipt_view(receipt))
