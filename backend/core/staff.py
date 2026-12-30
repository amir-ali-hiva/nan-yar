from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import mobile
from .models import (
    BookingPolicy,
    Business,
    Event,
    Invitation,
    Membership,
    Purchase,
    StaffEvent,
)
from .workflow import require


def roster(member):
    if member.role == "operator":
        return []
    members = (
        member.business.members.filter(active=True)
        .exclude(role="owner")
        .select_related("user")
    )
    return [
        dict(
            id=m.pk,
            name=m.user.first_name,
            role=m.role,
            phone=m.user.username if member.role == "owner" else "",
        )
        for m in members
    ]


@transaction.atomic
def end_membership(actor, member):
    shop = Business.objects.select_for_update().get(pk=member.business_id)
    active = Membership.objects.select_for_update().get(pk=member.pk)
    owner = shop.members.get(active=True, role="owner").user
    if actor not in (owner, active.user) and not actor.has_perm(
        "core.change_membership"
    ):
        raise PermissionDenied()
    require(active.active and active.role != "owner", "عضویت قابل لغو نیست")
    active.accessrequest_set.filter(revoked=None).update(revoked=timezone.now())
    active.active = False
    active.save(update_fields=["active"])
    active.assignments.update(operator=None)
    StaffEvent.objects.create(
        actor=actor, member=active.user, owner=owner, business=shop, action="ended"
    )


class Staff(APIView):
    def get(self, request):
        incoming = Invitation.objects.filter(
            phone=request.user.username, closed=None, business__approved=True
        )
        sent = Invitation.objects.filter(
            owner=request.user,
            closed=None,
            business__members__user=request.user,
            business__members__role="owner",
            business__members__active=True,
        )
        events = StaffEvent.objects.filter(
            Q(member=request.user) | Q(owner=request.user)
        ).order_by("-pk")[:20]
        return Response(
            dict(
                incoming=list(incoming.values("id", "business__name", "role")),
                sent=list(sent.values("id", "business__name", "phone", "role")),
                events=list(events.values("id", "business__name", "action", "at")),
            )
        )

    @transaction.atomic
    def post(self, request):
        data = request.data
        action = s.ChoiceField(
            choices=["invite", "accept", "decline", "withdraw", "end", "assign"]
        ).run_validation(data.get("action"))
        pk = s.IntegerField(min_value=1).run_validation(data.get("id"))
        user = User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        if action == "end":
            end_membership(user, get_object_or_404(Membership, pk=pk))
        elif action == "assign":
            order = get_object_or_404(
                Purchase.objects.select_for_update(),
                pk=pk,
                business__approved=True,
                state__in=["accepted", "preparing", "ready", "dispatched"],
            )
            get_object_or_404(
                Membership.objects.select_for_update(),
                user=user,
                business=order.business,
                active=True,
                role__in=["owner", "manager"],
            )
            require(order.customer_id != user.pk, "سفارش شخصی است")
            member = s.IntegerField(min_value=1, allow_null=True).run_validation(
                data.get("operator")
            )
            order.operator = (
                get_object_or_404(
                    Membership.objects.select_for_update().exclude(user=order.customer),
                    pk=member,
                    active=True,
                    business=order.business,
                    role="operator",
                )
                if member
                else None
            )
            order.save(update_fields=["operator"])
            Event.objects.create(actor=user, purchase=order, action="assigned")
        elif action == "invite":
            shop = get_object_or_404(
                Business.objects.select_for_update(), pk=pk, approved=True
            )
            get_object_or_404(
                Membership, user=user, business=shop, active=True, role="owner"
            )
            phone = mobile(data)
            role = s.ChoiceField(choices=["operator", "manager"]).run_validation(
                data.get("role")
            )
            require(
                not shop.members.filter(active=True, user__username=phone).exists()
                and not shop.invitations.filter(phone=phone, closed=None).exists(),
                "عضویت یا دعوت فعال وجود دارد",
            )
            shop.invitations.create(owner=user, phone=phone, role=role)
        else:
            invitations = Invitation.objects.select_for_update().filter(closed=None)
            invite = get_object_or_404(
                invitations.filter(owner=user)
                if action == "withdraw"
                else invitations.filter(phone=user.username),
                pk=pk,
            )
            if action == "accept":
                shop = get_object_or_404(
                    Business.objects.select_for_update(),
                    pk=invite.business_id,
                    approved=True,
                )
                require(
                    shop.members.filter(
                        user=invite.owner, role="owner", active=True
                    ).exists(),
                    "دعوت دیگر معتبر نیست",
                )
                require(
                    not shop.members.filter(user=user, active=True).exists(),
                    "عضویت فعال است",
                )
                require(
                    Membership.objects.filter(user=user, active=True)
                    .exclude(role="owner")
                    .count()
                    < BookingPolicy.current().staff_limit,
                    "سقف تعداد همکاری تکمیل است",
                )
                Membership.objects.update_or_create(
                    user=user,
                    business=shop,
                    defaults={"role": invite.role, "active": True},
                )
                invite.accepted = True
                StaffEvent.objects.create(
                    actor=user,
                    member=user,
                    owner=invite.owner,
                    business=shop,
                    action="joined",
                )
            invite.closed = timezone.now()
            invite.save()
        return Response({"ok": True})
