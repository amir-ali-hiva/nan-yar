from datetime import timedelta

from django.db.models import Count, F, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .capacity import remaining
from .models import (
    AddressAccess,
    Batch,
    BookingPolicy,
    BreadType,
    Business,
    Entitlement,
    Membership,
    Product,
    ProductionSlot,
    Purchase,
    Window,
)
from .payments import receipt_view
from .reviews import summaries
from .shifts import available
from .staff import roster
from .workflow import (
    attendance_summary,
    bread_key,
    cancellation_cutoff,
    checkout,
    code,
    transition,
)


class ItemInput(s.Serializer):
    product = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=100)


class CheckoutInput(s.Serializer):
    request_id = s.UUIDField()
    expected_start = s.DateTimeField(required=False)
    production_slot = s.IntegerField(required=False, min_value=1)
    entitlement = s.IntegerField(required=False, min_value=1)
    business = s.IntegerField(min_value=1)
    total = s.IntegerField(min_value=0)
    window = s.IntegerField(required=False, min_value=1)
    address = s.IntegerField(required=False, min_value=1)
    items = ItemInput(many=True, allow_empty=False, max_length=30)


class ActionInput(s.Serializer):
    delay_minutes = s.IntegerField(min_value=1, max_value=10080, required=False)
    resource = s.CharField(max_length=60, required=False)
    expected_late = s.BooleanField(required=False)
    action = s.ChoiceField(
        choices=[
            "cancel",
            "timing_proposed",
            "accept_time",
            "decline_time",
            "delay_cancel",
            "arrival_update",
            "amend",
            "accept_change",
            "change_pickup",
            "accept_pickup",
            "decline_pickup",
            "reject_change",
            "report_absence",
            "appeal",
            "shortfall",
            "unconfirmed",
            "confirm_delivery",
            "dispute_delivery",
            "approve_cancel",
            "deny_cancel",
            "move",
            "checkin",
            "complete",
            "reject",
            "accept",
            "prepare",
            "start_work",
            "end_work",
            "ready",
            "deliver",
            "dispatch",
        ]
    )
    version = s.IntegerField(min_value=0)
    changes = s.ListField(child=s.DictField(), required=False, max_length=100)
    removed = s.ListField(child=s.IntegerField(min_value=1), required=False)
    work = s.IntegerField(required=False, min_value=1)
    delivered = s.DictField(child=s.IntegerField(min_value=0), required=False)
    reason = s.CharField(required=False, max_length=500)
    code = s.CharField(required=False, max_length=6)
    window = s.IntegerField(required=False, min_value=1)


