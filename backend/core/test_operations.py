from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APITestCase

from .models import BookingPolicy, Business, Membership, Product, Window


class Operations(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("09000000991")
        self.client.force_authenticate(self.owner)
        self.shop = Business.objects.create(kind="subsidized", name="A", approved=True)
        self.m = Membership.objects.create(
            business=self.shop, user=self.owner, role="owner"
        )
        self.path = f"/api/v1/seller/{self.shop.pk}/"

    def test_operator(self):
        self.m.role = "operator"
        self.m.save()
        self.assertEqual(
            self.client.post(
                self.path + "pause", {"paused": True}, format="json"
            ).status_code,
            404,
        )
        self.shop.refresh_from_db()
        self.assertFalse(self.shop.paused)

    def test_new_owner_pending(self):
        self.client.force_authenticate(User.objects.create_user("09000000992"))
        body = dict(
            name="Home",
            city="city",
            area="area",
            kind="home",
            pickup="private",
            approved=True,
        )
        result = self.client.post("/api/v1/seller/apply", body, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertFalse(Business.objects.get(pk=result.data["id"]).approved)
        self.assertNotContains(self.client.get("/api/v1/catalog"), "Home")
        self.assertEqual(
            self.client.post("/api/v1/seller/apply", body, format="json").status_code,
            409,
        )

    def test_slot_overlap_and_quota(self):
        start = timezone.now() + timedelta(hours=1)
        data = dict(start=start.isoformat(), minutes=30, capacity=10)
        self.assertEqual(
            self.client.post(self.path + "windows", data, format="json").status_code,
            200,
        )
        data["start"] = (start + timedelta(minutes=10)).isoformat()
        self.assertEqual(
            self.client.post(self.path + "windows", data, format="json").status_code,
            409,
        )
        product = Product.objects.create(name="B", business=self.shop, price=10)
        BookingPolicy.objects.create(daily_loaves=1)
        self.client.force_authenticate(User.objects.create_user("09000000993"))
        req = dict(
            request_id=str(uuid4()),
            window=Window.objects.get().pk,
            business=self.shop.pk,
            total=20,
            items=[{"product": product.pk, "quantity": 2}],
        )
        self.assertEqual(
            self.client.post("/api/v1/purchases", req, format="json").status_code, 409
        )
        self.assertEqual(Window.objects.get().used, 0)

    def test_seller_catalog(self):
        self.shop.kind = "home"
        self.shop.save()
        self.client.post(
            self.path + "products", dict(name="Bread", price=42), format="json"
        )
        p = Product.objects.get()
        self.client.post(
            self.path + "batches",
            dict(product=p.pk, available=14, minutes=60),
            format="json",
        )
        self.assertEqual(
            self.client.get("/api/v1/catalog").data[0]["products"][0]["stock"], 14
        )
        self.client.post(self.path + "pause", dict(paused=True), format="json")
        self.assertEqual(self.client.get("/api/v1/catalog").data, [])

    def test_admin_requires_mfa(self):
        user = User.objects.create_superuser("admin")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.get("/admin/login/").status_code, 200)
        device = TOTPDevice.objects.create(user=user, name="test")
        session = self.client.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
        self.assertContains(self.client.get("/admin/"), "فروشندگان فعال")
