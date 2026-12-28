from django.contrib.auth.models import User
from django.db import models as m
from django.db.models import F, Q


class Challenge(m.Model):
    phone = m.CharField(max_length=11, primary_key=True)
    digest = m.CharField(max_length=128)
    sent = m.DateTimeField()
    attempts = m.PositiveSmallIntegerField(default=0)


class Session(m.Model):
    digest = m.CharField(primary_key=True, max_length=64)
    user = m.ForeignKey(User, m.CASCADE)
    expires = m.DateTimeField(db_index=True)


class Business(m.Model):
    TYPES = [("subsidized", "دولتی"), ("bakery", "آزاد"), ("home", "خانگی")]
    name = m.CharField(max_length=100)
    kind = m.CharField(max_length=16, choices=TYPES)
    city = m.CharField(max_length=60)
    area = m.CharField(max_length=80)
    pickup = m.CharField(max_length=300, blank=True)
    approved = m.BooleanField(default=False)
    paused = m.BooleanField(default=False)
    lead_minutes = m.PositiveSmallIntegerField(default=10)
    response_minutes = m.PositiveSmallIntegerField(default=10)

    def __str__(self):
        return self.name


class Membership(m.Model):
    user = m.ForeignKey(User, m.PROTECT)
    business = m.ForeignKey(Business, m.PROTECT, related_name="members")
    role = m.CharField(
        max_length=12,
        choices=[("owner", "مالک"), ("manager", "مدیر"), ("operator", "اپراتور")],
    )
    active = m.BooleanField(default=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["user", "business"], name="single_role"),
            m.UniqueConstraint(
                fields=["business"],
                condition=Q(role="owner", active=True),
                name="one_active_owner",
            ),
        ]


class Product(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="products")
    name = m.CharField(max_length=100)
    description = m.TextField(blank=True)
    ingredients = m.TextField(blank=True)
    price = m.PositiveIntegerField()
    active = m.BooleanField(default=True)
    units = m.PositiveIntegerField(default=1, help_text="Capacity units per loaf")

    def __str__(self):
        return f"{self.business} | {self.name}"


class Window(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="windows")
    start = m.DateTimeField(db_index=True)
    end = m.DateTimeField()
    capacity = m.PositiveIntegerField()
    used = m.PositiveIntegerField(default=0, editable=False)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=Q(end__gt=F("start")), name="window_positive"),
            m.CheckConstraint(
                condition=Q(used__lte=F("capacity")), name="window_limit"
            ),
            m.UniqueConstraint(fields=["business", "start"], name="unique_start"),
        ]


class Batch(m.Model):
    product = m.ForeignKey(Product, m.PROTECT, related_name="batches")
    baked = m.DateTimeField()
    fresh_until = m.DateTimeField(db_index=True)
    available = m.PositiveIntegerField()

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(fresh_until__gt=F("baked")), name="fresh_after_baking"
            )
        ]


class Purchase(m.Model):
    # A reservation always references a window. A marketplace order never does.
    customer = m.ForeignKey(User, m.PROTECT)
    business = m.ForeignKey(Business, m.PROTECT)
    window = m.ForeignKey(Window, m.PROTECT, null=True)
    state = m.CharField(max_length=20, db_index=True)
    created = m.DateTimeField(auto_now_add=True)
    deadline = m.DateTimeField(null=True, db_index=True)
    request_id = m.UUIDField()
    fingerprint = m.CharField(max_length=64)
    total = m.PositiveBigIntegerField()
    version = m.PositiveSmallIntegerField(default=0)
    failures = m.PositiveSmallIntegerField(default=0)
    blocked_until = m.DateTimeField(null=True)
    changes = m.PositiveSmallIntegerField(default=0)
    original_cutoff = m.DateTimeField(null=True)
    counts_quota = m.BooleanField(default=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["customer", "request_id"], name="unique_customer_request"
            )
        ]


class Line(m.Model):
    purchase = m.ForeignKey(Purchase, m.CASCADE, related_name="lines")
    product = m.ForeignKey(Product, m.PROTECT)
    name = m.CharField(max_length=100)
    quantity = m.PositiveIntegerField()
    price = m.PositiveIntegerField()
    units = m.PositiveIntegerField()
    batch = m.ForeignKey(Batch, m.PROTECT, null=True)


class Event(m.Model):
    at = m.DateTimeField(auto_now_add=True)
    actor = m.ForeignKey(User, m.PROTECT, null=True)
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="events")
    action = m.CharField(max_length=40)
    version = m.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["purchase", "version"], name="unique_event")
        ]


class Notice(m.Model):
    user = m.ForeignKey(User, m.CASCADE)
    event = m.ForeignKey(Event, m.PROTECT)
    read = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)
