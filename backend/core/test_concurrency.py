from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from .models import Batch, Business, Product, Purchase, Window
from .workflow import Conflict, checkout


@skipUnlessDBFeature("has_select_for_update")
class LastUnitTests(TransactionTestCase):
    def race(self, kind, independent=False):
        now = timezone.now()
        shop = Business.objects.create(kind=kind, approved=True)
        product = Product.objects.create(business=shop, price=10)
        data = dict(
            business=shop.pk, items=[dict(product=product.pk, quantity=1)], total=10
        )
        if kind == "home":
            Batch.objects.create(
                product=product,
                baked=now,
                fresh_until=now + timedelta(hours=1),
                available=1,
            )
        else:
            data["window"] = Window.objects.create(
                business=shop,
                start=now + timedelta(hours=1),
                end=now + timedelta(hours=2),
                capacity=1,
            ).pk
        if independent:
            from .models import CapacityPool

            window = Window.objects.get()
            window.capacity = 5
            window.save()
            other = Product.objects.create(business=shop, price=10)
            for p, n in [(product, 1), (other, 4)]:
                CapacityPool.objects.create(
                    window=window, products=[p.pk], name=str(p.pk), total=n, capacity=n
                )
        users = [User.objects.create_user(str(i)) for i in range(5)]
        barrier = Barrier(len(users))

        def book(user):
            try:
                barrier.wait(timeout=10)
                checkout(user, dict(data, request_id=uuid4()))
                return True
            except Conflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(users)) as pool:
            self.assertEqual(sum(pool.map(book, users)), 1)
        self.assertEqual(Purchase.objects.count(), 1)

    def test_inventory(self):
        self.race("home")
        self.assertEqual(Batch.objects.get().available, 0)

    def test_capacity(self):
        self.race("subsidized")
        self.assertEqual(Window.objects.get().used, 1)

    def test_independent_capacity(self):
        self.race("subsidized", independent=True)
        window = Window.objects.get()
        self.assertEqual(window.used, 1)
        self.assertEqual(
            list(window.pools.order_by("pk").values_list("used", flat=True)), [1, 0]
        )
