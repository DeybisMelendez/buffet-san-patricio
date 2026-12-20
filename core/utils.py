"""Utilidades comunes para validar parámetros numéricos."""

from decimal import Decimal, InvalidOperation

MAX_PAGE_LIMIT = 200
MAX_DAYS_AGO = 3650


def parse_finite_decimal(value):
    """Convierte un valor a Decimal finito o lanza ValueError."""
    if isinstance(value, str):
        value = value.strip()
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Número inválido.")
    if not amount.is_finite():
        raise ValueError("Número inválido.")
    return amount


def parse_int_in_range(value, default, minimum=None, maximum=None):
    """Convierte un entero y devuelve el valor por defecto si está fuera de rango."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None and number < minimum:
        return default
    if maximum is not None and number > maximum:
        return default
    return number


def parse_days_ago(value):
    """Devuelve un número de días atrás válido o 0."""
    return parse_int_in_range(value, 0, minimum=0, maximum=MAX_DAYS_AGO)


def parse_optional_id(value):
    """Devuelve un ID entero positivo o None si el valor no es válido."""
    if value is None or str(value).strip() == "":
        return None
    number = parse_int_in_range(value, None, minimum=1)
    return number


def parse_pagination(request, default_limit=25, max_limit=MAX_PAGE_LIMIT):
    """Obtiene page y limit válidos desde GET, convirtiendo offset de GridJS."""
    limit = parse_int_in_range(
        request.GET.get("limit"), default_limit, minimum=1, maximum=max_limit
    )
    offset = request.GET.get("offset")
    if offset is not None:
        offset_val = parse_int_in_range(offset, 0, minimum=0)
        page = (offset_val // limit) + 1
    else:
        page = parse_int_in_range(request.GET.get("page"), 1, minimum=1)
    return page, limit
