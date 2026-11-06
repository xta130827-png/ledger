from django.urls import path

from . import views

app_name = "reports"

urlpatterns = []
for name in ["inventory", "purchases", "payables", "sales"]:
    view = getattr(views, name)
    urlpatterns += [
        path(f"{name}/", view, name=name),
        path(f"{name}/export/", view, {"export": True}, name=f"{name}_export"),
    ]
