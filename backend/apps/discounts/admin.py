from django.contrib import admin

from .models import DiscountCode
from .services import with_use_counts


@admin.register(DiscountCode)
class DiscountCodeAdmin(admin.ModelAdmin):
    """A code can be added and turned on or off here; its other values change through the admin API, which checks its uses."""

    list_display = ["code", "type", "value", "expires_at", "used", "max_uses", "is_active"]
    list_filter = ["type", "is_active"]
    search_fields = ["code"]

    def get_queryset(self, request):
        return with_use_counts(super().get_queryset(request))

    @admin.display(description="used")
    def used(self, code):
        return code.used_count

    def get_readonly_fields(self, request, obj=None):
        return ["code", "type", "value", "expires_at", "max_uses"] if obj else []

    def has_delete_permission(self, request, obj=None):
        return False
