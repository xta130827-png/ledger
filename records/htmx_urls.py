from django.urls import path

from . import views

app_name = "htmx"

urlpatterns = [
    path("stalls/", views.stall_options, name="stall_options"),
    path("suppliers/", views.supplier_options, name="supplier_options"),
    path("products/", views.product_options, name="product_options"),
    path("amount/", views.amount_preview, name="amount_preview"),
]
