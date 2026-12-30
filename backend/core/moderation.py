from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    BookingPolicy,
    Event,
    ModerationAppeal,
    ModerationDecision,
    Notice,
    Review,
    ReviewRevision,
)
from .reviews import customer_notice, moderate
from .workflow import require


def announce(review):
    order = review.purchase
    if order.period != order.business.period:
        return
    event = Event.objects.create(purchase=order, action="review_published")
    Notice.objects.bulk_create(
        [
            Notice(event=event, user_id=uid)
            for uid in order.business.members.filter(
                active=True, role__in=["owner", "manager"]
            )
            .exclude(user_id=order.customer_id)
            .values_list("user_id", flat=True)
        ]
    )


def reject(review, user, reason):
    until = None
    if not review.invalid and not review.corrected:
        policy = BookingPolicy.current()
        event = review.purchase.events.filter(action=review.purchase.state).first()
        until = max(
            timezone.localdate(event.at if event else review.purchase.created)
            + timedelta(days=policy.rating_days),
            timezone.localdate() + timedelta(days=policy.text_days),
        )
    ModerationDecision.objects.create(
        review=review,
        reviewer=user,
        reason=reason,
        invalid=review.invalid,
        content=review.text,
        correct_until=until,
    )
    customer_notice(review.purchase, user, "moderated")


def restrictions(review, policy):
    result = dict(edit_limit=policy.edit_limit, decisions=[])
    latest = max(review.decisions.all(), key=lambda d: d.pk, default=None)
    for d in review.decisions.all():
        appeal = getattr(d, "appeal", None)
        until = timezone.localdate(d.notified) + timedelta(days=7)
        result["decisions"].append(
            dict(
                id=d.pk,
                reason=d.reason,
                can_appeal=not appeal and timezone.localdate() <= until,
                can_correct=bool(
                    d == latest
                    and not review.invalid
                    and not review.corrected
                    and not review.published
                    and d.correct_until
                    and timezone.localdate() <= d.correct_until
                ),
                outcome=appeal.outcome if appeal else None,
                final_reason=appeal.reason if appeal else None,
            )
        )
    return result


class ChallengeDecision(APIView):
    @transaction.atomic
    def post(self, request, pk):
        d = get_object_or_404(
            ModerationDecision, pk=pk, review__purchase__customer=request.user
        )
        review = get_object_or_404(
            Review.objects.select_for_update(), pk=d.review_id, withdrawn=False
        )
        text = s.CharField(max_length=500).run_validation(request.data.get("text"))
        if request.data.get("action") == "appeal":
            require(
                timezone.localdate()
                <= timezone.localdate(d.notified) + timedelta(days=7)
                and not hasattr(d, "appeal"),
                "مهلت یا تعداد اعتراض تمام شده است",
            )
            ModerationAppeal.objects.create(decision=d, explanation=text)
        else:
            require(
                request.data.get("action") == "correct"
                and not review.corrected
                and not review.published
                and not review.invalid
                and review.decisions.latest("id") == d
                and d.correct_until
                and timezone.localdate() <= d.correct_until,
                "اصلاح متن مجاز نیست",
            )
            review.text = text
            review.corrected = timezone.now()
            review.published = moderate(text)
            if review.published and not review.first_publication:
                review.first_publication = timezone.now()
                announce(review)
            review.save()
            ReviewRevision.objects.create(
                review=review, text=text, stars=review.stars, withdrawn=False
            )
        return Response({"ok": True})
