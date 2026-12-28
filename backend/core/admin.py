from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django_otp.admin import OTPAdminSite
from django_otp.plugins.otp_totp.models import TOTPDevice

from .models import Batch, Business, Event, Line, Membership, Product, Purchase, Window

site = OTPAdminSite(name="admin")
site.site_header = "مدیریت نان‌یار"
site.register(User, UserAdmin)
site.register(TOTPDevice)


@admin.register(Business, site=site)
class BusinessAdmin(admin.ModelAdmin):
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
    list_display = ("id", "business", "customer", "created", "state", "total")
    list_filter = ("state", "business")


@admin.register(Event, site=site)
class EventAdmin(History):
    list_display = ("at", "actor", "purchase_id", "action", "version")
    list_filter = ("action",)


site.register(Line, History)
site.register([Membership, Product, Window, Batch])
