from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Challenge


class DemoBoundary(APITestCase):
    def start(self, **headers):
        return self.client.post(
            "/api/v1/auth/start", {"phone": "09000000988"}, format="json", **headers
        )

    def test_isolated(self):
        for headers in [
            {"REMOTE_ADDR": "192.0.2.9"},
            {"HTTP_X_FORWARDED_FOR": "192.0.2.9"},
        ]:
            self.assertEqual(self.start(**headers).status_code, 403)
            self.assertEqual(
                self.client.get("/courier/example/", **headers).status_code, 403
            )
        self.assertFalse(Challenge.objects.exists())
        self.assertIn("no-store", self.start()["Cache-Control"])

    @override_settings(LOCAL=False, SMS_TOKEN="", SMS_GATEWAY="")
    def test_unavailable(self):
        result = self.start()
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("local_code", result.data)
        self.assertFalse(Challenge.objects.exists())
