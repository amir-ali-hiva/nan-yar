import re
from collections import defaultdict
from datetime import timedelta
from statistics import mean

from django.db import transaction
from django.db.models import F, Q, Window
from django.db.models.functions import RowNumber
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    BookingPolicy,
    Business,
    Complaint,
    ContentReport,
    Event,
    Membership,
    ModerationTerm,
    Notice,
    Purchase,
    Reply,
    ReplyRevision,
    Review,
    ReviewRevision,
)
from .workflow import require


def summaries(shops, policy):
    result = {shop.pk: {"comments": [], "period": shop.period} for shop in shops}
    qs = Review.objects.filter(
        purchase__business_id__in=result.keys(), withdrawn=False, invalid=False
    )
    experiences = defaultdict(list)
    products = defaultdict(lambda: defaultdict(list))
    for business, user, order, product, stars in (
        qs.filter(purchase__period=F("purchase__business__period"))
        .values_list(
            "purchase__business_id",
            "purchase__customer_id",
            "purchase_id",
            "product_id",
            "stars",
        )
        .iterator()
    ):
        metric = "quality" if product is not None else "service"
        experiences[business, metric, user, order].append(stars)
        if product is not None:
            products[product][user].append(stars)
    users = defaultdict(lambda: defaultdict(list))
    for (business, metric, user, order), scores in experiences.items():
        users[business, metric][user].append(mean(scores))

    def scores_for(group):
        return dict(
            count=sum(map(len, group.values())),
            average=round(mean(mean(v) for v in group.values()), 2)
            if len(group) >= policy.rating_threshold
            else None,
        )

    for shop in shops:
        data = result[shop.pk]
        for metric in ("quality", "service"):
            data[metric] = scores_for(users[shop.pk, metric])
        for product in shop.products.all():
            product.quality = scores_for(products[product.pk])
    comments = (
        qs.filter(published=True)
        .exclude(text="")
        .select_related("product", "purchase", "purchase__shortfall", "reply")
        .annotate(
            position=Window(
                expression=RowNumber(),
                partition_by=[F("purchase__business_id")],
                order_by=[F("updated").desc(), F("pk").desc()],
            )
        )
        .filter(position__lte=11)
        .order_by("-updated", "-pk")
    )
    for r in comments:
        group = result[r.purchase.business_id]
        if r.position == 11:
            group["has_more"] = True
        else:
            group["comments"].append(public_comment(r, group["period"]))
    return result


def public_comment(r, period):
    return dict(
        id=r.pk,
        previous=r.purchase.period != period,
        badge="partial"
        if hasattr(r.purchase, "shortfall") and r.purchase.state == "completed"
        else "not_delivered"
        if r.purchase.state == "not_delivered"
        else "bakery_cancelled"
        if r.purchase.state
        in ("bakery_cancelled", "stock_shortfall", "delay_cancelled")
        else "collection"
        if r.purchase.window_id
        else "purchase",
        reply=dict(text=r.reply.text, edited=bool(r.reply.revisions))
        if hasattr(r, "reply") and r.reply.published and not r.reply.deleted
        else None,
        name=r.display_name or "کاربر نان‌یار",
        item=r.product.name if r.product_id else "خدمات",
        text=r.text,
        stars=r.stars,
        edited=bool(r.revisions or r.corrected),
        updated=r.updated,
    )


