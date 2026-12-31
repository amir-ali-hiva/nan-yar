from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Address,
    Batch,
    BookingPolicy,
    Business,
    Membership,
    Notice,
    Product,
    SellerChange,
    Window,
    Zone,
)
from .workflow import require


class Application(s.ModelSerializer):
    class Meta:
        model = Business
        fields = ["name", "city", "area", "kind", "pickup"]
        extra_kwargs = {"pickup": {"required": True, "allow_blank": False}}


class Apply(APIView):
    @transaction.atomic
    def post(self, request):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        require(
            Membership.objects.filter(user=user, role="owner", active=True).count()
            < BookingPolicy.current().owner_limit,
            "یک درخواست یا فروشگاه فعال دارید",
        )
        data = Application(data=request.data)
        data.is_valid(raise_exception=True)
        kind = data.validated_data["kind"]
        defaults = Business(kind=kind, response_minutes=20 if kind == "home" else 10)
        shop = data.save(
            response_minutes=BookingPolicy.current().response_for(defaults)
        )
        Membership.objects.create(user=user, business=shop, role="owner")
        return Response({"id": shop.pk, "approved": False}, 201)


class ProductInput(s.ModelSerializer):
    alternatives = s.ListField(
        child=s.CharField(max_length=60), required=False, max_length=20
    )

    def validate(self, attrs):
        category = attrs.get("bread_type", getattr(self.instance, "bread_type", None))
        if category and category.fresh_default:
            minutes = attrs.get(
                "fresh_minutes", getattr(self.instance, "fresh_minutes", None)
            )
            if minutes is not None and not category.permits(minutes):
                raise s.ValidationError(
                    {"fresh_minutes": "زمان تازگی خارج از محدودهٔ نوع نان است"}
                )
            attrs["fresh_minutes"] = minutes or category.fresh_default
        return attrs

    def validate_alternatives(self, value):
        return list(dict.fromkeys(value))

    class Meta:
        model = Product
        fields = [
            "name",
            "price",
            "description",
            "ingredients",
            "active",
            "units",
            "bread_type",
            "first_minutes",
            "fresh_minutes",
            "made_to_order",
            "resource",
            "alternatives",
            "batch_size",
            "extra_minutes",
            "allergens",
        ]
        extra_kwargs = {"units": {"min_value": 1, "max_value": 1000}}


class BatchInput(s.Serializer):
    product = s.IntegerField(min_value=1)
    available = s.IntegerField(min_value=0, max_value=10000)
    produced = s.IntegerField(min_value=1, max_value=10000, required=False)
    baked = s.DateTimeField(required=False)
    minutes = s.IntegerField(min_value=1, max_value=1440, required=False)


class WindowInput(s.Serializer):
    start = s.DateTimeField()
    minutes = s.ChoiceField(choices=[15, 30, 45, 60])
    capacity = s.IntegerField(min_value=1, max_value=10000)


