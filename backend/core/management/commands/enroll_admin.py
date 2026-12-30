import sys

import qrcode
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Enroll an administrator's first authenticator device at a private interactive terminal."

    def add_arguments(self, parser):
        parser.add_argument("username")

    @transaction.atomic
    def handle(self, username, **options):
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise CommandError("Use a private interactive terminal.")
        user = (
            User.objects.select_for_update()
            .filter(username=username, is_staff=True, is_active=True)
            .first()
        )
        if not user or TOTPDevice.objects.filter(user=user).exists():
            raise CommandError("Requires an active staff account without a device.")
        device = TOTPDevice.objects.create(user=user, name="NanYar")
        qr = qrcode.QRCode()
        qr.add_data(device.config_url)
        qr.print_ascii(invert=True)
        if not device.verify_token(input("Authenticator code: ").strip()):
            raise CommandError("Enrollment cancelled.")
        self.stdout.write("Device enrolled.")
