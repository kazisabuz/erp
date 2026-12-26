"""hand-made POS pages (reports, prints) - their rights: core/rights.py (report:<key>; prints open to users)"""
from django.urls import path

from . import quick_sale, views

app_name = "pos"
urlpatterns = [
    path("pos/sale/", quick_sale.page, name="quick_sale"),
    path("pos/sale/find/", quick_sale.find, name="quick_find"),
    path("pos/sale/customers/", quick_sale.customers, name="quick_customers"),
    path("pos/sale/save/", quick_sale.save, name="quick_save"),
    path("pos/sale/receipt/<int:pk>/", quick_sale.receipt, name="quick_receipt"),
    path("pos/report/<slug:key>/", views.report, name="report"),
    path("pos/print/labels/", views.product_labels, name="product_labels"),
    path("pos/sales/", views.sales_list, name="sales_list"),
    path("pos/settings/sales/", views.sales_settings, name="sales_settings"),
    path("pos/print/invoice/<int:pk>/", views.invoice_print, name="invoice_print"),
    path("pos/print/<slug:kind>/<int:pk>/", views.receipt_print, name="receipt_print"),
]
