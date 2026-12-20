"""
Utilidades para gestión de usuarios, roles y permisos.
"""

from users.permissions import (
    GROUP_ADMINISTRADOR,
    GROUP_CAJERO,
    GROUP_COCINERO,
    GROUP_SERVICIO,
    GROUP_SUPERVISOR,
)

# ==========================
# 🔍 VERIFICACIÓN DE GRUPOS
# ==========================


def get_user_group_names(user):
    """Devuelve los nombres de los grupos del usuario cacheados en la instancia."""
    names = getattr(user, "_group_names_cache", None)
    if names is None:
        names = tuple(user.groups.values_list("name", flat=True))
        user._group_names_cache = names
    return names


def is_servicio(user):
    """Verifica si el usuario pertenece al grupo Servicio."""
    if user.is_superuser:
        return True
    return GROUP_SERVICIO in get_user_group_names(user)


def is_supervisor(user):
    """Verifica si el usuario pertenece al grupo Supervisor."""
    if user.is_superuser:
        return True
    return GROUP_SUPERVISOR in get_user_group_names(user)


def is_administrador(user):
    """Verifica si el usuario pertenece al grupo Administrador."""
    if user.is_superuser or user.is_staff:
        return True
    return GROUP_ADMINISTRADOR in get_user_group_names(user)


def is_cocinero(user):
    """Verifica si el usuario pertenece al grupo Cocinero."""
    if user.is_superuser:
        return True
    return GROUP_COCINERO in get_user_group_names(user)


def is_cajero(user):
    """Verifica si el usuario pertenece al grupo Cajero."""
    if user.is_superuser:
        return True
    return GROUP_CAJERO in get_user_group_names(user)


# Funciones de compatibilidad (mantener para vistas existentes)
def is_mesero(user):
    """Compatibilidad: alias de is_servicio."""
    return is_servicio(user)


def is_encargado(user):
    """Compatibilidad: alias de is_supervisor, is_administrador o is_cajero."""
    if user.is_superuser:
        return True
    groups = get_user_group_names(user)
    return any(
        name in groups
        for name in (GROUP_SUPERVISOR, GROUP_ADMINISTRADOR, GROUP_CAJERO)
    )


def is_admin(user):
    """Compatibilidad: alias de is_administrador."""
    return is_administrador(user)


# ==========================
# 🛡️ VERIFICACIÓN DE PERMISOS
# ==========================


def has_valid_role(user):
    """
    Verifica si el usuario tiene un rol válido (cualquiera de los grupos definidos)
    o es superusuario.
    """
    if user.is_superuser:
        return True
    valid_groups = (
        GROUP_SERVICIO,
        GROUP_SUPERVISOR,
        GROUP_ADMINISTRADOR,
        GROUP_COCINERO,
        GROUP_CAJERO,
    )
    groups = get_user_group_names(user)
    return any(name in groups for name in valid_groups)


def user_can_view_orders(user):
    """Verifica si el usuario puede ver órdenes."""
    return user.has_perm("orders.view_order")


def user_can_create_orders(user):
    """Verifica si el usuario puede crear órdenes."""
    return user.has_perm("orders.add_order")


def user_can_mark_paid(user):
    """Verifica si el usuario puede marcar órdenes como pagadas."""
    return user.has_perm("orders.change_order")


def user_can_manage_inventory(user):
    """Verifica si el usuario puede gestionar inventario."""
    return user.has_perm("orders.change_ingredient")


def user_can_manage_products(user):
    """Verifica si el usuario puede gestionar productos."""
    return user.has_perm("orders.change_product")


def user_can_manage_users(user):
    """Verifica si el usuario puede gestionar usuarios."""
    return user.has_perm("auth.change_user")


def user_can_manage_menu(user):
    """Verifica si el usuario puede gestionar el menú (productos, categorías, áreas)."""
    return (
        user.has_perm("orders.change_product")
        or user.has_perm("orders.change_productcategory")
        or user.has_perm("orders.change_dispatcharea")
    )


def user_can_view_inventory(user):
    """Verifica si el usuario puede ver inventario."""
    return user.has_perm("orders.view_ingredient") or user.has_perm(
        "orders.view_ingredientmovement"
    )


def user_can_add_inventory_movement(user):
    """Verifica si el usuario puede registrar movimientos de inventario."""
    return user.has_perm("orders.add_ingredientmovement")


def user_can_manage_inventory_full(user):
    """Verifica si el usuario puede gestionar inventario completamente."""
    return user.has_perm("orders.change_ingredient")


def user_can_view_reports(user):
    """Verifica si el usuario puede ver reportes."""
    return user.has_perm("orders.view_order") or user.has_perm("orders.view_product")


def user_can_use_food_converter(user):
    """Verifica si el usuario puede usar el conversor de alimentos."""
    return user.has_perm("orders.view_foodrecipe")


def user_can_manage_food_recipes(user):
    """Verifica si el usuario puede gestionar recetas de conversión."""
    return user.has_perm("orders.change_foodrecipe")


def user_can_view_sales_report(user):
    """Verifica si el usuario puede ver reporte de ventas por producto."""
    return user.has_perm("orders.view_invoice")


def user_can_view_menu(user):
    """Verifica si el usuario puede ver el menú (productos, categorías, áreas)."""
    return (
        user.has_perm("orders.view_product")
        or user.has_perm("orders.view_productcategory")
        or user.has_perm("orders.view_dispatcharea")
    )


def user_can_manage_tables(user):
    """Verifica si el usuario puede crear o modificar mesas."""
    return user.has_perm("orders.change_table") or user.has_perm("orders.add_table")


def user_can_invoice(user):
    """Verifica si el usuario puede facturar."""
    return user.has_perm("orders.add_invoice") or user.has_perm("orders.change_order")


def user_can_view_invoices(user):
    """Verifica si el usuario puede ver facturas."""
    return user.has_perm("orders.view_invoice")


def user_can_manage_cash_register(user):
    """Verifica si el usuario puede gestionar arqueo de caja."""
    return user.has_perm("orders.change_cashregister") or user.has_perm(
        "orders.add_cashregister"
    )


def user_can_cashier(user):
    """Verifica si el usuario tiene rol de cajero (puede procesar cobros)."""
    return user.has_perm("orders.add_invoice")


# ==========================
# 🏗️ CREACIÓN DE GRUPOS (para migraciones o setup)
# ==========================


def create_default_groups():
    """Crea los grupos predeterminados si no existen (usar desde migración)."""
    from users.permissions import create_groups_with_permissions

    create_groups_with_permissions()
