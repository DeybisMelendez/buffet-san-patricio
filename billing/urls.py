from django.urls import path

from . import views

urlpatterns = [
    # ==========================
    # 📊 PANEL PRINCIPAL
    # ==========================
    path("server/", views.dashboard, name="server_dashboard"),
    path("panel-servidor/", views.dashboard, name="server_dashboard_alt"),
    # ==========================
    # 🏪 NEGOCIO (POS)
    # ==========================
    path("server/business/", views.business_settings, name="server_business_settings"),
    path(
        "server/negocio/",
        views.business_settings,
        name="server_business_settings_alt",
    ),
    # ==========================
    # 🏢 EMISOR Y CUENTAS BANCARIAS
    # ==========================
    path("server/issuer/", views.issuer_settings, name="server_issuer_settings"),
    path(
        "server/emisor/",
        views.issuer_settings,
        name="server_issuer_settings_alt",
    ),
    path(
        "server/issuer/banks/new/",
        views.bank_account_create,
        name="server_bank_account_create",
    ),
    path(
        "server/issuer/banks/<int:account_id>/edit/",
        views.bank_account_edit,
        name="server_bank_account_edit",
    ),
    path(
        "server/issuer/banks/<int:account_id>/delete/",
        views.bank_account_delete,
        name="server_bank_account_delete",
    ),
    # ==========================
    # 🧾 FACTURAS DE SERVICIO
    # ==========================
    path("server/invoices/", views.invoice_list, name="server_invoice_list"),
    path(
        "server/invoices/generate/",
        views.invoice_generate,
        name="server_invoice_generate",
    ),
    path(
        "server/invoices/<int:invoice_number>/",
        views.invoice_detail,
        name="server_invoice_detail",
    ),
    path(
        "server/invoices/<int:invoice_number>/pdf/",
        views.invoice_pdf,
        name="server_invoice_pdf",
    ),
    path(
        "server/invoices/<int:invoice_number>/preview/",
        views.invoice_preview,
        name="server_invoice_preview",
    ),
    path(
        "server/invoices/<int:invoice_number>/pay/",
        views.invoice_pay,
        name="server_invoice_pay",
    ),
    path(
        "server/invoices/<int:invoice_number>/void/",
        views.invoice_void,
        name="server_invoice_void",
    ),
    path(
        "server/invoices/<int:invoice_number>/delete/",
        views.invoice_delete,
        name="server_invoice_delete",
    ),
    # ==========================
    # 🔌 API JSON
    # ==========================
    path("api/server/invoices/", views.api_invoices, name="api_server_invoices"),
]
