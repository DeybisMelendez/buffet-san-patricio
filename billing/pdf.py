"""
Generación del PDF de facturación de servicio.

Se replica el layout de la factura de referencia (cabecera con logotipo,
bloque de condiciones de pago, tabla de artículos y notas con las cuentas
bancarias del emisor).
"""

import base64
import logging

from django.conf import settings
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def get_image_data_uri(image_field):
    """Devuelve el logotipo como data URI base64 para incrustarlo en el PDF."""
    if not image_field:
        return None
    try:
        image = image_field.open("rb")
        content = image.read()
        image.close()
    except (OSError, ValueError):
        return None

    content_type = getattr(image_field.file, "content_type", None) or "image/png"
    encoded = base64.b64encode(content).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def weasyprint_available():
    """Indica si la librería WeasyPrint está instalada en el entorno."""
    try:
        import weasyprint  # noqa: F401
    except Exception:  # pragma: no cover - depende del entorno
        return False
    return True


def render_invoice_pdf(invoice):
    """
    Renderiza la factura de servicio y devuelve el PDF como bytes.

    Lanza RuntimeError si WeasyPrint no está disponible en el entorno.
    """
    if not weasyprint_available():
        raise RuntimeError(
            "WeasyPrint no está instalado. Ejecute 'pip install weasyprint' "
            "para poder generar los PDF de facturación."
        )

    import weasyprint

    from .models import BankAccount, IssuerProfile

    issuer = IssuerProfile.get_solo()
    context = {
        "invoice": invoice,
        "issuer": issuer,
        "items": invoice.items.all(),
        "bank_accounts": BankAccount.objects.filter(is_active=True),
        "logo_data_uri": get_image_data_uri(issuer.logo),
        "currency_code": issuer.currency_code,
    }

    html = render_to_string("billing/pdf/invoice_pdf.html", context)
    document = weasyprint.HTML(string=html, base_url=str(settings.BASE_DIR))
    return document.write_pdf()


def build_pdf_filename(invoice):
    """Construye el nombre del archivo PDF de la factura."""
    return f"Factura-{invoice.display_number}.pdf"
