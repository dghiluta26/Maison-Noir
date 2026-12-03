from django.contrib import admin

from .models import Category, Collection, Product, ProductImage


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "sort_order"]
    list_editable = ["sort_order"]
    prepopulated_fields = {"slug": ["name"]}
    search_fields = ["name"]


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "launch_year", "sort_order"]
    list_editable = ["sort_order"]
    prepopulated_fields = {"slug": ["name"]}
    search_fields = ["name"]


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ["image", "alt_text", "is_primary", "sort_order"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["sku", "name", "category", "collection", "price", "stock_quantity", "is_active"]
    list_filter = ["is_active", "category", "collection"]
    list_editable = ["price", "is_active"]
    search_fields = ["sku", "name", "description"]
    prepopulated_fields = {"slug": ["name"]}
    list_select_related = ["category", "collection"]
    inlines = [ProductImageInline]

    def get_readonly_fields(self, request, obj=None):
        """Stock changes only in the administration panel, which protects reserved units."""
        return ["stock_quantity"] if obj else []

    def save_model(self, request, obj, form, change):
        if change:
            # Only the edited fields: never write back a stock value a payment changed meanwhile.
            obj.save(update_fields=[*form.changed_data, "updated_at"])
        else:
            super().save_model(request, obj, form, change)
