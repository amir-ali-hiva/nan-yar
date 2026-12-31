from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models as m
from django.db.models import F, Q


class BookingPolicy(m.Model):
    buffer_min = m.PositiveSmallIntegerField(default=0)
    buffer_max = m.PositiveSmallIntegerField(default=1440)

    def buffer_for(self, shop):
        return min(self.buffer_max, max(self.buffer_min, shop.buffer_minutes))

    home_response_min = m.PositiveSmallIntegerField(default=10)
    home_response_max = m.PositiveSmallIntegerField(default=30)
    bakery_response_min = m.PositiveSmallIntegerField(default=5)
    bakery_response_max = m.PositiveSmallIntegerField(default=20)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(buffer_max__gte=F("buffer_min"), buffer_max__lte=1440),
                name="allowed_buffer_range",
            ),
            m.CheckConstraint(
                condition=Q(
                    home_response_min__gte=1,
                    home_response_max__gte=F("home_response_min"),
                    bakery_response_min__gte=1,
                    bakery_response_max__gte=F("bakery_response_min"),
                ),
                name="positive_response_ranges",
            ),
        ]

    def response_bounds(self, kind):
        if kind == "home":
            return self.home_response_min, self.home_response_max
        return self.bakery_response_min, self.bakery_response_max

    def response_for(self, shop):
        if shop.kind == "subsidized":
            return shop.response_minutes
        low, high = self.response_bounds(shop.kind)
        return min(high, max(low, shop.response_minutes))

    per_order = m.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1)]
    )
    daily_count = m.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1)]
    )
    daily_loaves = m.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1)]
    )
    active_limit = m.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    grace = m.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(60)])
    cancel_response_minutes = m.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1)]
    )
    staff_limit = m.PositiveSmallIntegerField(default=3)
    owner_limit = m.PositiveSmallIntegerField(default=1)
    appeal_hours = m.PositiveSmallIntegerField(
        default=24, validators=[MinValueValidator(1)]
    )
    unseen_hours = m.PositiveSmallIntegerField(
        default=48, validators=[MinValueValidator(1)]
    )
    dispute_days = m.PositiveSmallIntegerField(default=7)
    correction_hours = m.PositiveSmallIntegerField(
        default=24, validators=[MinValueValidator(1)]
    )
    correction_reminder_hours = m.PositiveSmallIntegerField(default=12)
    credit_days = m.PositiveSmallIntegerField(default=7)
    online_min = m.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(99)]
    )
    online_max = m.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(99)]
    )
    horizon_max = m.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1)]
    )
    same_day_lead = m.PositiveSmallIntegerField(default=30)
    rating_threshold = m.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1)]
    )
    rating_days = m.PositiveSmallIntegerField(default=7)
    text_days = m.PositiveSmallIntegerField(default=2)
    edit_limit = m.PositiveSmallIntegerField(default=2)
    reply_days = m.PositiveSmallIntegerField(default=14)
    reply_edit_days = m.PositiveSmallIntegerField(default=3)
    reply_edit_limit = m.PositiveSmallIntegerField(default=2)
    courier_after_eta = m.PositiveSmallIntegerField(default=60)
    courier_cap = m.PositiveSmallIntegerField(default=180)
    extension_count = m.PositiveSmallIntegerField(default=1)
    extension_minutes = m.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1)]
    )
    amendment_minutes = m.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(1)]
    )
    access_min = m.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1)]
    )
    access_max = m.PositiveSmallIntegerField(default=60)
    access_default = m.PositiveSmallIntegerField(default=15)
    correction_minutes = m.PositiveSmallIntegerField(default=5)
    late_group = m.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1)]
    )
    reservation_reminder = m.PositiveSmallIntegerField(default=30)
    work_reminder = m.PositiveSmallIntegerField(default=5)
    late_days = m.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1)]
    )
    timing_minutes = m.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(1)]
    )
    timing_limit = m.PositiveSmallIntegerField(default=1)
    moves = m.PositiveSmallIntegerField(default=2)

    def clean(self):
        from django.core.exceptions import ValidationError

        if not self.access_min <= self.access_default <= self.access_max:
            raise ValidationError("بازه دسترسی موقت معتبر نیست")
        if (self.online_min is None) != (self.online_max is None) or (
            self.online_max is not None and self.online_min > self.online_max
        ):
            raise ValidationError("محدوده سهم آنلاین را بررسی کنید")

    @classmethod
    def current(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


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
    visibility = m.CharField(
        max_length=1, default="C", choices=[(v, v) for v in "ABCD"]
    )
    separate_pickup = m.CharField(max_length=300, blank=True)
    pickup_enabled = m.BooleanField(default=True)
    pickup_suspended = m.BooleanField(default=False)
    province = m.CharField(max_length=60, blank=True)
    latitude = m.FloatField(null=True, blank=True)
    longitude = m.FloatField(null=True, blank=True)
    distance_bands = m.JSONField(default=list, blank=True)
    period = m.PositiveIntegerField(default=1, editable=False)
    TYPES = [("subsidized", "دولتی"), ("bakery", "آزاد"), ("home", "خانگی")]
    name = m.CharField(max_length=100)
    kind = m.CharField(max_length=16, choices=TYPES)
    city = m.CharField(max_length=60)
    area = m.CharField(max_length=80)
    pickup = m.CharField(max_length=300, blank=True)
    approved = m.BooleanField(default=False)
    paused = m.BooleanField(default=False)
    lead_minutes = m.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(5), MaxValueValidator(20)]
    )
    horizon = m.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    release_hour = m.PositiveSmallIntegerField(
        default=8, validators=[MinValueValidator(6), MaxValueValidator(10)]
    )
    prepare_minutes = m.PositiveSmallIntegerField(default=0)
    shared_stock = m.BooleanField(default=False)
    minimum = m.PositiveBigIntegerField(default=0)
    preorder = m.BooleanField(default=False)
    buffer_minutes = m.PositiveSmallIntegerField(default=15)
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


