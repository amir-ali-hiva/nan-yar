import hashlib
import json
import re
import secrets
from datetime import timedelta
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import Challenge, Session


def token_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def mobile(data):
    if not isinstance(data, dict):
        raise ValidationError({"detail": "درخواست معتبر نیست"})
    value = (
        str(data.get("phone", ""))
        .strip()
        .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    )
    if value.startswith("+98"):
        value = "0" + value[3:]
    if not re.fullmatch("09[0-9]{9}", value):
        raise ValidationError({"detail": "شماره موبایل را بررسی کنید"})
    return value


def code_digest(phone, code):
    return salted_hmac("login", phone + code, algorithm="sha256").hexdigest()


def send_sms(phone, code):
    if settings.SMS_GATEWAY.startswith("https://") and settings.SMS_TOKEN:
        try:
            req = Request(
                settings.SMS_GATEWAY,
                json.dumps({"phone": phone, "code": code}).encode(),
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + settings.SMS_TOKEN,
                },
            )
            with urlopen(req, timeout=5) as response:
                if response.status in (200, 201, 202, 204):
                    return True
        except OSError:
            pass
    return False


class SendLimit(AnonRateThrottle):
    scope = "otp"


class VerifyLimit(AnonRateThrottle):
    scope = "verification"


class Start(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [SendLimit]

    def post(self, request):
        phone = mobile(request.data)
        now = timezone.now()
        code = f"{secrets.randbelow(1000000):06d}"
        with transaction.atomic():
            obj, new = Challenge.objects.select_for_update().get_or_create(
                phone=phone, defaults={"sent": now}
            )
            if not new and obj.sent > now - timedelta(seconds=60):
                return Response({"detail": "یک دقیقه صبر کنید"}, 429)
            obj.sent, obj.attempts, obj.digest = now, 0, code_digest(phone, code)
            obj.save()
        if settings.LOCAL:
            return Response({"local_code": code})
        if send_sms(phone, code):
            return Response({"sent": True})
        Challenge.objects.filter(pk=phone, digest=obj.digest).delete()
        return Response({"detail": "ارسال پیامک ممکن نیست"}, 503)


class Verify(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [VerifyLimit]

    @transaction.atomic
    def post(self, request):
        phone = mobile(request.data)
        now = timezone.now()
        obj = (
            Challenge.objects.select_for_update()
            .filter(pk=phone, attempts__lt=5, sent__gt=now - timedelta(minutes=2))
            .first()
        )
        if not obj or not secrets.compare_digest(
            obj.digest, code_digest(phone, str(request.data.get("code", "")))
        ):
            if obj:
                obj.attempts += 1
                obj.save(update_fields=["attempts"])
            return Response({"detail": "کد معتبر نیست"}, 400)
        obj.delete()
        user, created = User.objects.get_or_create(username=phone)
        if created:
            user.set_unusable_password()
            user.save()
        if user.is_staff or user.is_superuser or not user.is_active:
            return Response({"detail": "دسترسی مجاز نیست"}, 403)
        token = secrets.token_urlsafe(32)
        Session.objects.create(
            user=user, digest=token_digest(token), expires=now + timedelta(days=14)
        )
        return Response({"token": token})


class Logout(APIView):
    def post(self, request):
        request.auth.delete()
        return Response(status=204)
