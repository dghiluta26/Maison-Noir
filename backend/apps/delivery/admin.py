from django.contrib import admin

from .models import DeliveryMethod


@admin.register(DeliveryMethod)
class DeliveryMethodAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "cost", "free_shipping_threshold", "estimated_days_min", "estimated_days_max", "is_active"]
    list_editable = ["cost", "is_active"]
    prepopulated_fields = {"code": ["name"]}
