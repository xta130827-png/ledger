from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="records:purchase_entry"), name="home"),
    path("entry/", include("records.urls")),
    path("reports/", include("reports.urls")),
    path("htmx/", include("records.htmx_urls")),
    path("admin/", admin.site.urls),
]
