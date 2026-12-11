"""Filtros de plantilla del panel de administración del servidor."""

from datetime import timedelta
from decimal import Decimal

from django import template

register = template.Library()


@register.filter(name="currency")
def currency(value, code=""):
    """
    Formatea un monto con separador de miles '.' y decimal ','.

    Ejemplo: 2000 -> '2.000,00'
    """
    try:
        amount = Decimal(str(value or 0))
    except (TypeError, ValueError):
        amount = Decimal("0")
    formatted = f"{amount:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
    if code:
        return f"{formatted} {code}"
    return formatted


@register.filter(name="date_long")
def date_long(value):
    """Formatea una fecha como 10/12/2026."""
    if not value:
        return ""
    return value.strftime("%d/%m/%Y")


@register.filter(name="date_short")
def date_short(value):
    """Formatea una fecha como 10/12/26."""
    if not value:
        return ""
    return value.strftime("%d/%m/%y")


@register.filter(name="get_item")
def get_item(value, key):
    """Accede a una clave de un diccionario dentro de una plantilla."""
    if value is None:
        return ""
    try:
        return value.get(key, "")
    except AttributeError:
        return ""


@register.filter(name="notice_start")
def notice_start(value, days):
    """
    Devuelve la fecha en que comienza el aviso previo al vencimiento.

    Es el vencimiento menos los días de aviso, contando el propio día del
    vencimiento como parte de la ventana.
    """
    if not value:
        return ""
    try:
        result = value - timedelta(days=int(days) - 1)
    except (TypeError, ValueError):
        return ""
    return result.strftime("%d/%m/%Y")
