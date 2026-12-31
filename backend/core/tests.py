from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Batch, Business, Membership, Product, Purchase, Window


class WorkflowTests(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.owner = User.objects.create_user("09000000001")
        self.customer = User.objects.create_user("09000000002")
        self.client.force_authenticate(self.customer)
        self.shop = Business.objects.create(
            kind="home", approved=True, name="A", pickup="private"
        )
        self.member = Membership.objects.create(
            business=self.shop, user=self.owner, role="owner"
        )
        self.p = Product.objects.create(name="B", business=self.shop, price=10)
        self.batch = Batch.objects.create(
            product=self.p,
            baked=self.now,
            fresh_until=self.now + timedelta(hours=2),
            available=5,
        )
        self.data = dict(
            business=self.shop.pk,
            items=[dict(product=self.p.pk, quantity=3)],
            total=30,
            request_id=str(uuid4()),
        )

    def post(self):
        return self.client.post("/api/v1/purchases", self.data, format="json")

    def change(self, order, action, **kw):
        return self.client.post(
            f"/api/v1/purchases/{order['id']}/actions",
            dict(action=action, version=order["version"], **kw),
            format="json",
        )

    def test_disputed_receipt_does_not_change_fulfillment(self):
        order = self.post().data
        url = f"/api/v1/purchases/{order['id']}/payment/"

        def act(action, **fields):
            return self.client.post(url + action, fields, format="json").status_code

        self.assertEqual(act("collect", amount=30, method="cash"), 403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(act("collect", amount=30, method="cash"), 409)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
        self.assertEqual(act("collect", amount=40, method="pos"), 200)
        self.assertEqual(act("collect", amount=30, method="pos"), 409)
        self.assertEqual(act("confirm"), 403)
        self.client.force_authenticate(self.customer)
        self.assertEqual(
            act("dispute", reason="amount", explanation="wrong total"), 200
        )
        self.assertEqual(act("confirm"), 409)
        row = self.client.get("/api/v1/purchases").data[0]
        self.assertEqual(row["receipt"]["amount"], 40)
        self.assertTrue(row["receipt"]["disputed"])
        self.assertEqual(row["state"], "ready")

    def test_independent_reviews(self):
        order = self.post().data
        url = f"/api/v1/purchases/{order['id']}/reviews"

        def rate(product, stars, text):
            return self.client.post(
                url, dict(product=product, stars=stars, text=text), format="json"
            )

        self.assertEqual(rate(None, 4, "ok").status_code, 409)
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
        self.client.force_authenticate(self.customer)
        secret = self.client.get("/api/v1/purchases").data[0]["code"]
        self.client.force_authenticate(self.owner)
        self.change(order, "deliver", code=secret)
        self.client.force_authenticate(self.customer)
        self.assertTrue(rate(self.p.pk, 3, "good").data["published"])
        self.assertFalse(rate(None, 4, "09121234567").data["published"])
        shop = self.client.get("/api/v1/catalog").data[0]
        self.assertEqual(shop["ratings"]["service"], dict(count=1, average=None))
        self.assertEqual(len(shop["ratings"]["comments"]), 1)
        self.assertNotIn("09121234567", str(shop))
        self.assertNotIn(self.customer.username, str(shop))
        for i in range(2):
            self.assertEqual(rate(self.p.pk, 4, "fine").status_code, 200)
        self.assertEqual(rate(self.p.pk, 5, "ok").status_code, 409)
        key = Purchase.objects.get().reviews.get(product=self.p).pk
        self.assertEqual(self.client.delete(url + f"?id={key}").status_code, 204)
        self.assertEqual(rate(self.p.pk, 1, "ok").status_code, 409)
        ratings = self.client.get("/api/v1/catalog").data[0]["ratings"]
        self.assertEqual(ratings["quality"]["count"], 0)
        self.assertEqual(ratings["service"]["count"], 1)

    def manage_location(self, action, **data):
        self.client.force_authenticate(self.owner)
        try:
            return self.client.post(
                f"/api/v1/seller/{self.shop.pk}/{action}", data, format="json"
            )
        finally:
            self.client.force_authenticate(self.customer)

    def test_pickup_consent_and_emergency(self):
        self.shop.area = "neighborhood"
        self.shop.save()
        row = self.post().data
        self.client.force_authenticate(self.owner)
        row = self.change(row, "accept").data
        options = dict(visibility="D", pickup_enabled=True, separate_pickup="")
        self.assertEqual(self.manage_location("privacy", **options).status_code, 400)
        self.assertEqual(
            self.manage_location("privacy", confirm=True, **options).status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/v1/catalog").data[0]["public_address"], "private"
        )
        options.update(visibility="A")
        self.assertEqual(self.manage_location("privacy", **options).status_code, 400)
        options.update(separate_pickup="meeting point", pickup="changed home")
        self.assertEqual(self.manage_location("privacy", **options).status_code, 200)
        profile = self.client.get("/api/v1/catalog").data[0]
        self.assertEqual(
            (profile["area"], profile["public_address"], profile["public_point"]),
            ("", "", []),
        )
        for decision in ("decline_pickup", "accept_pickup"):
            self.client.force_authenticate(self.owner)
            self.assertTrue(
                self.client.get("/api/v1/seller").data[0]["purchases"][0][
                    "can_change_pickup"
                ]
            )
            response = self.change(row, "change_pickup")
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("proposed_pickup", response.data)
            self.client.force_authenticate(self.customer)
            row = self.client.get("/api/v1/purchases").data[0]
            self.assertEqual(row["pickup"], "private")
            self.assertEqual(row["proposed_pickup"], "meeting point")
            row = self.change(row, decision).data
            self.assertEqual(
                row["pickup"],
                "private" if decision == "decline_pickup" else "meeting point",
            )
        self.assertEqual(
            self.manage_location("privacy", emergency=True, **options).status_code, 200
        )
        self.assertNotIn("pickup", self.client.get("/api/v1/purchases").data[0])
        self.data["request_id"] = str(uuid4())
        self.assertEqual(self.post().status_code, 409)

    def test_radius_quotes_and_address_snapshot(self):
        bands = [
            dict(km=1, fee=0, transport_minutes=5),
            dict(km=3, fee=9, transport_minutes=10),
        ]
        origin = dict(province="P", latitude=35, longitude=51)
        self.assertEqual(
            self.manage_location("coverage", bands=bands[::-1], **origin).status_code,
            400,
        )
        self.assertEqual(
            self.manage_location("coverage", bands=bands, **origin).status_code, 200
        )
        path = f"/api/v1/delivery-quotes/{self.shop.pk}"
        addr = dict(city="City", area="A", details="Unit", instructions="Bell")

        def save(**fields):
            return self.client.post(
                "/api/v1/addresses", {**addr, **fields}, format="json"
            )

        addr["id"] = save().data["id"]
        self.data.update(address=addr["id"])
        self.assertEqual(self.client.get(path).data, [])
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(save(latitude=36, longitude=51).status_code, 200)
        self.assertEqual(self.client.get(path).data, [])
        self.assertEqual(save(latitude=35.02, longitude=51).status_code, 200)
        self.assertEqual(save(longitude=None).status_code, 400)
        self.assertEqual(
            self.client.get(path).data, [dict(id=addr["id"], fee=9, minutes=10)]
        )
        self.assertEqual(self.post().status_code, 409)
        self.data.update(total=39)
        row = self.post().data
        save(latitude=None, longitude=None, instructions="")
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(path).data, [])
        before = self.client.get("/api/v1/seller").data[0]["purchases"][0]
        self.assertEqual((before["city"], before["approx_km"]), ("City", 2))
        for key in ("point", "instructions", "destination", "contact"):
            self.assertNotIn(key, before)
        after = self.change(row, "accept").data
        self.assertEqual(after["point"], [35.02, 51])
        self.assertEqual(after["instructions"], "Bell")

    def test_zone_requires_matching_province(self):
        self.shop.city = "City"
        self.shop.province = "P"
        self.shop.save()
        self.shop.zones.create(area="A", fee=0, transport_minutes=15)
        address = self.customer.address_set.create(
            city="City", province="Other", area="A", details="Unit"
        )
        path = f"/api/v1/delivery-quotes/{self.shop.pk}"
        self.data.update(address=address.pk)
        self.assertEqual(self.client.get(path).data, [])
        self.assertEqual(self.post().status_code, 409)
        address.province = "P"
        address.save()
        self.assertEqual(
            self.client.get(path).data, [dict(id=address.pk, fee=0, minutes=15)]
        )
        self.assertIn("id", self.post().data)

    def test_delivery_privacy(self):
        self.shop.city = "City"
        self.shop.save()
        self.shop.zones.create(area="A", fee=7)
        addr = self.client.post(
            "/api/v1/addresses",
            {"city": "City", "area": "A", "details": "Unit 11"},
            format="json",
        ).data
        self.data["address"] = addr["id"]
        self.assertEqual(self.post().status_code, 409)
        self.data["total"] += 7
        order = self.post().data
        self.client.delete(f"/api/v1/addresses?id={addr['id']}")
        self.client.force_authenticate(self.owner)
        dashboard = lambda: self.client.get("/api/v1/seller").data[0]["purchases"][0]
        self.assertNotIn("destination", dashboard())
        order = self.change(order, "accept").data
        self.assertEqual(order["destination"], "Unit 11")
        self.assertEqual(order["contact"], self.customer.username)
        operator = User.objects.create_user("09000000974")
        Membership.objects.create(business=self.shop, user=operator, role="operator")
        self.client.force_authenticate(operator)
        self.assertNotIn("destination", dashboard())
        self.client.force_authenticate(self.owner)
        for action in ("prepare", "ready", "dispatch"):
            order = self.change(order, action).data
            if action == "ready":
                self.client.force_authenticate(self.customer)
                ready_code = self.client.get("/api/v1/purchases").data[0]["code"]
                self.client.force_authenticate(self.owner)
        self.client.force_authenticate(self.customer)
        row = self.client.get("/api/v1/purchases").data[0]
        self.assertNotIn("pickup", row)
        self.assertEqual(row["code"], ready_code)
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.change(order, "deliver", code=row["code"]).data["state"], "completed"
        )
        self.assertNotIn("contact", dashboard())
        self.assertNotIn("destination", dashboard())

    def test_courier_link(self):
        from urllib.parse import urlsplit

        from django.test import Client

        order = self.post().data
        Purchase.objects.update(
            state="ready", area="A", destination_city="OtherCity", destination="Door17"
        )
        self.client.force_authenticate(self.owner)
        row = self.change(order, "dispatch").data

        def link():
            response = self.client.post(
                f"/api/v1/purchases/{row['id']}/courier",
                {"phone": "09000000066", "minutes": 30},
                format="json",
            )
            return urlsplit(response.data["url"]).path

        courier = Client()
        old = link()
        path = link()
        self.assertEqual(courier.get(old).status_code, 404)
        self.assertNotContains(courier.get(path), "Door17")
        otp = courier.post(path, {"action": "send"}).context["local_code"]
        response = courier.post(path, {"action": "verify", "otp": otp}, follow=True)
        self.assertContains(response, "Door17")
        self.assertContains(response, "OtherCity")
        self.client.force_authenticate(self.customer)
        code = self.client.get("/api/v1/purchases").data[0]["code"]
        result = courier.post(
            path, {"action": "deliver", "method": "cash", "code": code}
        )
        self.assertTrue(result.context["done"])
        self.assertEqual(courier.get(path).status_code, 404)
        row = self.client.get("/api/v1/purchases").data[0]
        self.assertFalse(row["receipt"]["confirmed"])
        self.assertEqual(row["state"], "completed")

    def test_separate_carts(self):
        other = Business.objects.create(kind="bakery", approved=True)
        p2 = Product.objects.create(name="Other", business=other, price=10)
        for product in (self.p, p2):
            res = self.client.put(
                "/api/v1/cart", dict(product=product.pk, quantity=3), format="json"
            )
            self.assertEqual(res.status_code, 200)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)
        self.assertEqual(self.post().status_code, 201)
        cart = self.client.get("/api/v1/cart").data
        self.assertEqual(len(cart), 1)
        self.assertEqual(cart[0]["product_id"], p2.pk)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/api/v1/cart").data, [])

    def test_mobile(self):
        self.client.force_authenticate(None)
        data = {"phone": "۰۹۱۲۱۲۳۴۵۶۷"}
        data["code"] = self.client.post("/api/v1/auth/start", data, format="json").data[
            "local_code"
        ]
        token = self.client.post("/api/v1/auth/verify", data, format="json").data[
            "token"
        ]
        self.assertEqual(
            self.client.post("/api/v1/auth/verify", data, format="json").status_code,
            400,
        )
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(
            self.client.get("/api/v1/profile").data["phone"], "09121234567"
        )
        self.client.post("/api/v1/auth/logout")
        self.assertEqual(self.client.get("/api/v1/profile").status_code, 401)

    def test_privacy_and_handover(self):
        self.assertNotContains(self.client.get("/api/v1/catalog"), "private")
        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
            self.assertNotIn("code", order)
        self.client.force_authenticate(self.customer)
        secret = self.client.get("/api/v1/purchases").data[0]["code"]
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(order, "deliver", code="bad").status_code, 400)
        self.assertEqual(
            self.change(order, "deliver", code=secret).data["state"], "completed"
        )
        self.assertEqual(self.change(order, "deliver", code=secret).status_code, 409)

    def test_expiry(self):
        self.post()
        Purchase.objects.update(deadline=self.now)
        call_command("expire")
        call_command("expire")
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)

    def test_rollback(self):
        other = Product.objects.create(name="missing", business=self.shop, price=5)
        self.data["items"].append(dict(product=other.id, quantity=1))
        self.data["total"] = 35
        self.assertEqual(self.post().status_code, 409)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)
        self.assertFalse(Purchase.objects.exists())

    def test_retry_and_cancellation(self):
        first = self.post().data
        self.assertEqual(first, self.post().data)
        self.assertEqual(self.change(first, "cancel").status_code, 200)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(first, "accept").status_code, 409)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)

    def test_revoke(self):
        order = self.post().data
        self.client.force_authenticate(self.owner)
        self.data["request_id"] = str(uuid4())
        self.assertEqual(self.post().status_code, 403)
        self.member.active = False
        self.member.save()
        self.assertEqual(self.change(order, "accept").status_code, 403)

    def test_move_cutoff_snapshot_and_rollback(self):
        from .models import BookingPolicy

        policy = BookingPolicy.objects.create(correction_minutes=7)
        self.shop.kind = "subsidized"
        self.shop.save()

        def window(minutes):
            start = self.now + timedelta(minutes=minutes)
            return Window.objects.create(
                business=self.shop,
                start=start,
                end=start + timedelta(minutes=30),
                capacity=3,
            )

        source, target = window(90), window(20)
        self.data.update(window=source.pk)
        row = self.post().data
        order = Purchase.objects.get()
        policy.correction_minutes = 25
        policy.save()
        created = self.now - timedelta(minutes=8)
        Purchase.objects.update(created=created)
        path = f"/api/v1/purchases/{order.pk}/move-preview?window={target.pk}"
        preview = self.client.get(path).data
        self.assertTrue(preview["late"])
        self.assertEqual(preview["free_until"], created + timedelta(minutes=7))
        self.assertEqual(
            self.change(row, "move", window=target.pk, expected_late=False).status_code,
            409,
        )
        target.refresh_from_db()
        self.assertEqual(target.used, 0)
        changed = self.change(row, "move", window=target.pk, expected_late=True).data
        self.assertEqual(changed["free_until"], preview["free_until"])
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_late_group_boundary(self):
        from .models import BookingPolicy, Event
        from .workflow import attendance_summary

        self.shop.kind = "subsidized"
        self.shop.save()
        slot = Window.objects.create(
            business=self.shop,
            start=self.now + timedelta(hours=1),
            end=self.now + timedelta(hours=2),
            capacity=3,
        )
        self.data.update(window=slot.pk)
        self.post()
        order = Purchase.objects.get()
        for days in [1, 2, 3, 30]:
            event = Event.objects.create(purchase=order, action="late_cancel")
            Event.objects.filter(pk=event.pk).update(at=self.now - timedelta(days=days))
        stats = attendance_summary(self.customer, self.now)
        self.assertEqual(
            (stats["late"], stats["equivalent"], stats["confirmed_all_time"]), (3, 1, 0)
        )
        BookingPolicy.objects.create(late_group=4)
        self.assertEqual(attendance_summary(self.customer, self.now)["equivalent"], 0)

    def test_move_and_checkin(self):
        self.shop.kind = "subsidized"
        self.shop.save()

        def slot(h, n):
            return Window.objects.create(
                business=self.shop,
                start=self.now + timedelta(hours=h),
                end=self.now + timedelta(hours=h, minutes=30),
                capacity=n,
            )

        first, second = slot(1, 3), slot(2, 2)
        self.data["window"] = first.pk
        order = self.post().data
        self.assertEqual(self.change(order, "move", window=second.pk).status_code, 409)
        first.refresh_from_db()
        self.assertEqual(first.used, 3)
        second.capacity = 5
        second.save()
        order = self.change(order, "move", window=second.pk).data
        first.refresh_from_db()
        self.assertEqual(first.used, 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.change(order, "checkin", code=order["code"]).status_code, 409
        )
        Window.objects.filter(pk=second.pk).update(start=self.now)
        arrived = self.change(order, "checkin", code=order["code"]).data
        self.assertEqual(arrived["state"], "arrived")
        self.assertEqual(self.change(arrived, "complete").data["state"], "completed")

    def test_active_feed_and_detail(self):
        order = self.post().data
        Purchase.objects.bulk_create(
            [
                Purchase(
                    customer=self.customer,
                    business=self.shop,
                    state="completed",
                    request_id=uuid4(),
                    total=10,
                )
                for _ in range(101)
            ]
        )
        url = "/api/v1/purchases"
        detail = f"{url}/{order['id']}"
        for user, path in [(self.customer, url), (self.owner, "/api/v1/seller")]:
            self.client.force_authenticate(user)

            def page(suffix, path=path, user=user):
                data = self.client.get(path + suffix).data
                return data if user == self.customer else data[0]["purchases"]

            rows = page("")
            self.assertEqual(len(rows), 101)
            self.assertEqual(rows[-1]["id"], order["id"])
            self.assertEqual(len(page("?before=" + str(rows[-2]["id"]))), 1)
            self.assertEqual(self.client.get(detail).status_code, 200)
        self.member.active = False
        self.member.save()
        self.assertEqual(self.client.get(detail).status_code, 404)

    def test_older_public_comments(self):
        from .models import Review

        for i in range(14):
            order = Purchase.objects.create(
                business=self.shop,
                customer=self.customer,
                total=30,
                request_id=uuid4(),
                state="completed",
            )
            Review.objects.create(
                purchase=order,
                stars=4,
                text=str(i),
                published=i != 0,
                withdrawn=i == 1,
                invalid=i == 2,
            )
        Review.objects.update(updated=self.now)
        self.client.force_authenticate(None)
        ratings = self.client.get("/api/v1/catalog").data[0]["ratings"]
        self.assertTrue(ratings["has_more"])
        self.assertEqual(len(ratings["comments"]), 10)
        last = ratings["comments"][-1]
        url = f"/api/v1/catalog/{self.shop.pk}/comments"
        params = dict(before=last["id"], updated=last["updated"].isoformat())
        page = self.client.get(url, params).data
        self.assertFalse(page["has_more"])
        self.assertEqual([r["text"] for r in page["comments"]], ["3"])
        self.assertNotIn(self.customer.username, str(page))
        self.shop.paused = True
        self.shop.save()
        self.assertEqual(self.client.get(url, params).status_code, 404)

    def test_product_and_experience_weights(self):
        from .models import BookingPolicy, Review

        BookingPolicy.objects.create(rating_threshold=2)
        second = Product.objects.create(business=self.shop, name="Other", price=20)
        for buyer, scores in (
            (self.customer, [5, 1]),
            (self.customer, [5]),
            (User.objects.create_user("09000000935"), [1]),
        ):
            order = Purchase.objects.create(
                business=self.shop,
                customer=buyer,
                total=30,
                request_id=uuid4(),
                state="completed",
            )
            for p, n in zip([self.p, second], scores):
                Review.objects.create(purchase=order, product=p, stars=n)
        catalog = self.client.get("/api/v1/catalog").data[0]
        self.assertEqual(catalog["ratings"]["quality"], {"average": 2.5, "count": 3})
        by_id = {p["id"]: p["quality"] for p in catalog["products"]}
        self.assertEqual(by_id[self.p.pk], {"average": 3, "count": 3})
        self.assertIsNone(by_id[second.pk]["average"])

    def test_catalog_query_budget(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        for n in (0, 9):
            Business.objects.bulk_create(
                [Business(name=str(i), kind="home", approved=True) for i in range(n)]
            )
            Business.objects.update(preorder=True)
            with CaptureQueriesContext(connection) as queries:
                result = self.client.get("/api/v1/catalog")
            self.assertEqual(len(result.data), n + 1)
            self.assertLessEqual(len(queries), 9)

    def test_address_profile_and_pickup_agreement(self):
        self.assertEqual(
            self.client.patch("/api/v1/profile", {"name": "Buyer"}, format="json").data[
                "name"
            ],
            "Buyer",
        )
        url = "/api/v1/addresses"
        a = self.client.post(
            url, dict(city="City", area="West", details="1"), format="json"
        ).data
        a["details"] = "2"
        self.assertEqual(self.client.post(url, a, format="json").data["details"], "2")
        self.assertEqual(
            self.client.delete(url + "?id=" + str(a["id"])).status_code, 204
        )
        order = self.post().data
        self.client.force_authenticate(self.owner)
        self.change(order, "accept")
        Business.objects.update(pickup="changed")
        self.client.force_authenticate(self.customer)
        self.assertEqual(
            self.client.get("/api/v1/purchases").data[0]["pickup"], "private"
        )

    def test_early_cancellation_and_stock_review(self):
        row = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            row = self.change(row, action).data
        self.client.force_authenticate(self.customer)
        row = self.change(row, "cancel").data
        self.assertEqual(row["state"], "cancelled")
        self.assertEqual(Batch.objects.get().available, 2)
        url = f"/api/v1/purchases/{row['id']}/reconcile"
        payload = [dict(line=row["items"][0]["line"], returned=2, wasted=1)]
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertTrue(
            self.client.get("/api/v1/seller").data[0]["purchases"][0]["reconcile"]
        )
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 200)
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 404)
        self.assertEqual(Batch.objects.get().available, 4)

    def test_quality_and_request_timeout(self):
        from unittest.mock import patch

        row = self.post().data
        self.client.force_authenticate(self.owner)
        row = self.change(row, "accept").data
        with patch(
            "django.utils.timezone.now", return_value=self.now + timedelta(hours=3)
        ):
            row = self.change(row, "prepare").data
            self.assertTrue(row["quality_issue"])
            self.client.force_authenticate(self.customer)
            row = self.change(row, "cancel").data
            self.assertTrue(row["cancel_requested"])
            self.client.force_authenticate(self.owner)
            row = self.change(row, "ready").data
            self.assertEqual(self.change(row, "deliver").status_code, 409)
        with patch(
            "django.utils.timezone.now", return_value=self.now + timedelta(hours=4)
        ):
            call_command("expire")
            call_command("expire")
        order = Purchase.objects.get()
        self.assertEqual(order.events.filter(action="quality_issue").count(), 1)
        self.assertIsNone(order.cancel_requested_at)
        self.assertEqual(order.state, "ready")

    def test_late_accept_and_backlog(self):
        from .models import Notice

        row = self.post().data
        Purchase.objects.update(deadline=self.now)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(row, "accept").data["state"], "expired")
        self.assertSetEqual(
            set(
                Notice.objects.filter(event__action="expired").values_list(
                    "user_id", flat=True
                )
            ),
            {self.owner.pk, self.customer.pk},
        )
        Purchase.objects.bulk_create(
            [
                Purchase(
                    customer=self.customer,
                    business=self.shop,
                    state="pending",
                    deadline=self.now,
                    request_id=uuid4(),
                    total=10,
                )
                for _ in range(501)
            ]
        )
        call_command("expire")
        call_command("expire")
        self.assertEqual(Purchase.objects.filter(state="expired").count(), 502)
        self.assertEqual(Notice.objects.filter(event__action="expired").count(), 1004)

    def test_guest_merge_preserves_server_quantity(self):
        path = "/api/v1/cart"
        self.client.put(path, {"product": self.p.pk, "quantity": 2}, format="json")
        result = self.client.post(
            path, {"items": [{"product": self.p.pk, "quantity": 1}]}, format="json"
        )
        self.assertEqual(result.data["preserved"], [self.p.pk])
        self.assertEqual(self.client.get(path).data[0]["quantity"], 2)

    def test_delivery_without_code(self):
        from .models import HandoverCase

        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
        self.assertEqual(self.change(order, "unconfirmed").status_code, 409)
        order = self.change(order, "unconfirmed", reason="No phone").data
        self.assertEqual(order["state"], "unconfirmed")
        self.assertEqual(self.change(order, "confirm_delivery").status_code, 409)
        self.client.force_authenticate(self.customer)
        note = self.client.get("/api/v1/notifications").data[0]
        self.assertIsNone(note["viewed_at"])

        def viewed():
            return self.client.post(
                "/api/v1/notifications", {"id": note["id"]}, format="json"
            ).data["viewed_at"]

        self.assertEqual(viewed(), viewed())
        HandoverCase.objects.update(opened=self.now - timedelta(hours=25))
        call_command("expire")
        self.assertIsNotNone(HandoverCase.objects.get().escalated)
        self.assertEqual(Purchase.objects.get().state, "unconfirmed")
        self.assertEqual(
            self.change(order, "dispute_delivery").data["state"], "disputed_delivery"
        )
        self.assertIsNotNone(HandoverCase.objects.get().disputed)

    def test_customer_confirms_without_payment(self):
        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
        order = self.change(order, "unconfirmed", reason="Phone unavailable").data
        self.client.force_authenticate(self.customer)
        done = self.change(order, "confirm_delivery").data
        self.assertEqual(done["state"], "completed")
        self.assertNotIn("receipt", done)

    def test_external_report_revokes_destination(self):
        from urllib.parse import urlsplit

        from django.test import Client

        from .models import HandoverCase

        row = self.post().data
        self.client.force_authenticate(self.owner)
        Purchase.objects.update(state="ready", area="A", destination="Door17")
        row = self.change(row, "dispatch").data
        result = self.client.post(
            f"/api/v1/purchases/{row['id']}/courier",
            {"phone": "09000000066", "minutes": 30},
            format="json",
        )
        path = urlsplit(result.data["url"]).path
        browser = Client()
        otp = browser.post(path, {"action": "send"}).context["local_code"]
        browser.post(path, {"action": "verify", "otp": otp})
        self.assertContains(browser.get(path), "Door17")
        result = browser.post(
            path, {"action": "unconfirmed", "reason": "Phone unavailable"}
        )
        self.assertNotContains(result, "Door17")
        self.assertEqual(browser.get(path).status_code, 404)
        self.assertIsNotNone(HandoverCase.objects.get().courier_id)

    def booking(self):
        self.shop.kind = "subsidized"
        self.shop.save()
        slot = Window.objects.create(
            business=self.shop,
            start=self.now + timedelta(hours=1),
            end=self.now + timedelta(hours=2),
            capacity=10,
        )
        self.data["window"] = slot.pk
        return self.post().data

    def test_partial_and_single_compensation(self):
        from .models import BookingPolicy, Entitlement

        BookingPolicy.objects.create(daily_count=1, daily_loaves=3)
        row = self.booking()
        slot = Window.objects.get()
        Window.objects.update(start=self.now)
        self.client.force_authenticate(self.owner)
        arrived = self.change(row, "checkin", code=row["code"]).data
        delivery = {str(row["items"][0]["line"]): 1}
        completed = self.change(
            arrived, "shortfall", reason="Batch lost", delivered=delivery
        ).data
        self.assertEqual(completed["total"], 10)
        credit = Entitlement.objects.get()
        self.client.force_authenticate(self.customer)
        Window.objects.update(start=slot.start)
        self.data.update(entitlement=credit.pk, request_id=str(uuid4()))
        self.assertEqual(self.post().status_code, 409)
        self.data["items"][0]["quantity"] = 2
        self.data["total"] = 20
        row = self.post().data
        self.assertTrue(Entitlement.objects.get().consumed)
        self.client.force_authenticate(self.owner)
        Window.objects.update(start=self.now)
        arrived = self.change(row, "checkin", code=row["code"]).data
        result = self.change(
            arrived,
            "shortfall",
            reason="Loss",
            delivered={str(row["items"][0]["line"]): 1},
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(Entitlement.objects.count(), 1)

    def test_unseen_report_and_appeal(self):
        from .models import AttendanceCase
        from .workflow import decide_attendance

        self.booking()
        Purchase.objects.update(deadline=self.now)
        call_command("expire")
        self.client.force_authenticate(self.owner)
        row = self.client.get("/api/v1/seller").data[0]["purchases"][0]
        reported = self.change(row, "report_absence", reason="No arrival").data
        self.assertEqual(reported["state"], "reported")
        AttendanceCase.objects.update(reported=self.now - timedelta(hours=49))
        from .models import Notice

        Notice.objects.filter(event__action="reported").update(viewed_at=self.now)
        call_command("expire")
        self.client.force_authenticate(self.customer)
        row = self.client.get("/api/v1/purchases").data[0]
        self.assertEqual(row["state"], "referred")
        self.assertEqual(
            self.change(row, "appeal", reason="I arrived").data["state"], "appealed"
        )
        AttendanceCase.objects.update(decision="Verified")
        reviewer = User.objects.create_superuser("reviewer")
        self.assertTrue(decide_attendance(row["id"], reviewer, True))
        self.assertFalse(Purchase.objects.get().counts_quota)
        self.assertFalse(decide_attendance(row["id"], reviewer, True))

    def paid(self):
        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data

        def act(action, **fields):
            return self.client.post(
                f"/api/v1/purchases/{order['id']}/payment/{action}",
                fields,
                format="json",
            )

        self.assertEqual(act("collect", amount=30, method="cash").status_code, 200)
        return act

    def test_financial_scope_and_reconciliation(self):
        from .models import Receipt

        act = self.paid()
        path = f"/api/v1/seller/{self.shop.pk}/report"

        def report():
            return self.client.get(path).data

        self.assertEqual(report()["current"]["collections"]["unconfirmed"], 30)
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(act("confirm").status_code, 200)
        self.client.force_authenticate(self.owner)
        self.assertEqual(report()["current"]["collections"]["confirmed"], 30)
        pk = act("correct", amount=25, reason="Count").data["corrections"][0]["id"]
        self.assertEqual(report()["current"]["collections"]["pending_correction"], 30)
        self.client.force_authenticate(self.customer)
        revised = act("approve_correction", id=pk).data
        self.assertTrue(revised["original_confirmed"])
        self.assertFalse(revised["confirmed"])
        self.client.force_authenticate(self.owner)
        before = report()["current"]
        self.assertEqual(before["collections"]["reported"], 25)
        self.assertEqual(
            before["collectors"][f"staff-{self.owner.pk}"]["unconfirmed"], 25
        )
        self.assertEqual(Receipt.objects.get().amount, 30)
        self.shop.period += 1
        self.shop.save()
        after = report()
        self.assertEqual(after["current"]["collections"]["reported"], 0)
        self.assertEqual(after["previous"]["collections"]["reported"], 25)
        self.assertNotIn("collectors", after["previous"])
        self.member.role = "operator"
        self.member.save()
        self.assertEqual(self.client.get(path).status_code, 404)

    def request_refund(self):
        act = self.paid()
        data = dict(request_id=str(uuid4()), amount=20, reason="Missing item")
        self.assertEqual(act("request_refund", **data).status_code, 403)
        self.client.force_authenticate(self.customer)
        for _ in range(2):
            rows = act("request_refund", **data).data["refunds"]
            self.assertEqual(len(rows), 1)
        return act, rows[0]["id"]

    def test_counteroffer_requires_customer(self):
        act, pk = self.request_refund()
        self.assertEqual(act("accept_refund", id=pk).status_code, 403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(act("offer_refund", id=pk, amount=20).status_code, 409)
        offer = act("offer_refund", id=pk, amount=12).data["refunds"][0]
        self.assertEqual(
            (offer["amount"], offer["offered"], offer["status"]), (20, 12, "offered")
        )
        self.assertEqual(act("accept_offer", id=pk).status_code, 403)
        self.assertEqual(act("report_refund", id=pk).status_code, 403)
        self.client.force_authenticate(self.customer)
        accepted = act("accept_offer", id=pk).data["refunds"][0]
        self.assertEqual(
            (accepted["amount"], accepted["requested"], accepted["status"]),
            (12, 20, "pending"),
        )
        self.assertIsNone(accepted["reported"])
        self.assertEqual(act("confirm_refund", id=pk).status_code, 403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(act("report_refund", id=pk).status_code, 200)
        self.client.force_authenticate(self.customer)
        self.assertTrue(act("dispute_refund", id=pk).data["refunds"][0]["review"])

    def test_seller_acceptance_and_manual_escalation(self):
        act, pk = self.request_refund()
        self.client.force_authenticate(self.owner)
        accepted = act("accept_refund", id=pk).data["refunds"][0]
        self.assertEqual(accepted["status"], "pending")
        self.assertIsNone(accepted["reported"])
        self.assertTrue(
            act("escalate_refund", id=pk, reason="Need support").data["refunds"][0][
                "review"
            ]
        )
        self.assertEqual(act("report_refund", id=pk).status_code, 409)

    def test_buyer_escalation(self):
        act, pk = self.request_refund()
        self.assertTrue(
            act("escalate_refund", id=pk, reason="Disagreement").data["refunds"][0][
                "review"
            ]
        )

    def test_support_finding_is_not_payment(self):
        from django.test import Client
        from django_otp import DEVICE_ID_SESSION_KEY
        from django_otp.plugins.otp_totp.models import TOTPDevice

        from .models import Refund, RefundReview

        act, pk = self.request_refund()
        act("escalate_refund", id=pk, reason="Disagreement")
        case = RefundReview.objects.get()
        admin = User.objects.create_superuser("reviewer")
        browser = Client()
        browser.force_login(admin)
        session = browser.session
        session[DEVICE_ID_SESSION_KEY] = TOTPDevice.objects.create(
            user=admin, name="test"
        ).persistent_id
        session.save()
        path = f"/admin/core/refundreview/{case.pk}/change/"
        self.assertEqual(
            browser.post(path, {"decision": "Return to parties"}).status_code, 302
        )
        case.refresh_from_db()
        self.assertEqual(case.reviewer, admin)
        refund = Refund.objects.get()
        self.assertIsNone(refund.agreed)
        self.assertIsNone(refund.reported)
        self.assertIsNone(refund.answered)
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            act("accept_refund", id=pk).data["refunds"][0]["status"], "pending"
        )

    def test_refund_48_hours(self):
        from .models import Refund, RefundReview
        from .payments import refer_due_refunds

        act, pk = self.request_refund()
        deadline = Refund.objects.get().created + timedelta(hours=48)
        refer_due_refunds(deadline - timedelta(microseconds=1))
        self.assertFalse(RefundReview.objects.exists())
        for _ in range(2):
            refer_due_refunds(deadline)
        self.assertEqual(RefundReview.objects.count(), 1)
        self.assertIsNone(RefundReview.objects.get().actor)
        self.assertIsNone(Refund.objects.get().agreed)
        self.client.force_authenticate(self.owner)
        self.assertEqual(act("accept_refund", id=pk).status_code, 409)

    def test_receipt_history_and_refund(self):
        from .models import Adjustment, Receipt

        act = self.paid()
        proposed = act("correct", amount=25, reason="Count")
        pk = proposed.data["corrections"][0]["id"]
        self.assertEqual(proposed.data["amount"], 30)
        self.assertEqual(act("approve_correction", id=pk).status_code, 403)
        self.client.force_authenticate(self.customer)
        receipt = act("approve_correction", id=pk).data
        self.assertEqual(receipt["amount"], 25)
        self.assertEqual(Receipt.objects.get().amount, 30)
        self.assertEqual(Adjustment.objects.get().delta, -5)
        self.assertEqual(act("approve_correction", id=pk).status_code, 403)
        Receipt.objects.update(issued=self.now - timedelta(days=9))
        self.assertEqual(
            act("dispute", reason="other", explanation="old").status_code, 409
        )
        self.assertEqual(
            act(
                "dispute_adjustment",
                id=Adjustment.objects.get().pk,
                reason="other",
                explanation="new",
            ).status_code,
            200,
        )
        self.client.force_authenticate(self.owner)
        key = str(uuid4())
        for _ in range(2):
            receipt = act("refund", request_id=key, amount=15, reason="Agreed").data
        self.assertEqual(len(receipt["refunds"]), 1)
        self.assertEqual(
            act(
                "refund", request_id=str(uuid4()), amount=11, reason="Agreed"
            ).status_code,
            409,
        )
        pk = receipt["refunds"][0]["id"]
        self.assertEqual(
            act("report_refund", id=pk).data["refunds"][0]["status"], "reported"
        )
        self.assertEqual(act("confirm_refund", id=pk).status_code, 403)
        self.client.force_authenticate(self.customer)
        self.assertEqual(
            act("confirm_refund", id=pk).data["refunds"][0]["status"], "confirmed"
        )

    def test_dispute_requires_support(self):
        from .models import Adjustment, Correction
        from .payments import support_decide

        act = self.paid()
        act("correct", amount=40, reason="Count")
        change = Correction.objects.get()
        self.client.force_authenticate(self.customer)
        act("dispute", reason="amount", explanation="question")
        self.assertEqual(act("approve_correction", id=change.pk).data["amount"], 30)
        self.assertFalse(Adjustment.objects.exists())
        Correction.objects.update(decision="Evidence checked")
        reviewer = User.objects.create_superuser("reviewer")
        self.assertTrue(support_decide(change.pk, reviewer, True))
        self.assertFalse(support_decide(change.pk, reviewer, True))
        self.assertEqual(Adjustment.objects.get().delta, 10)

    def test_unseen_correction_does_not_apply(self):
        from .models import Adjustment, Correction

        act = self.paid()
        act("correct", amount=45, reason="Count")
        Correction.objects.update(opened=self.now - timedelta(hours=49))
        call_command("expire")
        self.assertEqual(Correction.objects.get().status, "support")
        self.assertFalse(Adjustment.objects.exists())

    def test_customer_correction_view_and_reminder(self):
        from .models import Correction, Event, Notice

        act = self.paid()
        act("correct", amount=45, reason="Count")
        change = Correction.objects.get()
        Correction.objects.update(opened=self.now - timedelta(hours=15))
        Notice.objects.filter(pk=change.notice_id).update(
            viewed_at=self.now - timedelta(hours=13)
        )
        call_command("expire")
        call_command("expire")
        self.assertEqual(Event.objects.filter(action="correction_reminder").count(), 1)
        self.client.force_authenticate(self.customer)
        result = act("reject_correction", id=change.pk)
        self.assertEqual(result.data["corrections"][0]["status"], "support")
        self.assertEqual(result.data["amount"], 30)

    def test_complaint_privacy_and_single_official_reply(self):
        from .models import ContentReport, ReplyRevision

        order = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready"):
            order = self.change(order, action).data
        self.client.force_authenticate(self.customer)
        secret = self.client.get("/api/v1/purchases").data[0]["code"]
        self.client.force_authenticate(self.owner)
        self.change(order, "deliver", code=secret)
        self.client.force_authenticate(self.customer)
        path = f"/api/v1/purchases/{order['id']}"
        self.assertEqual(
            self.client.post(
                path + "/complaints", {"text": "private concern"}, format="json"
            ).status_code,
            201,
        )
        self.client.post(
            path + "/reviews", dict(product=None, stars=3, text="sample"), format="json"
        )

        def comment():
            return self.client.get("/api/v1/catalog").data[0]["ratings"]["comments"][0]

        self.assertNotIn("purchase", comment())
        url = f"/api/v1/feedback/{comment()['id']}/"

        def send(action):
            return self.client.post(
                url + action, dict(text="reply", reason="spam"), format="json"
            ).status_code

        self.assertEqual(send("reply"), 404)
        self.client.force_authenticate(self.owner)
        self.assertNotIn("private concern", str(self.client.get("/api/v1/seller").data))
        self.assertEqual(send("reply"), 200)
        self.assertEqual(comment()["reply"]["text"], "reply")
        self.assertEqual(send("report"), 200)
        self.assertEqual(send("report"), 409)
        self.assertEqual(ContentReport.objects.count(), 1)
        self.assertEqual(send("delete_reply"), 200)
        self.assertIsNone(comment()["reply"])
        self.assertEqual(send("reply"), 409)
        self.assertEqual(ReplyRevision.objects.count(), 2)

    def test_buffer_replan_and_compatible_resource(self):
        from unittest.mock import patch

        from .models import Work

        self.shop.preorder = True
        self.shop.save()
        self.p.first_minutes = 10
        self.p.fresh_minutes = 120
        self.p.made_to_order = True
        self.p.resource = "oven"
        self.p.alternatives = ["backup"]
        self.p.save()
        slot = self.shop.production_slots.create(
            start=self.now, end=self.now + timedelta(hours=2), capacity=10
        )
        self.data.update(production_slot=slot.pk)
        first = self.post().data
        self.data.update(request_id=str(uuid4()))
        second = self.post().data
        self.client.force_authenticate(self.owner)
        first = self.change(first, "accept").data
        second = self.change(second, "accept").data
        a, b = Work.objects.order_by("pk")
        with patch(
            "django.utils.timezone.now", return_value=b.start + timedelta(minutes=5)
        ):
            self.assertEqual(
                self.change(second, "start_work", work=b.pk).status_code, 200
            )
        a.refresh_from_db()
        self.assertEqual(a.start, a.original_start + timedelta(minutes=5))
        self.assertEqual(a.purchase.original_cutoff, a.original_start)
        with patch("django.utils.timezone.now", return_value=a.start):
            self.assertEqual(
                self.change(
                    first, "start_work", work=a.pk, resource="other"
                ).status_code,
                409,
            )
            self.assertEqual(
                self.change(first, "start_work", work=a.pk).status_code, 409
            )
            self.assertEqual(
                self.change(
                    first, "start_work", work=a.pk, resource="backup"
                ).status_code,
                200,
            )
        a.refresh_from_db()
        self.assertEqual((a.resource, a.original_resource), ("backup", "oven"))
        self.assertEqual(a.purchase.promised_at, slot.end)

    def test_backward_schedule_and_release(self):
        from .models import ProductionSlot, Work

        self.shop.preorder = True
        self.shop.save()
        self.p.first_minutes = 10
        self.p.made_to_order = True
        self.p.batch_size = 2
        self.p.extra_minutes = 5
        self.p.fresh_minutes = 120
        self.p.save()
        slot = ProductionSlot.objects.create(
            business=self.shop,
            start=self.now,
            end=self.now + timedelta(hours=2),
            capacity=10,
        )
        self.data["production_slot"] = slot.pk
        quote = self.client.post("/api/v1/quote", self.data, format="json")
        self.assertEqual(quote.status_code, 200)
        self.assertFalse(Work.objects.exists())
        self.data["expected_start"] = quote.data["free_until"].isoformat()
        row = self.post().data
        job = Work.objects.get()
        self.assertEqual(job.start, slot.end - timedelta(minutes=30))
        self.assertEqual(job.end - job.start, timedelta(minutes=15))
        self.data["request_id"] = str(uuid4())
        self.assertEqual(self.post().status_code, 409)
        del self.data["expected_start"]
        second = self.post().data
        self.assertEqual(Work.objects.get(purchase_id=second["id"]).end, job.start)
        self.assertEqual(self.change(second, "cancel").status_code, 200)
        slot.refresh_from_db()
        self.assertEqual(slot.used, 3)
        self.client.force_authenticate(self.owner)
        row = self.change(row, "accept").data
        row = self.change(row, "start_work", work=job.pk).data
        self.assertEqual(self.change(row, "ready").status_code, 409)
        row = self.change(row, "end_work", work=job.pk).data
        self.assertEqual(self.change(row, "ready").data["state"], "ready")

    def test_minimum_excludes_fee(self):
        self.shop.minimum = 31
        self.shop.city = "City"
        self.shop.save()
        self.shop.zones.create(area="A", fee=9)
        address = self.customer.address_set.create(
            city="City", area="A", details="Unit"
        )
        self.data.update(address=address.pk, total=39)
        self.assertEqual(self.post().status_code, 409)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)
        self.shop.minimum = 30
        self.shop.save()
        self.assertEqual(self.post().status_code, 201)

    def test_ready_stock_at_future_opening(self):
        self.shop.preorder = True
        self.shop.save()
        opening = self.now + timedelta(minutes=30)
        slot = self.shop.production_slots.create(
            start=opening, end=self.now + timedelta(minutes=90), capacity=1, used=1
        )
        self.assertEqual(self.post().status_code, 409)
        self.data["production_slot"] = slot.pk
        quote = self.client.post("/api/v1/quote", self.data, format="json").data
        self.assertEqual(
            quote["deadline"], opening + timedelta(minutes=self.shop.response_minutes)
        )
        self.assertEqual(quote["promised_at"], slot.end)
        self.data["expected_start"] = quote["free_until"].isoformat()
        self.assertEqual(self.post().status_code, 201)
        slot.refresh_from_db()
        self.assertEqual(slot.used, 1)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 2)

    def delayed(self):
        row = self.post().data
        self.client.force_authenticate(self.owner)
        row = self.change(row, "accept").data
        self.assertEqual(
            self.change(
                row, "timing_proposed", delay_minutes=150, reason="Late"
            ).status_code,
            409,
        )
        proposed = self.change(
            row, "timing_proposed", delay_minutes=30, reason="Late"
        ).data
        self.assertEqual(row["promised_at"], proposed["promised_at"])
        self.assertEqual(self.change(proposed, "prepare").status_code, 409)
        return proposed

    def test_time_consent_and_limit(self):
        row = self.delayed()
        self.client.force_authenticate(self.customer)
        changed = self.change(row, "accept_time").data
        self.assertEqual(changed["promised_at"], row["timing"]["proposed"])
        self.assertEqual(changed["free_until"], row["free_until"])
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.change(
                changed, "timing_proposed", delay_minutes=30, reason="Again"
            ).status_code,
            409,
        )
        self.assertEqual(
            self.change(changed, "delay_cancel", reason="Cannot deliver").data["state"],
            "delay_cancelled",
        )

    def test_time_decline_and_service(self):
        row = self.delayed()
        self.client.force_authenticate(self.customer)
        self.assertEqual(
            self.change(row, "decline_time").data["state"], "delay_cancelled"
        )
        self.assertEqual(self.client.get("/api/v1/purchases").data[0]["reviews"], [])
        url = f"/api/v1/purchases/{row['id']}/reviews"
        self.assertEqual(
            self.client.post(
                url, dict(product=self.p.pk, stars=2, text="Late"), format="json"
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                url, dict(product=None, stars=2, text="Late"), format="json"
            ).status_code,
            200,
        )

    def test_time_timeout_reconciles_once(self):
        from .models import StockReview
        from .timing import expire_times

        row = self.delayed()
        for _ in range(2):
            expire_times(row["timing"]["expires"])
        self.assertEqual(Purchase.objects.get().state, "delay_cancelled")
        self.assertEqual(StockReview.objects.count(), 1)
        self.assertEqual(Batch.objects.get().available, 2)

        path = f"/api/v1/purchases/{row['id']}/reconcile"
        data = {"lines": [dict(line=row["items"][0]["line"], returned=2, wasted=1)]}
        operator = User.objects.create_user("09000000931")
        Membership.objects.create(business=self.shop, user=operator, role="operator")
        self.client.force_authenticate(operator)
        self.assertEqual(self.client.post(path, data, format="json").status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(path, data, format="json").status_code, 200)
        self.assertEqual(Batch.objects.get().available, 4)
        self.assertEqual(self.client.post(path, data, format="json").status_code, 404)

    def test_dispatched_eta_is_not_consent(self):
        from .timing import expire_times

        self.shop.city = "City"
        self.shop.save()
        self.shop.zones.create(area="A", fee=0)
        self.data.update(
            address=self.customer.address_set.create(
                city="City", area="A", details="Unit"
            ).pk
        )
        row = self.post().data
        self.client.force_authenticate(self.owner)
        for action in ("accept", "prepare", "ready", "dispatch"):
            row = self.change(row, action).data
        update = self.change(
            row, "arrival_update", delay_minutes=60, reason="Traffic"
        ).data
        self.assertEqual(update["promised_at"], row["promised_at"])
        expire_times(self.now + timedelta(days=1))
        self.assertEqual(Purchase.objects.get().state, "dispatched")
        self.assertEqual(
            self.change(update, "delay_cancel", reason="Late").status_code, 409
        )

    def test_feasible_handover_choices_do_not_reserve(self):
        from .models import ProductionSlot, Work

        self.shop.preorder = True
        self.shop.save()
        self.batch.fresh_until = self.now + timedelta(minutes=100)
        self.batch.save()
        options = []
        for start, end in [(0, 15), (15, 90), (90, 140)]:
            options.append(
                ProductionSlot.objects.create(
                    business=self.shop,
                    start=self.now + timedelta(minutes=start),
                    end=self.now + timedelta(minutes=end),
                    capacity=4,
                ).pk
            )
        made = Product.objects.create(
            name="oven",
            business=self.shop,
            price=5,
            first_minutes=20,
            fresh_minutes=45,
            made_to_order=True,
        )
        self.data["items"].append(dict(product=made.pk, quantity=1))
        self.data["total"] = 35
        path = "/api/v1/quote/options"
        result = self.client.post(
            path, dict(self.data, slots=options + [options[1]]), format="json"
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual([v["slot"] for v in result.data], [options[1]])
        self.assertFalse(Purchase.objects.exists())
        self.assertFalse(Work.objects.exists())
        self.assertFalse(ProductionSlot.objects.filter(used__gt=0).exists())
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.available, 5)
        self.assertEqual(
            self.client.post(
                path, dict(self.data, slots=options * 2), format="json"
            ).status_code,
            400,
        )
        self.data.update(
            production_slot=options[1],
            expected_start=result.data[0]["free_until"].isoformat(),
        )
        self.assertEqual(self.post().status_code, 201)
        self.assertEqual(Work.objects.count(), 1)

    def test_buffer_bounds_and_ready_preparation(self):
        from django.core.exceptions import ValidationError

        from .models import BookingPolicy, ProductionSlot

        policy = BookingPolicy(buffer_min=20, buffer_max=18)
        with self.assertRaises(ValidationError):
            policy.full_clean()
        policy.buffer_max = 25
        policy.save()
        self.client.force_authenticate(self.owner)
        data = self.client.get("/api/v1/seller").data[0]["fulfillment"]
        self.assertEqual(data["buffer_minutes"], 20)
        path = f"/api/v1/seller/{self.shop.pk}/"
        data["preorder"] = True
        self.assertEqual(
            self.client.post(
                path + "fulfillment", dict(data, buffer_minutes=26), format="json"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(path + "fulfillment", data, format="json").status_code, 200
        )
        self.assertEqual(
            self.client.post(
                path + "products",
                dict(id=self.p.pk, first_minutes=7, batch_size=2, extra_minutes=3),
                format="json",
            ).status_code,
            200,
        )
        slot = ProductionSlot.objects.create(
            business=self.shop,
            start=self.now,
            end=self.now + timedelta(minutes=80),
            capacity=3,
        )
        self.client.force_authenticate(self.customer)
        self.data["production_slot"] = slot.pk
        quote = self.client.post("/api/v1/quote", self.data, format="json")
        self.assertEqual(quote.data["free_until"], slot.end - timedelta(minutes=30))

    def test_response_range_changes_only_future_promises(self):
        from django.core.exceptions import ValidationError

        from .models import BookingPolicy

        original = self.post().data
        order = Purchase.objects.get(pk=original["id"])
        deadline = order.deadline
        policy = BookingPolicy(home_response_min=25, home_response_max=12)
        with self.assertRaises(ValidationError):
            policy.full_clean()
        policy.home_response_max = 30
        policy.save()
        self.assertEqual(
            self.client.get("/api/v1/catalog").data[0]["response_minutes"], 25
        )
        order.refresh_from_db()
        self.assertEqual(order.deadline, deadline)
        self.client.force_authenticate(self.owner)
        dashboard = self.client.get("/api/v1/seller").data[0]
        data = dashboard["fulfillment"]
        self.assertEqual(data["response_minutes"], 25)
        path = f"/api/v1/seller/{self.shop.pk}/fulfillment"
        self.assertEqual(
            self.client.post(
                path, dict(data, response_minutes=24), format="json"
            ).status_code,
            400,
        )
        self.assertEqual(self.client.post(path, data, format="json").status_code, 200)
        self.client.force_authenticate(self.customer)
        self.data.update(
            request_id=str(uuid4()),
            items=[dict(product=self.p.pk, quantity=1)],
            total=10,
        )
        result = self.post()
        self.assertEqual(result.status_code, 201, result.data)
        self.assertGreaterEqual(
            Purchase.objects.get(pk=result.data["id"]).deadline,
            self.now + timedelta(minutes=25),
        )

    def test_category_freshness(self):
        from django.core.exceptions import ValidationError

        from .models import BreadType

        category = BreadType(name="Bread", fresh_min=30, fresh_default=70, fresh_max=60)
        with self.assertRaises(ValidationError):
            category.full_clean()
        category.fresh_default = 50
        category.save()
        self.client.force_authenticate(self.owner)
        path = f"/api/v1/seller/{self.shop.pk}/"

        def save(**fields):
            return self.client.post(
                path + "products", dict(id=self.p.pk, **fields), format="json"
            ).status_code

        self.assertEqual(save(bread_type=category.pk), 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.fresh_minutes, 50)
        self.assertEqual(save(fresh_minutes=61), 400)
        self.assertEqual(save(fresh_minutes=30), 200)
        data = dict(product=self.p.pk, available=1)
        self.assertEqual(
            self.client.post(
                path + "batches", dict(**data, minutes=60), format="json"
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(path + "batches", data, format="json").status_code, 200
        )
        batch = Batch.objects.latest("pk")
        self.assertEqual(batch.fresh_until - batch.baked, timedelta(minutes=30))
        category.fresh_min = 40
        category.save()
        self.assertEqual(
            self.client.post(path + "batches", data, format="json").status_code, 409
        )
        self.assertEqual(save(fresh_minutes=None), 200)

    def test_batch_channels_and_retry(self):
        from .models import SellerChange

        row = self.post().data
        self.client.force_authenticate(self.owner)
        path = f"/api/v1/seller/{self.shop.pk}/"

        def send(action, data):
            return self.client.post(path + action, data, format="json")

        payload = dict(
            batch=self.batch.pk,
            quantity=3,
            operation="to_walk_in",
            request_id=str(uuid4()),
        )
        self.assertEqual(send("inventory", payload).status_code, 409)
        payload["quantity"] = 2
        for _ in range(2):
            self.assertEqual(send("inventory", payload).data["walk_in"], 2)
        self.assertEqual(SellerChange.objects.count(), 1)
        payload.update(operation="sale", quantity=1)
        self.assertEqual(send("inventory", payload).status_code, 409)
        payload.update(request_id=str(uuid4()))
        self.assertEqual(send("inventory", payload).data["sold"], 1)
        self.change(row, "reject")
        self.batch.refresh_from_db()
        self.assertEqual(
            (self.batch.available, self.batch.walk_in, self.batch.sold), (3, 1, 1)
        )
        send("inventory_mode", {"shared": True})
        data = dict(
            product=self.p.pk,
            available=4,
            produced=4,
            minutes=60,
            baked=(self.now - timedelta(minutes=2)).isoformat(),
        )
        self.assertEqual(send("batches", data).status_code, 200)
        new = Batch.objects.latest("pk")
        self.assertEqual(new.fresh_until, new.baked + timedelta(minutes=60))
        payload.update(request_id=str(uuid4()), batch=new.pk)
        self.assertEqual(send("inventory", payload).data["available"], 3)

    def test_delivery_transport_freshness(self):
        self.shop.city = "City"
        self.shop.save()
        self.shop.zones.create(area="A", fee=0, transport_minutes=120)
        address = self.client.post(
            "/api/v1/addresses",
            dict(city="City", area="A", details="Door"),
            format="json",
        ).data
        self.data["address"] = address["id"]
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(Batch.objects.get().available, 5)

    def test_extension_same_phone_fresh_verification_and_separate_collection(self):
        from urllib.parse import urlsplit

        from django.test import Client

        from .models import CourierGrant

        order = self.post().data
        self.client.force_authenticate(self.owner)
        Purchase.objects.update(state="ready", area="A", destination="Door17")
        row = self.change(order, "dispatch").data
        url = f"/api/v1/purchases/{row['id']}/courier"

        def issue(**data):
            return self.client.post(url, data, format="json")

        old = urlsplit(issue(phone="09000000066", minutes=30).data["url"]).path
        browser = Client()

        def verify(path):
            otp = browser.post(path, {"action": "send"}).context["local_code"]
            browser.post(path, {"action": "verify", "otp": otp})

        verify(old)
        new = urlsplit(
            issue(extend=True, reason="traffic", phone="09000000067").data["url"]
        ).path
        self.assertEqual(CourierGrant.objects.get(revoked=False).phone, "09000000066")
        self.assertEqual(browser.get(old).status_code, 404)
        self.assertNotContains(browser.get(new), "Door17")
        verify(new)
        self.assertEqual(issue(extend=True, reason="delay").status_code, 202)
        self.client.force_authenticate(self.customer)
        code = self.client.get("/api/v1/purchases").data[0]["code"]
        done = browser.post(new, {"action": "deliver", "code": code})
        self.assertNotContains(done, "Door17")
        self.assertContains(done, "collection/record")
        path = "/courier/collection/record/"
        data = {"method": "cash", "amount": 27}
        self.assertEqual(Client().post(path, data).status_code, 404)
        self.assertNotContains(browser.post(path, data), "Door17")
        self.assertEqual(Purchase.objects.get().receipt.amount, 27)
        self.assertEqual(browser.post(path, data).status_code, 404)
        from .models import Correction

        receipt = Purchase.objects.get().receipt
        correction = "/courier/collection/correct/"
        form = dict(grant=receipt.courier_id, amount=28, reason="Count")
        self.assertEqual(Client().post(correction, form).status_code, 404)
        self.assertEqual(
            browser.post(correction, {**form, "grant": 0}).status_code, 404
        )
        self.assertNotContains(browser.post(correction, form), "Door17")
        self.assertEqual(browser.post(correction, form).status_code, 404)
        change = Correction.objects.get()
        self.assertEqual(change.courier_id, receipt.courier_id)
        self.assertIsNone(change.requester_id)
        self.assertEqual(change.status, "seller")
        self.client.force_authenticate(self.owner)
        decision = self.client.post(
            f"/api/v1/purchases/{row['id']}/payment/approve_correction",
            dict(id=change.pk),
            format="json",
        )
        self.assertEqual(decision.data["amount"], 28)
        receipt.refresh_from_db()
        self.assertEqual(receipt.amount, 27)

    def test_ownership_switch_is_atomic_and_history_is_private(self):
        from .models import Review, Transfer
        from .ownership import decide_transfer

        active = self.post().data
        old = Purchase.objects.create(
            customer=self.customer,
            business=self.shop,
            state="completed",
            request_id=uuid4(),
            total=20,
        )
        Review.objects.create(purchase=old, stars=4, text="prior", published=True)
        target = User.objects.create_user("09000000953")
        staff = Membership.objects.create(
            business=self.shop,
            user=User.objects.create_user("09000000954"),
            role="operator",
        )
        admin = User.objects.create_superuser("reviewer")
        self.client.force_authenticate(self.owner)

        def act(action, pk, **fields):
            return self.client.post(
                "/api/v1/ownership", dict(action=action, id=pk, **fields), format="json"
            ).status_code

        self.assertEqual(act("start", self.shop.pk, phone=target.username), 400)
        otp = self.client.post(
            "/api/v1/auth/start", {"phone": self.owner.username}, format="json"
        ).data["local_code"]
        self.assertEqual(
            act("start", self.shop.pk, phone=target.username, code=otp), 200
        )
        transfer = Transfer.objects.get()
        self.client.force_authenticate(target)
        self.assertEqual(act("accept", transfer.pk, roles={str(staff.pk): "end"}), 200)
        self.assertFalse(decide_transfer(transfer.pk, admin, True))
        self.assertEqual(self.client.get("/api/v1/seller").data, [])
        Transfer.objects.update(verified=True, decision="Checked")
        self.assertTrue(decide_transfer(transfer.pk, admin, True))
        self.assertFalse(decide_transfer(transfer.pk, admin, True))
        self.assertEqual(self.shop.members.filter(active=True).get().user, target)
        self.assertEqual(
            self.client.get(f"/api/v1/purchases/{old.pk}").status_code, 404
        )
        rows = self.client.get("/api/v1/seller").data[0]["purchases"]
        self.assertEqual([o["id"] for o in rows], [active["id"]])
        scores = self.client.get("/api/v1/catalog").data[0]["ratings"]
        self.assertTrue(scores["comments"][0]["previous"])
        self.assertEqual(scores["service"]["count"], 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/api/v1/seller").data, [])

    def propose_change(self):
        order = self.post().data
        self.client.force_authenticate(self.owner)
        order = self.change(order, "accept").data
        product = Product.objects.create(name="Alt", business=self.shop, price=8)
        batch = Batch.objects.create(
            product=product,
            baked=self.now,
            fresh_until=self.now + timedelta(hours=1),
            available=2,
        )
        change = dict(line=order["items"][0]["line"], keep=1, substitute=product.pk)
        proposal = self.change(order, "amend", changes=[change], reason="loss")
        self.assertEqual(proposal.status_code, 200)
        batch.refresh_from_db()
        self.assertEqual(batch.available, 0)
        self.assertEqual(proposal.data["total"], 30)
        self.assertEqual(
            self.change(
                proposal.data, "amend", changes=[change], reason="loss"
            ).status_code,
            409,
        )
        self.client.force_authenticate(self.customer)
        return proposal.data, batch

    def production_change(self):
        from .models import ProductionSlot, Work

        self.shop.preorder = True
        self.shop.save()
        slot = ProductionSlot.objects.create(
            business=self.shop,
            start=self.now,
            end=self.now + timedelta(minutes=90),
            capacity=2,
        )
        self.data["production_slot"] = slot.pk
        order = self.post().data
        self.client.force_authenticate(self.owner)
        order = self.change(order, "accept").data
        product = Product.objects.create(
            name="Alt",
            business=self.shop,
            price=8,
            made_to_order=True,
            first_minutes=10,
            fresh_minutes=60,
        )
        change = dict(line=order["items"][0]["line"], keep=1, substitute=product.pk)
        proposal = self.change(order, "amend", changes=[change], reason="loss")
        self.assertEqual(proposal.status_code, 200, proposal.data)
        self.assertEqual(proposal.data["work"], [])
        job = Work.objects.get()
        self.assertTrue(job.awaiting_consent)
        self.assertEqual(
            self.change(proposal.data, "start_work", work=job.pk).status_code, 404
        )
        slot.refresh_from_db()
        self.assertEqual(slot.used, 2)
        self.client.force_authenticate(self.customer)
        return proposal.data, slot, job

    def test_accept_production_substitute(self):
        row, slot, job = self.production_change()
        response = self.change(row, "accept_change")
        self.assertEqual(response.data["total"], 26)
        job.refresh_from_db()
        self.assertFalse(job.awaiting_consent)
        self.assertEqual(job.order_line.quantity, 2)
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.change(response.data, "start_work", work=job.pk).status_code, 200
        )

    def test_remove_production_substitute(self):
        row, slot, job = self.production_change()
        response = self.change(row, "accept_change", removed=[row["items"][0]["line"]])
        self.assertEqual(response.data["total"], 10)
        slot.refresh_from_db()
        self.assertEqual(slot.used, 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.change(response.data, "prepare").status_code, 200)

    def test_split_production_substitutes(self):
        from .models import ProductionSlot, Work

        self.shop.preorder = True
        self.shop.save()
        self.batch.available = 1
        self.batch.save()
        Batch.objects.create(
            product=self.p,
            baked=self.now,
            fresh_until=self.now + timedelta(hours=3),
            available=2,
        )
        slot = ProductionSlot.objects.create(
            business=self.shop,
            start=self.now,
            end=self.now + timedelta(minutes=90),
            capacity=3,
        )
        self.data["production_slot"] = slot.pk
        order = self.post().data
        self.client.force_authenticate(self.owner)
        order = self.change(order, "accept").data
        product = Product.objects.create(
            name="Alt",
            business=self.shop,
            price=8,
            made_to_order=True,
            first_minutes=10,
            fresh_minutes=60,
        )
        changes = [
            dict(line=line["line"], keep=0, substitute=product.pk)
            for line in order["items"]
        ]
        self.assertEqual(len(changes), 2)
        row = self.change(order, "amend", changes=changes, reason="loss").data
        self.client.force_authenticate(self.customer)
        response = self.change(row, "accept_change", removed=[changes[0]["line"]])
        self.assertEqual(response.status_code, 200)
        slot.refresh_from_db()
        job = Work.objects.get(released=False)
        self.assertEqual(slot.used, job.quantity)
        self.assertEqual(job.order_line.quantity, job.quantity)
        self.assertEqual(response.data["total"], job.quantity * 8)
        self.assertEqual(Work.objects.filter(released=True).count(), 1)

    def test_expire_production_substitute(self):
        from .models import Amendment

        row, slot, job = self.production_change()
        Amendment.objects.update(expires=self.now)
        call_command("expire")
        call_command("expire")
        slot.refresh_from_db()
        self.assertEqual(slot.used, 0)
        self.assertEqual(Purchase.objects.get().state, "stock_shortfall")

    def test_amendment_uses_checkout_ingredients(self):
        self.p.ingredients = "wheat"
        self.p.allergens = "sesame"
        self.p.save()
        order = self.post().data
        self.p.ingredients = "corn"
        self.p.allergens = ""
        self.p.save()
        self.client.force_authenticate(self.owner)
        order = self.change(order, "accept").data
        row = self.change(
            order,
            "amend",
            changes=[dict(line=order["items"][0]["line"], keep=1)],
            reason="loss",
        )
        original = row.data["amendment"]["original"][0]
        self.assertEqual(
            (original["ingredients"], original["allergens"]), ("wheat", "sesame")
        )

    def test_substitute_requires_consent(self):
        row, batch = self.propose_change()
        result = self.change(row, "accept_change")
        self.assertEqual(result.data["total"], 26)
        self.assertEqual(len(result.data["items"]), 2)

    def test_remove_substitute(self):
        row, batch = self.propose_change()
        result = self.change(row, "accept_change", removed=[row["items"][0]["line"]])
        self.assertEqual(result.data["total"], 10)
        batch.refresh_from_db()
        self.assertEqual(batch.available, 2)

    def test_amendment_timeout(self):
        from .models import Amendment

        row, batch = self.propose_change()
        Amendment.objects.update(expires=self.now)
        call_command("expire")
        call_command("expire")
        self.assertEqual(Purchase.objects.get().state, "stock_shortfall")
        batch.refresh_from_db()
        self.assertEqual(batch.available, 2)