class BreadType(m.Model):
    fresh_min = m.PositiveSmallIntegerField(null=True, blank=True)
    fresh_default = m.PositiveSmallIntegerField(null=True, blank=True)
    fresh_max = m.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(
                    fresh_min__isnull=True,
                    fresh_default__isnull=True,
                    fresh_max__isnull=True,
                )
                | Q(
                    fresh_min__isnull=False,
                    fresh_default__isnull=False,
                    fresh_max__isnull=False,
                    fresh_min__gte=1,
                    fresh_default__gte=F("fresh_min"),
                    fresh_default__lte=F("fresh_max"),
                    fresh_max__lte=1440,
                ),
                name="ordered_freshness_limits",
            )
        ]

    def permits(self, minutes):
        return self.fresh_default is None or (
            minutes is not None and self.fresh_min <= minutes <= self.fresh_max
        )

    name = m.CharField(max_length=100, unique=True)
    daily_limit = m.PositiveSmallIntegerField(null=True, blank=True)

    def __str__(self):
        return self.name


class Product(m.Model):
    fresh_minutes = m.PositiveSmallIntegerField(null=True, blank=True)
    made_to_order = m.BooleanField(default=False)
    alternatives = m.JSONField(default=list, blank=True)
    resource = m.CharField(max_length=60, blank=True)
    first_minutes = m.PositiveSmallIntegerField(null=True, blank=True)
    batch_size = m.PositiveSmallIntegerField(null=True, blank=True)
    extra_minutes = m.PositiveSmallIntegerField(default=0)
    allergens = m.CharField(max_length=300, blank=True)
    bread_type = m.ForeignKey(BreadType, m.PROTECT, null=True, blank=True)
    business = m.ForeignKey(Business, m.PROTECT, related_name="products")
    name = m.CharField(max_length=100)
    description = m.TextField(blank=True)
    ingredients = m.TextField(blank=True)
    price = m.PositiveIntegerField()
    active = m.BooleanField(default=True)
    units = m.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Capacity units per loaf",
    )

    def __str__(self):
        return f"{self.business} | {self.name}"


