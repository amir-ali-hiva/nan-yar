from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from .identity import token_digest
from .models import Business, Membership, Session
from .staff import end_membership


class SessionTests(APITestCase):
    def device(self, user, key):
        Session.objects.create(
            user=user,
            digest=token_digest(key),
            expires=timezone.now() + timedelta(days=1),
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer " + key)
        return client

    def test_scoped_revocation(self):
        user = User.objects.create_user("09000000010")
        owner = User.objects.create_user("09000000011")
        business = Business.objects.create(kind="home", approved=True)
        Membership.objects.create(user=owner, business=business, role="owner")
        member = Membership.objects.create(
            user=user, business=business, role="operator"
        )
        a, b = self.device(user, "a"), self.device(user, "b")
        other = self.device(owner, "other")
        access = "/api/v1/auth/access"
        first = a.get(access).data
        self.assertEqual(first, b.get(access).data)
        end_membership(owner, member)
        for client in (a, b):
            self.assertNotEqual(first, client.get(access).data)
            self.assertEqual(client.get("/api/v1/seller").data, [])
            self.assertEqual(client.get("/api/v1/profile").status_code, 200)
        self.assertEqual(a.post("/api/v1/auth/logout").status_code, 204)
        self.assertEqual(a.get(access).status_code, 401)
        self.assertEqual(b.get(access).status_code, 200)
        c = self.device(user, "c")
        self.assertEqual(b.post("/api/v1/auth/logout-all").status_code, 204)
        for client in (b, c):
            self.assertEqual(client.get(access).status_code, 401)
        self.assertEqual(other.get(access).status_code, 200)
