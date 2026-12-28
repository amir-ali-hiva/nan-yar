from datetime import timedelta

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Business, Membership, Purchase
from .workflow import checkout, code, transition


class ItemInput(s.Serializer):
    product = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=100)


class CheckoutInput(s.Serializer):
    request_id = s.UUIDField()
    business = s.IntegerField(min_value=1)
    total = s.IntegerField(min_value=0)
    window = s.IntegerField(required=False, min_value=1)
    items = ItemInput(many=True, allow_empty=False, max_length=30)


class ActionInput(s.Serializer):
    action = s.ChoiceField(
        choices=[
            "cancel",
            "move",
            "checkin",
            "complete",
            "reject",
            "accept",
            "prepare",
            "ready",
            "deliver",
        ]
    )
    version = s.IntegerField(min_value=0)
    code = s.CharField(required=False, max_length=6)
    window = s.IntegerField(required=False, min_value=1)


class Catalog(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        result = []
        for shop in Business.objects.filter(approved=True, paused=False).order_by(
            "name"
        ):
            eligible = Q(
                batches__baked__lte=now,
                batches__fresh_until__gt=now + timedelta(minutes=shop.response_minutes),
            )
            products = shop.products.filter(active=True).annotate(
                stock=Sum("batches__available", filter=eligible, default=0)
            )
            slots = shop.windows.filter(
                start__gte=now + timedelta(minutes=shop.lead_minutes)
            ).order_by("start")
            result.append(
                dict(
                    id=shop.id,
                    name=shop.name,
                    city=shop.city,
                    area=shop.area,
                    kind=shop.kind,
                    products=list(
                        products.values(
                            "id",
                            "name",
                            "price",
                            "description",
                            "ingredients",
                            "stock",
                            "units",
                        )
                    ),
                    windows=[
                        dict(
                            id=w.pk,
                            start=w.start,
                            end=w.end,
                            remaining=w.capacity - w.used,
                        )
                        for w in slots
                        if w.capacity > w.used
                    ],
                )
            )
        return Response(result)


def show(item, user):
    customer = item.customer_id == user.pk
    result = dict(
        id=item.pk,
        business=item.business_id,
        name=item.business.name,
        window=item.window_id,
        start=item.window.start if item.window_id else None,
        version=item.version,
        state=item.state,
        deadline=item.deadline,
        total=item.total,
        items=list(item.lines.values("name", "price", "quantity")),
    )
    if customer and item.state in ("reserved", "ready"):
        result["code"] = code(item)
    if customer and item.state in ("accepted", "preparing", "ready"):
        result["pickup"] = item.business.pickup
    return result


class Purchases(APIView):
    def get(self, request):
        items = (
            Purchase.objects.filter(customer=request.user)
            .select_related("business", "window")
            .order_by("-pk")
        )
        return Response([show(item, request.user) for item in items[:100]])

    def post(self, request):
        data = CheckoutInput(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            show(checkout(request.user, data.validated_data), request.user), 201
        )


class Action(APIView):
    def post(self, request, pk):
        data = ActionInput(data=request.data)
        data.is_valid(raise_exception=True)
        item = transition(request.user, pk, data.validated_data)
        if not item:
            return Response({"detail": "کد صحیح نیست"}, 400)
        return Response(show(item, request.user))


class Dashboard(APIView):
    def get(self, request):
        result = []
        for m in Membership.objects.filter(
            user=request.user, active=True, business__approved=True
        ).select_related("business"):
            items = (
                Purchase.objects.filter(business=m.business)
                .exclude(customer=request.user)
                .select_related("business", "window")
            )
            result.append(
                dict(
                    business=m.business_id,
                    name=m.business.name,
                    role=m.role,
                    purchases=[
                        show(item, request.user) for item in items.order_by("-pk")[:100]
                    ],
                )
            )
        return Response(result)


class Profile(APIView):
    def get(self, request):
        return Response(dict(phone=request.user.username, name=request.user.first_name))

    def patch(self, request):
        name = s.CharField(max_length=100).run_validation(request.data.get("name"))
        request.user.first_name = name
        request.user.save(update_fields=["first_name"])
        return self.get(request)
