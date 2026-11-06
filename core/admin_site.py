"""
自定义 Admin：在首页加一个"系统 → 备份"入口，以及备份页面的 URL。

settings.INSTALLED_APPS 里用 LedgerAdminConfig 代替 django.contrib.admin，
这样 admin.site 就是这里的 LedgerAdminSite，各 app 的 @admin.register 照常使用。
"""

from django.contrib import admin
from django.contrib.admin.apps import AdminConfig
from django.urls import path, reverse


class LedgerAdminSite(admin.AdminSite):
    site_header = "送餐公司账务系统"
    site_title = "账务系统管理"
    index_title = "管理"

    def get_urls(self):
        from . import views

        return [
            path("backups/", self.admin_view(views.backup_list), name="backups"),
            path("backups/<str:name>/download/", self.admin_view(views.backup_download),
                 name="backup_download"),
            *super().get_urls(),
        ]

    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)
        if app_label is None and request.user.is_superuser:
            url = reverse("admin:backups", current_app=self.name)
            app_list.append({
                "name": "系统",
                "app_label": "system",
                "app_url": url,
                "has_module_perms": True,
                "models": [{
                    "name": "备份",
                    "object_name": "Backup",
                    "admin_url": url,
                    "add_url": None,
                    "view_only": True,
                    "perms": {"view": True},
                }],
            })
        return app_list


class LedgerAdminConfig(AdminConfig):
    default_site = "core.admin_site.LedgerAdminSite"
