from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Batch, Business, Membership, Product, Purchase, Window


class WorkflowTests(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.owner = User.objects.create_user("09000000001")
        self.customer = User.objects.create_user("09000000002")
        self.client.force_authenticate(self.customer)
        self.shop = Business.objects.create(
            kind="home", approved=True, name="A", pickup="private"
        )
        self.member = Membership.objects.create(
            business=self.shop, user=self.owner, role="owner"
        )
        self.p = Product.objects.create(name="B", business=self.shop, price=10)
        self.batch = Batch.objects.create(
            product=self.p,
            baked=self.now,
            fresh_until=self.now + timedelta(hours=2),
            available=5,
        )
        self.data = dict(
            business=self.shop.pk,
            items=[dict(product=self.p.pk, quantity=3)],
            total=30,
            request_id=str(uuid4()),
        )

    def post(self):
        return self.client.post("/api/v1/purchases", self.data, format="json")

    def change(self, order, action, **kw):
        return self.client.post(
            f"/api/v1/purchases/{order['id']}/actions",
            dict(action=action, version=order["version"], **kw),
            format="json",
        )

    def test_mobile(self):
        self.client.force_authenticate(None)
        data = {"phone": "۰۹۱۲۱۲۳۴۵۶۷"}
        data["code"] = self.client.post("/api/v1/auth/start", data, format="json").data[
            "local_code"
        ]
        token = self.client.post("/api/v1/auth/verify", data, format="json").data[
            "token"
        ]
        self.assertEqual(
            self.client.post("/api/v1/auth/verify", data, format="json").status_code,
            400,
        )
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(
            self.client.get("/api/v1/profile").data["phone"], "09121234567"
        )
        self.client.post("/api/v1/auth/logout")
        self.assertEqual(self.client.get("/api/v1/profile").status_code, 401)

    def test_privacy_and_handover(self):
        self.assertNotContains(self.client.get("/api/v1/catalog"), "private")
        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
            self.assertNotIn("code", order)
        self.client.force_authenticate(self.customer)
        secret = self.client.get("/api/v1/purchases").data[0]["code"]
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(order, "deliver", code="bad").status_code, 400)
        self.assertEqual(
            self.change(order, "deliver", code=secret).data["state"], "completed"
        )
        self.assertEqual(self.change(order, "deliver", code=secret).status_code, 409)

    def test_expiry(self):
        self.post()
        Purchase.objects.update(deadline=self.now)
        call_command("expire")
        call_command("expire")
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)

    def test_rollback(self):
        other = Product.objects.create(name="missing", business=self.shop, price=5)
        self.data["items"].append(dict(product=other.id, quantity=1))
        self.data["total"] = 35
        self.assertEqual(self.post().status_code, 409)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)
        self.assertFalse(Purchase.objects.exists())

    def test_retry_and_cancellation(self):
        first = self.post().data
        self.assertEqual(first, self.post().data)
        self.assertEqual(self.change(first, "cancel").status_code, 200)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(first, "accept").status_code, 409)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)

    def test_revoke(self):
        order = self.post().data
        self.client.force_authenticate(self.owner)
        self.data["request_id"] = str(uuid4())
        self.assertEqual(self.post().status_code, 403)
        self.member.active = False
        self.member.save()
        self.assertEqual(self.change(order, "accept").status_code, 403)

    def test_move_and_checkin(self):
        self.shop.kind = "subsidized"
        self.shop.save()

        def slot(h, n):
            return Window.objects.create(
                business=self.shop,
                start=self.now + timedelta(hours=h),
                end=self.now + timedelta(hours=h, minutes=30),
                capacity=n,
            )

        first, second = slot(1, 3), slot(2, 2)
        self.data["window"] = first.pk
        order = self.post().data
        self.assertEqual(self.change(order, "move", window=second.pk).status_code, 409)
        first.refresh_from_db()
        self.assertEqual(first.used, 3)
        second.capacity = 5
        second.save()
        order = self.change(order, "move", window=second.pk).data
        first.refresh_from_db()
        self.assertEqual(first.used, 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.change(order, "checkin", code=order["code"]).status_code, 409
        )
        Window.objects.filter(pk=second.pk).update(start=self.now)
        arrived = self.change(order, "checkin", code=order["code"]).data
        self.assertEqual(arrived["state"], "arrived")
        self.assertEqual(self.change(arrived, "complete").data["state"], "completed")