class CartLine(m.Model):
    customer = m.ForeignKey(User, m.CASCADE)
    product = m.ForeignKey(Product, m.CASCADE)
    quantity = m.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["customer", "product"], name="one_cart_line"),
            m.CheckConstraint(
                condition=Q(quantity__gte=1, quantity__lte=100), name="cart_quantity"
            ),
        ]


class Shift(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="shifts")
    actor = m.ForeignKey(User, m.PROTECT)
    start = m.DateTimeField()
    end = m.DateTimeField()
    minutes = m.PositiveSmallIntegerField()
    total = m.PositiveIntegerField()
    share = m.PositiveSmallIntegerField()
    closed = m.DateTimeField(null=True)
    closed_by = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    reason = m.CharField(max_length=500, blank=True)
    emergency = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=Q(start__lt=F("end")), name="shift_positive"),
            m.CheckConstraint(condition=Q(share__lt=100), name="retain_walk_in"),
        ]


class Window(m.Model):
    shift = m.ForeignKey(Shift, m.PROTECT, null=True, related_name="windows")
    release_at = m.DateTimeField(null=True)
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
    shared = m.BooleanField(default=False)
    produced = m.PositiveIntegerField(null=True)
    walk_in = m.PositiveIntegerField(default=0)
    sold = m.PositiveIntegerField(default=0)
    product = m.ForeignKey(Product, m.PROTECT, related_name="batches")
    baked = m.DateTimeField()
    fresh_until = m.DateTimeField(db_index=True)
    available = m.PositiveIntegerField()

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(shared=False) | Q(walk_in=0), name="shared_has_one_stock"
            ),
            m.CheckConstraint(
                condition=Q(produced=None)
                | Q(produced__gte=F("available") + F("walk_in") + F("sold")),
                name="batch_balance",
            ),
            m.CheckConstraint(
                condition=Q(fresh_until__gt=F("baked")), name="fresh_after_baking"
            ),
        ]


class Address(m.Model):
    province = m.CharField(max_length=60, blank=True)
    latitude = m.FloatField(null=True, blank=True)
    longitude = m.FloatField(null=True, blank=True)
    instructions = m.CharField(max_length=300, blank=True)
    user = m.ForeignKey(User, m.CASCADE)
    city = m.CharField(max_length=60)
    area = m.CharField(max_length=80)
    details = m.CharField(max_length=300)


class Zone(m.Model):
    transport_minutes = m.PositiveSmallIntegerField(default=0)
    business = m.ForeignKey(Business, m.CASCADE, related_name="zones")
    area = m.CharField(max_length=80)
    fee = m.PositiveIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["business", "area"], name="one_fee_per_area")
        ]


class Purchase(m.Model):
    period = m.PositiveIntegerField(default=1, editable=False)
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
    destination_city = m.CharField(max_length=60, blank=True)
    destination = m.CharField(max_length=300, blank=True)
    area = m.CharField(max_length=80, blank=True)
    fee = m.PositiveIntegerField(default=0)
    version = m.PositiveSmallIntegerField(default=0)
    failures = m.PositiveSmallIntegerField(default=0)
    blocked_until = m.DateTimeField(null=True)
    correction_minutes = m.PositiveSmallIntegerField(default=5, editable=False)
    reminder_window = m.PositiveBigIntegerField(null=True, editable=False)
    changes = m.PositiveSmallIntegerField(default=0)
    entitlement = m.ForeignKey(
        "Entitlement", m.PROTECT, null=True, related_name="bookings"
    )
    operator = m.ForeignKey(
        Membership, m.PROTECT, null=True, related_name="assignments"
    )
    promised_at = m.DateTimeField(null=True)
    transport_minutes = m.PositiveSmallIntegerField(default=0)
    destination_point = m.JSONField(default=list)
    instructions = m.CharField(max_length=300, blank=True)
    distance_km = m.FloatField(null=True)
    proposed_pickup = m.CharField(max_length=300, blank=True)
    agreed_pickup = m.CharField(max_length=300, blank=True)
    quality_flagged_at = m.DateTimeField(null=True)
    cancel_requested_at = m.DateTimeField(null=True)
    original_cutoff = m.DateTimeField(null=True)
    counts_quota = m.BooleanField(default=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["customer", "request_id"], name="unique_customer_request"
            )
        ]


