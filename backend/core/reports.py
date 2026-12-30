from collections import Counter, defaultdict

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Membership, Purchase, Receipt


def summarize(orders, detail):
    stats = orders.aggregate(orders=Count("pk"))
    states = Counter(dict(orders.values_list("state").annotate(n=Count("pk"))))
    stats.update(
        completed=states["completed"],
        expired=states["expired"],
        shortfalls=orders.filter(
            Q(state="stock_shortfall")
            | Q(shortfall__isnull=False)
            | Q(amendment__isnull=False)
        ).count(),
        outstanding_stock=orders.filter(
            stock_review__isnull=False, stock_review__resolved__isnull=True
        ).count(),
        unconfirmed_starts=orders.filter(work__flagged=True).distinct().count(),
        delays=orders.filter(timings__isnull=False).distinct().count(),
        missed_cancel=orders.filter(events__action="cancel_timeout").distinct().count(),
        quality=orders.filter(quality_flagged_at__isnull=False).count(),
        sales=orders.filter(state="completed").aggregate(n=Sum("total", default=0))[
            "n"
        ],
    )
    rows = (
        Receipt.objects.filter(purchase__in=orders)
        .select_related("dispute")
        .prefetch_related("corrections__adjustment__dispute", "refunds")
    )
    totals = Counter(
        reported=0,
        confirmed=0,
        unconfirmed=0,
        disputed=0,
        review=0,
        pending_correction=0,
        refunded=0,
    )
    collectors = defaultdict(Counter)
    for row in rows.iterator(chunk_size=200):
        changes = list(row.corrections.all())
        adjustments = [c.adjustment for c in changes if hasattr(c, "adjustment")]
        amount = row.amount + sum(a.delta for a in adjustments)
        totals["reported"] += amount
        if any(c.resolved is None for c in changes):
            totals["pending_correction"] += amount
        if any(c.status == "support" for c in changes):
            status = "review"
        elif (hasattr(row, "dispute") and not row.dispute.resolved) or any(
            hasattr(a, "dispute") and not a.dispute.resolved for a in adjustments
        ):
            status = "disputed"
        elif row.confirmed_at and not adjustments:
            status = "confirmed"
        else:
            status = "unconfirmed"
        totals[status] += amount
        totals["refunded"] += sum(
            r.amount for r in row.refunds.all() if r.status == "confirmed"
        )
        if detail:
            key = (
                f"courier-{row.courier_id}"
                if row.courier_id
                else f"staff-{row.collector_id}"
            )
            collectors[key][status] += amount
            collectors[key]["reported"] += amount
    stats["collections"] = dict(totals)
    if detail:
        stats["collectors"] = {key: dict(value) for key, value in collectors.items()}
    return stats


class SellerReport(APIView):
    def get(self, request, pk):
        member = get_object_or_404(
            Membership.objects.select_related("business"),
            business_id=pk,
            active=True,
            business__approved=True,
            user=request.user,
            role__in=["owner", "manager"],
        )
        orders = Purchase.objects.filter(business=member.business)
        current = member.business.period
        return Response(
            dict(
                current=summarize(orders.filter(period=current), True),
                previous=summarize(orders.filter(period__lt=current), False)
                if current > 1
                else None,
            )
        )
