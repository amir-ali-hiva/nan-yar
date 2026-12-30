from datetime import timedelta

from core.models import Batch, Business, Membership, Product, Window
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        if not settings.LOCAL:
            raise CommandError("Local environment only")
        now = timezone.now().replace(second=0, microsecond=0)
        for i, (kind, name, bread, price) in enumerate(
            [
                ("subsidized", "سنگکی آفتاب", "سنگک ساده", 5000),
                ("bakery", "تنور بهار", "بربری کنجدی", 25000),
                ("home", "خانه نان مریم", "نان محلی", 42000),
            ]
        ):
            shop, _ = Business.objects.get_or_create(
                name=name,
                kind=kind,
                defaults=dict(
                    city="تهران",
                    area=["یوسف‌آباد", "فاطمی", "امیرآباد"][i],
                    pickup="نشانی آزمایشی، پلاک ۱۰",
                    approved=True,
                    response_minutes=20 if kind == "home" else 10,
                ),
            )
            user, _ = User.objects.get_or_create(username=f"0900000000{i + 1}")
            Membership.objects.get_or_create(
                business=shop, user=user, defaults={"role": "owner"}
            )
            product, _ = Product.objects.get_or_create(
                business=shop,
                name=bread,
                defaults={
                    "price": price,
                    "ingredients": "آرد گندم، آب، نمک و خمیرمایه",
                },
            )
            if i == 0:
                if not shop.windows.filter(
                    start__gt=now + timedelta(minutes=10)
                ).exists():
                    for offset in range(15, 226, 30):
                        start = now + timedelta(minutes=offset)
                        Window.objects.create(
                            business=shop,
                            start=start,
                            end=start + timedelta(minutes=30),
                            capacity=15,
                        )
            elif not product.batches.filter(
                fresh_until__gt=now + timedelta(minutes=15)
            ).exists():
                Batch.objects.create(
                    product=product,
                    baked=now,
                    fresh_until=now + timedelta(hours=3),
                    available=30,
                )
        self.stdout.write("Demo businesses ready")
