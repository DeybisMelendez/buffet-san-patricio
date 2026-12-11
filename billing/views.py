"""
Vistas del panel de administración del servidor.

Todo el módulo está restringido a superusuarios mediante el decorador
`superuser_required`.
"""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    BankAccountForm,
    BusinessProfileForm,
    InvoicePaymentForm,
    InvoiceVoidForm,
    IssuerProfileForm,
)
from .models import (
    BankAccount,
    BillingInvoice,
    BillingInvoiceItem,
    BusinessProfile,
    IssuerProfile,
)
from .pdf import build_pdf_filename, render_invoice_pdf, weasyprint_available


def superuser_required(user):
    """Verifica si el usuario es superusuario."""
    return user.is_superuser


def _get_invoice(request, invoice_number):
    """
    Obtiene una factura por su número visible.

    Si no existe, registra un mensaje y redirige al listado en lugar de
    mostrar un 404 con detalle técnico.
    """
    invoice = BillingInvoice.get_by_number(invoice_number)
    if invoice is None:
        messages.error(
            request,
            f" ⚠️ La factura #{invoice_number} no existe o fue eliminada.",
        )
        return None, redirect("server_invoice_list")
    return invoice, None


def _parse_date(value):
    """Convierte un texto ISO a fecha, devolviendo None si no es válida."""
    if not value:
        return None
    try:
        return timezone.datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


# ==========================
# 📊 PANEL PRINCIPAL
# ==========================


@login_required
@user_passes_test(superuser_required)
def dashboard(request):
    """Resumen del panel de administración del servidor."""
    invoices = BillingInvoice.objects.all()
    pending = invoices.filter(status="PENDIENTE")
    paid = invoices.filter(status="PAGADA")
    voided = invoices.filter(status="ANULADA")

    issuer = IssuerProfile.get_solo()
    today = timezone.localdate()
    notice_deadline = today + timedelta(days=issuer.notice_days)
    due_soon_count = (
        pending.filter(due_date__gte=today)
        .filter(
            Q(period_start__isnull=False, period_start__lte=notice_deadline)
            | Q(period_start__isnull=True, due_date__lte=notice_deadline)
        )
        .count()
    )

    context = {
        "business_profile": BusinessProfile.get_solo(),
        "issuer_profile": issuer,
        "total_pending": pending.aggregate(total=Sum("total"))["total"] or 0,
        "total_paid": paid.aggregate(total=Sum("total"))["total"] or 0,
        "total_voided": voided.aggregate(total=Sum("total"))["total"] or 0,
        "pending_count": pending.count(),
        "overdue_count": pending.filter(due_date__lt=today).count(),
        "due_soon_count": due_soon_count,
        "recent_invoices": invoices.order_by("-number")[:8],
        "pdf_available": weasyprint_available(),
    }
    return render(request, "billing/dashboard.html", context)


# ==========================
# 🏪 NEGOCIO (POS)
# ==========================


@login_required
@user_passes_test(superuser_required)
def business_settings(request):
    """Configura la información del negocio que opera el sistema."""
    profile = BusinessProfile.get_solo()

    if request.method == "POST":
        form = BusinessProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, " ✅ Información del negocio actualizada.")
            return redirect("server_business_settings")
    else:
        form = BusinessProfileForm(instance=profile)

    return render(
        request,
        "billing/business_settings.html",
        {"form": form, "profile": profile},
    )


# ==========================
# 🏢 EMISOR Y CUENTAS BANCARIAS
# ==========================


@login_required
@user_passes_test(superuser_required)
def issuer_settings(request):
    """Configura los datos del emisor de las facturas de servicio."""
    issuer = IssuerProfile.get_solo()

    if request.method == "POST":
        form = IssuerProfileForm(request.POST, request.FILES, instance=issuer)
        if form.is_valid():
            form.save()
            messages.success(request, " ✅ Datos del emisor actualizados.")
            return redirect("server_issuer_settings")
    else:
        form = IssuerProfileForm(instance=issuer)

    accounts = BankAccount.objects.all()

    return render(
        request,
        "billing/issuer_settings.html",
        {"form": form, "issuer": issuer, "accounts": accounts},
    )


@login_required
@user_passes_test(superuser_required)
def bank_account_create(request):
    """Crea una cuenta bancaria del emisor."""
    if request.method == "POST":
        form = BankAccountForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, " ✅ Cuenta bancaria agregada.")
            return redirect("server_issuer_settings")
    else:
        form = BankAccountForm()

    return render(
        request,
        "billing/bank_account_form.html",
        {"form": form, "account": None},
    )


