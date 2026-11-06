from django.contrib import admin
from django.db.models import Count

from core.admin import ActiveAdminMixin

from . import choices
from .models import Product, Restaurant, School, Stall, Supplier


@admin.register(School)
class SchoolAdmin(ActiveAdminMixin, admin.ModelAdmin):
    list_display = ["name", "active"]
    list_filter = ["active"]
    search_fields = ["name"]


@admin.register(Restaurant)
class RestaurantAdmin(ActiveAdminMixin, admin.ModelAdmin):
    list_display = ["name", "school", "active"]
    list_filter = ["school", "active"]
    search_fields = ["name"]


@admin.register(Stall)
class StallAdmin(ActiveAdminMixin, admin.ModelAdmin):
    list_display = ["name", "restaurant", "school", "supplier_count", "address", "active"]
    list_filter = ["restaurant__school", "restaurant", "active"]
    search_fields = ["name", "address", "note"]
    list_select_related = ["restaurant__school"]
    filter_horizontal = ["suppliers"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        field = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == "restaurant":
            # 餐厅按学校分组显示（不同学校可能都有"一楼"）
            field.choices = [("", "---------")] + choices.restaurant_choices()
        return field

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_supplier_count=Count("suppliers"))

    @admin.display(description="学校", ordering="restaurant__school__name")
    def school(self, obj):
        return obj.restaurant.school

    @admin.display(description="指定供应商数", ordering="_supplier_count")
    def supplier_count(self, obj):
        return obj._supplier_count


class ProductInline(admin.TabularInline):
    model = Product
    fields = ["name", "spec", "unit", "active"]
    extra = 0
    show_change_link = True

    # 产品在产品页里维护（被引用后有只读限制），这里只看
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Supplier)
class SupplierAdmin(ActiveAdminMixin, admin.ModelAdmin):
    list_display = ["short_name", "full_name", "phone", "bank_name", "active"]
    list_filter = ["active"]
    search_fields = ["short_name", "full_name", "tax_no", "phone"]
    inlines = [ProductInline]


@admin.register(Product)
class ProductAdmin(ActiveAdminMixin, admin.ModelAdmin):
    list_display = ["name", "spec", "unit", "supplier", "active"]
    list_filter = ["supplier", "active"]
    search_fields = ["name", "spec", "supplier__short_name"]
    list_select_related = ["supplier"]

    # 已被业务记录引用的产品：改这些字段会让历史记录"变了货"，所以锁住
    LOCKED_FIELDS = ["supplier", "name", "spec", "unit"]

    def get_readonly_fields(self, request, obj=None):
        if obj is not None and obj.is_referenced():
            return self.LOCKED_FIELDS
        return []
