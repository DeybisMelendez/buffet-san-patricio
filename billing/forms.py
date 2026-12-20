"""Formularios del panel de administración del servidor."""

from django import forms

from .models import BankAccount, BusinessProfile, IssuerProfile


class BusinessProfileForm(forms.ModelForm):
    """Formulario de la información del negocio que usa el sistema."""

    class Meta:
        model = BusinessProfile
        fields = [
            "name",
            "logo",
            "ruc",
            "address",
            "phone",
            "email",
            "slogan",
            "exchange_rate",
            "purchase_require_cost",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "ruc": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "slogan": forms.TextInput(attrs={"class": "form-control"}),
            "logo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "exchange_rate": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.0001", "min": "0"}
            ),
            "purchase_require_cost": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
        }


class IssuerProfileForm(forms.ModelForm):
    """Formulario de los datos del emisor, del cliente y del cobro mensual."""

    class Meta:
        model = IssuerProfile
        fields = [
            "name",
            "logo",
            "ruc",
            "address",
            "phone",
            "email",
            "slogan",
            "currency_code",
            "invoice_prefix",
            "payment_days",
            "notice_days",
            "default_notes",
            "client_name",
            "client_contact_name",
            "client_ruc",
            "client_address",
            "client_phone",
            "client_email",
            "system_name",
            "service_description",
            "monthly_amount",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "ruc": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "slogan": forms.TextInput(attrs={"class": "form-control"}),
            "currency_code": forms.TextInput(attrs={"class": "form-control"}),
            "invoice_prefix": forms.TextInput(attrs={"class": "form-control"}),
            "payment_days": forms.NumberInput(
                attrs={"class": "form-control", "min": 1}
            ),
            "notice_days": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "default_notes": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "client_name": forms.TextInput(attrs={"class": "form-control"}),
            "client_contact_name": forms.TextInput(attrs={"class": "form-control"}),
            "client_ruc": forms.TextInput(attrs={"class": "form-control"}),
            "client_address": forms.Textarea(
                attrs={"class": "form-control", "rows": 2}
            ),
            "client_phone": forms.TextInput(attrs={"class": "form-control"}),
            "client_email": forms.EmailInput(attrs={"class": "form-control"}),
            "system_name": forms.TextInput(attrs={"class": "form-control"}),
            "service_description": forms.TextInput(attrs={"class": "form-control"}),
            "monthly_amount": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "logo": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }


class BankAccountForm(forms.ModelForm):
    """Formulario de una cuenta bancaria del emisor."""

    class Meta:
        model = BankAccount
        fields = [
            "bank_name",
            "account_holder",
            "account_number",
            "account_type",
            "notes",
            "sort_order",
            "is_active",
        ]
        widgets = {
            "bank_name": forms.TextInput(attrs={"class": "form-control"}),
            "account_holder": forms.TextInput(attrs={"class": "form-control"}),
            "account_number": forms.TextInput(attrs={"class": "form-control"}),
            "account_type": forms.Select(attrs={"class": "form-select"}),
            "notes": forms.TextInput(attrs={"class": "form-control"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class InvoicePaymentForm(forms.Form):
    """Formulario para marcar una factura como pagada."""

    notes = forms.CharField(
        required=False,
        label="Notas",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class InvoiceVoidForm(forms.Form):
    """Formulario para anular una factura."""

    reason = forms.CharField(
        required=True,
        label="Motivo de la anulación",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