class Catalog(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        policy = BookingPolicy.current()
        result = []
        shops = list(
            Business.objects.filter(approved=True, paused=False)
            .order_by("name", "pk")
            .prefetch_related(
                "zones",
                Prefetch(
                    "products",
                    queryset=Product.objects.filter(active=True).prefetch_related(
                        Prefetch(
                            "batches",
                            queryset=Batch.objects.filter(
                                baked__lte=now, fresh_until__gt=now, available__gt=0
                            ),
                        )
                    ),
                ),
                Prefetch(
                    "windows",
                    queryset=Window.objects.filter(start__gte=now)
                    .select_related("shift")
                    .prefetch_related("pools")
                    .order_by("start"),
                ),
            )
        )
        from django.db.models import prefetch_related_objects

        prefetch_related_objects(
            [shop for shop in shops if shop.preorder],
            Prefetch(
                "production_slots",
                queryset=ProductionSlot.objects.filter(end__gt=now).order_by("start"),
                to_attr="future_slots",
            ),
        )
        ratings = summaries(shops, policy)
        for shop in shops:
            cutoff = now + timedelta(minutes=policy.response_for(shop))
            start = now + timedelta(minutes=shop.lead_minutes)
            slots = shop.windows.all()
            result.append(
                dict(
                    id=shop.id,
                    name=shop.name,
                    city=shop.city,
                    area="" if shop.visibility == "A" else shop.area,
                    province=shop.province,
                    pickup_enabled=shop.pickup_enabled,
                    radius=bool(shop.distance_bands),
                    public_address=shop.pickup if shop.visibility == "D" else "",
                    public_point=[shop.latitude, shop.longitude]
                    if shop.visibility == "D" and shop.latitude is not None
                    else [],
                    kind=shop.kind,
                    per_order=policy.per_order,
                    period=shop.period,
                    management_changes=list(
                        shop.transfers.filter(approved=True).values_list(
                            "resolved", flat=True
                        )
                    )
                    if shop.period > 1
                    else [],
                    production=[
                        dict(
                            id=t.pk,
                            start=t.start,
                            end=t.end,
                            remaining=t.capacity - t.used,
                        )
                        for t in shop.future_slots
                    ]
                    if shop.preorder
                    else [],
                    minimum=shop.minimum,
                    response_minutes=policy.response_for(shop),
                    lead_minutes=shop.lead_minutes,
                    zones=[dict(area=z.area, fee=z.fee) for z in shop.zones.all()],
                    ratings=ratings[shop.pk],
                    products=[
                        dict(
                            id=p.pk,
                            name=p.name,
                            price=p.price,
                            description=p.description,
                            ingredients=p.ingredients,
                            units=p.units,
                            made_to_order=p.made_to_order,
                            allergens=p.allergens,
                            quality=p.quality,
                            bread_key=bread_key(p),
                            stock=sum(
                                b.available
                                for b in p.batches.all()
                                if b.fresh_until > cutoff
                            ),
                        )
                        for p in shop.products.all()
                    ],
                    windows=[
                        dict(
                            id=w.pk,
                            start=w.start,
                            end=w.end,
                            remaining=w.capacity - w.used,
                            pools=remaining(w),
                        )
                        for w in slots
                        if w.capacity > w.used
                        and w.start >= start
                        and available(w, shop, now, policy)
                    ],
                )
            )
        return Response(result)


CLOSED = (
    "completed",
    "cancelled",
    "expired",
    "rejected",
    "not_delivered",
    "no_show",
    "excused",
    "bakery_cancelled",
    "stock_shortfall",
    "delay_cancelled",
)


def purchases():
    return Purchase.objects.select_related(
        "business",
        "customer",
        "window",
        "receipt__dispute",
        "stock_review",
        "handover_case",
        "amendment",
        "shortfall",
        "attendance",
    ).prefetch_related(
        "lines",
        "reviews__decisions__appeal",
        "receipt__corrections__adjustment__dispute",
        "receipt__refunds__reviews",
        "work",
        "complaints",
        "timings",
    )


def feed(items, request):
    terminal = Q(state__in=CLOSED)
    if request.path.endswith("/seller"):
        terminal &= ~Q(stock_review__isnull=False, stock_review__resolved__isnull=True)
    closed = items.filter(terminal).order_by("-pk")
    if "before" in request.query_params:
        before = s.IntegerField(min_value=1).run_validation(
            request.query_params["before"]
        )
        return closed.filter(pk__lt=before)[:100]
    return items.filter(~terminal | Q(pk__in=closed.values("pk")[:100])).order_by("-pk")


class PurchaseDetail(APIView):
    def get(self, request, pk):
        allowed = Q(customer=request.user) | Q(
            business__approved=True,
            business__members__active=True,
            business__members__user=request.user,
        )
        item = get_object_or_404(
            purchases()
            .filter(allowed)
            .filter(Q(customer=request.user) | Q(period=F("business__period")))
            .distinct(),
            pk=pk,
        )
        return Response(show(item, request.user))


def show(item, user):
    customer = item.customer_id == user.pk
    review = getattr(item, "stock_review", None)
    reconcile = not customer and review is not None and not review.resolved
    jobs = list(item.work.all())
    released = {w.pk for w in jobs if w.released}
    result = dict(
        promised_at=item.promised_at,
        work=[
            dict(
                id=w.pk,
                product=w.product_id,
                start=w.start,
                end=w.end,
                started=w.actual_start,
                finished=w.actual_end,
                resource=w.resource,
                alternatives=w.alternatives,
                at_risk=w.at_risk,
                original_start=w.original_start,
            )
            for w in jobs
            if not w.released and not w.awaiting_consent
        ]
        if not customer
        else [],
        id=item.pk,
        business=item.business_id,
        name=item.business.name,
        window=item.window_id,
        start=item.window.start if item.window_id else None,
        version=item.version,
        state=item.state,
        deadline=item.deadline,
        total=item.total,
        city=item.destination_city,
        area=item.area,
        approx_km=round(item.distance_km) if item.distance_km is not None else None,
        fee=item.fee,
        closed=item.state in CLOSED and not reconcile,
        reconcile=reconcile,
        cancel_requested=bool(item.cancel_requested_at),
        free_until=item.original_cutoff,
        quality_issue=bool(item.quality_flagged_at),
        items=[
            dict(
                line=l.pk,
                units=l.units,
                stock=l.batch_id is not None,
                delivered=l.delivered,
                product_id=l.product_id,
                name=l.name,
                price=l.price,
                quantity=l.quantity,
            )
            for l in item.lines.all()
            if not reconcile or l.work_id not in released
        ],
    )
    changes = sorted(item.timings.all(), key=lambda x: x.pk)
    if changes:
        change = changes[-1]
        result["timing"] = dict(
            original=change.original,
            proposed=change.proposed,
            reason=change.reason,
            expires=change.expires,
            outcome=change.outcome,
        )
    if (
        not customer
        and item.promised_at
        and item.state in ("accepted", "preparing", "ready")
    ):
        result["timing_left"] = max(
            0, BookingPolicy.current().timing_limit - len(changes)
        )
        result["can_delay"] = all(w.actual_end or w.released for w in jobs)
    change = getattr(item, "amendment", None)
    if change:
        result["amendment"] = dict(
            reason=change.reason,
            original=change.original,
            proposed=change.proposed,
            expires=change.expires,
            outcome=change.outcome,
        )
    if item.window_id:
        result["end"] = item.window.end
        result["created"] = item.created
        result["free_until"] = cancellation_cutoff(item)
        result["can_move"] = (
            item.state == "reserved"
            and item.changes < BookingPolicy.current().moves
            and item.window.start >= timezone.now() + timedelta(minutes=30)
        )
        if item.state in ("reported", "appealed", "referred"):
            result["absence_reason"] = item.attendance.reason
        if hasattr(item, "shortfall"):
            result["shortfall"] = item.shortfall.reason
    if item.state in ("unconfirmed", "disputed_delivery"):
        result["escalated"] = bool(item.handover_case.escalated)
    if customer:
        result["complaints"] = [
            dict(text=c.text, decision=c.decision if c.resolved else None)
            for c in item.complaints.all()
        ]
    if customer and item.state in (
        "completed",
        "bakery_cancelled",
        "not_delivered",
        "stock_shortfall",
        "delay_cancelled",
    ):
        from .moderation import restrictions

        policy = BookingPolicy.current()
        result["reviews"] = [
            {
                **restrictions(r, policy),
                **{
                    key: getattr(r, key)
                    for key in (
                        "id",
                        "product_id",
                        "stars",
                        "text",
                        "display_name",
                        "published",
                        "withdrawn",
                        "revisions",
                        "invalid",
                    )
                },
            }
            for r in item.reviews.all()
        ]
    if item.window_id is None and hasattr(item, "receipt"):
        result["receipt"] = receipt_view(item.receipt)
    if (
        not customer
        and item.state in CLOSED
        and item.destination
        and (
            item.state in ("completed", "not_delivered")
            or item.events.filter(action="accepted").exists()
        )
        and item.business.members.filter(
            Q(role__in=["owner", "manager"]) | Q(pk=item.operator_id),
            active=True,
            user=user,
        ).exists()
    ):
        result["access_fields"] = ["phone", "address"] + (
            ["point"] if item.destination_point else []
        )
    if not customer and item.state not in CLOSED:
        result["first_name"] = (
            item.customer.first_name.split()[0]
            if item.customer.first_name.strip()
            else ""
        )
        result["operator"] = item.operator_id
    if item.destination and item.state in (
        "accepted",
        "preparing",
        "ready",
        "dispatched",
    ):
        if customer:
            result["destination"] = item.destination
        elif item.business.members.filter(
            Q(role__in=["owner", "manager"]) | Q(pk=item.operator_id, role="operator"),
            active=True,
            user=user,
        ).exists():
            AddressAccess.objects.create(actor=user, purchase=item)
            result["destination"] = item.destination
            result["contact"] = item.customer.username
    if "destination" in result:
        result.update(point=item.destination_point, instructions=item.instructions)
    if (
        customer
        and item.proposed_pickup
        and not item.business.pickup_suspended
        and item.state in ("accepted", "preparing", "ready")
    ):
        result["proposed_pickup"] = item.proposed_pickup
    if (
        not customer
        and not item.destination
        and item.business.kind == "home"
        and item.state in ("accepted", "preparing", "ready")
        and item.business.pickup_enabled
        and not item.business.pickup_suspended
        and not item.proposed_pickup
        and (item.business.separate_pickup or item.business.pickup)
        != item.agreed_pickup
        and item.business.members.filter(
            user=user, active=True, role__in=["owner", "manager"]
        ).exists()
    ):
        result["can_change_pickup"] = True
    if customer and item.state in ("reserved", "ready", "dispatched"):
        result["code"] = code(item)
    if (
        customer
        and not item.destination
        and not item.business.pickup_suspended
        and item.state in ("accepted", "preparing", "ready")
    ):
        result["pickup"] = item.agreed_pickup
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

    def post(self, request):
        from django.contrib.auth.models import User
        from django.db import transaction

        from .models import CartLine

        data = ItemInput(
            data=request.data.get("items") if isinstance(request.data, dict) else None,
            many=True,
            max_length=500,
        )
        data.is_valid(raise_exception=True)
        skipped = []
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            for row in data.validated_data:
                pk = row["product"]
                eligible = Product.objects.filter(
                    pk=pk, active=True, business__approved=True, business__paused=False
                ).exclude(business__kind="subsidized")
                if (
                    not eligible.exists()
                    or Membership.objects.filter(
                        user=request.user, active=True, business__products__pk=pk
                    ).exists()
                ):
                    skipped.append(pk)
                    continue
                _, created = CartLine.objects.get_or_create(
                    customer=request.user,
                    product_id=pk,
                    defaults={"quantity": row["quantity"]},
                )
                if not created:
                    skipped.append(pk)
        return Response({"preserved": skipped})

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


class QuoteOptions(APIView):
    """Preview a bounded page of candidate windows using checkout validation."""

    def post(self, request):
        from uuid import uuid4

        from django.db import transaction
        from django.http import Http404

        from .workflow import Conflict

        if not isinstance(request.data, dict):
            raise s.ValidationError("درخواست نامعتبر است")
        ids = s.ListField(
            child=s.IntegerField(min_value=0, max_value=2**63 - 1),
            min_length=1,
            max_length=5,
        ).run_validation(request.data.get("slots"))
        data = CheckoutInput(data={**request.data, "request_id": uuid4()})
        data.is_valid(raise_exception=True)
        base = data.validated_data
        if any(
            k in base
            for k in ("production_slot", "window", "entitlement", "expected_start")
        ):
            raise s.ValidationError("درخواست بازه نامعتبر است")
        result = []
        for key in dict.fromkeys(ids):
            candidate = dict(base)
            if key:
                candidate["production_slot"] = key
            try:
                with transaction.atomic():
                    item = checkout(request.user, candidate)
                    result.append(
                        dict(
                            slot=key,
                            deadline=item.deadline,
                            free_until=item.original_cutoff,
                            promised_at=item.promised_at,
                            total=item.total,
                        )
                    )
                    transaction.set_rollback(True)
            except (Conflict, Http404):
                continue
        return Response(result)


class Quote(APIView):
    def post(self, request):
        from uuid import uuid4

        from django.db import transaction

        if not isinstance(request.data, dict):
            raise s.ValidationError("درخواست نامعتبر است")
        data = CheckoutInput(data={**request.data, "request_id": uuid4()})
        data.is_valid(raise_exception=True)
        with transaction.atomic():
            item = checkout(request.user, data.validated_data)
            result = dict(
                total=item.total,
                free_until=item.original_cutoff,
                promised_at=item.promised_at,
                deadline=item.deadline,
            )
            transaction.set_rollback(True)
        return Response(result)


class Purchases(APIView):
    def get(self, request):
        items = feed(purchases().filter(customer=request.user), request)
        return Response([show(item, request.user) for item in items])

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
        policy = BookingPolicy.current()
        result = []
        for m in Membership.objects.filter(
            user=request.user, active=True, business__approved=True
        ).select_related("business"):
            items = (
                purchases()
                .filter(business=m.business, period=m.business.period)
                .exclude(customer=request.user)
                .select_related("business", "window")
            )
            result.append(
                dict(
                    business=m.business_id,
                    period=m.business.period,
                    kind=m.business.kind,
                    shared_stock=m.business.shared_stock,
                    batches=list(
                        Batch.objects.filter(
                            product__business=m.business, fresh_until__gt=timezone.now()
                        )
                        .filter(Q(available__gt=0) | Q(walk_in__gt=0))
                        .order_by("fresh_until")
                        .values(
                            "id",
                            "product__name",
                            "shared",
                            "available",
                            "walk_in",
                            "sold",
                            "baked",
                            "fresh_until",
                        )
                    )
                    if m.role != "operator"
                    else [],
                    zones=list(m.business.zones.values("area", "fee")),
                    paused=m.business.paused,
                    products=list(
                        m.business.products.values(
                            "id",
                            "name",
                            "price",
                            "active",
                            "ingredients",
                            "units",
                            "description",
                            "bread_type_id",
                            "made_to_order",
                            "resource",
                            "alternatives",
                            "batch_size",
                            "first_minutes",
                            "extra_minutes",
                            "fresh_minutes",
                            "allergens",
                        )
                    ),
                    name=m.business.name,
                    role=m.role,
                    bread_types=list(
                        BreadType.objects.values(
                            "id", "name", "fresh_min", "fresh_default", "fresh_max"
                        )
                    ),
                    membership=m.pk,
                    coverage=dict(
                        public=m.business.visibility == "D",
                        province=m.business.province,
                        latitude=m.business.latitude,
                        longitude=m.business.longitude,
                        bands=m.business.distance_bands,
                    )
                    if m.role != "operator"
                    else None,
                    privacy=dict(
                        visibility=m.business.visibility,
                        pickup=m.business.pickup,
                        city=m.business.city,
                        area=m.business.area,
                        pickup_enabled=m.business.pickup_enabled,
                        separate_pickup=m.business.separate_pickup,
                    )
                    if m.role == "owner" and m.business.kind == "home"
                    else None,
                    buffer_bounds=[policy.buffer_min, policy.buffer_max],
                    response_bounds=policy.response_bounds(m.business.kind),
                    fulfillment={
                        key: policy.response_for(m.business)
                        if key == "response_minutes"
                        else policy.buffer_for(m.business)
                        if key == "buffer_minutes"
                        else getattr(m.business, key)
                        for key in (
                            "minimum",
                            "prepare_minutes",
                            "response_minutes",
                            "buffer_minutes",
                            "preorder",
                        )
                    },
                    shifts=list(
                        m.business.shifts.filter(closed=None, end__gt=timezone.now())
                        .annotate(
                            affected=Count(
                                "windows__purchase",
                                filter=Q(
                                    windows__purchase__state="reserved",
                                    windows__purchase__deadline__gt=timezone.now(),
                                ),
                            )
                        )
                        .values("id", "start", "end", "affected", "share")
                    ),
                    schedule={
                        "horizon": m.business.horizon,
                        "release_hour": m.business.release_hour,
                        "lead_minutes": m.business.lead_minutes,
                        "managed": BookingPolicy.current().online_max is not None,
                    },
                    staff=roster(m),
                    purchases=[
                        show(item, request.user) for item in feed(items, request)
                    ],
                )
            )
        return Response(result)


class MovePreview(APIView):
    def get(self, request, pk):
        item = get_object_or_404(
            Purchase, pk=pk, customer=request.user, state="reserved"
        )
        target = get_object_or_404(
            Window,
            business=item.business,
            pk=s.IntegerField(min_value=1).run_validation(
                request.query_params.get("window")
            ),
        )
        cutoff = cancellation_cutoff(item, target.start)
        return Response(
            dict(free_until=cutoff, late=timezone.now() > cutoff, start=target.start)
        )


class Profile(APIView):
    def get(self, request):
        return Response(
            dict(
                phone=request.user.username,
                attendance=attendance_summary(request.user, timezone.now()),
                name=request.user.first_name,
                entitlements=list(
                    Entitlement.objects.filter(
                        original__customer=request.user,
                        consumed=False,
                        expires__gte=timezone.localdate(),
                    ).values("id", "expires", "quantities")
                ),
                can_apply=Membership.objects.filter(
                    user=request.user, active=True, role="owner"
                ).count()
                < BookingPolicy.current().owner_limit,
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
