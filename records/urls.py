from django.urls import path

from . import views

app_name = "records"

urlpatterns = [
    path("purchase/", views.purchase_entry, name="purchase_entry"),
    path("sale/", views.sale_entry, name="sale_entry"),
    path("writeoff/", views.writeoff_entry, name="writeoff_entry"),
]
