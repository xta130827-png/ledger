"""备份页面。通过 LedgerAdminSite.admin_view 注册，所以已经要求登录 Admin。"""

from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_http_methods

from . import backup


def _require_superuser(request):
    if not request.user.is_superuser:
        raise PermissionDenied


@require_http_methods(["GET", "POST"])
def backup_list(request):
    _require_superuser(request)
    if request.method == "POST":
        try:
            path = backup.create_backup()
        except backup.BackupError as e:
            messages.error(request, str(e))
        else:
            messages.success(request, f"已备份：{path.name}")
        return redirect("admin:backups")

    return TemplateResponse(request, "admin/backups.html", {
        **admin.site.each_context(request),
        "title": "备份",
        "backups": backup.list_backups(),
        "backup_dir": backup.backup_dir(),
        "keep": settings.BACKUP_KEEP,
    })


def backup_download(request, name):
    _require_superuser(request)
    file = backup.get_backup(name)
    if file is None:
        raise Http404("备份不存在")
    return FileResponse(file.path.open("rb"), as_attachment=True, filename=file.name)
