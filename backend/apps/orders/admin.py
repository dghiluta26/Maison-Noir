from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ["product", "product_name", "sku", "unit_price", "quantity", "line_total"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Read-only in the Django admin: status changes go through the order service (task 2.2)."""

    list_display = ["number", "user", "status", "payment_status", "total", "created_at"]
    list_filter = ["status", "payment_status"]
    search_fields = ["number", "customer_email"]
    inlines = [OrderItemInline]

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