class StockReview(m.Model):
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="stock_review")
    opened = m.DateTimeField(auto_now_add=True)
    reminded = m.BooleanField(default=False)
    resolved = m.DateTimeField(null=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)


class AddressAccess(m.Model):
    actor = m.ForeignKey(User, m.PROTECT)
    purchase = m.ForeignKey(Purchase, m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)


class Line(m.Model):
    ingredients = m.TextField(null=True)
    allergens = m.CharField(max_length=300, null=True)
    work = m.OneToOneField("Work", m.PROTECT, null=True, related_name="order_line")
    purchase = m.ForeignKey(Purchase, m.CASCADE, related_name="lines")
    product = m.ForeignKey(Product, m.PROTECT)
    name = m.CharField(max_length=100)
    quantity = m.PositiveIntegerField()
    price = m.PositiveIntegerField()
    units = m.PositiveIntegerField()
    batch = m.ForeignKey(Batch, m.PROTECT, null=True)
    bread_type = m.ForeignKey(BreadType, m.PROTECT, null=True)
    delivered = m.PositiveIntegerField(null=True)
    returned = m.PositiveIntegerField(default=0)
    wasted = m.PositiveIntegerField(default=0)


class Event(m.Model):
    at = m.DateTimeField(auto_now_add=True)
    actor = m.ForeignKey(User, m.PROTECT, null=True)
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="events")
    action = m.CharField(max_length=40)
    version = m.PositiveSmallIntegerField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["purchase", "version"], name="unique_event")
        ]


class Notice(m.Model):
    queued = m.BooleanField(default=False, db_index=True)
    user = m.ForeignKey(User, m.CASCADE)
    event = m.ForeignKey(Event, m.PROTECT)
    read = m.BooleanField(default=False)
    viewed_at = m.DateTimeField(null=True, editable=False)
    created = m.DateTimeField(auto_now_add=True)


class Receipt(m.Model):
    METHODS = [("cash", "نقدی"), ("pos", "کارت‌خوان"), ("transfer", "کارت‌به‌کارت")]
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="receipt")
    collector = m.ForeignKey(User, m.PROTECT, null=True)
    courier = m.ForeignKey("CourierGrant", m.PROTECT, null=True)
    amount = m.PositiveBigIntegerField()
    method = m.CharField(max_length=12, choices=METHODS)
    issued = m.DateTimeField(auto_now_add=True)
    confirmed_at = m.DateTimeField(null=True)


class Dispute(m.Model):
    receipt = m.OneToOneField(Receipt, m.PROTECT, related_name="dispute")
    opened = m.DateTimeField(auto_now_add=True)
    reason = m.CharField(max_length=30)
    explanation = m.TextField()
    decision = m.TextField(blank=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)
    resolved = m.DateTimeField(null=True)


