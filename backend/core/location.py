from math import asin, cos, isfinite, radians, sin, sqrt

from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Business


def coordinates(data):
    lat, lon = data.get("latitude"), data.get("longitude")
    if lat is None and lon is None:
        return
    if (
        lat is None
        or lon is None
        or not isfinite(lat)
        or not isfinite(lon)
        or abs(lat) > 90
        or abs(lon) > 180
    ):
        raise s.ValidationError({"detail": "مختصات معتبر نیست"})


def distance(shop, address):
    a, b = radians(shop.latitude), radians(address.latitude)
    x = (
        sin((b - a) / 2) ** 2
        + cos(a) * cos(b) * sin(radians(address.longitude - shop.longitude) / 2) ** 2
    )
    return 12742 * asin(sqrt(min(1, x)))


def quote(shop, address):
    if shop.distance_bands:
        if None in (address.latitude, address.longitude, shop.latitude, shop.longitude):
            return None
        km = distance(shop, address)
        for band in shop.distance_bands:
            if km <= band["km"]:
                return band["fee"], band["transport_minutes"], km
    elif shop.city == address.city and shop.province == address.province:
        zone = shop.zones.filter(area=address.area).first()
        if zone:
            return zone.fee, zone.transport_minutes, None
    return None


class DeliveryQuotes(APIView):
    def get(self, request, pk):
        shop = get_object_or_404(
            Business.objects.exclude(kind="subsidized"),
            pk=pk,
            approved=True,
            paused=False,
        )
        results = []
        for address in request.user.address_set.all():
            info = quote(shop, address)
            if info:
                results.append(dict(id=address.pk, fee=info[0], minutes=info[1]))
        return Response(results)


class Band(s.Serializer):
    km = s.FloatField(min_value=0.01, max_value=20040)
    fee = s.IntegerField(min_value=0, max_value=100000000)
    transport_minutes = s.IntegerField(min_value=1, max_value=1440)


class Coverage(s.Serializer):
    province = s.CharField(max_length=60, allow_blank=True)
    latitude = s.FloatField(allow_null=True)
    longitude = s.FloatField(allow_null=True)
    bands = Band(many=True, max_length=100)

    def validate(self, data):
        coordinates(data)
        values = [b["km"] for b in data["bands"]]
        if values and (
            data["latitude"] is None
            or values != sorted(set(values))
            or not all(isfinite(x) for x in values)
        ):
            raise s.ValidationError({"detail": "مبدأ و بازه‌های افزایشی فاصله لازم است"})
        return data


class Visibility(s.Serializer):
    pickup = s.CharField(max_length=300, required=False)
    visibility = s.ChoiceField(choices=list("ABCD"))
    pickup_enabled = s.BooleanField()
    separate_pickup = s.CharField(allow_blank=True, max_length=300)
    confirm = s.BooleanField(default=False)
    emergency = s.BooleanField(default=False)

    def validate(self, data):
        if data["visibility"] == "D" and not data["confirm"]:
            raise s.ValidationError({"detail": "انتشار عمومی نشانی نیازمند تأیید است"})
        if (
            data["visibility"] in ("A", "B")
            and data["pickup_enabled"]
            and not data["separate_pickup"]
        ):
            raise s.ValidationError({"detail": "نشانی مجزای دریافت ضروری است"})
        return data
