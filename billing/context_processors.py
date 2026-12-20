"""
Context processors del panel de facturación del servidor.

Permiten recordar a todos los usuarios autenticados que existe una factura de
servicio por vencer o vencida. El aviso es puramente informativo: nunca bloquea
el uso del sistema.
"""

from decimal import Decimal

from django.utils import timezone

from .models import BillingInvoice, IssuerProfile


def billing_notices(request):
    """Provee las facturas de servicio que requieren recordatorio de pago."""
    if not request.user.is_authenticated:
        return {
            "billing_notices": [],
            "billing_notice_total": 0,
            "billing_currency_code": "NIO",
        }

    try:
        issuer = IssuerProfile.get_solo()
        today = timezone.localdate()
        invoices = list(
            BillingInvoice.pending_payment_notices(today=today, issuer=issuer)
        )
    except Exception:
        return {
            "billing_notices": [],
            "billing_notice_total": 0,
            "billing_currency_code": "NIO",
        }

    notices = []
    for invoice in invoices:
        state = invoice.get_notice_state(issuer=issuer, today=today)
        if state:
            invoice.notice_state_display = state
            invoice.display_number_display = invoice.get_display_number(issuer)
            notices.append(invoice)
    total = sum((invoice.balance_due for invoice in notices), Decimal("0"))

    return {
        "billing_notices": notices,
        "billing_notice_total": total,
        "billing_currency_code": issuer.currency_code,
    }
