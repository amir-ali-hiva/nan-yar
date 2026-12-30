from datetime import timedelta

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AddressAccess, BookingPolicy, Business, Membership, Purchase
from .payments import receipt_view
from .reviews import summary
from .workflow import checkout, code, transition


class ItemInput(s.Serializer):
    product = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=100)


class CheckoutInput(s.Serializer):
    request_id = s.UUIDField()
    business = s.IntegerField(min_value=1)
    total = s.IntegerField(min_value=0)
    window = s.IntegerField(required=False, min_value=1)
    address = s.IntegerField(required=False, min_value=1)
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
            "dispatch",
        ]
    )
    version = s.IntegerField(min_value=0)
    code = s.CharField(required=False, max_length=6)
    window = s.IntegerField(required=False, min_value=1)


class Catalog(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        policy = BookingPolicy.current()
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
                    per_order=policy.per_order,
                    zones=list(shop.zones.values("area", "fee")),
                    ratings=summary(shop),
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
        area=item.area,
        fee=item.fee,
        items=list(item.lines.values("product_id", "name", "price", "quantity")),
    )
    if customer and item.state == "completed":
        result["reviews"] = list(
            item.reviews.values(
                "id",
                "product_id",
                "stars",
                "text",
                "display_name",
                "published",
                "withdrawn",
                "revisions",
            )
        )
    if item.window_id is None and hasattr(item, "receipt"):
        result["receipt"] = receipt_view(item.receipt)
    if item.destination and item.state in (
        "accepted",
        "preparing",
        "ready",
        "dispatched",
    ):
        if customer:
            result["destination"] = item.destination
        elif item.business.members.filter(
            active=True, user=user, role__in=["owner", "manager"]
        ).exists():
            AddressAccess.objects.create(actor=user, purchase=item)
            result["destination"] = item.destination
            result["contact"] = item.customer.username
    if customer and item.state in ("reserved", "ready", "dispatched"):
        result["code"] = code(item)
    if (
        customer
        and not item.destination
        and item.state in ("accepted", "preparing", "ready")
    ):
        result["pickup"] = item.business.pickup
    return result


class Cart(APIView):
    def get(self, request):
        from .models import CartLine

        rows = CartLine.objects.filter(
            customer=request.user, product__business__approved=True
        )
        return Response(
            list(rows.values("product_id", "quantity", "product__business_id"))
        )

    def put(self, request):
        from django.contrib.auth.models import User
        from django.db import transaction
        from django.shortcuts import get_object_or_404

        from .models import CartLine, Product
        from .workflow import require

        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            pk = s.IntegerField(min_value=1).run_validation(request.data.get("product"))
            n = s.IntegerField(min_value=0, max_value=100).run_validation(
                request.data.get("quantity")
            )
            if not n:
                CartLine.objects.filter(customer=request.user, product_id=pk).delete()
                return Response(status=204)
            product = get_object_or_404(
                Product,
                pk=pk,
                active=True,
                business__approved=True,
                business__paused=False,
            )
            require(product.business.kind != "subsidized", "برای نان دولتی نوبت بگیرید")
            require(
                not product.business.members.filter(
                    user=request.user, active=True
                ).exists(),
                "امکان خرید از کسب‌وکار خود را ندارید",
            )
            CartLine.objects.update_or_create(
                customer=request.user, product=product, defaults={"quantity": n}
            )
        return Response({"quantity": n})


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
                    kind=m.business.kind,
                    zones=list(m.business.zones.values("area", "fee")),
                    paused=m.business.paused,
                    products=list(
                        m.business.products.values(
                            "id", "name", "price", "active", "ingredients", "units"
                        )
                    ),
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
        return Response(
            dict(
                phone=request.user.username,
                name=request.user.first_name,
                owned=Membership.objects.filter(
                    user=request.user, active=True, role="owner"
                )
                .values_list("business__name", flat=True)
                .first(),
            )
        )

    def patch(self, request):
        name = s.CharField(max_length=100).run_validation(request.data.get("name"))
        request.user.first_name = name
        request.user.save(update_fields=["first_name"])
        return self.get(request)