class Review(m.Model):
    corrected = m.DateTimeField(null=True, editable=False)
    first_publication = m.DateTimeField(null=True, editable=False)
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="reviews")
    product = m.ForeignKey(Product, m.PROTECT, null=True)
    stars = m.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    text = m.CharField(max_length=500, blank=True)
    display_name = m.CharField(max_length=100, blank=True)
    published = m.BooleanField(default=False)
    withdrawn = m.BooleanField(default=False)
    invalid = m.BooleanField(default=False)
    updated = m.DateTimeField(auto_now=True)
    revisions = m.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["purchase", "product"], name="one_review_per_product"
            ),
            m.UniqueConstraint(
                fields=["purchase"],
                condition=Q(product__isnull=True),
                name="one_service_review",
            ),
            m.CheckConstraint(
                condition=Q(stars__gte=1, stars__lte=5), name="star_range"
            ),
        ]


class ReviewRevision(m.Model):
    review = m.ForeignKey(Review, m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    stars = m.PositiveSmallIntegerField()
    text = m.CharField(max_length=500, blank=True)
    withdrawn = m.BooleanField()


class ModerationTerm(m.Model):
    term = m.CharField(max_length=70, unique=True)


class CourierGrant(m.Model):
    purchase = m.ForeignKey(Purchase, m.PROTECT)
    issuer = m.ForeignKey(User, m.PROTECT)
    digest = m.CharField(max_length=64, unique=True)
    phone = m.CharField(max_length=11)
    created = m.DateTimeField(auto_now_add=True)
    expires = m.DateTimeField()
    revoked = m.BooleanField(default=False)
    challenge = m.CharField(max_length=64, blank=True)
    sent = m.DateTimeField(null=True)
    attempts = m.PositiveSmallIntegerField(default=0)


class CourierActivity(m.Model):
    grant = m.ForeignKey(CourierGrant, m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    action = m.CharField(max_length=24)


class HandoverCase(m.Model):
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="handover_case")
    reporter = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    courier = m.ForeignKey(CourierGrant, m.PROTECT, null=True)
    reason = m.CharField(max_length=500)
    opened = m.DateTimeField(auto_now_add=True)
    escalated = m.DateTimeField(null=True)
    disputed = m.DateTimeField(null=True)
    resolved = m.DateTimeField(null=True)
    decision = m.CharField(max_length=500, blank=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=(
                    Q(reporter__isnull=False, courier__isnull=True)
                    | Q(reporter__isnull=True, courier__isnull=False)
                ),
                name="handover_reporter",
            )
        ]


class Invitation(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="invitations")
    owner = m.ForeignKey(User, m.PROTECT)
    phone = m.CharField(max_length=11)
    role = m.CharField(
        max_length=12, choices=Membership._meta.get_field("role").choices[1:]
    )
    created = m.DateTimeField(auto_now_add=True)
    closed = m.DateTimeField(null=True)
    accepted = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["business", "phone"],
                condition=Q(closed=None),
                name="one_pending_invitation",
            )
        ]


class StaffEvent(m.Model):
    business = m.ForeignKey(Business, m.PROTECT)
    actor = m.ForeignKey(User, m.PROTECT, related_name="+")
    member = m.ForeignKey(User, m.PROTECT, related_name="+")
    owner = m.ForeignKey(User, m.PROTECT, related_name="+")
    action = m.CharField(max_length=20)
    at = m.DateTimeField(auto_now_add=True)


class Entitlement(m.Model):
    original = m.OneToOneField(Purchase, m.PROTECT, related_name="remedy")
    expires = m.DateField()
    quantities = m.JSONField(default=dict)
    consumed = m.BooleanField(default=False)
    issued = m.DateTimeField(auto_now_add=True)


class AttendanceCase(m.Model):
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="attendance")
    reason = m.CharField(max_length=500)
    reporter = m.ForeignKey(User, m.PROTECT, related_name="+")
    reported = m.DateTimeField(auto_now_add=True)
    appealed = m.DateTimeField(null=True)
    explanation = m.CharField(max_length=500, blank=True)
    escalated = m.DateTimeField(null=True)
    resolved = m.DateTimeField(null=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    decision = m.CharField(max_length=500, blank=True)


class Shortfall(m.Model):
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="shortfall")
    seller = m.ForeignKey(User, m.PROTECT)
    reason = m.CharField(max_length=500)
    reported = m.DateTimeField(auto_now_add=True)


