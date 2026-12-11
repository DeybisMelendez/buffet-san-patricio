from django.contrib import admin

from .models import (
    BankAccount,
    BillingInvoice,
    BillingInvoiceItem,
    BusinessProfile,
    IssuerProfile,
)


@admin.register(BusinessProfile)
class BusinessProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "ruc", "phone", "updated_at")


@admin.register(IssuerProfile)
class IssuerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "ruc",
        "currency_code",
        "client_name",
        "monthly_amount",
        "updated_at",
    )


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("bank_name", "account_holder", "account_number", "is_active")
    list_editable = ("is_active",)


class BillingInvoiceItemInline(admin.TabularInline):
    model = BillingInvoiceItem
    extra = 1


@admin.register(BillingInvoice)
class BillingInvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "issue_date", "due_date", "total", "status")
    list_filter = ("status",)
    inlines = [BillingInvoiceItemInline]
