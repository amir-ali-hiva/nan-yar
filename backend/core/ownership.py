import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import code_digest, mobile
from .models import (
    BookingPolicy,
    Business,
    Challenge,
    Membership,
    StaffEvent,
    Transfer,
)
from .workflow import require


def team(shop, target):
    return (
        shop.members.filter(active=True)
        .exclude(role="owner")
        .exclude(user=target)
        .select_related("user")
    )


class Ownership(APIView):
    def get(self, request):
        pending = Transfer.objects.filter(
            Q(incoming=request.user) | Q(outgoing=request.user), resolved=None
        )
        return Response(
            [
                dict(
                    id=t.pk,
                    name=t.business.name,
                    incoming=t.incoming_id == request.user.pk,
                    accepted=bool(t.accepted),
                    staff=[
                        dict(id=m.pk, name=m.user.first_name, role=m.role)
                        for m in team(t.business, t.incoming)
                    ],
                )
                for t in pending
            ]
        )

    @transaction.atomic
    def post(self, request):
        data = request.data
        pk = s.IntegerField(min_value=1).run_validation(data.get("id"))
        action = s.ChoiceField(choices=["start", "accept", "cancel"]).run_validation(
            data.get("action")
        )
        now = timezone.now()
        if action == "start":
            phone = mobile(data)
            shop = get_object_or_404(
                Business.objects.select_for_update(), pk=pk, approved=True
            )
            get_object_or_404(
                Membership, user=request.user, active=True, business=shop, role="owner"
            )
            require(
                not shop.transfers.filter(resolved=None).exists(),
                "انتقال باز وجود دارد",
            )
            proof = (
                Challenge.objects.select_for_update()
                .filter(
                    phone=request.user.username,
                    sent__gt=now - timedelta(minutes=2),
                    attempts__lt=5,
                )
                .first()
            )
            if not proof or not secrets.compare_digest(
                proof.digest,
                code_digest(request.user.username, str(data.get("code", ""))),
            ):
                if proof:
                    proof.attempts += 1
                    proof.save(update_fields=["attempts"])
                return Response({"detail": "کد تأیید مالک معتبر نیست"}, 400)
            proof.delete()
            target = get_object_or_404(
                User.objects.exclude(pk=request.user.pk),
                username=phone,
                is_active=True,
                is_superuser=False,
                is_staff=False,
            )
            Transfer.objects.create(
                business=shop, outgoing=request.user, incoming=target
            )
        else:
            t = get_object_or_404(
                Transfer.objects.select_for_update().filter(
                    Q(incoming=request.user) | Q(outgoing=request.user)
                ),
                pk=pk,
                resolved=None,
            )
            if action == "cancel":
                t.resolved = now
                t.decision = "Cancelled by participant"
                t.reviewer = request.user
            else:
                require(
                    t.incoming_id == request.user.pk and not t.accepted,
                    "انتقال قابل پذیرش نیست",
                )
                decisions = s.DictField(
                    child=s.ChoiceField(choices=["operator", "manager", "end"])
                ).run_validation(data.get("roles"))
                staff = list(team(t.business, t.incoming))
                require(
                    set(decisions) == {str(m.pk) for m in staff},
                    "وضعیت تمام همکاران لازم است",
                )
                t.roster = {
                    str(m.pk): [m.user_id, m.role, decisions[str(m.pk)]] for m in staff
                }
                t.accepted = now
            t.save()
        return Response({"ok": True})


@transaction.atomic
def decide_transfer(pk, reviewer, approve):
    transfer = Transfer.objects.select_for_update().get(pk=pk)
    now = timezone.now()
    if transfer.resolved or not transfer.decision.strip() or not transfer.accepted:
        return False
    if approve:
        target = User.objects.select_for_update(no_key=True).get(
            pk=transfer.incoming_id
        )
        shop = Business.objects.select_for_update().get(pk=transfer.business_id)
        if not (
            transfer.verified
            and shop.approved
            and target.is_active
            and not target.is_staff
            and not target.is_superuser
        ):
            return False
        if (
            Membership.objects.filter(user=target, role="owner", active=True).count()
            >= BookingPolicy.current().owner_limit
        ):
            return False
        old = (
            shop.members.select_for_update()
            .filter(role="owner", user=transfer.outgoing, active=True)
            .first()
        )
        members = list(team(shop, target).select_for_update())
        if not old or {str(m.pk): [m.user_id, m.role] for m in members} != {
            k: v[:2] for k, v in transfer.roster.items()
        }:
            return False
        from .models import AccessRequest

        AccessRequest.objects.filter(member__business=shop, revoked=None).update(
            revoked=now
        )
        old.active = False
        old.save(update_fields=["active"])
        new, _ = Membership.objects.update_or_create(
            user=target, business=shop, defaults={"active": True, "role": "owner"}
        )
        new.assignments.update(operator=None)
        for m in members:
            choice = transfer.roster[str(m.pk)][2]
            m.active = choice != "end"
            if m.active:
                m.role = choice
            if not m.active or choice != "operator":
                m.assignments.update(operator=None)
            m.save()
            StaffEvent.objects.create(
                business=shop,
                actor=reviewer,
                member=m.user,
                owner=target,
                action=choice,
            )
        shop.invitations.filter(closed=None).update(closed=now)
        shop.period += 1
        shop.save(update_fields=["period"])
        shop.purchase_set.filter(
            state__in=[
                "pending",
                "reserved",
                "accepted",
                "arrived",
                "preparing",
                "ready",
                "dispatched",
            ]
        ).update(period=shop.period)
        StaffEvent.objects.create(
            business=shop,
            actor=reviewer,
            member=old.user,
            owner=target,
            action="transferred",
        )
    transfer.approved = approve
    transfer.resolved = now
    transfer.reviewer = reviewer
    transfer.save()
    return True