class Correction(m.Model):
    receipt = m.ForeignKey(Receipt, m.PROTECT, related_name="corrections")
    requester = m.ForeignKey(User, m.PROTECT, related_name="+", null=True)
    courier = m.ForeignKey(CourierGrant, m.PROTECT, null=True)
    before = m.PositiveBigIntegerField()
    proposed = m.PositiveBigIntegerField()
    reason = m.CharField(max_length=500)
    status = m.CharField(max_length=20)
    opened = m.DateTimeField(auto_now_add=True)
    notice = m.OneToOneField(Notice, m.PROTECT, null=True)
    reminded = m.BooleanField(default=False)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    support = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    decision = m.CharField(max_length=500, blank=True)
    resolved = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["receipt"],
                condition=Q(resolved=None),
                name="one_active_correction",
            ),
            m.CheckConstraint(
                condition=(
                    Q(requester__isnull=False, courier__isnull=True)
                    | Q(requester__isnull=True, courier__isnull=False)
                ),
                name="single_correction_actor",
            ),
        ]


class Adjustment(m.Model):
    correction = m.OneToOneField(Correction, m.PROTECT, related_name="adjustment")
    delta = m.BigIntegerField()
    issued = m.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Adjustments are append-only")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Adjustments are append-only")


class AdjustmentDispute(m.Model):
    adjustment = m.OneToOneField(Adjustment, m.PROTECT, related_name="dispute")
    reason = m.CharField(max_length=30)
    explanation = m.TextField()
    opened = m.DateTimeField(auto_now_add=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)
    decision = m.TextField(blank=True)
    resolved = m.DateTimeField(null=True)


class Refund(m.Model):
    requested = m.PositiveBigIntegerField(null=True)
    offered = m.PositiveBigIntegerField(null=True)
    responded = m.DateTimeField(null=True)
    agreed = m.DateTimeField(null=True)
    receipt = m.ForeignKey(Receipt, m.PROTECT, related_name="refunds")
    reporter = m.ForeignKey(User, m.PROTECT)
    amount = m.PositiveBigIntegerField()
    reason = m.CharField(max_length=500)
    created = m.DateTimeField(auto_now_add=True)
    status = m.CharField(max_length=20, default="pending")
    reported = m.DateTimeField(null=True)
    answered = m.DateTimeField(null=True)
    request_id = m.UUIDField(unique=True)


class Reply(m.Model):
    review = m.OneToOneField(Review, m.PROTECT, related_name="reply")
    author = m.ForeignKey(User, m.PROTECT)
    text = m.CharField(max_length=500)
    published = m.BooleanField(default=False)
    first_publication = m.DateTimeField(null=True)
    deleted = m.DateTimeField(null=True)
    revisions = m.PositiveSmallIntegerField(default=0)


class ReplyRevision(m.Model):
    reply = m.ForeignKey(Reply, m.PROTECT)
    editor = m.ForeignKey(User, m.PROTECT)
    text = m.CharField(max_length=500)
    at = m.DateTimeField(auto_now_add=True)
    deleted = m.BooleanField(default=False)


class ContentReport(m.Model):
    review = m.ForeignKey(Review, m.PROTECT)
    reply = m.BooleanField(default=False)
    reporter = m.ForeignKey(User, m.PROTECT)
    reason = m.CharField(max_length=500)
    priority = m.BooleanField(default=False)
    opened = m.DateTimeField(auto_now_add=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    decision = m.CharField(max_length=500, blank=True)
    resolved = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["reporter", "review", "reply"], name="single_report"
            )
        ]


