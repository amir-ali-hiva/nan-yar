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
    BookingPolicy,
    CourierActivity,
    CourierExtension,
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
        member = get_object_or_404(
            Membership.objects.select_for_update(),
            business=order.business,
            user=request.user,
            active=True,
            business__approved=True,
        )
        require(
            order.customer_id != request.user.pk, "امکان مدیریت سفارش شخصی وجود ندارد"
        )
        policy = BookingPolicy.current()
        extension = None
        if request.data.get("extend") is True:
            require(
                member.role in ("owner", "manager") or member.pk == order.operator_id,
                "دسترسی ندارید",
            )
            previous = get_object_or_404(
                CourierGrant.objects.select_for_update(), purchase=order, revoked=False
            )
            phone = previous.phone
            count = CourierExtension.objects.filter(
                previous__purchase=order, replacement__isnull=False
            ).count()
            reason = s.CharField(max_length=500).run_validation(
                request.data.get("reason")
            )
            extension, _ = CourierExtension.objects.get_or_create(
                previous=previous,
                defaults={"requester": request.user, "reason": reason},
            )
            if count >= policy.extension_count and not extension.approved_by_id:
                return Response({"pending": True}, 202)
            expires = max(previous.expires, timezone.now()) + timedelta(
                minutes=policy.extension_minutes
            )
        else:
            require(member.role in ("owner", "manager"), "دسترسی ندارید")
            phone = mobile(request.data)
            start = order.events.get(action="dispatched").at
            scheduled = order.promised_at
            if not scheduled:
                minutes = s.IntegerField(min_value=1, max_value=180).run_validation(
                    request.data.get("minutes")
                )
                scheduled = start + timedelta(minutes=minutes)
            expires = min(
                start + timedelta(minutes=policy.courier_cap),
                scheduled + timedelta(minutes=policy.courier_after_eta),
            )
        require(expires > timezone.now(), "مهلت دسترسی به پایان رسیده است")
        CourierGrant.objects.filter(purchase=order).update(revoked=True)
        secret = secrets.token_urlsafe(32)
        grant = CourierGrant.objects.create(
            purchase=order,
            issuer=request.user,
            digest=token_digest(secret),
            phone=phone,
            expires=expires,
        )
        if extension:
            extension.replacement = grant
            extension.save(update_fields=["replacement"])
            event = Event.objects.create(
                purchase=order, actor=request.user, action="courier_extended"
            )
            Notice.objects.create(user=order.customer, event=event)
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
            return closed(request, order, grant, reported=True)
        if method == "collect":
            return collect(request, order, grant)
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
                return closed(request, order, grant, done=True)
            context["error"] = "کد تحویل معتبر نیست یا موقتاً مسدود شده است"
    return render(request, "core/courier.html", context)


def closed(request, order, grant, **context):
    if not hasattr(order, "receipt"):
        request.session["collection_grant"] = grant.pk
        context["collect_only"] = True
        context["total"] = order.total
    elif order.receipt.courier_id == grant.pk:
        request.session["correction_grant"] = grant.pk
        context["correction"] = grant.pk
    return render(request, "core/courier.html", context)


def collect(request, order, grant):
    from .payments import Collection

    form = Collection(data=request.POST)
    if not form.is_valid() or hasattr(order, "receipt"):
        return HttpResponse(status=400)
    Receipt.objects.create(purchase=order, courier=grant, **form.validated_data)
    event = Event.objects.create(purchase=order, action="collect")
    Notice.objects.create(event=event, user=order.customer)
    CourierActivity.objects.create(grant=grant, action="collect")
    return redirect(request.path)


@never_cache
@require_http_methods(["POST"])
@transaction.atomic
def collection(request):
    grant = get_object_or_404(
        CourierGrant,
        pk=request.session.get("collection_grant"),
        revoked=True,
        expires__gt=timezone.now(),
    )
    order = get_object_or_404(
        Purchase.objects.select_for_update(),
        pk=grant.purchase_id,
        state__in=["completed", "unconfirmed", "disputed_delivery"],
        business__approved=True,
    )
    response = collect(request, order, grant)
    if response.status_code != 302:
        return response
    request.session.pop("collection_grant", None)
    return closed(request, order, grant, done=True)


@never_cache
@require_http_methods(["POST"])
@transaction.atomic
def correct_collection(request):
    from .models import Correction
    from .payments import effective, notify

    grant_id = request.session.get("correction_grant")
    if grant_id is None or request.POST.get("grant") != str(grant_id):
        return HttpResponse(status=404)
    grant = get_object_or_404(
        CourierGrant, pk=grant_id, revoked=True, expires__gt=timezone.now()
    )
    order = get_object_or_404(
        Purchase.objects.select_for_update(),
        pk=grant.purchase_id,
        business__approved=True,
    )
    receipt = get_object_or_404(
        Receipt.objects.select_for_update(), courier=grant, purchase=order
    )
    amount = s.IntegerField(min_value=0, max_value=10**11)
    reason = s.CharField(max_length=500)
    try:
        proposed = amount.run_validation(request.POST.get("amount"))
        explanation = reason.run_validation(request.POST.get("reason"))
    except s.ValidationError:
        return HttpResponse(status=400)
    before = effective(receipt)
    if before == proposed or receipt.corrections.filter(resolved=None).exists():
        return HttpResponse(status=409)
    change = Correction.objects.create(
        receipt=receipt,
        courier=grant,
        before=before,
        proposed=proposed,
        reason=explanation,
        status="seller",
    )
    change.notice = notify(receipt, None, "correct")
    change.save(update_fields=["notice"])
    CourierActivity.objects.create(grant=grant, action="request_correction")
    request.session.pop("correction_grant", None)
    return render(request, "core/courier.html", {"correction_sent": True})