class Manage(APIView):
    @transaction.atomic
    def post(self, request, pk, action):
        shop = get_object_or_404(
            Business.objects.select_for_update(), pk=pk, approved=True
        )
        get_object_or_404(
            Membership.objects.select_for_update(),
            business=shop,
            user=request.user,
            active=True,
            role__in=["owner", "manager"],
        )
        log = SellerChange(
            business=shop, actor=request.user, period=shop.period, action=action
        )
        if action == "inventory":
            key = str(s.UUIDField().run_validation(request.data.get("request_id")))
            existing = SellerChange.objects.filter(
                business=shop,
                actor=request.user,
                period=shop.period,
                action=action,
                details__request_id=key,
            ).first()
            if existing:
                require(
                    existing.target == request.data.get("batch")
                    and all(
                        existing.details[k] == request.data.get(k)
                        for k in ("operation", "quantity")
                    ),
                    "شناسه تکراری است",
                )
                return Response(existing.details)
        response = self.apply(request, shop, action, log)
        if action == "inventory":
            log.details["request_id"] = key
        if response.status_code < 300:
            log.save()
        return response

    def apply(self, request, shop, action, log):
        now = timezone.now()
        if action == "inventory_mode" and shop.kind != "subsidized":
            shop.shared_stock = s.BooleanField().run_validation(
                request.data.get("shared")
            )
            shop.save(update_fields=["shared_stock"])
            log.details = {"shared": shop.shared_stock}
            return Response({"ok": True})
        if action == "inventory" and shop.kind != "subsidized":
            batch = get_object_or_404(
                Batch.objects.select_for_update(),
                product__business=shop,
                pk=s.IntegerField(min_value=1).run_validation(
                    request.data.get("batch")
                ),
            )
            quantity = s.IntegerField(min_value=1, max_value=10000).run_validation(
                request.data.get("quantity")
            )
            operation = s.ChoiceField(
                choices=["sale", "to_online", "to_walk_in"]
            ).run_validation(request.data.get("operation"))
            require(
                batch.baked <= now and batch.fresh_until > now,
                "مهلت تازگی این پخت گذشته است",
            )
            require(
                operation == "sale" or not batch.shared, "این پخت موجودی مشترک دارد"
            )
            from_online = batch.shared or operation == "to_walk_in"
            require(
                quantity <= (batch.available if from_online else batch.walk_in),
                "موجودی آزاد کافی نیست",
            )
            if from_online:
                batch.available -= quantity
            else:
                batch.walk_in -= quantity
            if operation == "sale":
                batch.sold += quantity
            elif from_online:
                batch.walk_in += quantity
            else:
                batch.available += quantity
            batch.save()
            log.target = batch.pk
            log.details = dict(
                operation=operation,
                quantity=quantity,
                available=batch.available,
                walk_in=batch.walk_in,
                sold=batch.sold,
            )
            return Response(log.details)
        if action == "coverage" and shop.kind != "subsidized":
            from .location import Coverage

            form = Coverage(data=request.data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            require(
                shop.visibility != "D" or request.data.get("confirm") is True,
                "تغییر موقعیت عمومی نیازمند تأیید است",
            )
            shop.province = data["province"]
            shop.latitude, shop.longitude = data["latitude"], data["longitude"]
            shop.distance_bands = data["bands"]
            shop.save()
            return Response({"ok": True})
        if action == "privacy" and shop.kind == "home":
            from .location import Visibility

            get_object_or_404(
                Membership, user=request.user, active=True, business=shop, role="owner"
            )
            form = Visibility(data=request.data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            if not data["emergency"]:
                shop.pickup = data.get("pickup", shop.pickup)
            shop.pickup_suspended = data["emergency"]
            shop.pickup_enabled = data["pickup_enabled"] and not shop.pickup_suspended
            shop.visibility = "A" if shop.pickup_suspended else data["visibility"]
            shop.separate_pickup = data["separate_pickup"]
            require(
                not (
                    shop.visibility in ("A", "B")
                    and shop.pickup_enabled
                    and shop.separate_pickup == shop.pickup
                ),
                "نشانی مجزا لازم است",
            )
            shop.save()
            return Response({"ok": True})
        if action == "production" and shop.kind != "subsidized":
            from .production import create_slot

            create_slot(shop, request.data)
            return Response({"ok": True})
        if action == "fulfillment" and shop.kind != "subsidized":
            shop.minimum = s.IntegerField(min_value=0, max_value=10**11).run_validation(
                request.data.get("minimum", shop.minimum)
            )
            shop.preorder = s.BooleanField().run_validation(
                request.data.get("preorder")
            )
            shop.prepare_minutes = s.IntegerField(
                min_value=0, max_value=1440
            ).run_validation(request.data.get("prepare_minutes"))
            policy = BookingPolicy.current()
            shop.buffer_minutes = s.IntegerField(
                min_value=policy.buffer_min, max_value=policy.buffer_max
            ).run_validation(request.data.get("buffer_minutes"))
            low, high = policy.response_bounds(shop.kind)
            shop.response_minutes = s.IntegerField(
                min_value=low, max_value=high
            ).run_validation(request.data.get("response_minutes"))
            shop.save()
            return Response({"ok": True})
        if action == "shifts" and shop.kind == "subsidized":
            from .shifts import create_shift

            return Response(
                {"windows": create_shift(shop, request.user, request.data, now)}
            )
        if action == "close_shift" and shop.kind == "subsidized":
            from .shifts import close_shift

            return Response(
                {"affected": close_shift(shop, request.user, request.data, now)}
            )
        if action == "schedule" and shop.kind == "subsidized":
            policy = BookingPolicy.current()
            require(
                not shop.shifts.filter(closed=None, end__gt=now).exists(),
                "ابتدا شیفت‌های فعال را بررسی کنید",
            )
            shop.horizon = s.IntegerField(
                min_value=1, max_value=policy.horizon_max
            ).run_validation(request.data.get("horizon"))
            shop.lead_minutes = s.IntegerField(
                min_value=5, max_value=20
            ).run_validation(request.data.get("lead_minutes"))
            shop.release_hour = s.IntegerField(
                min_value=6, max_value=10
            ).run_validation(request.data.get("release_hour"))
            shop.save()
        elif action == "pause":
            shop.paused = s.BooleanField().run_validation(request.data.get("paused"))
            shop.save(update_fields=["paused"])
        elif action == "zones" and shop.kind != "subsidized":
            area = s.CharField(max_length=80).run_validation(request.data.get("area"))
            if request.data.get("remove") is True:
                shop.zones.filter(area=area).delete()
            else:
                fee = s.IntegerField(min_value=0, max_value=100000000).run_validation(
                    request.data.get("fee")
                )
                Zone.objects.update_or_create(
                    business=shop,
                    area=area,
                    defaults={
                        "fee": fee,
                        "transport_minutes": s.IntegerField(
                            min_value=0, max_value=1440
                        ).run_validation(request.data.get("transport_minutes", 0)),
                    },
                )
        elif action == "products":
            product = None
            if "id" in request.data:
                product = get_object_or_404(
                    Product,
                    business=shop,
                    pk=s.IntegerField().run_validation(request.data["id"]),
                )
            data = ProductInput(product, data=request.data, partial=product is not None)
            data.is_valid(raise_exception=True)
            if (
                product
                and product.line_set.exists()
                and "bread_type" in data.validated_data
            ):
                require(
                    product.bread_type == data.validated_data["bread_type"],
                    "نوع نان دارای سابقه را نمی‌توان تغییر داد",
                )
            saved = data.save(business=shop)
            log.target = saved.pk
            log.details = dict(
                price=saved.price, active=saved.active, units=saved.units
            )
        elif action == "batches" and shop.kind != "subsidized":
            data = BatchInput(data=request.data)
            data.is_valid(raise_exception=True)
            info = data.validated_data
            product = get_object_or_404(
                Product, pk=info["product"], business=shop, active=True
            )
            baked = info.get("baked", now)
            category = product.bread_type
            limit = product.fresh_minutes or (category and category.fresh_default)
            minutes = info.get("minutes", limit)
            require(minutes and 1 <= minutes <= 1440, "مهلت تازگی لازم است")
            if category and category.fresh_default:
                require(
                    category.permits(minutes) and minutes == limit,
                    "مهلت تازگی محصول را بررسی کنید",
                )
            fresh_until = baked + timedelta(minutes=minutes)
            produced = info.get("produced", info["available"])
            require(
                produced > 0
                and info["available"] <= produced
                and (not shop.shared_stock or info["available"] == produced),
                "سهم آنلاین با تعداد پخت همخوانی ندارد",
            )
            require(
                baked <= now
                and fresh_until
                > now + timedelta(minutes=BookingPolicy.current().response_for(shop)),
                "زمان پخت یا مهلت تازگی معتبر نیست",
            )
            batch = Batch.objects.create(
                product=product,
                baked=baked,
                fresh_until=fresh_until,
                available=info["available"],
                produced=produced,
                walk_in=produced - info["available"],
                shared=shop.shared_stock,
            )
            log.target = batch.pk
            log.details = dict(
                produced=produced,
                available=batch.available,
                walk_in=batch.walk_in,
                shared=batch.shared,
            )
        elif action == "windows" and shop.kind == "subsidized":
            require(
                BookingPolicy.current().online_max is None,
                "برای ساخت نوبت از شیفت استفاده کنید",
            )
            data = WindowInput(data=request.data)
            data.is_valid(raise_exception=True)
            start = data.validated_data["start"]
            end = start + timedelta(minutes=data.validated_data["minutes"])
            require(
                now + timedelta(minutes=shop.lead_minutes) <= start,
                "بازه بیش از حد نزدیک است",
            )
            require(
                timezone.localdate(start)
                <= timezone.localdate(now) + timedelta(days=2),
                "بازه خارج از سه روز آینده است",
            )
            require(
                not shop.windows.filter(start__lt=end, end__gt=start).exists(),
                "این بازه با نوبت دیگری تداخل دارد",
            )
            from .capacity import definition, install

            pools, capacity = definition(
                shop, request.data.get("pools", []), data.validated_data["capacity"]
            )
            slot = Window.objects.create(
                business=shop,
                start=start,
                end=end,
                capacity=capacity,
            )
            install([slot], pools)
        else:
            return Response(status=404)
        return Response({"ok": True})


class AddressInput(s.ModelSerializer):
    class Meta:
        model = Address
        fields = [
            "id",
            "city",
            "area",
            "details",
            "latitude",
            "longitude",
            "province",
            "instructions",
        ]

    def validate(self, data):
        from .location import coordinates

        if ("latitude" in data) != ("longitude" in data):
            raise s.ValidationError(
                {"detail": "هر دو مختصات را با هم وارد یا پاک کنید"}
            )
        coordinates(data)
        return data


class Addresses(APIView):
    def get(self, request):
        return Response(
            AddressInput(
                Address.objects.filter(user=request.user).order_by("pk"), many=True
            ).data
        )

    def post(self, request):
        current = None
        if "id" in request.data:
            current = get_object_or_404(
                Address,
                user=request.user,
                pk=s.IntegerField().run_validation(request.data["id"]),
            )
        data = AddressInput(current, data=request.data)
        data.is_valid(raise_exception=True)
        data.save(user=request.user)
        return Response(data.data)

    def delete(self, request):
        pk = s.IntegerField().run_validation(request.query_params.get("id"))
        get_object_or_404(Address, user=request.user, pk=pk).delete()
        return Response(status=204)


class Inbox(APIView):
    def post(self, request):
        pk = s.IntegerField(min_value=1).run_validation(request.data.get("id"))
        note = get_object_or_404(self.visible(request), pk=pk)
        Notice.objects.filter(pk=note.pk, viewed_at=None).update(
            read=True, viewed_at=timezone.now()
        )
        note.refresh_from_db()
        return Response({"viewed_at": note.viewed_at})

    def visible(self, request):
        notes = (
            Notice.objects.filter(user=request.user)
            .filter(
                models.Q(event__purchase__customer=request.user)
                | models.Q(
                    event__purchase__business__members__user=request.user,
                    event__purchase__business__members__active=True,
                )
            )
            .distinct()
            .order_by("-pk")
        )
        return notes

    def get(self, request):
        notes = self.visible(request)[:50]
        return Response(
            [
                {
                    "id": n.pk,
                    "viewed_at": n.viewed_at,
                    "action": n.event.action,
                    "number": None
                    if n.event.action == "review_published"
                    else n.event.purchase_id,
                    "shop": n.event.purchase.business.name,
                    "created": n.created,
                }
                for n in notes.select_related("event__purchase__business")
            ]
        )


class StockDecision(s.Serializer):
    line = s.IntegerField(min_value=1)
    returned = s.IntegerField(min_value=0)
    wasted = s.IntegerField(min_value=0)


class Reconcile(APIView):
    @transaction.atomic
    def post(self, request, pk):
        from .models import Event, Purchase, StockReview

        item = get_object_or_404(
            Purchase.objects.select_for_update().exclude(customer=request.user),
            pk=pk,
            period=models.F("business__period"),
            state__in=["cancelled", "stock_shortfall", "delay_cancelled"],
        )
        get_object_or_404(
            Membership.objects.select_for_update(),
            business=item.business,
            user=request.user,
            active=True,
            business__approved=True,
            role__in=["owner", "manager"],
        )
        review = get_object_or_404(
            StockReview.objects.select_for_update(), purchase=item, resolved=None
        )
        data = StockDecision(
            data=request.data.get("lines")
            if isinstance(request.data, dict)
            else request.data,
            many=True,
            allow_empty=False,
        )
        data.is_valid(raise_exception=True)
        choices = {row["line"]: row for row in data.validated_data}
        lines = list(item.lines.exclude(work__released=True).order_by("batch_id"))
        require(
            len(lines) == len(choices) == len(data.validated_data),
            "همه اقلام را بررسی کنید",
        )
        now = timezone.now()
        for line in lines:
            row = choices.get(line.pk)
            require(
                row and row["returned"] + row["wasted"] == line.quantity,
                "مجموع تعداد درست نیست",
            )
            line.returned, line.wasted = row["returned"], row["wasted"]
            if line.returned:
                if line.batch_id:
                    batch = Batch.objects.select_for_update().get(pk=line.batch_id)
                else:
                    work = line.work
                    require(work and work.actual_end, "اتمام پخت ثبت نشده است")
                    batch = Batch.objects.create(
                        product=line.product,
                        baked=work.actual_end,
                        fresh_until=work.actual_end
                        + timedelta(minutes=work.fresh_minutes),
                        available=0,
                    )
                require(batch.fresh_until > now, "مهلت تازگی گذشته است")
                batch.available += line.returned
                batch.save(update_fields=["available"])
            line.save(update_fields=["returned", "wasted"])
        review.reviewer = request.user
        review.resolved = now
        review.save()
        Event.objects.create(purchase=item, actor=request.user, action="reconciled")
        return Response({"ok": True})
