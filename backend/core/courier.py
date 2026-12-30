import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import code_digest, mobile, send_sms, token_digest
from .models import (
    CourierActivity,
    CourierGrant,
    Event,
    Membership,
    Notice,
    Purchase,
    Receipt,
)
from .workflow import (
    Conflict,
    finish,
    flag_quality,
    require,
    unconfirmed,
    verify_handover,
)


class Issue(APIView):
    @transaction.atomic
    def post(self, request, pk):
        order = get_object_or_404(
            Purchase.objects.select_for_update(), pk=pk, state="dispatched"
        )
        get_object_or_404(
            Membership.objects.select_for_update(),
            business=order.business,
            user=request.user,
            role__in=["owner", "manager"],
            active=True,
            business__approved=True,
        )
        require(
            order.customer_id != request.user.pk, "امکان مدیریت سفارش شخصی وجود ندارد"
        )
        phone = mobile(request.data)
        minutes = s.IntegerField(min_value=1, max_value=180).run_validation(
            request.data.get("minutes")
        )
        start = order.events.get(action="dispatched").at
        expires = min(
            start + timedelta(hours=3), start + timedelta(minutes=minutes + 60)
        )
        require(expires > timezone.now(), "مهلت دسترسی به پایان رسیده است")
        CourierGrant.objects.filter(purchase=order).update(revoked=True)
        secret = secrets.token_urlsafe(32)
        CourierGrant.objects.create(
            purchase=order,
            issuer=request.user,
            digest=token_digest(secret),
            phone=phone,
            expires=expires,
        )
        return Response(
            {
                "url": request.build_absolute_uri("/courier/" + secret + "/"),
                "expires": expires,
            }
        )


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def page(request, secret):
    now = timezone.now()
    grants = CourierGrant.objects.filter(
        digest=token_digest(secret), expires__gt=now, revoked=False
    )
    ref = get_object_or_404(grants)
    order = get_object_or_404(
        Purchase.objects.select_for_update(),
        pk=ref.purchase_id,
        state="dispatched",
        business__approved=True,
    )
    grant = get_object_or_404(grants.select_for_update())
    verified = request.session.get("verified_grant") == grant.pk
    method = request.POST.get("action", "view")
    CourierActivity.objects.create(
        grant=grant,
        action=method
        if method in ("send", "verify", "deliver", "unconfirmed")
        else "view",
    )
    context = {"seconds": max(0, int((grant.expires - now).total_seconds()))}
    if method == "send" and not verified:
        if grant.sent and grant.sent + timedelta(seconds=60) > now:
            context["error"] = "یک دقیقه صبر کنید"
        else:
            otp = f"{secrets.randbelow(1000000):06d}"
            if settings.LOCAL or send_sms(grant.phone, otp):
                grant.sent = now
                grant.challenge = code_digest(secret, otp)
                grant.attempts = 0
                grant.save()
                if settings.LOCAL:
                    context["local_code"] = otp
            else:
                context["error"] = "پیامک ارسال نشد"
    elif method == "verify" and not verified:
        if (
            grant.sent
            and grant.sent + timedelta(minutes=2) > now
            and grant.attempts < 5
            and secrets.compare_digest(
                grant.challenge, code_digest(secret, request.POST.get("otp", ""))
            )
        ):
            grant.challenge = ""
            grant.save()
            request.session.cycle_key()
            request.session["verified_grant"] = grant.pk
            return redirect(request.path)
        if grant.attempts < 5:
            grant.attempts += 1
            grant.save()
        context["error"] = "کد معتبر نیست"
    if verified:
        has_receipt = hasattr(order, "receipt")
        context.update(order=order, paid=has_receipt)
        if method == "unconfirmed":
            reason = request.POST.get("reason", "").strip()
            if not reason or len(reason) > 500:
                return HttpResponse(status=400)
            unconfirmed(order, reason, courier=grant)
            request.session.pop("verified_grant", None)
            return render(request, "core/courier.html", {"reported": True})
        if method == "deliver":
            payment = request.POST.get("method", "")
            if payment and payment not in dict(Receipt.METHODS):
                return HttpResponse(status=400)
            try:
                valid = verify_handover(order, request.POST.get("code", ""), now)
            except Conflict:
                valid = False
            if valid:
                flag_quality(order, now)
                if payment and not has_receipt:
                    Receipt.objects.create(
                        purchase=order,
                        courier=grant,
                        amount=order.total,
                        method=payment,
                    )
                    event = Event.objects.create(purchase=order, action="collect")
                    Notice.objects.create(event=event, user=order.customer)
                finish(order, None, "completed")
                grant.revoked = True
                grant.save()
                CourierActivity.objects.create(grant=grant, action="completed")
                request.session.pop("verified_grant", None)
                return render(request, "core/courier.html", {"done": True})
            context["error"] = "کد تحویل معتبر نیست یا موقتاً مسدود شده است"
    return render(request, "core/courier.html", context)
