from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AccessRequest,
    AccessView,
    BookingPolicy,
    Business,
    Event,
    Membership,
    Notice,
    Purchase,
)
from .workflow import require

FIELDS = ("phone", "address", "point")


def eligible(order, member):
    from .views import CLOSED

    return (
        member.active
        and member.business_id == order.business_id
        and member.user_id != order.customer_id
        and order.business.approved
        and order.period == order.business.period
        and order.state in CLOSED
        and bool(order.destination)
        and (
            order.state in ("completed", "not_delivered")
            or order.events.filter(action="accepted").exists()
        )
        and (member.role in ("owner", "manager") or member.pk == order.operator_id)
    )


class ExceptionalAccess(APIView):
    @transaction.atomic
    def post(self, request, pk):
        shop = get_object_or_404(
            Business.objects.select_for_update(), purchase__pk=pk, approved=True
        )
        order = get_object_or_404(Purchase, pk=pk, business=shop)
        member = get_object_or_404(
            Membership, user=request.user, active=True, business=shop
        )
        require(eligible(order, member), "دسترسی به این سفارش ممکن نیست")
        grants = AccessRequest.objects.filter(
            purchase=order, member=member, revoked=None
        )
        now = timezone.now()
        active = grants.filter(decision="approve", expires__gt=now).first()
        if request.data.get("action") == "request":
            reason = s.CharField(max_length=500).run_validation(
                request.data.get("reason")
            )
            fields = s.ListField(
                child=s.ChoiceField(choices=FIELDS), allow_empty=False, max_length=3
            ).run_validation(request.data.get("fields"))
            require(
                "point" not in fields or order.destination_point, "مختصات ثبت نشده است"
            )
            require(
                not active and not grants.filter(decided=None).exists(),
                "درخواست فعال است",
            )
            grant = grants.create(
                purchase=order,
                member=member,
                reason=reason,
                requested=sorted(set(fields)),
                minutes=BookingPolicy.current().access_default,
            )
            return Response({"id": grant.pk}, 201)
        require(request.data.get("action") == "view" and active, "مجوز فعالی ندارید")
        allowed = [f for f in FIELDS if f in active.requested and getattr(active, f)]
        values = {
            "phone": order.customer.username,
            "address": order.destination,
            "point": order.destination_point,
        }
        AccessView.objects.create(grant=active, actor=request.user, fields=allowed)
        return Response(
            dict(
                fields={f: values[f] for f in allowed},
                remaining_ms=int((active.expires - now).total_seconds() * 1000),
            )
        )


def record_decision(grant, user):
    now = timezone.now()
    grant.reviewer = user
    grant.decided = now
    if grant.decision == "approve":
        grant.expires = now + timedelta(minutes=grant.minutes)
        event = Event.objects.create(
            purchase=grant.purchase, actor=user, action="access_granted"
        )
        Notice.objects.create(user=grant.purchase.customer, event=event)
    grant.save()
