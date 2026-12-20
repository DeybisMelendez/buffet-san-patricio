"""
Etiquetas de plantilla para verificación de grupos y permisos.
Reemplaza a user_extras.py con un enfoque más correcto.
"""

from django import template

from users.permissions import GROUP_ADMINISTRADOR, GROUP_CAJERO, GROUP_SUPERVISOR
from users.utils import (
    get_user_group_names,
    is_administrador,
    is_cajero,
    is_cocinero,
    is_servicio,
    is_supervisor,
)

register = template.Library()


# ==========================
# 🔍 FILTROS DE GRUPOS
# ==========================


@register.filter(name="is_servicio")
def filter_is_servicio(user):
    """Verifica si el usuario pertenece al grupo Servicio."""
    return is_servicio(user)


@register.filter(name="is_supervisor")
def filter_is_supervisor(user):
    """Verifica si el usuario pertenece al grupo Supervisor."""
    return is_supervisor(user)


@register.filter(name="is_administrador")
def filter_is_administrador(user):
    """Verifica si el usuario pertenece al grupo Administrador."""
    return is_administrador(user)


@register.filter(name="is_cocinero")
def filter_is_cocinero(user):
    """Verifica si el usuario pertenece al grupo Cocinero."""
    return is_cocinero(user)


@register.filter(name="is_cajero")
def filter_is_cajero(user):
    """Verifica si el usuario pertenece al grupo Cajero."""
    return is_cajero(user)


# ==========================
# 🛡️ FILTROS DE PERMISOS COMUNES
# ==========================


@register.filter(name="can_view_orders")
def filter_can_view_orders(user):
    """Verifica si el usuario puede ver órdenes."""
    return user.has_perm("orders.view_order")


@register.filter(name="can_create_orders")
def filter_can_create_orders(user):
    """Verifica si el usuario puede crear órdenes."""
    return user.has_perm("orders.add_order")


@register.filter(name="can_mark_paid")
def filter_can_mark_paid(user):
    """Verifica si el usuario puede marcar órdenes como pagadas."""
    return user.has_perm("orders.change_order")


@register.filter(name="can_cashier")
def filter_can_cashier(user):
    """Verifica si el usuario tiene rol de cajero (puede procesar cobros)."""
    return user.has_perm("orders.add_invoice")


@register.filter(name="can_manage_inventory")
def filter_can_manage_inventory(user):
    """Verifica si el usuario puede gestionar inventario."""
    return user.has_perm("orders.change_ingredient")


@register.filter(name="can_manage_products")
def filter_can_manage_products(user):
    """Verifica si el usuario puede gestionar productos."""
    return user.has_perm("orders.change_product")


@register.filter(name="can_manage_users")
def filter_can_manage_users(user):
    """Verifica si el usuario puede gestionar usuarios."""
    return user.has_perm("auth.change_user")


# ==========================
# 📋 FILTROS DE PERMISOS ESPECÍFICOS PARA NAVEGACIÓN
# ==========================


@register.filter(name="can_manage_menu")
def filter_can_manage_menu(user):
    """
    Verifica si el usuario puede gestionar el menú
    (productos, categorías, áreas de despacho).
    """
    return (
        user.has_perm("orders.change_product")
        or user.has_perm("orders.change_productcategory")
        or user.has_perm("orders.change_dispatcharea")
    )


@register.filter(name="can_view_inventory")
def filter_can_view_inventory(user):
    """Verifica si el usuario puede ver inventario."""
    return user.has_perm("orders.view_ingredient") or user.has_perm(
        "orders.view_ingredientmovement"
    )


@register.filter(name="can_add_inventory_movement")
def filter_can_add_inventory_movement(user):
    """Verifica si el usuario puede registrar movimientos de inventario."""
    return user.has_perm("orders.add_ingredientmovement")


@register.filter(name="can_manage_inventory_full")
def filter_can_manage_inventory_full(user):
    """Verifica si el usuario puede gestionar inventario (cambiar ingredientes)."""
    return user.has_perm("orders.change_ingredient")


@register.filter(name="can_view_reports")
def filter_can_view_reports(user):
    """
    Verifica si el usuario puede ver reportes.
    Asume que si puede ver órdenes o productos, puede ver reportes.
    """
    return user.has_perm("orders.view_order") or user.has_perm("orders.view_product")


@register.filter(name="can_view_sales_report")
def filter_can_view_sales_report(user):
    """Verifica si el usuario puede ver reporte de ventas por producto."""
    if user.is_superuser:
        return True
    allowed_groups = (GROUP_SUPERVISOR, GROUP_ADMINISTRADOR, GROUP_CAJERO)
    groups = get_user_group_names(user)
    return any(name in groups for name in allowed_groups)


@register.filter(name="can_view_order_history")
def filter_can_view_order_history(user):
    """Verifica si el usuario puede ver historial de comandas."""
    return user.has_perm("orders.view_order")


@register.filter(name="can_view_invoices")
def filter_can_view_invoices(user):
    """Verifica si el usuario puede ver facturas."""
    return user.has_perm("orders.view_invoice") or user.is_superuser


@register.filter(name="can_view_products")
def filter_can_view_products(user):
    """Verifica si el usuario puede ver productos."""
    return user.has_perm("orders.view_product")


@register.filter(name="can_view_ingredients")
def filter_can_view_ingredients(user):
    """Verifica si el usuario puede ver ingredientes."""
    return user.has_perm("orders.view_ingredient")


@register.filter(name="can_use_food_converter")
def filter_can_use_food_converter(user):
    """Verifica si el usuario puede usar el conversor de alimentos."""
    from users.utils import user_can_use_food_converter

    return user_can_use_food_converter(user)


# ==========================
# 📋 FILTROS DE GRUPOS (compatibilidad)
# ==========================


@register.filter(name="has_group")
def filter_has_group(user, group_name):
    """Verifica si el usuario pertenece a un grupo específico."""
    return group_name in get_user_group_names(user)


@register.filter(name="get_group")
def filter_get_group(user):
    """
    Devuelve el nombre del primer grupo al que pertenece el usuario.
    Si no pertenece a ninguno, devuelve None.
    """
    groups = get_user_group_names(user)
    return groups[0] if groups else None


@register.filter(name="get_item")
def filter_get_item(dictionary, key):
    """
    Obtiene un elemento de un diccionario por su clave.
    Uso: {{ dict|get_item:key }}
    """
    if dictionary is None:
        return {}
    return dictionary.get(key, {})


@register.filter(name="starts_with")
def filter_starts_with(path, prefixes):
    """
    Devuelve True si el path empieza con alguna de las rutas indicadas
    (separadas por comas). Se usa para marcar la sección activa del navbar.
    """
    return any(
        str(path).startswith(prefix.strip())
        for prefix in str(prefixes).split(",")
        if prefix.strip()
    )