@login_required
@user_passes_test(superuser_required)
def bank_account_edit(request, account_id):
    """Edita una cuenta bancaria del emisor."""
    account = get_object_or_404(BankAccount, id=account_id)

    if request.method == "POST":
        form = BankAccountForm(request.POST, instance=account)
        if form.is_valid():
            form.save()
            messages.success(request, " ✅ Cuenta bancaria actualizada.")
            return redirect("server_issuer_settings")
    else:
        form = BankAccountForm(instance=account)

    return render(
        request,
        "billing/bank_account_form.html",
        {"form": form, "account": account},
    )


@login_required
@user_passes_test(superuser_required)
def bank_account_delete(request, account_id):
    """Elimina una cuenta bancaria del emisor."""
    account = get_object_or_404(BankAccount, id=account_id)

    if request.method == "POST":
        account.delete()
        messages.success(request, " ✅ Cuenta bancaria eliminada.")
        return redirect("server_issuer_settings")

    return render(
        request,
        "billing/bank_account_confirm_delete.html",
        {"account": account},
    )


# ==========================
# 🧾 FACTURAS DE SERVICIO
# ==========================


@login_required
@user_passes_test(superuser_required)
def invoice_list(request):
    """Listado de facturas de servicio."""
    context = {
        "status": request.GET.get("status", ""),
        "issuer": IssuerProfile.get_solo(),
    }
    return render(request, "billing/invoice_list.html", context)


@login_required
@user_passes_test(superuser_required)
def api_invoices(request):
    """API JSON: lista de facturas de servicio con paginación y filtros."""
    invoices = BillingInvoice.objects.all()

    status = request.GET.get("status", "").strip()
    if status:
        invoices = invoices.filter(status=status)

    search = request.GET.get("search", "").strip()
    if search:
        invoices = invoices.filter(
            Q(number__icontains=search) | Q(notes__icontains=search)
        )

    sort = request.GET.get("sort", "").strip()
    sort_field_map = {
        "number": "number",
        "issue_date": "issue_date",
        "due_date": "due_date",
        "total": "total",
        "status": "status",
    }
    sort_field = None
    if sort:
        try:
            field, direction = sort.split(",")
        except ValueError:
            field = None
        if field in sort_field_map:
            sort_field = sort_field_map[field]
            if direction == "desc":
                sort_field = f"-{sort_field}"
    invoices = invoices.order_by(sort_field or "-number")

    try:
        page = int(request.GET.get("page", 1))
        limit = int(request.GET.get("limit", 25))
    except ValueError:
        page = 1
        limit = 25

    total = invoices.count()

    if limit == 0:
        items = list(invoices.all())
    else:
        start = (page - 1) * limit
        end = start + limit
        items = list(invoices[start:end])

    data = [
        {
            "id": item.id,
            "invoice_number": item.number,
            "number": item.display_number,
            "issue_date": item.issue_date.strftime("%d/%m/%Y"),
            "due_date": item.due_date.strftime("%d/%m/%Y"),
            "total": float(item.total),
            "status": item.status,
            "period_start": (
                item.period_start.strftime("%d/%m/%Y") if item.period_start else ""
            ),
            "period_end": (
                item.period_end.strftime("%d/%m/%y") if item.period_end else ""
            ),
        }
        for item in items
    ]

    return JsonResponse({"count": total, "results": data})


@login_required
@user_passes_test(superuser_required)
def invoice_detail(request, invoice_number):
    """Detalle de una factura de servicio."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    return render(
        request,
        "billing/invoice_detail.html",
        {
            "invoice": invoice,
            "items": invoice.items.all(),
            "issuer": IssuerProfile.get_solo(),
        },
    )


@login_required
@user_passes_test(superuser_required)
def invoice_pdf(request, invoice_number):
    """Descarga la factura de servicio en formato PDF."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    try:
        pdf_bytes = render_invoice_pdf(invoice)
    except RuntimeError as error:
        messages.error(request, f" ⚠️ {error}")
        return redirect("server_invoice_detail", invoice_number=invoice.number)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{build_pdf_filename(invoice)}"'
    )
    return response


