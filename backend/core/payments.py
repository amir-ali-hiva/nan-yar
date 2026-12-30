from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Dispute, Membership, Purchase, Receipt
from .workflow import require


class Collection(s.Serializer):
    method = s.ChoiceField(choices=Receipt.METHODS)
    amount = s.IntegerField(min_value=1, max_value=10**11)


class Objection(s.Serializer):
    reason = s.ChoiceField(choices=["amount", "duplicate", "other"])
    explanation = s.CharField(max_length=1000)


def receipt_view(receipt):
    dispute = getattr(receipt, "dispute", None)
    return dict(
        amount=receipt.amount,
        method=receipt.method,
        issued=receipt.issued,
        confirmed=bool(receipt.confirmed_at),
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
                require(not receipt.confirmed_at, "قبلاً تأیید شده است")
                receipt.confirmed_at = timezone.now()
                receipt.save(update_fields=["confirmed_at"])
            elif action == "dispute":
                require(
                    timezone.localdate()
                    <= timezone.localdate(receipt.issued) + timedelta(days=7),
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
