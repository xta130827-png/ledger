from django.contrib import admin, messages


class ActiveAdminMixin:
    """基础资料共用：列表里的"批量启用 / 停用"操作。"""

    actions = ["activate", "deactivate"]

    @admin.action(description="启用所选的 %(verbose_name_plural)s")
    def activate(self, request, queryset):
        count = queryset.update(active=True)
        self.message_user(request, f"已启用 {count} 条。", messages.SUCCESS)

    @admin.action(description="停用所选的 %(verbose_name_plural)s")
    def deactivate(self, request, queryset):
        count = queryset.update(active=False)
        self.message_user(request, f"已停用 {count} 条。", messages.SUCCESS)
