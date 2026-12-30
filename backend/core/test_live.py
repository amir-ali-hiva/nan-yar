import os
import subprocess
from pathlib import Path
from unittest import skipUnless

from django.core.management import call_command
from django.test import LiveServerTestCase


@skipUnless(
    os.getenv("RUN_DART_SMOKE"), "Requires local Dart SDK and resolved Flutter packages"
)
class ClientSmokeTest(LiveServerTestCase):
    host = "127.0.0.1"

    def test_mobile_order(self):
        call_command("seed_demo")
        subprocess.run(
            [
                os.environ["RUN_DART_SMOKE"],
                "-DAPI_URL=" + self.live_server_url + "/api/v1",
                "tool/smoke.dart",
            ],
            check=True,
            timeout=60,
            cwd=Path(__file__).resolve().parents[2] / "mobile",
        )
