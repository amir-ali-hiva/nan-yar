from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.utils import timezone
from django_otp.admin import OTPAdminSite
from django_otp.plugins.otp_totp.models import TOTPDevice

from .models import (
    AccessRequest,
    AccessView,
    AddressAccess,
    Adjustment,
    AdjustmentDispute,
    Amendment,
    AttendanceCase,
    Batch,
    BookingPolicy,
    BreadType,
    Business,
    Complaint,
    ContentReport,
    Correction,
    CourierActivity,
    CourierExtension,
    Delivery,
    Dispute,
    Entitlement,
    Event,
    HandoverCase,
    Invitation,
    Line,
    Membership,
    ModerationAppeal,
    ModerationDecision,
    ModerationTerm,
    Product,
    ProductionSlot,
    Purchase,
    Receipt,
    Refund,
    RefundReview,
    Reply,
    ReplyRevision,
    Review,
    ReviewRevision,
    SellerChange,
    Shift,
    Shortfall,
    StaffEvent,
    TimingChange,
    Transfer,
    Window,
    Work,
)


class PlatformAdmin(OTPAdminSite):
    index_template = "core/dashboard.html"

    def index(self, request, extra_context=None):
        stats = {}
        if request.user.is_superuser:
            stats = {
                "مشتریان": User.objects.filter(is_staff=False).count(),
                "فروشندگان فعال": Business.objects.filter(
                    approved=True, paused=False
                ).count(),
                "نوبت‌ها": Purchase.objects.filter(window__isnull=False).count(),
                "سفارش‌ها": Purchase.objects.filter(window__isnull=True).count(),
            }
        return super().index(request, {**(extra_context or {}), "stats": stats})


site = PlatformAdmin(name="admin")


@admin.register(BookingPolicy, site=site)
class PolicyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not BookingPolicy.objects.exists() and super().has_add_permission(
            request
        )

    def has_delete_permission(self, request, obj=None):
        return False


site.site_header = "مدیریت نان‌یار"
site.register(User, UserAdmin)
site.register(TOTPDevice)


