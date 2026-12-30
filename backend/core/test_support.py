from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APITestCase

from .models import AccessRequest, AccessView, Business, Membership, Notice, Purchase
from .staff import end_membership


class GrantTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user("09000000001")
        self.buyer = User.objects.create_user("09000000002")
        self.shop = Business.objects.create(kind="home", approved=True)
        self.owner = User.objects.create_user("09000000003")
        Membership.objects.create(user=self.owner, business=self.shop, role="owner")
        self.member = Membership.objects.create(
            user=user, business=self.shop, role="manager"
        )
        order = Purchase.objects.create(
            business=self.shop,
            customer=self.buyer,
            state="completed",
            destination="Street",
            total=10,
            request_id=uuid4(),
            deadline=timezone.now(),
        )
        self.path = f"/api/v1/purchases/{order.pk}/access"
        self.client.force_authenticate(user)
        admin = User.objects.create_superuser("support")
        self.browser = Client()
        self.browser.force_login(admin)
        device = TOTPDevice.objects.create(user=admin, name="test")
        session = self.browser.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()

    def request_access(self):
        return self.client.post(
            self.path,
            dict(action="request", fields=["address", "phone"], reason="Dispute"),
            format="json",
        )

    def view(self):
        return self.client.post(self.path, dict(action="view"), format="json")

    def approve(self):
        self.assertEqual(self.request_access().status_code, 201)
        self.assertEqual(self.request_access().status_code, 409)
        grant = AccessRequest.objects.latest("id")
        path = f"/admin/core/accessrequest/{grant.pk}/change/"
        data = dict(
            decision="approve", explanation="Verified dispute", address="on", minutes=15
        )
        self.assertEqual(
            self.browser.post(path, {**data, "minutes": 61}).status_code, 200
        )
        self.assertEqual(
            self.browser.post(path, {**data, "point": "on"}).status_code, 200
        )
        self.assertEqual(self.view().status_code, 409)
        self.assertEqual(self.browser.post(path, data).status_code, 302)
        self.assertEqual(self.browser.post(path, data).status_code, 403)
        self.assertEqual(self.view().data["fields"], {"address": "Street"})
        self.assertEqual(AccessView.objects.count(), 1)
        self.assertTrue(
            Notice.objects.filter(
                user=self.buyer, event__action="access_granted"
            ).exists()
        )

    def test_rejected_order_never_reveals_destination(self):
        Purchase.objects.update(state="rejected")
        self.assertEqual(self.request_access().status_code, 409)
        self.assertFalse(AccessRequest.objects.exists())

    def test_scoped_expiry(self):
        self.approve()
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.view().status_code, 409)
        self.client.force_authenticate(self.member.user)
        self.assertEqual(self.view().status_code, 200)
        self.assertEqual(AccessView.objects.count(), 2)
        AccessRequest.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.view().status_code, 409)
        self.assertEqual(self.request_access().status_code, 201)

    def test_departure_is_permanent(self):
        self.approve()
        end_membership(self.owner, self.member)
        self.assertEqual(self.view().status_code, 404)
        Membership.objects.filter(pk=self.member.pk).update(active=True)
        self.assertEqual(self.view().status_code, 409)
