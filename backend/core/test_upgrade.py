"""Exercise populated upgrades in Django's disposable test database."""

from datetime import timedelta
from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from . import models


class UpgradeTests(TransactionTestCase):
    def test_from_delivery_city(self):
        executor = MigrationExecutor(connection)
        start = [("core", "0021_delivery_city")]
        latest = executor.loader.graph.leaf_nodes()
        try:
            apps = executor.migrate(start).apps

            def insert(model, **kwargs):
                return apps.get_model("core", model).objects.create(**kwargs)

            user = apps.get_model("auth", "User").objects.create(username="upgrade")
            now = timezone.now()
            end = now + timedelta(hours=1)
            shop = insert("Business", name="Demo", kind="home")
            product = insert("Product", business=shop, name="Bread", price=20)
            insert("CartLine", customer=user, product=product, quantity=3)
            batch = insert(
                "Batch", product=product, baked=now, fresh_until=end, available=4
            )
            slot = insert(
                "ProductionSlot", business=shop, start=now, end=end, used=2, capacity=5
            )
            order = insert(
                "Purchase",
                customer=user,
                business=shop,
                state="delivered",
                total=40,
                request_id=uuid4(),
                fingerprint="a" * 64,
            )
            job = insert(
                "Work",
                purchase=order,
                product=product,
                slot=slot,
                resource="oven",
                quantity=2,
                start=now,
                end=end,
                fresh_minutes=45,
            )
            insert(
                "Line",
                purchase=order,
                product=product,
                quantity=2,
                name="Bread",
                units=1,
                price=20,
            )
            receipt = insert("Receipt", purchase=order, amount=50, method="cash")
            correction = insert(
                "Correction",
                receipt=receipt,
                requester=user,
                before=50,
                proposed=40,
                reason="Change",
                status="approved",
                resolved=now,
            )
            insert("Adjustment", correction=correction, delta=-10)
            event = insert("Event", purchase=order, action="deliver")
            notice = insert("Notice", user=user, event=event)
        finally:
            MigrationExecutor(connection).migrate(latest)

        self.assertEqual(
            models.CartLine.objects.get(
                customer_id=user.pk, product_id=product.pk
            ).quantity,
            3,
        )
        stock = models.Batch.objects.get(pk=batch.pk)
        self.assertEqual(
            (stock.available, stock.walk_in, stock.sold, stock.produced, stock.shared),
            (4, 0, 0, None, False),
        )
        window = models.ProductionSlot.objects.get(pk=slot.pk)
        self.assertEqual((window.used, window.capacity), (2, 5))
        purchase = models.Purchase.objects.get(request_id=order.request_id)
        self.assertEqual(
            (purchase.state, purchase.total, purchase.receipt.amount),
            ("delivered", 40, 50),
        )
        self.assertEqual(purchase.lines.get().work_id, job.pk)
        adjustment = models.Adjustment.objects.get(correction__receipt=purchase.receipt)
        self.assertEqual(purchase.receipt.amount + adjustment.delta, purchase.total)
        self.assertTrue(models.Notice.objects.get(pk=notice.pk).queued)
        self.assertFalse(models.Delivery.objects.exists())