@admin.register(Business, site=site)
class BusinessAdmin(admin.ModelAdmin):
    readonly_fields = (
        "response_minutes",
        "prepare_minutes",
        "buffer_minutes",
        "preorder",
        "shared_stock",
        "minimum",
        "visibility",
        "separate_pickup",
        "pickup_enabled",
        "pickup_suspended",
        "latitude",
        "longitude",
        "distance_bands",
        "province",
        "kind",
        "city",
        "area",
        "pickup",
        "horizon",
        "release_hour",
        "lead_minutes",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("name", "kind", "city", "approved", "paused")
    search_fields = ("name", "city")
    list_filter = ("kind", "approved", "paused")


class History(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Purchase, site=site)
class PurchaseAdmin(History):
    exclude = (
        "destination_point",
        "instructions",
        "proposed_pickup",
        "destination",
        "agreed_pickup",
        "fingerprint",
        "request_id",
    )
    list_display = ("id", "business", "customer", "created", "state", "total")
    list_filter = ("state", "business")


@admin.register(Event, site=site)
class EventAdmin(History):
    list_display = ("at", "actor", "purchase_id", "action", "version")
    list_filter = ("action",)


site.register(Line, History)
site.register(TimingChange, History)
site.register(AddressAccess, History)
site.register(CourierActivity, History)
site.register(ReviewRevision, History)
site.register(ModerationTerm)


class ReviewDecisionForm(forms.ModelForm):
    rejection = forms.ChoiceField(
        required=False,
        choices=[
            ("", "—"),
            ("abuse", "توهین"),
            ("privacy", "اطلاعات شخصی"),
            ("advert", "تبلیغ"),
            ("fraud", "ارزیابی جعلی"),
            ("conflict", "تعارض منافع"),
            ("manipulation", "دستکاری امتیاز"),
        ],
    )

    class Meta:
        model = Review
        fields = ("published", "rejection")

    def clean(self):
        data = super().clean()
        if bool(data.get("published")) == bool(data.get("rejection")):
            raise forms.ValidationError("انتشار یا علت رد را انتخاب کنید")
        return data


@admin.register(Review, site=site)
class Moderation(admin.ModelAdmin):
    form = ReviewDecisionForm

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj and request.method == "POST":
            return self.model.objects.select_for_update().get(pk=obj.pk)
        return obj

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            not isinstance(obj, Review) or not (obj.withdrawn or obj.invalid)
        )

    def save_model(self, request, obj, form, change):
        from .moderation import announce, reject

        if isinstance(obj, Reply):
            if obj.published and not obj.first_publication:
                obj.first_publication = timezone.now()
            return super().save_model(request, obj, form, change)
        if obj.published:
            if obj.text and not obj.first_publication:
                obj.first_publication = timezone.now()
                announce(obj)
        else:
            reason = form.cleaned_data["rejection"]
            obj.invalid = reason in ("fraud", "conflict", "manipulation")
            reject(obj, request.user, dict(form.fields["rejection"].choices)[reason])
        obj.save(update_fields=["invalid", "published", "first_publication"])

    list_display = ("purchase", "product", "stars", "published", "withdrawn", "invalid")
    list_filter = ("published", "withdrawn", "invalid")
    readonly_fields = (
        "purchase",
        "product",
        "stars",
        "text",
        "display_name",
        "withdrawn",
        "updated",
        "revisions",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


site.register(Receipt, History)


@admin.register(Dispute, site=site)
class DisputeAdmin(admin.ModelAdmin):
    list_display = ("receipt", "opened", "reviewer", "resolved")
    readonly_fields = (
        "receipt",
        "opened",
        "reason",
        "explanation",
        "reviewer",
        "resolved",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return (not obj or not obj.resolved) and super().has_change_permission(
            request, obj
        )

    def save_model(self, request, obj, form, change):
        if obj.decision.strip():
            obj.reviewer = request.user
            obj.resolved = timezone.now()
        super().save_model(request, obj, form, change)


site.register([Product, Window, Batch, StaffEvent, Invitation], History)


@admin.register(Membership, site=site)
class MembershipAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        from .staff import end_membership

        if not obj.active:
            end_membership(request.user, obj)

    list_display = ("business", "user", "role", "active")
    readonly_fields = ("business", "user", "role")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return (
            obj is None or (obj.active and obj.role != "owner")
        ) and super().has_change_permission(request, obj)


@admin.register(HandoverCase, site=site)
class HandoverAdmin(History):
    list_display = (
        "purchase",
        "opened",
        "escalated",
        "disputed",
        "resolved",
        "reporter",
        "courier",
    )
    list_filter = ("escalated", "resolved", "disputed")
    readonly_fields = (
        "purchase",
        "opened",
        "escalated",
        "reporter",
        "courier",
        "reason",
        "resolved",
        "reviewer",
        "disputed",
    )
    actions = ["delivered", "failed"]

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm("core.change_handovercase") and (
            not obj or bool(obj.escalated and not obj.resolved)
        )

    def resolve(self, request, queryset, state):
        from django.db import transaction

        from .workflow import finish

        for pk in queryset.values_list("purchase_id", flat=True):
            with transaction.atomic():
                item = Purchase.objects.select_for_update().get(pk=pk)
                case = HandoverCase.objects.select_for_update().get(purchase=item)
                if not case.escalated or case.resolved or not case.decision.strip():
                    self.message_user(
                        request,
                        "ابتدا علت تصمیم را برای پرونده ارجاع‌شده ثبت کنید",
                        level="warning",
                    )
                    continue
                case.reviewer = request.user
                case.resolved = timezone.now()
                case.save()
                finish(item, request.user, state)
                self.log_change(request, case, state)

    @admin.action(permissions=["change"], description="تأیید تحویل پس از بررسی")
    def delivered(self, request, queryset):
        self.resolve(request, queryset, "completed")

    @admin.action(permissions=["change"], description="تأیید عدم تحویل پس از بررسی")
    def failed(self, request, queryset):
        self.resolve(request, queryset, "not_delivered")


site.register(BreadType)
site.register([Entitlement, Shortfall, Shift, ProductionSlot, Work], History)


@admin.register(AttendanceCase, site=site)
class AttendanceAdmin(History):
    list_display = (
        "purchase",
        "reported",
        "reporter",
        "appealed",
        "escalated",
        "resolved",
    )
    list_filter = ("escalated", "resolved")
    readonly_fields = (
        "purchase",
        "reported",
        "reporter",
        "reason",
        "explanation",
        "appealed",
        "escalated",
        "resolved",
        "reviewer",
    )
    actions = ["excuse", "confirm"]

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm("core.change_attendancecase") and (
            not obj or bool(obj.escalated and not obj.resolved)
        )

    def resolve(self, request, queryset, upheld):
        from .workflow import decide_attendance

        for case in queryset:
            if decide_attendance(case.purchase_id, request.user, upheld):
                self.log_change(request, case, "excused" if upheld else "no_show")
            else:
                self.message_user(
                    request, "علت تصمیم یا ارجاع پرونده ثبت نشده است", level="warning"
                )

    @admin.action(permissions=["change"], description="پذیرش اعتراض")
    def excuse(self, request, queryset):
        self.resolve(request, queryset, True)

    @admin.action(permissions=["change"], description="تأیید غیبت")
    def confirm(self, request, queryset):
        self.resolve(request, queryset, False)


site.register([Adjustment, Refund], History)


@admin.register(AdjustmentDispute, site=site)
class AdjustmentDisputeAdmin(DisputeAdmin):
    readonly_fields = (
        "adjustment",
        "opened",
        "reason",
        "explanation",
        "reviewer",
        "resolved",
    )
    list_display = ("adjustment", "opened", "reviewer", "resolved")


@admin.register(Correction, site=site)
class CorrectionAdmin(History):
    list_display = ("receipt", "before", "proposed", "status", "opened", "resolved")
    list_filter = ("status",)
    readonly_fields = tuple(
        f.name for f in Correction._meta.fields if f.name != "decision"
    )
    actions = ["approve", "reject"]

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm("core.change_correction") and (
            not obj or obj.status == "support"
        )

    def decide(self, request, queryset, approve):
        from .payments import support_decide

        for change in queryset:
            if support_decide(change.pk, request.user, approve):
                self.log_change(request, change, "approved" if approve else "rejected")
            else:
                self.message_user(
                    request, "علت تصمیم یا ارجاع لازم است", level="warning"
                )

    @admin.action(permissions=["change"], description="تأیید اصلاح رسید")
    def approve(self, request, queryset):
        self.decide(request, queryset, True)

    @admin.action(permissions=["change"], description="رد اصلاح رسید")
    def reject(self, request, queryset):
        self.decide(request, queryset, False)


site.register(ReplyRevision, History)


@admin.register(Reply, site=site)
class ReplyAdmin(Moderation):
    form = forms.ModelForm
    readonly_fields = (
        "review",
        "author",
        "text",
        "first_publication",
        "deleted",
        "revisions",
    )
    list_display = ("review", "author", "published", "deleted")
    list_filter = ("published", "deleted")

    def save_model(self, request, obj, form, change):
        from .reviews import customer_notice

        if obj.published and not obj.first_publication and not obj.deleted:
            customer_notice(obj.review.purchase, request.user, "reply")
        super().save_model(request, obj, form, change)


@admin.register(Complaint, site=site)
class ComplaintAdmin(DisputeAdmin):
    ordering = ("-urgent", "opened")
    readonly_fields = ("purchase", "urgent", "text", "opened", "reviewer", "resolved")
    list_display = ("purchase", "urgent", "opened", "resolved", "reviewer")

    def save_model(self, request, obj, form, change):
        from .reviews import customer_notice

        super().save_model(request, obj, form, change)
        if obj.resolved:
            customer_notice(obj.purchase, request.user, "complaint_resolved")


@admin.register(ContentReport, site=site)
class ReportAdmin(DisputeAdmin):
    readonly_fields = (
        "review",
        "reply",
        "reporter",
        "reason",
        "priority",
        "opened",
        "reviewer",
        "resolved",
    )
    list_display = ("review", "reply", "priority", "opened", "resolved")
    ordering = ("-priority", "opened")


@admin.register(CourierExtension, site=site)
class ExtensionAdmin(History):
    list_display = ("previous", "requester", "reason", "approved_by", "replacement")
    actions = ["authorize"]

    @admin.action(permissions=["change"], description="تأیید تمدید استثنایی پیک")
    def authorize(self, request, queryset):
        for extension in queryset.filter(
            replacement=None, approved_by=None, previous__revoked=False
        ):
            if CourierExtension.objects.filter(
                pk=extension.pk, approved_by=None, replacement=None
            ).update(approved_by=request.user):
                self.log_change(request, extension, "Extension approved")

    def has_change_permission(self, request, obj=None):
        return obj is None and request.user.has_perm("core.change_courierextension")


@admin.register(Transfer, site=site)
class TransferAdmin(History):
    readonly_fields = tuple(
        f.name for f in Transfer._meta.fields if f.name not in ("decision", "verified")
    )
    list_display = (
        "business",
        "incoming",
        "accepted",
        "verified",
        "approved",
        "resolved",
    )
    actions = ["approve", "reject"]

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm("core.change_transfer") and (
            not obj or bool(obj.accepted and not obj.resolved)
        )

    def decide(self, request, queryset, approve):
        from .ownership import decide_transfer

        for t in queryset:
            if decide_transfer(t.pk, request.user, approve):
                self.log_change(request, t, "approved" if approve else "rejected")
            else:
                self.message_user(
                    request,
                    "پذیرش، احراز هویت، مدارک، فهرست همکاران و محدودیت مالکیت را بررسی کنید",
                    level="warning",
                )

    @admin.action(permissions=["change"], description="تأیید انتقال پس از بررسی مدارک")
    def approve(self, request, queryset):
        self.decide(request, queryset, True)

    @admin.action(permissions=["change"], description="رد انتقال")
    def reject(self, request, queryset):
        self.decide(request, queryset, False)


site.register(Amendment, History)


class GrantForm(forms.ModelForm):
    class Meta:
        model = AccessRequest
        fields = ("decision", "explanation", "minutes", "phone", "address", "point")

    def clean(self):
        from .support import FIELDS, eligible

        data = super().clean()
        if self.errors:
            return data
        grant = self.instance
        if not data["decision"] or not data["explanation"]:
            raise forms.ValidationError("تصمیم و علت را وارد کنید")
        fields = {f for f in FIELDS if data[f]}
        policy = BookingPolicy.current()
        if data["decision"] == "approve":
            if (
                not fields
                or not fields.issubset(grant.requested)
                or not eligible(grant.purchase, grant.member)
            ):
                raise forms.ValidationError("مجوز یا فیلدهای انتخابی معتبر نیست")
            if not policy.access_min <= data["minutes"] <= policy.access_max:
                raise forms.ValidationError("مدت دسترسی خارج از محدوده است")
        elif fields:
            raise forms.ValidationError("برای رد درخواست فیلدی انتخاب نکنید")
        return data


@admin.register(AccessRequest, site=site)
class GrantAdmin(admin.ModelAdmin):
    form = GrantForm
    list_display = (
        "id",
        "purchase_id",
        "member_id",
        "decision",
        "created",
        "expires",
        "revoked",
    )
    readonly_fields = (
        "purchase",
        "member",
        "reason",
        "requested",
        "created",
        "reviewer",
        "decided",
        "expires",
        "revoked",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            obj is None
            or (
                not obj.revoked
                and not obj.decided
                and request.user.pk
                not in (obj.member.user_id, obj.purchase.customer_id)
            )
        )

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj and request.method == "POST":
            Business.objects.select_for_update().get(pk=obj.purchase.business_id)
            return AccessRequest.objects.select_for_update().get(pk=obj.pk)
        return obj

    def save_model(self, request, obj, form, change):
        from .support import record_decision

        record_decision(obj, request.user)


@admin.register(AccessView, site=site)
class GrantViews(History):
    list_display = ("grant_id", "actor", "fields", "at")


@admin.register(Delivery, site=site)
class DeliveryAdmin(History):
    list_display = (
        "id",
        "notice_id",
        "channel",
        "status",
        "attempts",
        "due",
        "finished",
    )
    list_filter = ("status", "channel")


@admin.register(RefundReview, site=site)
class RefundReviewAdmin(DisputeAdmin):
    readonly_fields = ("refund", "actor", "reason", "opened", "reviewer", "resolved")
    list_display = ("refund", "opened", "actor", "reviewer", "resolved")

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj and request.method == "POST":
            Refund.objects.select_for_update().get(pk=obj.refund_id)
            return RefundReview.objects.select_for_update().get(pk=obj.pk)
        return obj

    def save_model(self, request, obj, form, change):
        from .payments import notify

        super().save_model(request, obj, form, change)
        if obj.resolved:
            notify(obj.refund.receipt, request.user, "refund_reviewed")


@admin.register(ModerationDecision, site=site)
class ModerationLog(History):
    list_display = ("id", "review", "reviewer", "notified", "reason", "invalid")


class AppealForm(forms.ModelForm):
    class Meta:
        model = ModerationAppeal
        fields = ("outcome", "reason", "exception")

    def clean(self):
        data = super().clean()
        if not data.get("outcome") or not data.get("reason"):
            raise forms.ValidationError("نتیجه و علت الزامی است")
        if self.instance.decision.reviewer_id == self.actor.pk:
            if not self.actor.has_perm("core.senior_moderation") or not data.get(
                "exception"
            ):
                raise forms.ValidationError(
                    "بررسی مستقل یا مجوز ارشد با علت استثنا لازم است"
                )
            others = User.objects.filter(
                is_active=True,
                is_staff=True,
                pk__in=TOTPDevice.objects.filter(confirmed=True).values("user_id"),
            ).exclude(pk=self.actor.pk)
            if any(u.has_perm("core.change_moderationappeal") for u in others):
                raise forms.ValidationError("بررسی‌کننده مستقل در دسترس است")
        return data


@admin.register(ModerationAppeal, site=site)
class AppealAdmin(admin.ModelAdmin):
    list_display = ("decision", "opened", "reviewer", "outcome", "self_review")
    list_filter = ("self_review", "outcome")
    form = AppealForm
    readonly_fields = (
        "decision",
        "explanation",
        "opened",
        "reviewer",
        "resolved",
        "self_review",
    )

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        return type("ReviewerForm", (base,), {"actor": request.user})

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj and request.method == "POST":
            return ModerationAppeal.objects.select_for_update().get(pk=obj.pk)
        return obj

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            not obj or not obj.resolved
        )

    def save_model(self, request, obj, form, change):
        from .moderation import announce
        from .reviews import customer_notice

        obj.reviewer = request.user
        obj.self_review = request.user.pk == obj.decision.reviewer_id
        obj.resolved = timezone.now()
        review = Review.objects.select_for_update().get(pk=obj.decision.review_id)
        if (
            obj.outcome == "restore"
            and not review.withdrawn
            and review.decisions.latest("id") == obj.decision
        ):
            review.invalid = False
            if review.text == obj.decision.content:
                review.published = True
                if review.text and not review.first_publication:
                    review.first_publication = timezone.now()
                    announce(review)
            review.save(update_fields=["published", "invalid", "first_publication"])
        super().save_model(request, obj, form, change)
        customer_notice(review.purchase, request.user, "moderation_result")


@admin.register(SellerChange, site=site)
class ChangeHistory(History):
    list_display = ("business", "period", "actor", "action", "target", "at")
    list_filter = ("business", "action")