@login_required
@user_passes_test(superuser_required)
def invoice_preview(request, invoice_number):
    """Vista imprimible de la factura de servicio (replica del PDF)."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    issuer = IssuerProfile.get_solo()

    from .pdf import get_image_data_uri

    return render(
        request,
        "billing/invoice_preview.html",
        {
            "invoice": invoice,
            "items": invoice.items.all(),
            "issuer": issuer,
            "bank_accounts": BankAccount.objects.filter(is_active=True),
            "logo_data_uri": get_image_data_uri(issuer.logo),
            "currency_code": issuer.currency_code,
        },
    )


@login_required
@user_passes_test(superuser_required)
def invoice_pay(request, invoice_number):
    """Marca una factura de servicio como pagada."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    if invoice.status == "ANULADA":
        messages.error(
            request, " ⚠️ Una factura anulada no se puede marcar como pagada."
        )
        return redirect("server_invoice_detail", invoice_number=invoice.number)

    if request.method == "POST":
        form = InvoicePaymentForm(request.POST)
        if form.is_valid():
            invoice.mark_paid(user=request.user, notes=form.cleaned_data["notes"])
            messages.success(
                request, f" ✅ Factura #{invoice.display_number} marcada como pagada."
            )
            return redirect("server_invoice_detail", invoice_number=invoice.number)
    else:
        form = InvoicePaymentForm()

    return render(
        request,
        "billing/invoice_pay.html",
        {"invoice": invoice, "form": form, "issuer": IssuerProfile.get_solo()},
    )


@login_required
@user_passes_test(superuser_required)
def invoice_void(request, invoice_number):
    """Anula una factura de servicio."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    if invoice.status == "PAGADA":
        messages.error(request, " ⚠️ Una factura pagada no se puede anular.")
        return redirect("server_invoice_detail", invoice_number=invoice.number)

    if request.method == "POST":
        form = InvoiceVoidForm(request.POST)
        if form.is_valid():
            invoice.void(user=request.user, reason=form.cleaned_data["reason"])
            messages.success(request, f" ✅ Factura #{invoice.display_number} anulada.")
            return redirect("server_invoice_detail", invoice_number=invoice.number)
    else:
        form = InvoiceVoidForm()

    return render(
        request,
        "billing/invoice_void.html",
        {"invoice": invoice, "form": form, "issuer": IssuerProfile.get_solo()},
    )


@login_required
@user_passes_test(superuser_required)
def invoice_delete(request, invoice_number):
    """Elimina una factura de servicio pendiente."""
    invoice, error_response = _get_invoice(request, invoice_number)
    if error_response:
        return error_response

    if invoice.status != "PENDIENTE":
        messages.error(request, " ⚠️ Solo se pueden eliminar facturas pendientes.")
        return redirect("server_invoice_detail", invoice_number=invoice.number)

    if request.method == "POST":
        invoice.delete()
        messages.success(request, " ✅ Factura eliminada.")
        return redirect("server_invoice_list")

    return render(
        request,
        "billing/invoice_confirm_delete.html",
        {"invoice": invoice, "issuer": IssuerProfile.get_solo()},
    )


# ==========================
# 🔄 GENERACIÓN MENSUAL
# ==========================


@login_required
@user_passes_test(superuser_required)
def invoice_generate(request):
    """Genera la factura mensual del siguiente periodo."""
    issuer = IssuerProfile.get_solo()
    reference_date = timezone.localdate()
    period_start, period_end = issuer.next_period(reference_date)

    if not issuer.client_name:
        messages.error(
            request,
            " ⚠️ Configure el cliente antes de generar la factura mensual.",
        )
        return redirect("server_issuer_settings")

    if request.method == "POST":
        with transaction.atomic():
            existing = issuer.find_existing_period_invoice(period_start, period_end)
            if existing:
                messages.warning(
                    request,
                    f" ⚠️ Ya existe la factura #{existing.display_number} "
                    f"para el periodo seleccionado.",
                )
                return redirect("server_invoice_list")

            invoice = BillingInvoice.objects.create(
                issue_date=reference_date,
                due_date=period_end,
                period_start=period_start,
                period_end=period_end,
                created_by=request.user,
                notes=issuer.default_notes,
            )
            BillingInvoiceItem.objects.create(
                invoice=invoice,
                description=issuer.get_service_line(period_start, period_end),
                quantity=1,
                rate=issuer.monthly_amount,
            )
            invoice.recalculate_totals()
            invoice.save()
        messages.success(
            request, f" ✅ Factura mensual #{invoice.display_number} generada."
        )
        return redirect("server_invoice_list")

    return render(
        request,
        "billing/invoice_generate.html",
        {
            "issuer": issuer,
            "period_start": period_start,
            "period_end": period_end,
            "existing_invoice": issuer.find_existing_period_invoice(
                period_start, period_end
            ),
        },
    )
