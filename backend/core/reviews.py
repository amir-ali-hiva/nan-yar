import re
from collections import defaultdict
from datetime import timedelta
from statistics import mean

from django.db import transaction
from django.db.models import Avg, F, Window
from django.db.models.functions import RowNumber
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ModerationTerm, Purchase, Review, ReviewRevision
from .workflow import require


def summaries(shops):
    result = {shop.pk: {"comments": []} for shop in shops}
    qs = Review.objects.filter(
        purchase__business_id__in=result.keys(), withdrawn=False, invalid=False
    )
    for metric in ("quality", "service"):
        users = defaultdict(lambda: defaultdict(list))
        for row in (
            qs.filter(product__isnull=metric == "service")
            .values("purchase__business_id", "purchase__customer_id", "purchase_id")
            .annotate(score=Avg("stars"))
        ):
            users[row["purchase__business_id"]][row["purchase__customer_id"]].append(
                row["score"]
            )
        for pk, data in result.items():
            group = users[pk]
            data[metric] = dict(
                count=sum(map(len, group.values())),
                average=round(mean(mean(v) for v in group.values()), 2)
                if len(group) >= 5
                else None,
            )
    comments = (
        qs.filter(published=True)
        .exclude(text="")
        .select_related("product", "purchase")
        .annotate(
            position=Window(
                expression=RowNumber(),
                partition_by=[F("purchase__business_id")],
                order_by=[F("updated").desc(), F("pk").desc()],
            )
        )
        .filter(position__lte=10)
        .order_by("-updated", "-pk")
    )
    for r in comments:
        result[r.purchase.business_id]["comments"].append(
            dict(
                name=r.display_name or "کاربر نان‌یار",
                item=r.product.name if r.product_id else "خدمات",
                text=r.text,
                stars=r.stars,
                edited=bool(r.revisions),
                updated=r.updated,
            )
        )
    return result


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
        require(item.state == "completed", "تحویل تأیید نشده است")
        completed = item.events.get(action="completed")
        require(
            timezone.localdate()
            <= timezone.localdate(completed.at) + timedelta(days=7),
            "مهلت ثبت نظر به پایان رسیده است",
        )
        data = Evaluation(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        product = values["product"]
        require(
            product is None
            or item.lines.filter(product_id=product).exclude(delivered=0).exists(),
            "محصول در سفارش نیست",
        )
        review, new = Review.objects.select_for_update().get_or_create(
            purchase=item, product_id=product, defaults={"stars": values["stars"]}
        )
        require(
            not review.invalid and not review.withdrawn and review.revisions < 2,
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