class Complaint(m.Model):
    urgent = m.BooleanField(default=False)
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="complaints")
    text = m.CharField(max_length=1000)
    opened = m.DateTimeField(auto_now_add=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)
    decision = m.CharField(max_length=500, blank=True)
    resolved = m.DateTimeField(null=True)


class ProductionSlot(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="production_slots")
    start = m.DateTimeField()
    end = m.DateTimeField()
    capacity = m.PositiveIntegerField()
    used = m.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(end__gt=F("start"), used__lte=F("capacity")),
                name="production_capacity",
            )
        ]


class Work(m.Model):
    awaiting_consent = m.BooleanField(default=False)
    alternatives = m.JSONField(default=list, blank=True)
    original_start = m.DateTimeField(null=True)
    original_end = m.DateTimeField(null=True)
    original_resource = m.CharField(max_length=60, blank=True)
    at_risk = m.BooleanField(default=False)
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="work")
    product = m.ForeignKey(Product, m.PROTECT)
    slot = m.ForeignKey(ProductionSlot, m.PROTECT)
    resource = m.CharField(max_length=60)
    quantity = m.PositiveIntegerField()
    start = m.DateTimeField()
    end = m.DateTimeField()
    reminded = m.BooleanField(default=False)
    flagged = m.BooleanField(default=False)
    actual_start = m.DateTimeField(null=True)
    actual_end = m.DateTimeField(null=True)
    fresh_minutes = m.PositiveSmallIntegerField()
    released = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=Q(end__gt=F("start")), name="work_duration")
        ]
        indexes = [m.Index(fields=["resource", "start", "end"])]


class CourierExtension(m.Model):
    previous = m.OneToOneField(
        CourierGrant, m.PROTECT, related_name="extension_request"
    )
    requester = m.ForeignKey(User, m.PROTECT)
    reason = m.CharField(max_length=500)
    created = m.DateTimeField(auto_now_add=True)
    approved_by = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    replacement = m.OneToOneField(
        CourierGrant, m.PROTECT, null=True, related_name="extension_source"
    )


class Transfer(m.Model):
    business = m.ForeignKey(Business, m.PROTECT, related_name="transfers")
    outgoing = m.ForeignKey(User, m.PROTECT, related_name="+")
    incoming = m.ForeignKey(User, m.PROTECT, related_name="+")
    created = m.DateTimeField(auto_now_add=True)
    accepted = m.DateTimeField(null=True)
    roster = m.JSONField(default=dict)
    verified = m.BooleanField(default=False)
    decision = m.CharField(max_length=500, blank=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    resolved = m.DateTimeField(null=True)
    approved = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["business"], condition=Q(resolved=None), name="one_transfer"
            )
        ]


class Amendment(m.Model):
    purchase = m.OneToOneField(Purchase, m.PROTECT, related_name="amendment")
    actor = m.ForeignKey(User, m.PROTECT)
    reason = m.CharField(max_length=500)
    proposed = m.JSONField()
    original = m.JSONField()
    created = m.DateTimeField(auto_now_add=True)
    expires = m.DateTimeField()
    reminded = m.BooleanField(default=False)
    outcome = m.CharField(max_length=30, blank=True)
    resolved = m.DateTimeField(null=True)
    removed = m.JSONField(default=list)


class AccessRequest(m.Model):
    purchase = m.ForeignKey(Purchase, m.PROTECT)
    member = m.ForeignKey(Membership, m.PROTECT)
    reason = m.CharField(max_length=500)
    requested = m.JSONField()
    created = m.DateTimeField(auto_now_add=True)
    decision = m.CharField(
        max_length=10, choices=[("approve", "تأیید"), ("deny", "رد")], blank=True
    )
    explanation = m.CharField(max_length=500, blank=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)
    decided = m.DateTimeField(null=True)
    expires = m.DateTimeField(null=True)
    revoked = m.DateTimeField(null=True)
    minutes = m.PositiveSmallIntegerField()
    phone = m.BooleanField(default=False)
    address = m.BooleanField(default=False)
    point = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["purchase", "member"],
                condition=Q(decided=None, revoked=None),
                name="one_pending_access",
            )
        ]


