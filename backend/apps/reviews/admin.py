from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Moderation only: a review is written by a verified buyer through the API."""

    list_display = ["product", "user", "rating", "is_hidden", "created_at"]
    list_filter = ["is_hidden", "rating"]
    search_fields = ["product__name", "user__email", "comment"]
    list_select_related = ["product", "user"]
    readonly_fields = ["user", "product", "rating", "comment", "created_at", "updated_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
