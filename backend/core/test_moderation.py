from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import Permission, User
from django.test import Client
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APITestCase

from .models import (
    Business,
    Event,
    ModerationAppeal,
    ModerationDecision,
    Purchase,
    Review,
)


class ModerationTests(APITestCase):
    def staff(self, name, senior=True):
        reviewer = User.objects.create_user(name, is_staff=True, is_superuser=senior)
        if not senior:
            reviewer.user_permissions.add(
                *Permission.objects.filter(
                    codename__in=[
                        "change_review",
                        "change_moderationappeal",
                        "view_review",
                    ]
                )
            )
        browser = Client()
        browser.force_login(reviewer)
        session = browser.session
        session[DEVICE_ID_SESSION_KEY] = TOTPDevice.objects.create(
            user=reviewer, name="test"
        ).persistent_id
        session.save()
        return browser

    def setUp(self):
        shop = Business.objects.create(kind="home", approved=True)
        self.customer = User.objects.create_user("09000000935")
        self.client.force_authenticate(self.customer)
        order = Purchase.objects.create(
            business=shop,
            customer=self.customer,
            state="completed",
            request_id=uuid4(),
            total=30,
        )
        Event.objects.create(purchase=order, action="completed")
        self.review = Review.objects.create(
            purchase=order, stars=3, text="Test", published=True, revisions=2
        )
        self.path = f"/admin/core/review/{self.review.pk}/change/"

    def reject(self, staff, reason):
        self.assertEqual(staff.post(self.path, {"rejection": reason}).status_code, 302)
        decision = ModerationDecision.objects.latest("id")
        return f"/api/v1/moderation/{decision.pk}"

    def test_text_only_once(self):
        admin = self.staff("moderator")
        path = self.reject(admin, "privacy")
        body = dict(action="correct", text="New", stars=5)
        self.assertEqual(self.client.post(path, body, format="json").status_code, 200)
        self.review.refresh_from_db()
        self.assertEqual(
            (self.review.stars, self.review.revisions, self.review.text), (3, 2, "New")
        )
        again = self.reject(admin, "advert")
        self.assertEqual(self.client.post(again, body, format="json").status_code, 409)

    def test_reviewer_separation_and_restoration(self):
        staff = self.staff("first", False)
        path = self.reject(staff, "fraud")
        self.assertEqual(
            self.client.post(
                path, dict(action="correct", text="No"), format="json"
            ).status_code,
            409,
        )
        body = dict(action="appeal", text="Review the handover")
        self.assertEqual(self.client.post(path, body, format="json").status_code, 200)
        self.assertEqual(self.client.post(path, body, format="json").status_code, 409)
        appeal = ModerationAppeal.objects.get()
        url = f"/admin/core/moderationappeal/{appeal.pk}/change/"
        ruling = dict(outcome="restore", reason="Verified", exception="No colleague")
        self.assertEqual(staff.post(url, ruling).status_code, 200)
        self.assertIsNone(ModerationAppeal.objects.get().resolved)
        independent = self.staff("second")
        self.assertEqual(independent.post(url, ruling).status_code, 302)
        self.review.refresh_from_db()
        self.assertTrue(self.review.published)
        self.assertFalse(self.review.invalid)
        self.assertEqual(independent.post(url, ruling).status_code, 403)

    def test_senior_exception_and_expiry(self):
        senior = self.staff("senior")
        path = self.reject(senior, "abuse")
        body = dict(action="appeal", text="Check")
        ModerationDecision.objects.update(notified=timezone.now() - timedelta(days=8))
        self.assertEqual(self.client.post(path, body, format="json").status_code, 409)
        ModerationDecision.objects.update(notified=timezone.now())
        self.assertEqual(self.client.post(path, body, format="json").status_code, 200)
        appeal = ModerationAppeal.objects.get()
        url = f"/admin/core/moderationappeal/{appeal.pk}/change/"
        ruling = dict(outcome="reject", reason="Reviewed")
        self.assertEqual(senior.post(url, ruling).status_code, 200)
        ruling["exception"] = "Only reviewer"
        self.staff("other")
        self.assertEqual(senior.post(url, ruling).status_code, 200)
        User.objects.filter(username="other").update(is_active=False)
        self.assertEqual(senior.post(url, ruling).status_code, 302)
        self.assertTrue(ModerationAppeal.objects.get().self_review)
