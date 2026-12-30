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

    def test_walk_in_against_checkout(self):
        from rest_framework.test import APIClient

        from .models import Membership

        now = timezone.now()
        owner, buyer = [User.objects.create_user(name) for name in ("owner", "buyer")]
        shop = Business.objects.create(kind="home", approved=True)
        Membership.objects.create(user=owner, role="owner", business=shop)
        product = Product.objects.create(business=shop, price=10)
        batch = Batch.objects.create(
            product=product,
            baked=now,
            fresh_until=now + timedelta(hours=1),
            shared=True,
            produced=1,
            available=1,
        )
        barrier = Barrier(2)

        def attempt(sale):
            try:
                client = APIClient()
                client.force_authenticate(owner if sale else buyer)
                barrier.wait(timeout=10)
                if sale:
                    return client.post(
                        f"/api/v1/seller/{shop.pk}/inventory",
                        dict(
                            request_id=str(uuid4()),
                            batch=batch.pk,
                            operation="sale",
                            quantity=1,
                        ),
                        format="json",
                    ).status_code
                return client.post(
                    "/api/v1/purchases",
                    dict(
                        business=shop.pk,
                        request_id=str(uuid4()),
                        items=[dict(product=product.pk, quantity=1)],
                        total=10,
                    ),
                    format="json",
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(attempt, [True, False]))
        self.assertIn(codes, ([200, 409], [409, 201]))
        batch.refresh_from_db()
        self.assertEqual(batch.available, 0)
        self.assertEqual(batch.sold + Purchase.objects.count(), 1)

    def simultaneous(self, *actions):
        barrier = Barrier(len(actions))

        def attempt(action):
            try:
                barrier.wait(timeout=10)
                action()
                return True
            except Conflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(actions)) as pool:
            return sum(pool.map(attempt, actions))

    def pending_race(self, late):
        from .models import Membership
        from .workflow import transition

        now = timezone.now()
        owner, buyer = [User.objects.create_user(name) for name in ("owner", "buyer")]
        shop = Business.objects.create(kind="home", approved=True)
        Membership.objects.create(user=owner, role="owner", business=shop)
        product = Product.objects.create(business=shop, price=10)
        batch = Batch.objects.create(
            product=product,
            baked=now,
            fresh_until=now + timedelta(hours=1),
            available=1,
            produced=1,
        )
        order = checkout(
            buyer,
            dict(
                business=shop.pk,
                request_id=uuid4(),
                items=[dict(product=product.pk, quantity=1)],
                total=10,
            ),
        )
        if late:
            Purchase.objects.update(deadline=now)
        version = order.version
        actors_locked = Barrier(2)

        def compete(user, pk, data):
            # Force both actor locks to precede either shop lock.
            def synchronize(execute, sql, params, many, context):
                result = execute(sql, params, many, context)
                if 'FROM "auth_user"' in sql and "FOR " in sql:
                    actors_locked.wait(timeout=10)
                return result

            with connections["default"].execute_wrapper(synchronize):
                transition(user, pk, data)

        self.assertEqual(
            self.simultaneous(
                lambda: compete(
                    owner, order.pk, dict(action="accept", version=version)
                ),
                lambda: compete(
                    buyer, order.pk, dict(action="cancel", version=version)
                ),
            ),
            1,
        )
        order.refresh_from_db()
        batch.refresh_from_db()
        self.assertIn(order.state, ["expired"] if late else ["cancelled", "accepted"])
        self.assertEqual(order.version, version + 1)
        self.assertEqual(batch.available, int(order.state != "accepted"))

    def test_expired_accept_against_cancel(self):
        self.pending_race(True)

    def test_accept_against_cancel(self):
        self.pending_race(False)

    def test_same_resource_with_spare_count_capacity(self):
        from .models import ProductionSlot, Work

        now = timezone.now()
        shop = Business.objects.create(kind="home", approved=True, preorder=True)
        product = Product.objects.create(
            business=shop,
            price=10,
            made_to_order=True,
            first_minutes=60,
            batch_size=1,
            fresh_minutes=120,
        )
        slot = ProductionSlot.objects.create(
            business=shop, start=now, end=now + timedelta(minutes=110), capacity=10
        )

        def book(user):
            checkout(
                user,
                dict(
                    business=shop.pk,
                    production_slot=slot.pk,
                    request_id=uuid4(),
                    items=[dict(product=product.pk, quantity=1)],
                    total=10,
                ),
            )

        a, b = [User.objects.create_user(str(i)) for i in range(2)]
        self.assertEqual(self.simultaneous(lambda: book(a), lambda: book(b)), 1)
        self.assertEqual(Work.objects.count(), 1)
        slot.refresh_from_db()
        self.assertEqual(slot.used, 1)
