from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APITestCase

from .models import BookingPolicy, Business, Membership, Product, Window


class Operations(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("09000000991")
        self.client.force_authenticate(self.owner)
        self.shop = Business.objects.create(kind="subsidized", name="A", approved=True)
        self.m = Membership.objects.create(
            business=self.shop, user=self.owner, role="owner"
        )
        self.path = f"/api/v1/seller/{self.shop.pk}/"

    def test_operator(self):
        self.m.role = "operator"
        self.m.save()
        self.assertEqual(
            self.client.post(
                self.path + "pause", {"paused": True}, format="json"
            ).status_code,
            404,
        )
        self.shop.refresh_from_db()
        self.assertFalse(self.shop.paused)

    def test_new_owner_pending(self):
        self.client.force_authenticate(User.objects.create_user("09000000992"))
        body = dict(
            name="Home",
            city="city",
            area="area",
            kind="home",
            pickup="private",
            approved=True,
        )
        result = self.client.post("/api/v1/seller/apply", body, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertFalse(Business.objects.get(pk=result.data["id"]).approved)
        self.assertNotContains(self.client.get("/api/v1/catalog"), "Home")
        self.assertEqual(
            self.client.post("/api/v1/seller/apply", body, format="json").status_code,
            409,
        )

    def test_slot_overlap_and_quota(self):
        start = timezone.now() + timedelta(hours=1)
        data = dict(start=start.isoformat(), minutes=30, capacity=10)
        self.assertEqual(
            self.client.post(self.path + "windows", data, format="json").status_code,
            200,
        )
        data["start"] = (start + timedelta(minutes=10)).isoformat()
        self.assertEqual(
            self.client.post(self.path + "windows", data, format="json").status_code,
            409,
        )
        product = Product.objects.create(name="B", business=self.shop, price=10)
        BookingPolicy.objects.create(daily_loaves=1)
        self.client.force_authenticate(User.objects.create_user("09000000993"))
        req = dict(
            request_id=str(uuid4()),
            window=Window.objects.get().pk,
            business=self.shop.pk,
            total=20,
            items=[{"product": product.pk, "quantity": 2}],
        )
        self.assertEqual(
            self.client.post("/api/v1/purchases", req, format="json").status_code, 409
        )
        self.assertEqual(Window.objects.get().used, 0)

    def test_seller_catalog(self):
        self.shop.kind = "home"
        self.shop.save()
        self.client.post(
            self.path + "products", dict(name="Bread", price=42), format="json"
        )
        p = Product.objects.get()
        self.client.post(
            self.path + "batches",
            dict(product=p.pk, available=14, minutes=60),
            format="json",
        )
        self.assertEqual(
            self.client.get("/api/v1/catalog").data[0]["products"][0]["stock"], 14
        )
        self.client.post(self.path + "pause", dict(paused=True), format="json")
        self.assertEqual(self.client.get("/api/v1/catalog").data, [])

    def test_admin_requires_mfa(self):
        user = User.objects.create_superuser("admin")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.get("/admin/login/").status_code, 200)
        device = TOTPDevice.objects.create(user=user, name="test")
        session = self.client.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
        self.assertContains(self.client.get("/admin/"), "فروشندگان فعال")

    def test_real_admin_forms_and_protected_records(self):
        from django.test import Client
        from django_otp.oath import totp

        from .models import Dispute, Purchase, Receipt, Review

        password = str(uuid4())
        admin = User.objects.create_superuser("operator-admin", password=password)
        device = TOTPDevice.objects.create(user=admin, name="test")
        browser = Client()
        login = browser.post(
            "/admin/login/",
            dict(
                username=admin.username,
                password=password,
                otp_device=device.persistent_id,
                otp_token=str(
                    totp(device.bin_key, step=device.step, digits=device.digits)
                ).zfill(device.digits),
                next="/admin/",
            ),
            follow=True,
        )
        self.assertContains(login, "فروشندگان فعال")
        url = "/admin/core/"
        self.shop.approved = False
        self.shop.save()
        self.assertEqual(
            browser.post(
                url + f"business/{self.shop.pk}/change/",
                dict(
                    name="Bakery",
                    approved="on",
                    lead_minutes=10,
                    horizon=2,
                    release_hour=8,
                    prepare_minutes=0,
                    buffer_minutes=15,
                    response_minutes=10,
                    _save="Save",
                ),
            ).status_code,
            302,
        )
        self.shop.refresh_from_db()
        self.assertTrue(self.shop.approved)
        browser.post(
            url + "bookingpolicy/add/",
            dict(
                buffer_min=0,
                buffer_max=1440,
                home_response_min=10,
                home_response_max=30,
                bakery_response_min=5,
                bakery_response_max=20,
                per_order=6,
                daily_count=2,
                daily_loaves=10,
                active_limit=1,
                grace=10,
                moves=2,
                timing_minutes=15,
                timing_limit=1,
                cancel_response_minutes=10,
                appeal_hours=24,
                unseen_hours=48,
                credit_days=7,
                access_min=5,
                access_default=15,
                access_max=60,
                correction_minutes=5,
                reservation_reminder=30,
                work_reminder=5,
                late_group=3,
                late_days=30,
                amendment_minutes=15,
                courier_after_eta=60,
                courier_cap=180,
                extension_count=1,
                extension_minutes=30,
                rating_threshold=5,
                rating_days=7,
                text_days=2,
                edit_limit=2,
                reply_days=14,
                reply_edit_days=3,
                reply_edit_limit=2,
                horizon_max=3,
                same_day_lead=30,
                dispute_days=7,
                correction_hours=24,
                correction_reminder_hours=12,
                staff_limit=3,
                owner_limit=1,
                _save="Save",
            ),
        )
        self.assertEqual(BookingPolicy.current().per_order, 6)
        order = Purchase.objects.create(
            customer=User.objects.create_user("09000000988"),
            business=self.shop,
            request_id=uuid4(),
            total=25,
            destination="private-123",
            state="completed",
        )
        self.assertNotContains(
            browser.get(url + f"purchase/{order.pk}/change/"), "private-123"
        )
        review = Review.objects.create(purchase=order, stars=4, text="good")
        browser.post(
            url + f"review/{review.pk}/change/", dict(published="on", _save="Save")
        )
        review.refresh_from_db()
        self.assertTrue(review.published)
        receipt = Receipt.objects.create(
            purchase=order, collector=self.owner, amount=25, method="cash"
        )
        dispute = Dispute.objects.create(
            receipt=receipt, reason="other", explanation="check"
        )
        browser.post(
            url + f"dispute/{dispute.pk}/change/",
            dict(decision="resolved", _save="Save"),
        )
        dispute.refresh_from_db()
        self.assertEqual(dispute.reviewer, admin)
        self.assertIsNotNone(dispute.resolved)
        self.assertEqual(
            browser.post(url + f"membership/{self.m.pk}/change/", {}).status_code, 403
        )
        for name in ("window", "product", "batch", "membership"):
            self.assertEqual(browser.get(url + name + "/add/").status_code, 403)

    def test_staff_assignment_and_revocation(self):
        from .models import Purchase

        staff = User.objects.create_user("09000000974")
        buyer = User.objects.create_user("09000000975")

        def act(action, pk, **fields):
            return self.client.post(
                "/api/v1/staff", dict(action=action, id=pk, **fields), format="json"
            ).status_code

        self.assertEqual(
            act("invite", self.shop.pk, phone=staff.username, role="operator"), 200
        )
        invite = self.shop.invitations.get()
        self.client.force_authenticate(buyer)
        self.assertEqual(act("accept", invite.pk), 404)
        self.client.force_authenticate(staff)
        self.assertEqual(len(self.client.get("/api/v1/staff").data["incoming"]), 1)
        self.assertEqual(act("accept", invite.pk), 200)
        self.assertEqual(act("accept", invite.pk), 404)
        member = Membership.objects.get(user=staff)
        order = Purchase.objects.create(
            business=self.shop,
            customer=buyer,
            state="accepted",
            destination="Private",
            request_id=uuid4(),
            total=1,
        )
        path = f"/api/v1/purchases/{order.pk}"
        self.assertNotIn("destination", self.client.get(path).data)
        self.client.force_authenticate(self.owner)
        self.assertEqual(act("assign", order.pk, operator=member.pk), 200)
        self.client.force_authenticate(staff)
        self.assertEqual(self.client.get(path).data["destination"], "Private")
        self.assertEqual(act("end", member.pk), 200)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(act("accept", invite.pk), 404)
        self.assertEqual(
            self.client.get("/api/v1/staff").data["events"][0]["action"], "ended"
        )
        order.refresh_from_db()
        self.assertIsNone(order.operator_id)

    def test_release_time_boundaries(self):
        from .shifts import release_time

        first = timezone.localtime().replace(hour=11, minute=0, second=0, microsecond=0)
        policy = BookingPolicy.current()
        self.assertEqual(
            release_time(self.shop, first.date(), first, policy),
            first - timedelta(days=1, hours=3),
        )
        self.shop.horizon = 1
        self.assertEqual(
            release_time(self.shop, first.date(), first, policy),
            first - timedelta(minutes=30),
        )

    def test_shift_grace_release_share_and_emergency(self):
        from unittest.mock import patch

        from .models import Purchase

        now = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        start = now + timedelta(hours=1)
        BookingPolicy.objects.create(online_min=10, online_max=50)
        params = dict(
            start=start.isoformat(),
            end=(start + timedelta(minutes=70)).isoformat(),
            minutes=30,
            share=60,
            total=20,
        )
        with patch("django.utils.timezone.now", return_value=now):
            self.assertEqual(
                self.client.post(
                    self.path + "shifts", params, format="json"
                ).status_code,
                409,
            )
            params["share"] = 40
            self.assertEqual(
                self.client.post(self.path + "shifts", params, format="json").data[
                    "windows"
                ],
                2,
            )
            slot = Window.objects.order_by("pk").first()
            self.assertEqual(slot.capacity, 8)
            bread = Product.objects.create(name="B", business=self.shop, price=10)
            buyer = User.objects.create_user("09000000919")
            self.client.force_authenticate(buyer)
            req = dict(
                business=self.shop.pk,
                window=slot.pk,
                total=10,
                items=[dict(product=bread.pk, quantity=1)],
                request_id=str(uuid4()),
            )
            self.assertEqual(
                self.client.post("/api/v1/purchases", req, format="json").status_code,
                201,
            )
            self.client.force_authenticate(self.owner)
            shift = self.client.get("/api/v1/seller").data[0]["shifts"][0]
            self.assertEqual(shift["affected"], 1)
            body = dict(
                id=shift["id"], affected=1, emergency=True, reason="Power outage"
            )
            self.assertEqual(
                self.client.post(
                    self.path + "close_shift", body, format="json"
                ).status_code,
                200,
            )
            self.assertFalse(Purchase.objects.get().counts_quota)
            self.assertEqual(self.client.get("/api/v1/catalog").data[0]["windows"], [])
            req["request_id"] = str(uuid4())
            self.client.force_authenticate(buyer)
            self.assertEqual(
                self.client.post("/api/v1/purchases", req, format="json").status_code,
                409,
            )

    def test_pool_shift(self):
        from unittest.mock import patch

        now = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        start = now + timedelta(hours=1)
        BookingPolicy.objects.create(online_min=10, online_max=50)
        a, b = [
            Product.objects.create(name=name, price=10, business=self.shop)
            for name in "AB"
        ]
        params = dict(
            start=start.isoformat(),
            end=(start + timedelta(minutes=70)).isoformat(),
            minutes=30,
            share=40,
            total=10,
            pools=[
                dict(name="A", products=[a.pk], total=4),
                dict(name="B", products=[b.pk], total=6),
            ],
        )
        with patch("django.utils.timezone.now", return_value=now):
            self.assertEqual(
                self.client.post(self.path + "shifts", params, format="json").data[
                    "windows"
                ],
                2,
            )
            for window in Window.objects.all():
                self.assertEqual(window.capacity, 3)
                self.assertEqual(
                    sorted(window.pools.values_list("capacity", flat=True)), [1, 2]
                )

    def test_pool_atomic_booking_move_and_release(self):
        a, b, c = [
            Product.objects.create(name=name, price=10, units=units, business=self.shop)
            for name, units in [("A", 2), ("B", 1), ("C", 1)]
        ]

        def create(hours, first=2, second=4):
            params = dict(
                start=(timezone.now() + timedelta(hours=hours)).isoformat(),
                minutes=30,
                capacity=6,
                pools=[
                    dict(name="Oven", products=[a.pk, b.pk], total=first),
                    dict(name="Line", products=[c.pk], total=second),
                ],
            )
            return self.client.post(self.path + "windows", params, format="json")

        self.assertEqual(create(1, 2, 2).status_code, 409)
        for h in (1, 2, 3):
            self.assertEqual(
                (create(h, 1, 5) if h == 2 else create(h)).status_code, 200
            )
        first, second, third = Window.objects.order_by("start")
        pools = self.client.get("/api/v1/catalog").data[0]["windows"][0]["pools"]
        self.assertEqual(sum(p["remaining"] for p in pools), 6)
        self.client.force_authenticate(User.objects.create_user("09000000925"))

        def book(*products):
            return self.client.post(
                "/api/v1/purchases",
                dict(
                    business=self.shop.pk,
                    window=first.pk,
                    total=10 * len(products),
                    items=[dict(product=p.pk, quantity=1) for p in products],
                    request_id=str(uuid4()),
                ),
                format="json",
            )

        self.assertEqual(book(c, a, b).status_code, 409)
        self.assertEqual(
            list(first.pools.order_by("pk").values_list("used", flat=True)), [0, 0]
        )
        order = book(a, c).data
        self.assertEqual(
            list(first.pools.order_by("pk").values_list("used", flat=True)), [2, 1]
        )

        def change(action, **fields):
            return self.client.post(
                f"/api/v1/purchases/{order['id']}/actions",
                dict(version=order["version"], action=action, **fields),
                format="json",
            )

        self.assertEqual(change("move", window=second.pk).status_code, 409)
        self.assertEqual(Window.objects.get(pk=first.pk).used, 3)
        order = change("move", window=third.pk).data
        self.assertEqual(
            list(third.pools.order_by("pk").values_list("used", flat=True)), [2, 1]
        )
        self.assertEqual(change("cancel").status_code, 200)
        self.assertFalse(Window.objects.filter(used__gt=0).exists())
        self.assertFalse(Window.objects.filter(pools__used__gt=0).exists())
