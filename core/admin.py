from django.contrib import admin
from django.db.models import Count
from .models import MenuItem, Payment, Place, Report


class ItemInline(admin.TabularInline):
    model = MenuItem
    extra = 0


@admin.action(description="✅ Approve (make live)")
def approve(modeladmin, request, qs):
    qs.update(is_active=True)


@admin.action(description="⛔ Hide from site")
def hide(modeladmin, request, qs):
    qs.update(is_active=False)


@admin.action(description="✔ Mark as verified")
def verify(modeladmin, request, qs):
    qs.update(is_verified=True)


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "place_type", "area", "owner", "phone", "plan", "plan_expires", "is_active", "is_verified", "is_featured", "views", "reports")
    list_filter = ("is_active", "is_verified", "place_type", "plan", "is_featured", "area")
    list_editable = ("is_active", "is_verified", "is_featured")
    search_fields = ("name", "area", "phone", "owner__username", "owner__email")
    actions = [approve, hide, verify]
    inlines = [ItemInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_r=Count("reports"))

    @admin.display(ordering="_r", description="Reports")
    def reports(self, obj):
        return obj._r


@admin.action(description="✅ Confirm payment received (activate plan)")
def confirm_payment(modeladmin, request, qs):
    for p in qs.exclude(status="paid"):
        p.activate()


@admin.action(description="❌ Reject (fake / not received)")
def reject_payment(modeladmin, request, qs):
    qs.exclude(status="paid").update(status="rejected")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("created", "place", "plan", "months", "amount", "method", "status", "proof_ref", "user")
    list_filter = ("status", "method", "plan")
    search_fields = ("place__name", "proof_ref", "reference", "user__username")
    readonly_fields = ("reference", "created", "paid_at")
    actions = [confirm_payment, reject_payment]


@admin.action(description="Mark resolved")
def resolve(modeladmin, request, qs):
    qs.update(resolved=True)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("created", "place", "reason", "details", "resolved")
    list_filter = ("resolved", "reason")
    actions = [resolve]


admin.site.register(MenuItem)