class AccessView(m.Model):
    grant = m.ForeignKey(AccessRequest, m.PROTECT)
    actor = m.ForeignKey(User, m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    fields = m.JSONField()


class CapacityPool(m.Model):
    window = m.ForeignKey(Window, m.PROTECT, related_name="pools")
    name = m.CharField(max_length=60)
    products = m.JSONField()
    total = m.PositiveIntegerField()
    capacity = m.PositiveIntegerField()
    used = m.PositiveIntegerField(default=0, editable=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["window", "name"], name="unique_pool"),
            m.CheckConstraint(
                condition=Q(
                    used__lte=F("capacity"), capacity__gt=0, capacity__lte=F("total")
                ),
                name="pool_limit",
            ),
        ]


class Delivery(m.Model):
    notice = m.ForeignKey(Notice, m.PROTECT)
    channel = m.CharField(max_length=8)
    status = m.CharField(max_length=12, default="pending")
    attempts = m.PositiveIntegerField(default=0)
    due = m.DateTimeField(db_index=True)
    finished = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["notice", "channel"], name="one_delivery_per_channel"
            )
        ]


class RefundReview(m.Model):
    refund = m.ForeignKey(Refund, m.PROTECT, related_name="reviews")
    actor = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    reason = m.CharField(max_length=500)
    opened = m.DateTimeField(auto_now_add=True)
    decision = m.CharField(max_length=500, blank=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True, related_name="+")
    resolved = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["refund"],
                condition=Q(resolved=None),
                name="one_active_refund_review",
            )
        ]


class TimingChange(m.Model):
    purchase = m.ForeignKey(Purchase, m.PROTECT, related_name="timings")
    actor = m.ForeignKey(User, m.PROTECT)
    original = m.DateTimeField()
    proposed = m.DateTimeField()
    reason = m.CharField(max_length=500)
    created = m.DateTimeField(auto_now_add=True)
    expires = m.DateTimeField(null=True)
    resolved = m.DateTimeField(null=True)
    outcome = m.CharField(max_length=20, blank=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["purchase"],
                condition=Q(resolved=None),
                name="one_active_timing",
            )
        ]


class ModerationDecision(m.Model):
    review = m.ForeignKey(Review, m.PROTECT, related_name="decisions")
    reviewer = m.ForeignKey(User, m.PROTECT)
    notified = m.DateTimeField(auto_now_add=True)
    reason = m.CharField(max_length=100)
    invalid = m.BooleanField()
    content = m.TextField()
    correct_until = m.DateField(null=True)


class ModerationAppeal(m.Model):
    decision = m.OneToOneField(ModerationDecision, m.PROTECT, related_name="appeal")
    explanation = m.CharField(max_length=500)
    opened = m.DateTimeField(auto_now_add=True)
    reviewer = m.ForeignKey(User, m.PROTECT, null=True)
    resolved = m.DateTimeField(null=True)
    outcome = m.CharField(
        max_length=20,
        blank=True,
        choices=[("restore", "پذیرش اعتراض"), ("reject", "رد اعتراض")],
    )
    reason = m.CharField(max_length=500, blank=True)
    exception = m.CharField(max_length=500, blank=True)
    self_review = m.BooleanField(default=False, editable=False)

    class Meta:
        permissions = [
            ("senior_moderation", "May handle a justified exceptional self-review")
        ]


class SellerChange(m.Model):
    business = m.ForeignKey(Business, m.PROTECT)
    actor = m.ForeignKey(User, m.PROTECT)
    period = m.PositiveIntegerField()
    action = m.CharField(max_length=32)
    at = m.DateTimeField(auto_now_add=True)
    target = m.PositiveBigIntegerField(null=True)
    details = m.JSONField(default=dict)