class OlderComments(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        shop = get_object_or_404(Business, pk=pk, approved=True, paused=False)
        before = s.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(
            request.query_params.get("before")
        )
        updated = s.DateTimeField().run_validation(request.query_params.get("updated"))
        rows = list(
            Review.objects.filter(
                Q(updated__lt=updated) | Q(updated=updated, pk__lt=before),
                purchase__business=shop,
                published=True,
                withdrawn=False,
                invalid=False,
            )
            .exclude(text="")
            .select_related("product", "purchase", "purchase__shortfall", "reply")
            .order_by("-updated", "-pk")[:11]
        )
        return Response(
            dict(
                comments=[public_comment(r, shop.period) for r in rows[:10]],
                has_more=len(rows) > 10,
            )
        )


class Evaluation(s.Serializer):
    product = s.IntegerField(min_value=1, allow_null=True)
    stars = s.IntegerField(min_value=1, max_value=5)
    text = s.CharField(required=False, default="", allow_blank=True, max_length=500)
    named = s.BooleanField(default=False)


def moderate(text):
    if re.search(
        r"\d[\s\d-]{6,}|https?://|www\.|@|\.ir\b|\.com\b", text, re.IGNORECASE
    ):
        return False
    return not any(
        t.casefold() in text.casefold()
        for t in ModerationTerm.objects.values_list("term", flat=True)
    )


class Evaluate(APIView):
    @transaction.atomic
    def post(self, request, pk):
        item = get_object_or_404(
            Purchase.objects.select_for_update(), pk=pk, customer=request.user
        )
        if item.business.members.filter(user=request.user, active=True).exists():
            raise PermissionDenied()
        policy = BookingPolicy.current()
        require(
            item.state
            in (
                "completed",
                "not_delivered",
                "bakery_cancelled",
                "stock_shortfall",
                "delay_cancelled",
            ),
            "تحویل تأیید نشده است",
        )
        completed = item.events.get(action=item.state)
        require(
            timezone.localdate()
            <= timezone.localdate(completed.at) + timedelta(days=policy.rating_days),
            "مهلت ثبت نظر به پایان رسیده است",
        )
        data = Evaluation(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        product = values["product"]
        require(
            product is None or item.state == "completed",
            "برای عدم تحویل فقط امتیاز خدمات مجاز است",
        )
        require(
            product is None
            or item.lines.filter(product_id=product).exclude(delivered=0).exists(),
            "محصول در سفارش نیست",
        )
        review, new = Review.objects.select_for_update().get_or_create(
            purchase=item, product_id=product, defaults={"stars": values["stars"]}
        )
        require(
            not review.invalid
            and not review.withdrawn
            and (new or review.revisions < policy.edit_limit),
            "امکان ویرایش وجود ندارد",
        )
        review.revisions += int(not new)
        review.stars = values["stars"]
        review.text = values["text"]
        name = request.user.first_name.split()
        review.display_name = (
            name[0] if values["named"] and name and name[0].isalpha() else ""
        )
        review.published = moderate(review.text)
        if review.text and review.published and not review.first_publication:
            from .moderation import announce

            review.first_publication = timezone.now()
            announce(review)
        review.save()
        ReviewRevision.objects.create(
            review=review, text=review.text, stars=review.stars, withdrawn=False
        )
        return Response({"published": review.published})

    @transaction.atomic
    def delete(self, request, pk):
        item = get_object_or_404(
            Purchase.objects.select_for_update(), pk=pk, customer=request.user
        )
        reviews = item.reviews.select_for_update().filter(withdrawn=False)
        if "id" in request.query_params:
            reviews = reviews.filter(
                pk=s.IntegerField().run_validation(request.query_params["id"])
            )
        for review in reviews:
            review.withdrawn = True
            review.save(update_fields=["withdrawn"])
            ReviewRevision.objects.create(
                review=review, text=review.text, stars=review.stars, withdrawn=True
            )
        return Response(status=204)


def customer_notice(purchase, actor, action):
    event = Event.objects.create(purchase=purchase, actor=actor, action=action)
    Notice.objects.create(user=purchase.customer, event=event)


class Complaints(APIView):
    @transaction.atomic
    def post(self, request, pk):
        order = get_object_or_404(Purchase, pk=pk, customer=request.user)
        text = s.CharField(max_length=1000).run_validation(request.data.get("text"))
        complaint = Complaint.objects.create(
            purchase=order, text=text, urgent=order.state == "dispatched"
        )
        return Response({"id": complaint.pk}, 201)


class Feedback(APIView):
    @transaction.atomic
    def post(self, request, pk, action):
        review = get_object_or_404(
            Review.objects.select_for_update().exclude(text=""),
            pk=pk,
            published=True,
            invalid=False,
            withdrawn=False,
            purchase__business__approved=True,
        )
        now = timezone.now()
        reply = Reply.objects.select_for_update().filter(review=review).first()
        if action in ("report", "report_reply"):
            is_reply = action == "report_reply"
            if is_reply:
                require(
                    reply and reply.published and not reply.deleted,
                    "پاسخ در دسترس نیست",
                )
            reason = s.CharField(max_length=500).run_validation(
                request.data.get("reason")
            )
            content = reply if is_reply else review
            priority = not moderate(content.text)
            _, created = ContentReport.objects.get_or_create(
                review=review,
                reply=is_reply,
                reporter=request.user,
                defaults={"reason": reason, "priority": priority},
            )
            require(created, "گزارش قبلاً ثبت شده است")
            if priority:
                content.published = False
                content.save(update_fields=["published"])
            return Response({"ok": True})
        if action not in ("reply", "delete_reply"):
            return Response(status=404)
        member = get_object_or_404(
            Membership.objects.select_for_update(),
            business=review.purchase.business,
            user=request.user,
            role__in=["owner", "manager"],
            active=True,
        )
        if (
            review.purchase.period != review.purchase.business.period
            or review.purchase.customer_id == request.user.pk
        ):
            raise PermissionDenied()
        policy = BookingPolicy.current()
        if reply:
            require(
                not reply.deleted
                and (member.role == "owner" or reply.author == request.user),
                "ویرایش مجاز نیست",
            )
            if action == "delete_reply":
                reply.deleted = now
                reply.published = False
            else:
                require(
                    reply.revisions < policy.reply_edit_limit
                    and (
                        not reply.first_publication
                        or timezone.localdate()
                        <= timezone.localdate(reply.first_publication)
                        + timedelta(days=policy.reply_edit_days)
                    ),
                    "مهلت ویرایش پاسخ پایان یافته است",
                )
                reply.revisions += 1
        else:
            require(
                action == "reply"
                and review.first_publication
                and timezone.localdate()
                <= timezone.localdate(review.first_publication)
                + timedelta(days=policy.reply_days),
                "مهلت پاسخ پایان یافته است",
            )
            reply = Reply(review=review, author=request.user)
        if not reply.deleted:
            reply.text = s.CharField(max_length=500).run_validation(
                request.data.get("text")
            )
            reply.published = moderate(reply.text)
            if reply.published and not reply.first_publication:
                reply.first_publication = now
                customer_notice(review.purchase, request.user, "reply")
        reply.save()
        ReplyRevision.objects.create(
            reply=reply,
            editor=request.user,
            text=reply.text,
            deleted=bool(reply.deleted),
        )
        return Response({"published": reply.published})
