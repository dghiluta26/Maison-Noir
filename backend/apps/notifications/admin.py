from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Read-only: emails are created by the order lifecycle and sent by the worker."""

    list_display = ["order", "type", "status", "attempts", "sent_at", "last_error"]
    list_filter = ["type", "status"]
    search_fields = ["order__number", "order__customer_email"]
    list_select_related = ["order"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
