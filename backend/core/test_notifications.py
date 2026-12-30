from datetime import timedelta
from unittest.mock import Mock
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (
    Business,
    Delivery,
    Event,
    Membership,
    Notice,
    Product,
    ProductionSlot,
    Purchase,
    Window,
    Work,
)
from .notifications import drain, enqueue, reminders_due


class NotificationTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.owner = User.objects.create_user("seller")
        self.buyer = User.objects.create_user("buyer")
        self.shop = Business.objects.create(approved=True, kind="home")
        self.member = Membership.objects.create(
            user=self.owner, business=self.shop, role="owner"
        )
        self.order = Purchase.objects.create(
            customer=self.buyer,
            business=self.shop,
            total=10,
            request_id=uuid4(),
            state="accepted",
        )

    def test_retry_and_simulation_do_not_start_customer_clock(self):
        notice = Notice.objects.create(
            event=Event.objects.create(purchase=self.order, action="reported"),
            user=self.buyer,
        )
        enqueue(self.now)
        enqueue(self.now)
        self.assertEqual(Delivery.objects.count(), 2)
        offline = Mock(side_effect=OSError())
        drain(self.now, offline)
        self.assertEqual(offline.call_count, 2)
        sent = Mock()
        drain(self.now, sent)
        self.assertFalse(sent.called)
        for _ in range(2):
            drain(self.now + timedelta(seconds=2), sent)
        self.assertEqual(sent.call_count, 2)
        self.assertEqual(
            Delivery.objects.filter(status="simulated", attempts=2).count(), 2
        )
        notice.refresh_from_db()
        self.assertIsNone(notice.viewed_at)

    @override_settings(LOCAL=False)
    def test_no_public_simulator(self):
        with self.assertRaises(CommandError):
            call_command("simulate_notifications")

    def test_reservation_reminder_once(self):
        self.order.state = "reserved"
        self.order.window = Window.objects.create(
            business=self.shop,
            start=self.now + timedelta(minutes=30),
            end=self.now + timedelta(minutes=60),
            capacity=2,
        )
        self.order.save()
        reminders_due(self.now - timedelta(seconds=1))
        self.assertFalse(Notice.objects.exists())
        for _ in range(2):
            reminders_due(self.now)
        self.assertEqual(Notice.objects.get().event.action, "pickup_reminder")

    def test_work_warning_and_revocation(self):
        start = self.now + timedelta(minutes=5)
        end = start + timedelta(minutes=20)
        slot = ProductionSlot.objects.create(
            business=self.shop, start=start, end=end, capacity=2
        )
        product = Product.objects.create(business=self.shop, price=10)
        job = Work.objects.create(
            purchase=self.order,
            product=product,
            slot=slot,
            quantity=1,
            start=start,
            end=end,
            fresh_minutes=20,
        )
        for moment in (self.now, self.now, start, start):
            reminders_due(moment)
        self.assertEqual(Notice.objects.filter(user=self.owner).count(), 2)
        self.assertEqual(
            Notice.objects.get(user=self.buyer).event.action, "work_unconfirmed"
        )
        job.refresh_from_db()
        self.assertIsNone(job.actual_start)
        self.member.active = False
        self.member.save()
        enqueue(start)
        sender = Mock()
        drain(start, sender)
        self.assertEqual(sender.call_count, 1)
        self.assertEqual(Delivery.objects.filter(status="revoked").count(), 2)
