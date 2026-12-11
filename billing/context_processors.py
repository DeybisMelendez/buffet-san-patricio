"""
Context processors del panel de facturación del servidor.

Permiten recordar a todos los usuarios autenticados que existe una factura de
servicio por vencer o vencida. El aviso es puramente informativo: nunca bloquea
el uso del sistema.
"""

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
        invoices = list(BillingInvoice.pending_payment_notices())
    except Exception:
        return {
            "billing_notices": [],
            "billing_notice_total": 0,
            "billing_currency_code": "NIO",
        }

    notices = [invoice for invoice in invoices if invoice.notice_state]
    total = sum((invoice.balance_due for invoice in notices), 0)

    return {
        "billing_notices": notices,
        "billing_notice_total": total,
        "billing_currency_code": issuer.currency_code,
    }
