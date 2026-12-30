from collections import Counter

from rest_framework import serializers as s

from .models import CapacityPool
from .workflow import require


class Pool(s.Serializer):
    name = s.CharField(max_length=60)
    total = s.IntegerField(min_value=1, max_value=100000)
    products = s.ListField(
        child=s.IntegerField(min_value=1), allow_empty=False, max_length=500
    )


def definition(shop, data, total, share=100):
    form = Pool(data=data, many=True, max_length=100)
    form.is_valid(raise_exception=True)
    pools = form.validated_data
    if not pools:
        return [], total * share // 100
    ids = [pk for pool in pools for pk in pool["products"]]
    require(
        len(ids) == len(set(ids)) and len({p["name"] for p in pools}) == len(pools),
        "نام خط یا محصول تکراری است",
    )
    require(
        shop.products.filter(pk__in=ids, active=True).count() == len(ids),
        "محصول خط تولید معتبر نیست",
    )
    require(
        sum(p["total"] for p in pools) == total, "جمع ظرفیت خطوط با ظرفیت کل برابر نیست"
    )
    for p in pools:
        p["capacity"] = p["total"] * share // 100
        require(p["capacity"] > 0, "سهم آنلاین هر خط باید مثبت باشد")
    return pools, sum(p["capacity"] for p in pools)


def install(slots, pools):
    CapacityPool.objects.bulk_create(
        [CapacityPool(window=slot, **pool) for slot in slots for pool in pools]
    )


def allocate(slot, selection, direction=1):
    # Caller holds the window lock throughout booking, move or release.
    pools = list(slot.pools.select_for_update().order_by("pk"))
    if not pools:
        return
    by_product = {pk: p for p in pools for pk in p.products}
    needs = Counter()
    for product, n in selection:
        pk = getattr(product, "product_id", product.pk)
        require(pk in by_product, "این نان برای بازه انتخابی ارائه نمی‌شود")
        needs[by_product[pk]] += product.units * n
    for pool, amount in needs.items():
        pool.used += direction * amount
        require(0 <= pool.used <= pool.capacity, "ظرفیت خط تولید کافی نیست")
    CapacityPool.objects.bulk_update(list(needs), ["used"])


def remaining(slot):
    return [
        dict(products=p.products, remaining=p.capacity - p.used)
        for p in slot.pools.all()
    ]
