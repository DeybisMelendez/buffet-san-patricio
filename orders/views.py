import csv
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.forms import modelformset_factory
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from billing.models import BusinessProfile
from core.utils import (
    parse_days_ago,
    parse_finite_decimal,
    parse_optional_id,
    parse_pagination,
)
from users.utils import (
    has_valid_role,
    user_can_add_inventory_movement,
    user_can_cashier,
    user_can_invoice,
    user_can_manage_cash_register,
    user_can_manage_food_recipes,
    user_can_manage_inventory_full,
    user_can_manage_menu,
    user_can_manage_tables,
    user_can_mark_paid,
    user_can_use_food_converter,
    user_can_view_inventory,
    user_can_view_invoices,
    user_can_view_menu,
    user_can_view_reports,
    user_can_view_sales_report,
)

from .forms import ProductIngredientForm, TableForm
from .models import (
    CashRegister,
    DailyReport,
    DailyReportBalance,
    DailyReportEntry,
    DispatchArea,
    FoodRecipe,
    FoodRecipeItem,
    Ingredient,
    IngredientMovement,
    Invoice,
    InvoiceItem,
    Order,
    OrderItem,
    Product,
    ProductCategory,
    ProductIngredient,
    Purchase,
    PurchaseItem,
    RecipeExecutionReport,
    Supplier,
    Table,
    Warehouse,
)

# ==========================
# 🔐 UTILIDADES Y PERMISOS
# ==========================


def get_local_day_range(target_date):
    """Devuelve el inicio y fin del día en la zona horaria local."""
    start = timezone.make_aware(datetime.combine(target_date, time.min))
    end = timezone.make_aware(datetime.combine(target_date, time.max))
    return start, end


def parse_date_range(request):
    """Obtiene el rango de fechas desde GET o usa el día actual."""
    date_format = "%Y-%m-%dT%H:%M"
    start_str = request.GET.get("start")
    end_str = request.GET.get("end")

    today = timezone.localdate()
    start, end = get_local_day_range(today)

    if start_str and end_str:
        try:
            start = timezone.make_aware(datetime.strptime(start_str, date_format))
            end = timezone.make_aware(datetime.strptime(end_str, date_format))
        except ValueError:
            pass
    return start, end


# ==========================
# 🪑 MESAS Y COMANDAS
# ==========================


@login_required
@user_passes_test(has_valid_role)
def table_list(request):
    """Muestra todas las mesas y su total pendiente."""
    tables = Table.objects.all().order_by("name")

    totals = (
        Order.objects.filter(is_paid=False)
        .values("table_id")
        .annotate(total=Sum(F("orderitem__quantity") * F("orderitem__product__price")))
    )
    totals_by_table = {row["table_id"]: row["total"] or 0 for row in totals}
    table_data = [
        {"table": table, "total_due": totals_by_table.get(table.id, 0)}
        for table in tables
    ]

    # Estado de la caja: solo se muestra el aviso si NO hay un turno abierto
    cash_register_open = CashRegister.get_active() is not None

    return render(
        request,
        "pos/table_list.html",
        {"table_data": table_data, "cash_register_open": cash_register_open},
    )


@login_required
@user_passes_test(has_valid_role)
def table_orders(request, table_id):
    """Lista de comandas activas de una mesa."""
    table = get_object_or_404(Table, id=table_id)
    orders = (
        Order.objects.filter(table=table, is_paid=False)
        .prefetch_related("orderitem_set__product")
        .order_by("-created_at")
    )
    return render(request, "pos/table_orders.html", {"table": table, "orders": orders})


# ==========================
# 🍽️ CREACIÓN Y DETALLE DE COMANDAS
# ==========================


@login_required
@user_passes_test(has_valid_role)
def create_order(request, table_id):
    """Crea una nueva comanda para una mesa."""
    table = get_object_or_404(Table, id=table_id)

    # No se puede comandar si no hay una caja abierta
    if not CashRegister.get_active():
        messages.error(
            request,
            " No puedes comandar sin una caja abierta. Abre un turno en 'Caja' antes de comandar.",
        )
        return redirect("table_list")

    products = Product.objects.all().order_by("category__name", "sort_order", "name")
    categories = ProductCategory.objects.all().order_by("name")
    context = {"table": table, "products": products, "categories": categories}

    if request.method == "POST":
        with transaction.atomic():
            order = Order.objects.create(table=table, user=request.user)
            created_items = 0

            for key, value in request.POST.items():
                if not key.startswith("product_"):
                    continue
                product_id = key.split("_", 1)[1]
                if not value.isdigit() or not product_id.isdigit() or int(value) <= 0:
                    continue
                product = Product.objects.filter(id=int(product_id)).first()
                if product is None:
                    continue
                OrderItem.objects.create(
                    order=order, product=product, quantity=int(value)
                )
                created_items += 1

            if not created_items:
                order.delete()

        if created_items:
            messages.success(
                request, f" Comanda #{order.id} creada con {created_items} productos."
            )
            context["order"] = order
            return render(request, "pos/create_order.html", context)

        messages.warning(request, " No se seleccionaron productos.")
        return redirect("create_order", table_id=table.id)

    return render(request, "pos/create_order.html", context)


@login_required
@user_passes_test(has_valid_role)
def order_detail(request, order_id):
    """Muestra el detalle de una comanda."""
    order = get_object_or_404(Order, id=order_id)
    items = order.orderitem_set.select_related("product")

    return render(
        request,
        "pos/order_detail.html",
        {"order": order, "items": items, "total": order.get_total()},
    )


@login_required
@user_passes_test(user_can_mark_paid)
def edit_order(request, order_id):
    """Permite editar una comanda (mesa, usuario)."""
    order = get_object_or_404(Order, id=order_id)
    tables = Table.objects.all().order_by("name")
    users = User.objects.all().order_by("username")

    if request.method == "POST":
        order.table_id = request.POST.get("table") or None
        order.user_id = request.POST.get("user") or None
        order.save()
        messages.success(request, f" Comanda #{order.id} actualizada correctamente.")
        return redirect("order_detail", order_id=order.id)

    return render(
        request,
        "pos/edit_order.html",
        {"order": order, "tables": tables, "users": users},
    )


@login_required
@user_passes_test(has_valid_role)
def print_order(request, order_id):
    """Vista de impresión de comanda."""
    order = get_object_or_404(Order, id=order_id)
    items = order.orderitem_set.select_related("product").all()

    if not items.exists():
        messages.warning(request, f" La comanda #{order.id} no tiene productos.")

    return render(
        request,
        "pos/print_order.html",
        {
            "order": order,
            "items": items,
            "total": order.get_total(),
            # Solo al crear una comanda se vuelve a la lista de mesas al cerrar impresion
            "redirect_to_tables": request.GET.get("from_create") == "1",
        },
    )


# ==========================
# 🕒 HISTORIAL Y REPORTES
# ==========================


@login_required
@user_passes_test(has_valid_role)
def order_history(request):
    """Muestra comandas de un día específico."""
    days_ago = parse_days_ago(request.GET.get("days_ago"))
    target_date = timezone.localdate() - timedelta(days=days_ago)
    start, end = get_local_day_range(target_date)

    orders = (
        Order.objects.filter(created_at__range=(start, end))
        .select_related("table", "user")
        .prefetch_related("orderitem_set__product")
        .order_by("-created_at")
    )

    return render(
        request,
        "orders/order_history.html",
        {
            "orders": orders,
            "target_date": target_date,
            "days_ago": days_ago,
            "prev_days_ago": days_ago + 1,
            "next_days_ago": max(days_ago - 1, 0),
        },
    )


def get_daily_report_data(target_date):
    """Recopila ventas, filas manuales y resumen del reporte diario."""
    start, end = get_local_day_range(target_date)

    # Ventas y cobros comparten la misma base temporal: fecha de pago de la
    # factura, o su fecha de creación en facturas históricas sin payment_date.
    invoices = list(
        Invoice.objects.filter(
            Q(payment_date__range=(start, end))
            | Q(payment_date__isnull=True, created_at__range=(start, end))
        )
        .exclude(payment_type="PENDIENTE")
        .prefetch_related("invoiceitem_set__product")
    )

    summary, total_sales = {}, Decimal("0")
    for invoice in invoices:
        for item in invoice.invoiceitem_set.all():
            name, price = item.product.name, item.unit_price
            subtotal = item.total
            total_sales += subtotal

            summary.setdefault(
                name, {"qty": 0, "price": price, "subtotal": Decimal("0")}
            )
            summary[name]["qty"] += item.quantity
            summary[name]["subtotal"] += subtotal

    report = (
        DailyReport.objects.filter(date=target_date)
        .prefetch_related("entries", "balances")
        .first()
    )
    entries = list(report.entries.all()) if report else []
    balances = list(report.balances.all()) if report else []
    expenses = [e for e in entries if e.entry_type == "EXPENSE"]
    credits = [e for e in entries if e.entry_type == "CREDIT"]
    payments = [e for e in entries if e.entry_type == "PAYMENT"]

    # Agrupa los saldos por ingrediente para mostrar totales y filas de impresión.
    balance_groups = []
    groups_by_ingredient = {}
    for balance in balances:
        group = groups_by_ingredient.get(balance.ingredient)
        if group is None:
            group = {
                "ingredient": balance.ingredient,
                "rows": [],
                "total": Decimal("0"),
            }
            groups_by_ingredient[balance.ingredient] = group
            balance_groups.append(group)
        group["rows"].append(balance)
        group["total"] += balance.quantity

    balance_print_rows = []
    for group in balance_groups:
        for balance in group["rows"]:
            comment = (
                f"{balance.ingredient} - {balance.comment}"
                if balance.comment
                else balance.ingredient
            )
            balance_print_rows.append(
                {"comment": comment, "quantity": balance.quantity, "is_total": False}
            )
        if len(group["rows"]) > 1:
            balance_print_rows.append(
                {
                    "comment": f"Total {group['ingredient']}",
                    "quantity": group["total"],
                    "is_total": True,
                }
            )

    def total_for(rows):
        return sum((row.amount for row in rows), Decimal("0"))

    expenses_total = total_for(expenses)
    credits_total = total_for(credits)
    payments_total = total_for(payments)

    # Efectivo y tarjeta: valor manual guardado o automático de las facturas del día.
    auto_cash_total = sum(
        (inv.total for inv in invoices if inv.payment_type == "EFECTIVO"),
        Decimal("0"),
    )
    auto_card_total = sum(
        (inv.total for inv in invoices if inv.payment_type != "EFECTIVO"),
        Decimal("0"),
    )
    cash_total = (
        report.cash_amount
        if report and report.cash_amount is not None
        else auto_cash_total
    )
    card_total = (
        report.card_amount
        if report and report.card_amount is not None
        else auto_card_total
    )

    deliver_total = total_sales - expenses_total - credits_total - payments_total
    received_total = cash_total + card_total
    difference = received_total - deliver_total

    return {
        "product_summary": summary,
        "total_sales": total_sales,
        "report": report,
        "balances": balances,
        "balance_print_rows": balance_print_rows,
        "expenses": expenses,
        "credits": credits,
        "payments": payments,
        "expenses_total": expenses_total,
        "credits_total": credits_total,
        "payments_total": payments_total,
        "deliver_total": deliver_total,
        "cash_total": cash_total,
        "card_total": card_total,
        "received_total": received_total,
        "difference": difference,
    }


def get_daily_report_context(request, target_date):
    """Contexto común para la pantalla y la impresión del reporte diario."""
    data = get_daily_report_data(target_date)
    concepts = {}
    for entry_type in ("EXPENSE", "CREDIT", "PAYMENT"):
        concepts[entry_type] = list(
            DailyReportEntry.objects.filter(entry_type=entry_type)
            .exclude(concept="")
            .values_list("concept", flat=True)
            .distinct()
            .order_by("concept")
        )
    ingredients = sorted(Ingredient.objects.values_list("name", flat=True))
    comment_suggestions = list(
        DailyReportBalance.objects.exclude(comment="")
        .values_list("comment", flat=True)
        .distinct()
        .order_by("comment")
    )
    return {
        **data,
        "target_date": target_date,
        "employee_name": request.user.get_full_name() or request.user.username,
        "expense_concepts": concepts["EXPENSE"],
        "credit_concepts": concepts["CREDIT"],
        "payment_concepts": concepts["PAYMENT"],
        "ingredients": ingredients,
        "comment_suggestions": comment_suggestions,
        "blank_rows": range(max(0, 14 - len(data["product_summary"]))),
        "balance_blank_rows": range(max(0, 15 - len(data["balance_print_rows"]))),
        "expense_blank_rows": range(max(0, 7 - len(data["expenses"]))),
        "credit_blank_rows": range(max(0, 7 - len(data["credits"]))),
        "payment_blank_rows": range(max(0, 6 - len(data["payments"]))),
    }


def parse_daily_report_entries(post):
    """Valida las filas enviadas para gastos, créditos y pagos."""
    groups = [
        ("EXPENSE", "expense"),
        ("CREDIT", "credit"),
        ("PAYMENT", "payment"),
    ]
    parsed = []
    for entry_type, prefix in groups:
        concepts = post.getlist(f"{prefix}_concept")
        amounts = post.getlist(f"{prefix}_amount")
        for concept, amount_str in zip(concepts, amounts):
            concept = concept.strip()
            amount_str = amount_str.strip()
            if not concept and not amount_str:
                continue
            if not concept:
                raise ValueError("Falta el detalle en una fila.")
            try:
                amount = Decimal(amount_str or "0")
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError(f"Monto inválido en '{concept}'.")
            if not amount.is_finite():
                raise ValueError(f"Monto inválido en '{concept}'.")
            if amount < 0:
                raise ValueError(f"El monto de '{concept}' no puede ser negativo.")
            parsed.append((entry_type, concept, amount))
    return parsed


def parse_daily_report_balances(post, target_date):
    """Valida las filas manuales de ingrediente, comentario y saldo."""
    ingredients = post.getlist("balance_ingredient")
    comments = post.getlist("balance_comment")
    quantities = post.getlist("balance_quantity")
    saved_ingredients = DailyReportBalance.objects.filter(
        report__date=target_date
    ).values_list("ingredient", flat=True)
    valid_ingredients = set(Ingredient.objects.values_list("name", flat=True)) | set(
        saved_ingredients
    )
    parsed = []
    for ingredient, comment, quantity_str in zip(ingredients, comments, quantities):
        ingredient = ingredient.strip()
        comment = comment.strip()
        quantity_str = quantity_str.strip()
        if not ingredient and not comment and not quantity_str:
            continue
        if not ingredient:
            raise ValueError("Falta el ingrediente en una fila de saldo.")
        if ingredient not in valid_ingredients:
            raise ValueError(f"El ingrediente '{ingredient}' no está en el listado.")
        try:
            quantity = Decimal(quantity_str or "0")
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError(f"Cantidad inválida en '{ingredient}'.")
        if not quantity.is_finite():
            raise ValueError(f"Cantidad inválida en '{ingredient}'.")
        if quantity < 0:
            raise ValueError(f"La cantidad de '{ingredient}' no puede ser negativa.")
        parsed.append((ingredient, comment, quantity))
    return parsed


def parse_daily_report_amounts(post):
    """Valida los montos manuales de efectivo y tarjeta del resumen."""
    parsed = {}
    for field in ("cash_amount", "card_amount"):
        raw = post.get(field, "").strip()
        if not raw:
            parsed[field] = None
            continue
        try:
            amount = Decimal(raw)
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("Monto inválido en el resumen del día.")
        if not amount.is_finite():
            raise ValueError("Monto inválido en el resumen del día.")
        if amount < 0:
            raise ValueError("El monto del resumen no puede ser negativo.")
        parsed[field] = amount
    return parsed


@login_required
@user_passes_test(user_can_view_sales_report)
def daily_report(request):
    """Reporte diario de ventas con gastos, créditos y pagos."""
    days_ago = parse_days_ago(request.GET.get("days_ago"))
    target_date = timezone.localdate() - timedelta(days=days_ago)

    if request.method == "POST":
        try:
            entries = parse_daily_report_entries(request.POST)
            amounts = parse_daily_report_amounts(request.POST)
            balances = parse_daily_report_balances(request.POST, target_date)
        except ValueError as exc:
            messages.error(request, f" {exc}")
            return redirect(f"{reverse('daily_report')}?days_ago={days_ago}")

        has_amounts = any(value is not None for value in amounts.values())
        with transaction.atomic():
            report = DailyReport.objects.filter(date=target_date).first()
            if entries or balances or report or has_amounts:
                if not report:
                    report = DailyReport.objects.create(
                        date=target_date, created_by=request.user
                    )
                report.cash_amount = amounts["cash_amount"]
                report.card_amount = amounts["card_amount"]
                report.save(update_fields=["cash_amount", "card_amount", "updated_at"])
                report.entries.all().delete()
                DailyReportEntry.objects.bulk_create(
                    [
                        DailyReportEntry(
                            report=report,
                            entry_type=entry_type,
                            concept=concept,
                            amount=amount,
                        )
                        for entry_type, concept, amount in entries
                    ]
                )
                report.balances.all().delete()
                DailyReportBalance.objects.bulk_create(
                    [
                        DailyReportBalance(
                            report=report,
                            ingredient=ingredient,
                            comment=comment,
                            quantity=quantity,
                        )
                        for ingredient, comment, quantity in balances
                    ]
                )

        messages.success(request, " Reporte del día guardado.")
        return redirect(f"{reverse('daily_report')}?days_ago={days_ago}")

    context = get_daily_report_context(request, target_date)
    context.update(
        {
            "days_ago": days_ago,
            "prev_days_ago": days_ago + 1,
            "next_days_ago": max(days_ago - 1, 0),
        }
    )
    messages.info(
        request,
        f" Ventas del {target_date}: {context['total_sales']:.2f} total.",
    )
    return render(request, "orders/daily_report.html", context)


@login_required
@user_passes_test(user_can_view_sales_report)
def print_daily_report(request):
    """Vista imprimible del reporte diario (carta o rollo de 58mm)."""
    days_ago = parse_days_ago(request.GET.get("days_ago"))
    target_date = timezone.localdate() - timedelta(days=days_ago)
    print_format = request.GET.get("format", "carta")
    if print_format not in ("carta", "58mm"):
        print_format = "carta"

    context = get_daily_report_context(request, target_date)
    context["back_url"] = f"{reverse('daily_report')}?days_ago={days_ago}"
    context["print_format"] = print_format

    if print_format == "58mm":
        context["print_toolbar_alt_url"] = (
            f"{reverse('daily_report_print')}?days_ago={days_ago}&format=carta"
        )
        context["print_toolbar_alt_label"] = "Imprimir Carta"
        context["print_toolbar_alt_icon"] = "description"
        template_name = "orders/print_daily_report_ticket.html"
    else:
        context["print_toolbar_alt_url"] = (
            f"{reverse('daily_report_print')}?days_ago={days_ago}&format=58mm"
        )
        context["print_toolbar_alt_label"] = "Imprimir Móvil 58mm"
        context["print_toolbar_alt_icon"] = "receipt_long"
        template_name = "orders/print_daily_report.html"

    return render(request, template_name, context)


@login_required
@user_passes_test(user_can_view_sales_report)
def daily_report_pdf(request):
    """Genera el PDF carta del reporte diario para compartir o descargar."""
    try:
        import weasyprint
    except ImportError:
        messages.error(
            request,
            " ⚠️ WeasyPrint no está instalado. Ejecute 'pip install weasyprint' "
            "para poder generar el PDF.",
        )
        return redirect("daily_report")

    days_ago = parse_days_ago(request.GET.get("days_ago"))
    target_date = timezone.localdate() - timedelta(days=days_ago)
    context = get_daily_report_context(request, target_date)
    context["pdf_mode"] = True
    html = render_to_string("orders/print_daily_report.html", context, request=request)
    pdf_bytes = weasyprint.HTML(string=html).write_pdf()

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    filename = f"Reporte-Ventas-{target_date:%Y-%m-%d}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# ==========================
# 🧾 INVENTARIO Y MOVIMIENTOS
# ==========================


@login_required
@user_passes_test(user_can_add_inventory_movement)
def inventory_movement(request):
    """Ajustes de inventario físico."""
    ingredients = Ingredient.objects.all().order_by("warehouse", "name")

    if request.method == "POST":
        note = request.POST.get("note", "").strip()
        count = 0
        with transaction.atomic():
            for ing in ingredients:
                found_str = request.POST.get(f"found_{ing.id}")
                if not found_str:
                    continue
                try:
                    found_qty = parse_finite_decimal(found_str)
                except ValueError:
                    messages.error(request, f" Valor inválido para {ing.name}.")
                    continue
                if found_qty < 0:
                    messages.error(
                        request, f" La cantidad de {ing.name} no puede ser negativa."
                    )
                    continue
                diff = found_qty - ing.stock_quantity
                if diff != 0:
                    IngredientMovement.objects.create(
                        ingredient=ing,
                        quantity=diff,
                        user=request.user,
                        reason=f"Ajuste por inventario físico. {note}",
                    )
                    count += 1
        if count:
            messages.success(request, f" {count} ajustes aplicados.")
        else:
            messages.info(request, " No se realizaron ajustes.")
    return render(request, "inventory/inventory.html", {"ingredients": ingredients})


def _parse_factor(request):
    """Lee el factor del POST y devuelve None si no es un número finito mayor a cero."""
    try:
        factor = parse_finite_decimal(request.POST.get("factor", "1"))
    except ValueError:
        return None
    return factor if factor > 0 else None


def _apply_recipe_conversion(request, recipe, factor, create_report=False, notes=""):
    """Aplica una receta de forma atómica y con descuento condicional de stock.

    Devuelve un mensaje de error, o None si la conversión se aplicó completa.
    """
    raw_materials_used = []
    products_created = []
    total_produced = Decimal("0")

    try:
        with transaction.atomic():
            items = list(recipe.items.select_related("ingredient"))
            required = {}
            for item in items:
                if item.is_input:
                    qty = item.quantity * factor
                    required[item.ingredient_id] = (
                        required.get(item.ingredient_id, Decimal("0")) + qty
                    )

            # Actualiza stock con una condición en la misma transacción para
            # evitar carreras entre conversiones simultáneas.
            for ingredient_id, qty in required.items():
                updated = Ingredient.objects.filter(
                    pk=ingredient_id, stock_quantity__gte=qty
                ).update(stock_quantity=F("stock_quantity") - qty)
                if not updated:
                    ingredient = Ingredient.objects.filter(pk=ingredient_id).first()
                    name = ingredient.name if ingredient else "ingrediente"
                    available = (
                        ingredient.stock_quantity if ingredient else "?"
                    )
                    unit = ingredient.unit if ingredient else ""
                    raise ValueError(
                        f"Stock insuficiente para {name}. "
                        f"Tienes {available} {unit}."
                    )

            movements = []
            for item in items:
                qty = item.quantity * factor
                if item.is_input:
                    movements.append(
                        IngredientMovement(
                            ingredient=item.ingredient,
                            quantity=-qty,
                            user=request.user,
                            reason=f"Conversión: {recipe.name} (entrada)",
                        )
                    )
                    raw_materials_used.append(
                        {
                            "id": item.ingredient.id,
                            "name": item.ingredient.name,
                            "quantity": float(qty),
                            "unit": item.ingredient.unit,
                        }
                    )
                else:
                    Ingredient.objects.filter(pk=item.ingredient_id).update(
                        stock_quantity=F("stock_quantity") + qty
                    )
                    movements.append(
                        IngredientMovement(
                            ingredient=item.ingredient,
                            quantity=qty,
                            user=request.user,
                            reason=f"Conversión: {recipe.name} (salida)",
                        )
                    )
                    products_created.append(
                        {
                            "id": item.ingredient.id,
                            "name": item.ingredient.name,
                            "quantity": float(qty),
                            "unit": item.ingredient.unit,
                        }
                    )
                    total_produced += qty

            # bulk_create evita que IngredientMovement.save() aplique el stock
            # una segunda vez; los ajustes ya se hicieron arriba.
            IngredientMovement.objects.bulk_create(movements)

            if create_report:
                RecipeExecutionReport.objects.create(
                    recipe=recipe,
                    is_manual=False,
                    quantity_produced=total_produced,
                    raw_materials_used=raw_materials_used,
                    products_created=products_created,
                    notes=notes,
                    created_by=request.user,
                )
    except ValueError as exc:
        return str(exc)

    return None


@login_required
@user_passes_test(user_can_use_food_converter)
def conversion_history(request):
    """Historial de conversiones de ingredientes (manuales y por receta)."""
    today = timezone.localdate()
    start, end = get_local_day_range(today)

    start_str = request.GET.get("start")
    end_str = request.GET.get("end")
    date_format = "%Y-%m-%dT%H:%M"

    if start_str and end_str:
        try:
            start = timezone.make_aware(datetime.strptime(start_str, date_format))
            end = timezone.make_aware(datetime.strptime(end_str, date_format))
        except ValueError:
            start, end = get_local_day_range(today)

    search = request.GET.get("search", "").strip()

    return render(
        request,
        "inventory/conversion_history.html",
        {
            "start": start,
            "end": end,
            "search": search,
        },
    )


@login_required
@user_passes_test(user_can_use_food_converter)
def api_recipe_executions(request):
    """API JSON: Historial de ejecuciones de recetas (conversiones) con paginación."""
    start, end = parse_date_range(request)

    queryset = RecipeExecutionReport.objects.filter(
        created_at__range=(start, end)
    ).select_related("recipe", "created_by")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(recipe__name__icontains=search)
            | Q(notes__icontains=search)
            | Q(created_by__username__icontains=search)
        )

    sort = request.GET.get("sort", "")
    if sort:
        try:
            field, direction = sort.split(",")
            sort_field_map = {
                "date": "created_at",
                "recipe": "recipe__name",
                "user": "created_by__username",
                "produced": "quantity_produced",
            }
            field = sort_field_map.get(field, field)
            if direction == "desc":
                field = f"-{field}"
            queryset = queryset.order_by(field)
        except ValueError:
            queryset = queryset.order_by("-created_at")
    else:
        queryset = queryset.order_by("-created_at")

    page, limit = parse_pagination(request)

    def format_materials(materials):
        if not materials:
            return "-"
        return ", ".join(
            [f"{m['name']}: {m['quantity']} {m['unit']}" for m in materials]
        )

    if limit == 0:
        items = list(
            queryset.values(
                "id",
                "created_at",
                "recipe__name",
                "is_manual",
                "quantity_produced",
                "raw_materials_used",
                "products_created",
                "notes",
                "created_by__username",
            )
        )
        data = [
            {
                "id": i["id"],
                "date": i["created_at"].strftime("%d/%m/%Y %H:%M"),
                "recipe": (
                    i["recipe__name"] if i["recipe__name"] else "Conversión Manual"
                ),
                "is_manual": i["is_manual"],
                "quantity_produced": (
                    float(i["quantity_produced"]) if i["quantity_produced"] else 0
                ),
                "raw_materials": format_materials(i["raw_materials_used"]),
                "products": format_materials(i["products_created"]),
                "notes": i["notes"] or "",
                "user": i["created_by__username"] or "—",
            }
            for i in items
        ]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    items = list(
        queryset.values(
            "id",
            "created_at",
            "recipe__name",
            "is_manual",
            "quantity_produced",
            "raw_materials_used",
            "products_created",
            "notes",
            "created_by__username",
        )[start_idx:end_idx]
    )

    data = [
        {
            "id": i["id"],
            "date": i["created_at"].strftime("%d/%m/%Y %H:%M"),
            "recipe": i["recipe__name"] if i["recipe__name"] else "Conversión Manual",
            "is_manual": i["is_manual"],
            "quantity_produced": (
                float(i["quantity_produced"]) if i["quantity_produced"] else 0
            ),
            "raw_materials": format_materials(i["raw_materials_used"]),
            "products": format_materials(i["products_created"]),
            "notes": i["notes"] or "",
            "user": i["created_by__username"] or "—",
        }
        for i in items
    ]

    return JsonResponse({"count": total, "results": data}, safe=False)


@login_required
@user_passes_test(user_can_use_food_converter)
def recipe_converter(request):
    """Conversor de ingredientes por receta guardada (deja historial)."""
    ingredients = Ingredient.objects.all().order_by("name")
    recipes = FoodRecipe.objects.filter(is_active=True)

    if request.method == "POST":
        factor = _parse_factor(request)
        if factor is None:
            messages.error(request, " El factor debe ser un número mayor a cero.")
            return redirect("recipe_converter")

        try:
            recipe = FoodRecipe.objects.get(
                id=request.POST.get("recipe"), is_active=True
            )
        except (FoodRecipe.DoesNotExist, ValueError):
            messages.error(request, " Receta no encontrada.")
            return redirect("recipe_converter")

        error = _apply_recipe_conversion(
            request,
            recipe,
            factor,
            create_report=True,
            notes=request.POST.get("notes", ""),
        )
        if error:
            messages.error(request, f" {error}")
            return redirect("recipe_converter")

        messages.success(request, f" Conversión '{recipe.name}' aplicada exitosamente.")
        return redirect("recipe_converter")

    return render(
        request,
        "inventory/recipe_converter.html",
        {"ingredients": ingredients, "recipes": recipes},
    )


@login_required
@user_passes_test(user_can_use_food_converter)
def manual_converter(request):
    """Conversor manual de ingredientes: múltiples entradas y salidas con cantidades directas."""
    ingredients = Ingredient.objects.all().order_by("name")

    if request.method == "POST":
        inputs = {}
        outputs = {}

        for key, value in request.POST.items():
            if not key.startswith("ing_"):
                continue
            row_id = key.replace("ing_", "")
            try:
                ing_id = int(value)
                qty = parse_finite_decimal(request.POST.get(f"qty_{row_id}", "0"))
            except ValueError:
                continue
            direction = request.POST.get(f"dir_{row_id}", "")
            if qty <= 0:
                continue
            if direction == "input":
                inputs[ing_id] = inputs.get(ing_id, Decimal("0")) + qty
            elif direction == "output":
                outputs[ing_id] = outputs.get(ing_id, Decimal("0")) + qty

        if not inputs:
            messages.error(
                request, " Debes agregar al menos un ingrediente de entrada."
            )
            return redirect("manual_converter")

        if not outputs:
            messages.error(request, " Debes agregar al menos un ingrediente de salida.")
            return redirect("manual_converter")

        raw_materials_used = []
        products_created = []
        total_produced = Decimal("0")

        try:
            with transaction.atomic():
                ingredients_by_id = {
                    ing.id: ing
                    for ing in Ingredient.objects.filter(
                        id__in=set(inputs) | set(outputs)
                    )
                }

                for ing_id, qty in inputs.items():
                    ing = ingredients_by_id.get(ing_id)
                    if not ing:
                        continue
                    updated = Ingredient.objects.filter(
                        pk=ing_id, stock_quantity__gte=qty
                    ).update(stock_quantity=F("stock_quantity") - qty)
                    if not updated:
                        ingredient = Ingredient.objects.filter(pk=ing_id).first()
                        available = (
                            ingredient.stock_quantity if ingredient else "?"
                        )
                        unit = ingredient.unit if ingredient else ""
                        raise ValueError(
                            f"Stock insuficiente para {ing.name}. "
                            f"Tienes {available} {unit}."
                        )

                movements = []
                for ing_id, qty in inputs.items():
                    ing = ingredients_by_id.get(ing_id)
                    if not ing:
                        continue

                    movements.append(
                        IngredientMovement(
                            ingredient=ing,
                            quantity=-qty,
                            user=request.user,
                            reason="Conversión manual (entrada)",
                        )
                    )
                    raw_materials_used.append(
                        {
                            "id": ing.id,
                            "name": ing.name,
                            "quantity": float(qty),
                            "unit": ing.unit,
                        }
                    )

                for ing_id, qty in outputs.items():
                    ing = ingredients_by_id.get(ing_id)
                    if not ing:
                        continue

                    Ingredient.objects.filter(pk=ing_id).update(
                        stock_quantity=F("stock_quantity") + qty
                    )
                    movements.append(
                        IngredientMovement(
                            ingredient=ing,
                            quantity=qty,
                            user=request.user,
                            reason="Conversión manual (salida)",
                        )
                    )
                    products_created.append(
                        {
                            "id": ing.id,
                            "name": ing.name,
                            "quantity": float(qty),
                            "unit": ing.unit,
                        }
                    )
                    total_produced += qty

                # bulk_create evita que IngredientMovement.save() aplique el
                # stock una segunda vez; los ajustes ya se hicieron arriba.
                IngredientMovement.objects.bulk_create(movements)

                RecipeExecutionReport.objects.create(
                    recipe=None,
                    is_manual=True,
                    quantity_produced=total_produced,
                    raw_materials_used=raw_materials_used,
                    products_created=products_created,
                    notes=request.POST.get("notes", ""),
                    created_by=request.user,
                )
        except ValueError as exc:
            messages.error(request, f" {exc}")
            return redirect("manual_converter")

        messages.success(request, " Conversión manual aplicada exitosamente.")
        return redirect("manual_converter")

    return render(
        request,
        "inventory/manual_converter.html",
        {"ingredients": ingredients},
    )


@login_required
@user_passes_test(user_can_manage_food_recipes)
def food_recipe_list(request):
    """Lista de recetas de conversión."""
    recipes = FoodRecipe.objects.all().order_by("-created_at")
    return render(request, "inventory/food_recipe_list.html", {"recipes": recipes})


@login_required
@user_passes_test(user_can_manage_food_recipes)
def food_recipe_create(request):
    """Crea una nueva receta de conversión."""
    ingredients = Ingredient.objects.all().order_by("name")

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()

        if not name:
            messages.error(request, " El nombre es requerido.")
            return redirect("food_recipe_create")

        if FoodRecipe.objects.filter(name__iexact=name).exists():
            messages.error(request, " Ya existe una receta con ese nombre.")
            return redirect("food_recipe_create")

        try:
            recipe = FoodRecipe.objects.create(name=name, description=description)
        except IntegrityError:
            messages.error(request, " Ya existe una receta con ese nombre.")
            return redirect("food_recipe_create")

        with transaction.atomic():
            for key, value in request.POST.items():
                if key.startswith("ing_"):
                    parts = key[4:].split("_")
                    try:
                        row_id = int(parts[0])
                        ing_id = int(value)
                        qty_key = f"qty_{row_id}"
                        qty = parse_finite_decimal(request.POST.get(qty_key, "0"))
                        if qty <= 0 or not ing_id:
                            continue
                    except (ValueError, IndexError):
                        continue

                    is_input_key = f"type_{row_id}"
                    is_input = request.POST.get(is_input_key) == "input"

                    try:
                        ing = Ingredient.objects.get(id=ing_id)
                    except Ingredient.DoesNotExist:
                        continue

                    FoodRecipeItem.objects.create(
                        recipe=recipe,
                        ingredient=ing,
                        quantity=qty,
                        is_input=is_input,
                    )

        messages.success(request, f" Receta '{recipe.name}' creada exitosamente.")
        return redirect("food_recipe_list")

    return render(
        request, "inventory/food_recipe_form.html", {"ingredients": ingredients}
    )


@login_required
@user_passes_test(user_can_manage_food_recipes)
def food_recipe_edit(request, recipe_id):
    """Edita una receta de conversión."""
    try:
        recipe = FoodRecipe.objects.get(id=recipe_id)
    except FoodRecipe.DoesNotExist:
        messages.error(request, " Receta no encontrada.")
        return redirect("food_recipe_list")

    ingredients = Ingredient.objects.all().order_by("name")

    if request.POST.get("delete"):
        recipe_name = recipe.name
        recipe.soft_delete()
        messages.success(request, f" Receta '{recipe_name}' eliminada.")
        return redirect("food_recipe_list")

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        is_active = request.POST.get("is_active") == "on"

        if not name:
            messages.error(request, " El nombre es requerido.")
            return redirect("food_recipe_edit", recipe_id)

        if FoodRecipe.objects.filter(name__iexact=name).exclude(id=recipe_id).exists():
            messages.error(request, " Ya existe otra receta con ese nombre.")
            return redirect("food_recipe_edit", recipe_id)

        recipe.name = name
        recipe.description = description
        recipe.is_active = is_active
        try:
            recipe.save()
        except IntegrityError:
            messages.error(request, " Ya existe otra receta con ese nombre.")
            return redirect("food_recipe_edit", recipe_id)

        recipe.items.all().delete()

        with transaction.atomic():
            for key, value in request.POST.items():
                if key.startswith("ing_"):
                    parts = key[4:].split("_")
                    try:
                        row_id = int(parts[0])
                        ing_id = int(value)
                        qty_key = f"qty_{row_id}"
                        qty = parse_finite_decimal(request.POST.get(qty_key, "0"))
                        if qty <= 0 or not ing_id:
                            continue
                    except (ValueError, IndexError):
                        continue

                    is_input_key = f"type_{row_id}"
                    is_input = request.POST.get(is_input_key) == "input"

                    try:
                        ing = Ingredient.objects.get(id=ing_id)
                    except Ingredient.DoesNotExist:
                        continue

                    FoodRecipeItem.objects.create(
                        recipe=recipe,
                        ingredient=ing,
                        quantity=qty,
                        is_input=is_input,
                    )

        messages.success(request, f" Receta '{recipe.name}' actualizada.")
        return redirect("food_recipe_list")

    return render(
        request,
        "inventory/food_recipe_form.html",
        {"ingredients": ingredients, "recipe": recipe},
    )


@login_required
@user_passes_test(user_can_manage_food_recipes)
@require_POST
def food_recipe_delete(request, recipe_id):
    """Elimina una receta de conversión."""
    try:
        recipe = FoodRecipe.objects.get(id=recipe_id)
    except FoodRecipe.DoesNotExist:
        messages.error(request, " Receta no encontrada.")
        return redirect("food_recipe_list")

    recipe_name = recipe.name
    recipe.soft_delete()
    messages.success(request, f" Receta '{recipe_name}' eliminada.")
    return redirect("food_recipe_list")


@login_required
@user_passes_test(user_can_view_inventory)
def report_inventory(request):
    """Muestra el estado actual del inventario."""
    ingredients = Ingredient.objects.all().order_by("name")
    total = ingredients.count()
    context = {"ingredients": ingredients, "total_items": total}
    if request.method == "GET" and request.GET.get("print") == "true":
        context["print"] = True
    return render(request, "reports/report_inventory.html", context)


@login_required
@user_passes_test(user_can_view_inventory)
def print_inventory_report(request):
    ingredients = Ingredient.objects.all().order_by("name")
    total = ingredients.count()
    today = timezone.localtime()
    return render(
        request,
        "reports/print_inventory_report.html",
        {"ingredients": ingredients, "total_items": total, "today": today},
    )


@login_required
@user_passes_test(user_can_view_inventory)
def export_inventory_csv(request):
    """Exporta el inventario actual a CSV."""
    ingredients = Ingredient.objects.all().order_by("name")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="inventario_{timezone.localtime():%Y%m%d_%H%M}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(["Ingrediente", "Cantidad", "Unidad"])
    for i in ingredients:
        writer.writerow([i.name, i.stock_quantity, getattr(i, "unit", "—")])
    return response


# ==========================
# 💾 REPORTES CSV
# ==========================


@login_required
@user_passes_test(user_can_view_reports)
def report_orders(request):
    """Reporte de comandas por rango de fechas."""
    start, end = parse_date_range(request)
    table = parse_optional_id(request.GET.get("table"))
    items = None
    if table:
        items = OrderItem.objects.filter(
            order__created_at__range=(start, end), order__table_id=table
        ).select_related("order", "product", "order__table", "order__user")
    else:
        items = OrderItem.objects.filter(
            order__created_at__range=(start, end)
        ).select_related("order", "product", "order__table", "order__user")
    total = sum((i.get_total() or 0) for i in items)
    items = items.order_by("-id")
    tables = Table.objects.all()
    return render(
        request,
        "orders/report_orders.html",
        {
            "order_items": items,
            "start": start,
            "end": end,
            "tables": tables,
            "table": table,
            "selected_table_id": table,
            "total": total,
        },
    )


@login_required
@user_passes_test(user_can_view_reports)
def export_orders_csv(request):
    """Exporta las comandas a CSV."""
    start, end = parse_date_range(request)
    table = parse_optional_id(request.GET.get("table"))
    items = None
    if table:
        items = OrderItem.objects.filter(
            order__created_at__range=(start, end), order__table_id=table
        ).select_related("order", "product", "order__table", "order__user")
    else:
        items = OrderItem.objects.filter(
            order__created_at__range=(start, end)
        ).select_related("order", "product", "order__table", "order__user")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="comandas_{timezone.localtime():%Y%m%d_%H%M}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(
        [
            "Fecha",
            "Comanda",
            "Servicio",
            "Mesa",
            "Cantidad",
            "Producto",
            "Precio",
            "Total",
        ]
    )
    for i in items:
        writer.writerow(
            [
                i.order.created_at.strftime("%Y-%m-%d %H:%M"),
                i.order.id,
                i.order.user.username if i.order.user else "—",
                i.order.table.name if i.order.table else "—",
                i.quantity,
                i.product.name,
                i.product.price,
                i.get_total(),
            ]
        )
    return response


@login_required
@user_passes_test(user_can_view_inventory)
def report_movements(request):
    """Lista los movimientos de inventario."""
    start, end = parse_date_range(request)

    moves = IngredientMovement.objects.filter(
        created_at__range=(start, end)
    ).select_related("ingredient")

    # --- Búsqueda ---
    search = request.GET.get("search")
    if search:
        moves = moves.filter(
            Q(reason__icontains=search) | Q(ingredient__name__icontains=search)
        )

    return render(
        request,
        "reports/report_movements.html",
        {
            "movements": moves,
            "start": start,
            "end": end,
            "search": search,
            "api_url": f"/api/movements/?start={start.strftime('%Y-%m-%dT%H:%M')}&end={end.strftime('%Y-%m-%dT%H:%M')}&search={search or ''}",
        },
    )


@login_required
@user_passes_test(user_can_view_inventory)
def export_movements_csv(request):
    """Exporta los movimientos de inventario a CSV."""
    start, end = parse_date_range(request)

    moves = IngredientMovement.objects.filter(
        created_at__range=(start, end)
    ).select_related("ingredient")

    # --- Filtro de búsqueda (igual que la vista principal) ---
    search = request.GET.get("search")
    if search:
        moves = moves.filter(
            Q(reason__icontains=search) | Q(ingredient__name__icontains=search)
        )

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="movimientos_{timezone.localtime():%Y%m%d_%H%M}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(["Fecha", "Cantidad", "Ingrediente", "Razón", "Usuario"])

    for m in moves:
        writer.writerow(
            [
                m.created_at.strftime("%Y-%m-%d %H:%M"),
                m.quantity,
                m.ingredient.name,
                m.reason or "—",
                m.user.username if m.user else "—",
            ]
        )

    return response


def get_sales_by_product_report_data(start, end):
    """Obtiene los items y totales del reporte de ventas por producto."""
    # Filtramos solo órdenes pagadas en el rango seleccionado
    items = (
        OrderItem.objects.filter(
            order__is_paid=True, order__created_at__range=(start, end)
        )
        .select_related(
            "product",
        )
        .values(
            "product__name",
            "product__dispatch_area__name",
            "product__sort_order",
        )
        .annotate(
            total_qty=Sum("quantity"),
            total_sales=Sum(F("quantity") * F("product__price")),
            price=F("product__price"),
        )
        .order_by(
            "product__dispatch_area__name", "product__sort_order", "product__name"
        )
    )

    # Total general del rango
    total_sales = sum((i["total_sales"] or 0) for i in items)

    totals_by_dispatch_area = (
        OrderItem.objects.filter(
            order__is_paid=True, order__created_at__range=(start, end)
        )
        .values("product__dispatch_area__name")
        .annotate(
            area_total_qty=Sum("quantity"),
            area_total_sales=Sum(F("quantity") * F("product__price")),
        )
        .order_by("product__dispatch_area__name")
    )

    return items, totals_by_dispatch_area, total_sales


@login_required
@user_passes_test(user_can_view_sales_report)
def sales_report_by_product(request):
    """Reporte de ventas por producto (filtrable por fecha)."""
    start, end = parse_date_range(request)
    items, totals_by_dispatch_area, total_sales = get_sales_by_product_report_data(
        start, end
    )

    api_url = (
        f"/api/sales-by-product/?start={start.strftime('%Y-%m-%dT%H:%M')}"
        f"&end={end.strftime('%Y-%m-%dT%H:%M')}"
    )

    context = {
        "items": items,
        "total_sales": total_sales,
        "start": start,
        "end": end,
        "totals_by_dispatch_area": totals_by_dispatch_area,
        "api_url": api_url,
    }
    return render(request, "reports/sales_report_by_product.html", context)


@login_required
@user_passes_test(user_can_view_sales_report)
def export_sales_by_product_csv(request):
    """Exporta el reporte de ventas por producto a CSV."""
    start, end = parse_date_range(request)
    items, _, _ = get_sales_by_product_report_data(start, end)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="ventas_por_producto_{timezone.localtime():%Y%m%d_%H%M}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(["Producto", "Precio Unitario", "Cantidad", "Total"])
    for i in items:
        writer.writerow(
            [i["product__name"], i["price"], i["total_qty"], i["total_sales"]]
        )

    return response


# ==========================
#  APIs JSON PARA REPORTES
# ==========================


@login_required
@user_passes_test(user_can_view_inventory)
def api_inventory(request):
    """API JSON: Inventario actual con paginación."""
    queryset = Ingredient.objects.select_related("warehouse").order_by("name")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(name__icontains=search)

    warehouse_id = request.GET.get("warehouse", "").strip()
    if warehouse_id:
        queryset = queryset.filter(warehouse_id=warehouse_id)

    ingredient_type = request.GET.get("ingredient_type", "").strip()
    if ingredient_type:
        queryset = queryset.filter(ingredient_type=ingredient_type)

    sort = request.GET.get("sort", "")
    sort_field_map = {
        "name": "name",
        "stock": "stock_quantity",
        "unit": "unit",
        "warehouse": "warehouse__name",
        "ingredient_type": "ingredient_type",
    }
    if sort:
        try:
            field, direction = sort.split(",")
        except ValueError:
            field = None
        if field in sort_field_map:
            sort_field = sort_field_map[field]
            if direction == "desc":
                sort_field = f"-{sort_field}"
            queryset = queryset.order_by(sort_field)

    page, limit = parse_pagination(request)

    if limit == 0:
        items = list(
            queryset.values(
                "id",
                "name",
                "stock_quantity",
                "unit",
                "warehouse__name",
                "ingredient_type",
            )
        )
        data = [
            {
                "id": i["id"],
                "name": i["name"],
                "stock": float(i["stock_quantity"]),
                "unit": dict(Ingredient.UNITS).get(i["unit"], i["unit"]),
                "warehouse": i["warehouse__name"] or "—",
                "ingredient_type": dict(Ingredient.INGREDIENT_TYPES).get(
                    i["ingredient_type"], i["ingredient_type"]
                ),
            }
            for i in items
        ]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start = (page - 1) * limit
    end = start + limit
    items = list(
        queryset.values(
            "id", "name", "stock_quantity", "unit", "warehouse__name", "ingredient_type"
        )[start:end]
    )

    data = [
        {
            "id": i["id"],
            "name": i["name"],
            "stock": float(i["stock_quantity"]),
            "unit": dict(Ingredient.UNITS).get(i["unit"], i["unit"]),
            "warehouse": i["warehouse__name"] or "—",
            "ingredient_type": dict(Ingredient.INGREDIENT_TYPES).get(
                i["ingredient_type"], i["ingredient_type"]
            ),
        }
        for i in items
    ]

    return JsonResponse({"count": total, "results": data}, safe=False)


@login_required
@user_passes_test(user_can_view_inventory)
def api_movements(request):
    """API JSON: Movimientos de inventario con paginación."""
    start, end = parse_date_range(request)

    queryset = IngredientMovement.objects.filter(
        created_at__range=(start, end)
    ).select_related("ingredient", "user")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(reason__icontains=search) | Q(ingredient__name__icontains=search)
        )

    sort = request.GET.get("sort", "")
    sort_field_map = {
        "date": "created_at",
        "ingredient": "ingredient__name",
        "quantity": "quantity",
        "reason": "reason",
        "user": "user__username",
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
    queryset = queryset.order_by(sort_field or "-created_at")

    page, limit = parse_pagination(request)

    if limit == 0:
        items = list(
            queryset.values(
                "id",
                "created_at",
                "ingredient__name",
                "quantity",
                "reason",
                "user__username",
            )
        )
        data = [
            {
                "id": i["id"],
                "date": i["created_at"].strftime("%d/%m/%Y %H:%M"),
                "ingredient": i["ingredient__name"],
                "quantity": float(i["quantity"]),
                "reason": i["reason"] or "—",
                "user": i["user__username"] or "—",
            }
            for i in items
        ]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start = (page - 1) * limit
    end = start + limit
    items = list(
        queryset.values(
            "id",
            "created_at",
            "ingredient__name",
            "quantity",
            "reason",
            "user__username",
        )[start:end]
    )

    data = [
        {
            "id": i["id"],
            "date": i["created_at"].strftime("%d/%m/%Y %H:%M"),
            "ingredient": i["ingredient__name"],
            "quantity": float(i["quantity"]),
            "reason": i["reason"] or "—",
            "user": i["user__username"] or "—",
        }
        for i in items
    ]

    return JsonResponse({"count": total, "results": data}, safe=False)


@login_required
@user_passes_test(user_can_view_sales_report)
def api_sales_by_product(request):
    """API JSON: Ventas por producto con paginación."""
    start, end = parse_date_range(request)

    queryset = (
        OrderItem.objects.filter(
            order__is_paid=True, order__created_at__range=(start, end)
        )
        .select_related("product", "product__dispatch_area")
        .values(
            "product__name",
            "product__dispatch_area__name",
            "product__price",
            "product__sort_order",
        )
        .annotate(
            total_qty=Sum("quantity"),
            total_sales=Sum(F("quantity") * F("product__price")),
            price=F("product__price"),
        )
    )

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(product__name__icontains=search)

    sort = request.GET.get("sort", "")
    sort_fields = {
        "sort_order": "product__sort_order",
        "dispatch_area": "product__dispatch_area__name",
        "product": "product__name",
        "price": "product__price",
        "quantity": "total_qty",
        "total": "total_sales",
    }
    sort_field = None
    if sort:
        try:
            field, direction = sort.split(",")
            if field in sort_fields:
                sort_field = sort_fields[field]
                if direction == "desc":
                    sort_field = f"-{sort_field}"
        except ValueError:
            sort_field = None

    if sort_field:
        queryset = queryset.order_by(sort_field)
    else:
        queryset = queryset.order_by(
            "product__dispatch_area__name", "product__sort_order", "product__name"
        )

    page, limit = parse_pagination(request)

    if limit == 0:
        items = list(queryset)
        data = [
            {
                "sort_order": i["product__sort_order"],
                "dispatch_area": i["product__dispatch_area__name"] or "Sin área",
                "product": i["product__name"],
                "price": float(i["price"]),
                "quantity": i["total_qty"],
                "total": float(i["total_sales"] or 0),
            }
            for i in items
        ]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    items = list(queryset[start_idx:end_idx])

    data = [
        {
            "sort_order": i["product__sort_order"],
            "dispatch_area": i["product__dispatch_area__name"] or "Sin área",
            "product": i["product__name"],
            "price": float(i["price"]),
            "quantity": i["total_qty"],
            "total": float(i["total_sales"] or 0),
        }
        for i in items
    ]

    return JsonResponse({"count": total, "results": data}, safe=False)


@login_required
@user_passes_test(user_can_view_reports)
def api_orders_report(request):
    """API JSON: Reporte de comandas con paginación."""
    start, end = parse_date_range(request)
    table_id = parse_optional_id(request.GET.get("table"))

    queryset = (
        OrderItem.objects.filter(order__created_at__range=(start, end))
        .select_related("order", "product", "order__table", "order__user")
        .order_by("-order__created_at", "-id")
    )

    if table_id:
        queryset = queryset.filter(order__table_id=table_id)

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(product__name__icontains=search)
            | Q(order__table__name__icontains=search)
            | Q(order__user__username__icontains=search)
        )

    sort = request.GET.get("sort", "")
    sort_field_map = {
        "date": "order__created_at",
        "order_id": "order__id",
        "user": "order__user__username",
        "table": "order__table__name",
        "quantity": "quantity",
        "product": "product__name",
        "price": "product__price",
        "total": "computed_total",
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
    if sort_field == "computed_total" or sort_field == "-computed_total":
        queryset = queryset.annotate(computed_total=F("quantity") * F("product__price"))
    if sort_field:
        queryset = queryset.order_by(sort_field)

    page, limit = parse_pagination(request)

    if limit == 0:
        items = list(queryset)
        data = [
            {
                "id": i.id,
                "date": (
                    i.order.created_at.strftime("%d/%m/%Y %H:%M") if i.order else "—"
                ),
                "order_id": i.order.id if i.order else None,
                "user": i.order.user.username if i.order and i.order.user else "—",
                "table": i.order.table.name if i.order and i.order.table else "—",
                "quantity": i.quantity,
                "product": i.product.name,
                "price": float(i.product.price),
                "total": float(i.get_total() or 0),
            }
            for i in items
        ]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    items = list(queryset[start_idx:end_idx])

    data = [
        {
            "id": i.id,
            "date": i.order.created_at.strftime("%d/%m/%Y %H:%M") if i.order else "—",
            "order_id": i.order.id if i.order else None,
            "user": i.order.user.username if i.order and i.order.user else "—",
            "table": i.order.table.name if i.order and i.order.table else "—",
            "quantity": i.quantity,
            "product": i.product.name,
            "price": float(i.product.price),
            "total": float(i.get_total() or 0),
        }
        for i in items
    ]

    return JsonResponse({"count": total, "results": data}, safe=False)


# ==========================
# 📦 GESTIÓN DE PRODUCTOS
# ==========================


@login_required
@user_passes_test(user_can_view_menu)
def product_list(request):
    """Lista todos los productos."""
    return render(request, "menu/product_list.html")


@login_required
@user_passes_test(user_can_manage_menu)
def product_create(request):
    """Crea un nuevo producto."""
    categories = ProductCategory.objects.all().order_by("name")
    dispatch_areas = DispatchArea.objects.all().order_by("name")

    if request.method == "POST":
        name = request.POST.get("name")
        category_id = request.POST.get("category") or None
        dispatch_area_id = request.POST.get("dispatch_area") or None
        price = request.POST.get("price")
        sort_order_raw = request.POST.get("sort_order")
        try:
            sort_order = (
                int(sort_order_raw) if sort_order_raw not in (None, "") else None
            )
        except ValueError:
            sort_order = None

        if not name or not price:
            messages.error(request, " Nombre y precio son obligatorios.")
        else:
            try:
                if sort_order is None:
                    last_product = Product.objects.order_by("-sort_order").first()
                    sort_order = (last_product.sort_order if last_product else 0) + 10
                product = Product.objects.create(
                    name=name,
                    category_id=category_id,
                    dispatch_area_id=dispatch_area_id,
                    price=Decimal(price),
                    sort_order=sort_order,
                )
                messages.success(
                    request, f" Producto '{product.name}' creado exitosamente."
                )
                return redirect("product_list")
            except Exception as e:
                messages.error(request, f" Error al crear producto: {e}")

    return render(
        request,
        "menu/product_form.html",
        {
            "categories": categories,
            "dispatch_areas": dispatch_areas,
            "title": "Crear Producto",
        },
    )


@login_required
@user_passes_test(user_can_manage_menu)
def product_edit(request, product_id):
    """Edita un producto existente."""
    product = get_object_or_404(Product, id=product_id)
    categories = ProductCategory.objects.all().order_by("name")
    dispatch_areas = DispatchArea.objects.all().order_by("name")

    if request.method == "POST":
        name = request.POST.get("name")
        category_id = request.POST.get("category") or None
        dispatch_area_id = request.POST.get("dispatch_area") or None
        price = request.POST.get("price")
        sort_order_raw = request.POST.get("sort_order")
        try:
            sort_order = (
                int(sort_order_raw) if sort_order_raw not in (None, "") else None
            )
        except ValueError:
            sort_order = None

        if not name or not price:
            messages.error(request, " Nombre y precio son obligatorios.")
        else:
            try:
                product.name = name
                product.category_id = category_id
                product.dispatch_area_id = dispatch_area_id
                product.price = Decimal(price)
                if sort_order is not None:
                    product.sort_order = sort_order
                product.save()
                messages.success(
                    request, f" Producto '{product.name}' actualizado exitosamente."
                )
                return redirect("product_list")
            except Exception as e:
                messages.error(request, f" Error al actualizar producto: {e}")

    return render(
        request,
        "menu/product_form.html",
        {
            "product": product,
            "categories": categories,
            "dispatch_areas": dispatch_areas,
            "title": "Editar Producto",
        },
    )


@login_required
@user_passes_test(user_can_manage_menu)
def product_delete(request, product_id):
    """Elimina un producto (soft delete)."""
    product = get_object_or_404(Product, id=product_id)

    if request.method == "POST":
        try:
            product_name = product.name
            product.soft_delete()
            messages.success(
                request, f" Producto '{product_name}' eliminado exitosamente."
            )
            return redirect("product_list")
        except Exception as e:
            messages.error(request, f" Error al eliminar producto: {e}")
            return redirect("product_list")

    return render(request, "menu/product_confirm_delete.html", {"product": product})


@login_required
@user_passes_test(user_can_manage_menu)
@require_POST
def product_restore(request, product_id):
    """Restaura un producto eliminado."""
    product = get_object_or_404(Product.all_objects, id=product_id)
    if not product.is_deleted:
        messages.warning(request, " El producto no está eliminado.")
        return redirect("product_list")
    product.restore()
    messages.success(request, f" Producto '{product.name}' restaurado exitosamente.")
    return redirect("product_list")


# ==========================
# 🏷️ GESTIÓN DE CATEGORÍAS DE PRODUCTOS
# ==========================


@login_required
@user_passes_test(user_can_view_menu)
def category_list(request):
    """Lista todas las categorías de productos."""
    categories = ProductCategory.objects.all().order_by("name")
    return render(request, "menu/category_list.html", {"categories": categories})


@login_required
@user_passes_test(user_can_manage_menu)
def category_create(request):
    """Crea una nueva categoría de producto."""
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()

        if not name:
            messages.error(request, " El nombre de la categoría es obligatorio.")
        elif ProductCategory.objects.filter(name__iexact=name).exists():
            messages.error(request, " Ya existe una categoría con ese nombre.")
        else:
            try:
                category = ProductCategory.objects.create(name=name)
                messages.success(
                    request, f" Categoría '{category.name}' creada exitosamente."
                )
                return redirect("category_list")
            except IntegrityError:
                messages.error(request, " Ya existe una categoría con ese nombre.")

    return render(request, "menu/category_form.html", {"title": "Crear Categoría"})


@login_required
@user_passes_test(user_can_manage_menu)
def category_edit(request, category_id):
    """Edita una categoría existente."""
    category = get_object_or_404(ProductCategory, id=category_id)

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()

        if not name:
            messages.error(request, " El nombre de la categoría es obligatorio.")
        elif (
            ProductCategory.objects.filter(name__iexact=name)
            .exclude(pk=category.pk)
            .exists()
        ):
            messages.error(request, " Ya existe una categoría con ese nombre.")
        else:
            try:
                category.name = name
                category.save()
                messages.success(
                    request, f" Categoría '{category.name}' actualizada exitosamente."
                )
                return redirect("category_list")
            except IntegrityError:
                messages.error(request, " Ya existe una categoría con ese nombre.")

    return render(
        request,
        "menu/category_form.html",
        {"category": category, "title": "Editar Categoría"},
    )


@login_required
@user_passes_test(user_can_manage_menu)
def category_delete(request, category_id):
    """Elimina una categoría (soft delete)."""
    category = get_object_or_404(ProductCategory, id=category_id)

    # Verificar si hay productos usando esta categoría
    products_using_category = Product.objects.filter(category=category).count()

    if request.method == "POST":
        try:
            category_name = category.name
            category.soft_delete()
            messages.success(
                request, f" Categoría '{category_name}' eliminada exitosamente."
            )
            return redirect("category_list")
        except Exception as e:
            messages.error(request, f" Error al eliminar categoría: {e}")
            return redirect("category_list")

    return render(
        request,
        "menu/category_confirm_delete.html",
        {
            "category": category,
            "products_using_category": products_using_category,
        },
    )


@login_required
@user_passes_test(user_can_manage_menu)
@require_POST
def category_restore(request, category_id):
    """Restaura una categoría eliminada."""
    category = get_object_or_404(ProductCategory.all_objects, id=category_id)
    if not category.is_deleted:
        messages.warning(request, " La categoría no está eliminada.")
        return redirect("category_list")
    if ProductCategory.objects.filter(name__iexact=category.name).exists():
        messages.error(
            request,
            " Ya existe una categoría activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("category_list")
    try:
        category.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe una categoría activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("category_list")
    messages.success(request, f" Categoría '{category.name}' restaurada exitosamente.")
    return redirect("category_list")


# ==========================
# 🚚 GESTIÓN DE ÁREAS DE DESPACHO
# ==========================


@login_required
@user_passes_test(user_can_view_menu)
def dispatch_area_list(request):
    """Lista todas las áreas de despacho."""
    areas = DispatchArea.objects.all().order_by("name")
    return render(request, "menu/dispatch_area_list.html", {"areas": areas})


@login_required
@user_passes_test(user_can_manage_menu)
def dispatch_area_create(request):
    """Crea una nueva área de despacho."""
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()

        if not name:
            messages.error(
                request, " El nombre del área de despacho es obligatorio."
            )  # noqa: E501
        elif DispatchArea.objects.filter(name__iexact=name).exists():
            messages.error(request, " Ya existe un área de despacho con ese nombre.")
        else:
            try:
                area = DispatchArea.objects.create(name=name)
                messages.success(
                    request,
                    f" Área de despacho '{area.name}' creada exitosamente.",
                )
                return redirect("dispatch_area_list")
            except IntegrityError:
                messages.error(
                    request, " Ya existe un área de despacho con ese nombre."
                )

    return render(
        request,
        "menu/dispatch_area_form.html",
        {"title": "Crear Área de Despacho"},
    )


@login_required
@user_passes_test(user_can_manage_menu)
def dispatch_area_edit(request, area_id):
    """Edita un área de despacho existente."""
    area = get_object_or_404(DispatchArea, id=area_id)

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()

        if not name:
            messages.error(
                request, " El nombre del área de despacho es obligatorio."
            )  # noqa: E501
        elif (
            DispatchArea.objects.filter(name__iexact=name)
            .exclude(pk=area.pk)
            .exists()
        ):
            messages.error(request, " Ya existe un área de despacho con ese nombre.")
        else:
            try:
                area.name = name
                area.save()
                messages.success(
                    request,
                    f" Área de despacho '{area.name}' actualizada exitosamente.",
                )
                return redirect("dispatch_area_list")
            except IntegrityError:
                messages.error(
                    request, " Ya existe un área de despacho con ese nombre."
                )

    return render(
        request,
        "menu/dispatch_area_form.html",
        {"area": area, "title": "Editar Área de Despacho"},
    )


@login_required
@user_passes_test(user_can_manage_menu)
def dispatch_area_delete(request, area_id):
    """Elimina un área de despacho (soft delete)."""
    area = get_object_or_404(DispatchArea, id=area_id)

    # Verificar si hay productos usando esta área
    products_using_area = Product.objects.filter(dispatch_area=area).count()

    if request.method == "POST":
        try:
            area_name = area.name
            area.soft_delete()
            messages.success(
                request,
                f" Área de despacho '{area_name}' eliminada exitosamente.",
            )
            return redirect("dispatch_area_list")
        except Exception as e:
            messages.error(request, f" Error al eliminar área de despacho: {e}")
            return redirect("dispatch_area_list")

    return render(
        request,
        "menu/dispatch_area_confirm_delete.html",
        {
            "area": area,
            "products_using_area": products_using_area,
        },
    )


@login_required
@user_passes_test(user_can_manage_menu)
@require_POST
def dispatch_area_restore(request, area_id):
    """Restaura un área de despacho eliminada."""
    area = get_object_or_404(DispatchArea.all_objects, id=area_id)
    if not area.is_deleted:
        messages.warning(request, " El área de despacho no está eliminada.")
        return redirect("dispatch_area_list")
    if DispatchArea.objects.filter(name__iexact=area.name).exists():
        messages.error(
            request,
            " Ya existe un área de despacho activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("dispatch_area_list")
    try:
        area.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe un área de despacho activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("dispatch_area_list")
    messages.success(
        request, f" Área de despacho '{area.name}' restaurada exitosamente."
    )
    return redirect("dispatch_area_list")


# ==========================
# 🍽️ GESTIÓN DE MESAS
# ==========================


@login_required
@user_passes_test(has_valid_role)
def table_management_list(request):
    """Lista todas las mesas activas."""
    tables = Table.objects.all().order_by("name")
    return render(request, "tables/table_list.html", {"tables": tables})


@login_required
@user_passes_test(user_can_manage_tables)
def table_management_create(request):
    """Crea una nueva mesa."""
    if request.method == "POST":
        form = TableForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, " Mesa creada exitosamente.")
            return redirect("table_management_list")
        else:
            messages.error(request, f" Error: {form.errors}")
    else:
        form = TableForm()
    return render(
        request, "tables/table_form.html", {"form": form, "title": "Crear Mesa"}
    )


@login_required
@user_passes_test(has_valid_role)
def table_management_detail(request, table_id):
    """Muestra el detalle de una mesa."""
    table = get_object_or_404(Table, id=table_id)
    return render(request, "tables/table_detail.html", {"table": table})


@login_required
@user_passes_test(user_can_manage_tables)
def table_management_edit(request, table_id):
    """Edita una mesa existente."""
    table = get_object_or_404(Table, id=table_id)
    if request.method == "POST":
        form = TableForm(request.POST, instance=table)
        if form.is_valid():
            form.save()
            messages.success(request, f" Mesa '{table.name}' actualizada exitosamente.")
            return redirect("table_management_list")
        else:
            messages.error(request, f" Error: {form.errors}")
    else:
        form = TableForm(instance=table)
    return render(
        request,
        "tables/table_form.html",
        {"form": form, "table": table, "title": "Editar Mesa"},
    )


@login_required
@user_passes_test(user_can_manage_tables)
def table_management_delete(request, table_id):
    """Elimina una mesa (soft delete)."""
    table = get_object_or_404(Table, id=table_id)
    if request.method == "POST":
        table.soft_delete()
        messages.success(request, f" Mesa '{table.name}' eliminada exitosamente.")
        return redirect("table_management_list")
    return render(request, "tables/table_confirm_delete.html", {"table": table})


@login_required
@user_passes_test(user_can_manage_tables)
@require_POST
def table_management_restore(request, table_id):
    """Restaura una mesa eliminada."""
    table = get_object_or_404(Table.all_objects, id=table_id)
    if not table.is_deleted:
        messages.warning(request, " La mesa no está eliminada.")
        return redirect("table_management_list")
    if Table.objects.filter(name__iexact=table.name).exists():
        messages.error(
            request,
            " Ya existe una mesa activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("table_management_list")
    try:
        table.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe una mesa activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("table_management_list")
    messages.success(request, f" Mesa '{table.name}' restaurada exitosamente.")
    return redirect("table_management_list")


# ==========================
# 📋 GESTIÓN DE RECETAS
# ==========================


@login_required
@user_passes_test(user_can_manage_menu)
def product_recipes(request, product_id):
    """Gestiona todos los ingredientes de un producto usando formsets."""
    product = get_object_or_404(Product, id=product_id)

    # Crear formset para ProductIngredient
    ProductIngredientFormSet = modelformset_factory(
        ProductIngredient,
        form=ProductIngredientForm,
        extra=1,  # 1 formulario vacío inicial para agregar nuevos ingredientes dinámicamente
        can_delete=True,
    )

    # Queryset solo para este producto
    queryset = ProductIngredient.objects.filter(product=product).order_by(
        "ingredient__name"
    )

    if request.method == "POST":
        formset = ProductIngredientFormSet(
            request.POST,
            queryset=queryset,
            form_kwargs={"product": product},  # Pasar producto para validación
        )

        if formset.is_valid():
            try:
                with transaction.atomic():
                    instances = formset.save(commit=False)

                    # Validar que no haya ingredientes duplicados en el formset
                    ingredient_ids = []
                    for instance in instances:
                        if not instance.id:  # Nueva instancia
                            instance.product = product

                        # Verificar duplicados dentro del formset
                        if instance.ingredient_id in ingredient_ids:
                            messages.error(
                                request,
                                f" El ingrediente '{instance.ingredient.name}' está duplicado.",
                            )
                            return redirect("product_recipes", product_id=product.id)
                        ingredient_ids.append(instance.ingredient_id)

                    # Guardar todas las instancias
                    for instance in instances:
                        instance.save()

                    # Eliminar las marcadas para borrar
                    for obj in formset.deleted_objects:
                        obj.delete()

                    messages.success(request, " Receta actualizada exitosamente.")
                    return redirect("product_recipes", product_id=product.id)

            except Exception as e:
                messages.error(request, f" Error al guardar receta: {e}")
        else:
            messages.error(request, " Corrige los errores en el formulario.")
    else:
        formset = ProductIngredientFormSet(
            queryset=queryset,
            form_kwargs={"product": product},
        )

    return render(
        request,
        "menu/product_recipes.html",
        {
            "product": product,
            "formset": formset,
        },
    )


# ==========================
# 🧂 GESTIÓN DE INGREDIENTES
# ==========================


@login_required
@user_passes_test(user_can_manage_inventory_full)
def ingredient_list(request):
    """Lista todos los ingredientes con búsqueda por nombre, almacén y tipo."""
    ingredients = Ingredient.objects.all().select_related("warehouse")

    search = request.GET.get("search", "").strip()
    warehouse_id = request.GET.get("warehouse", "").strip()
    ingredient_type = request.GET.get("ingredient_type", "").strip()

    if search:
        ingredients = ingredients.filter(name__icontains=search)

    if warehouse_id:
        ingredients = ingredients.filter(warehouse_id=warehouse_id)

    if ingredient_type:
        ingredients = ingredients.filter(ingredient_type=ingredient_type)

    ingredients = ingredients.order_by("name")
    warehouses = Warehouse.objects.all().order_by("name")
    return render(
        request,
        "inventory/ingredient_list.html",
        {
            "ingredients": ingredients,
            "warehouses": warehouses,
            "ingredient_types": Ingredient.INGREDIENT_TYPES,
        },
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
def ingredient_create(request):
    """Crea un nuevo ingrediente."""
    warehouses = Warehouse.objects.all().order_by("name")

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        unit = request.POST.get("unit")
        ingredient_type = request.POST.get("ingredient_type")
        warehouse_id = request.POST.get("warehouse") or None

        if not name or not unit or not ingredient_type:
            messages.error(request, " Nombre, unidad y tipo son obligatorios.")
        elif Ingredient.objects.filter(name__iexact=name).exists():
            messages.error(request, " Ya existe un ingrediente con ese nombre.")
        else:
            try:
                ingredient = Ingredient.objects.create(
                    name=name,
                    unit=unit,
                    ingredient_type=ingredient_type,
                    warehouse_id=warehouse_id,
                )
                messages.success(
                    request, f" Ingrediente '{ingredient.name}' creado exitosamente."
                )
                return redirect("ingredient_list")
            except IntegrityError:
                messages.error(request, " Ya existe un ingrediente con ese nombre.")

    return render(
        request,
        "inventory/ingredient_form.html",
        {
            "warehouses": warehouses,
            "units": Ingredient.UNITS,
            "ingredient_types": Ingredient.INGREDIENT_TYPES,
            "title": "Crear Ingrediente",
        },
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
def ingredient_edit(request, ingredient_id):
    """Edita un ingrediente existente."""
    ingredient = get_object_or_404(Ingredient, id=ingredient_id)
    warehouses = Warehouse.objects.all().order_by("name")

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        unit = request.POST.get("unit")
        ingredient_type = request.POST.get("ingredient_type")
        warehouse_id = request.POST.get("warehouse") or None

        if not name or not unit or not ingredient_type:
            messages.error(request, " Nombre, unidad y tipo son obligatorios.")
        elif (
            Ingredient.objects.filter(name__iexact=name)
            .exclude(pk=ingredient.pk)
            .exists()
        ):
            messages.error(request, " Ya existe un ingrediente con ese nombre.")
        else:
            try:
                ingredient.name = name
                ingredient.unit = unit
                ingredient.ingredient_type = ingredient_type
                ingredient.warehouse_id = warehouse_id
                ingredient.save()
                messages.success(
                    request,
                    f" Ingrediente '{ingredient.name}' actualizado exitosamente.",
                )
                return redirect("ingredient_list")
            except IntegrityError:
                messages.error(request, " Ya existe un ingrediente con ese nombre.")

    return render(
        request,
        "inventory/ingredient_form.html",
        {
            "ingredient": ingredient,
            "warehouses": warehouses,
            "units": Ingredient.UNITS,
            "ingredient_types": Ingredient.INGREDIENT_TYPES,
            "title": "Editar Ingrediente",
        },
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
def ingredient_delete(request, ingredient_id):
    """Elimina un ingrediente (soft delete)."""
    ingredient = get_object_or_404(Ingredient, id=ingredient_id)

    # Verificar si hay movimientos o recetas usando este ingrediente
    movements_count = IngredientMovement.objects.filter(ingredient=ingredient).count()
    recipes_count = ProductIngredient.objects.filter(ingredient=ingredient).count()

    if request.method == "POST":
        try:
            ingredient_name = ingredient.name
            ingredient.soft_delete()
            messages.success(
                request, f" Ingrediente '{ingredient_name}' eliminado exitosamente."
            )
            return redirect("ingredient_list")
        except Exception as e:
            messages.error(request, f" Error al eliminar ingrediente: {e}")
            return redirect("ingredient_list")

    return render(
        request,
        "inventory/ingredient_confirm_delete.html",
        {
            "ingredient": ingredient,
            "movements_count": movements_count,
            "recipes_count": recipes_count,
        },
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
@require_POST
def ingredient_restore(request, ingredient_id):
    """Restaura un ingrediente eliminado."""
    ingredient = get_object_or_404(Ingredient.all_objects, id=ingredient_id)
    if not ingredient.is_deleted:
        messages.warning(request, " El ingrediente no está eliminado.")
        return redirect("ingredient_list")
    if Ingredient.objects.filter(name__iexact=ingredient.name).exists():
        messages.error(
            request,
            " Ya existe un ingrediente activo con ese nombre; renómbralo antes de restaurar.",
        )
        return redirect("ingredient_list")
    try:
        ingredient.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe un ingrediente activo con ese nombre; renómbralo antes de restaurar.",
        )
        return redirect("ingredient_list")
    messages.success(
        request, f" Ingrediente '{ingredient.name}' restaurado exitosamente."
    )
    return redirect("ingredient_list")


# ==========================
# 🏢 GESTIÓN DE BODEGAS
# ==========================


@login_required
@user_passes_test(user_can_manage_inventory_full)
def warehouse_list(request):
    """Lista todas las bodegas."""
    warehouses = Warehouse.objects.all().order_by("name")
    return render(request, "inventory/warehouse_list.html", {"warehouses": warehouses})


@login_required
@user_passes_test(user_can_manage_inventory_full)
def warehouse_create(request):
    """Crea una nueva bodega."""
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, " El nombre es obligatorio.")
        elif Warehouse.objects.filter(name__iexact=name).exists():
            messages.error(request, " Ya existe una bodega con ese nombre.")
        else:
            try:
                warehouse = Warehouse.objects.create(name=name)
                messages.success(
                    request, f" Bodega '{warehouse.name}' creada exitosamente."
                )
                return redirect("warehouse_list")
            except IntegrityError:
                messages.error(request, " Ya existe una bodega con ese nombre.")
    return render(request, "inventory/warehouse_form.html", {"title": "Crear Bodega"})


@login_required
@user_passes_test(user_can_manage_inventory_full)
def warehouse_edit(request, warehouse_id):
    """Edita una bodega existente."""
    warehouse = get_object_or_404(Warehouse, id=warehouse_id)
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, " El nombre es obligatorio.")
        elif (
            Warehouse.objects.filter(name__iexact=name)
            .exclude(pk=warehouse.pk)
            .exists()
        ):
            messages.error(request, " Ya existe una bodega con ese nombre.")
        else:
            try:
                warehouse.name = name
                warehouse.save()
                messages.success(
                    request,
                    f" Bodega '{warehouse.name}' actualizada exitosamente.",
                )
                return redirect("warehouse_list")
            except IntegrityError:
                messages.error(request, " Ya existe una bodega con ese nombre.")
    return render(
        request,
        "inventory/warehouse_form.html",
        {"warehouse": warehouse, "title": "Editar Bodega"},
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
def warehouse_delete(request, warehouse_id):
    """Elimina una bodega (soft delete)."""
    warehouse = get_object_or_404(Warehouse, id=warehouse_id)

    if request.method == "POST":
        try:
            warehouse_name = warehouse.name
            warehouse.soft_delete()
            messages.success(
                request, f" Bodega '{warehouse_name}' eliminada exitosamente."
            )
            return redirect("warehouse_list")
        except Exception as e:
            messages.error(request, f" Error al eliminar bodega: {e}")
            return redirect("warehouse_list")

    return render(
        request,
        "inventory/warehouse_confirm_delete.html",
        {"warehouse": warehouse},
    )


@login_required
@user_passes_test(user_can_manage_inventory_full)
@require_POST
def warehouse_restore(request, warehouse_id):
    """Restaura una bodega eliminada."""
    warehouse = get_object_or_404(Warehouse.all_objects, id=warehouse_id)
    if not warehouse.is_deleted:
        messages.warning(request, " La bodega no está eliminada.")
        return redirect("warehouse_list")
    if Warehouse.objects.filter(name__iexact=warehouse.name).exists():
        messages.error(
            request,
            " Ya existe una bodega activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("warehouse_list")
    try:
        warehouse.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe una bodega activa con ese nombre; renómbrala antes de restaurar.",
        )
        return redirect("warehouse_list")
    messages.success(request, f" Bodega '{warehouse.name}' restaurada exitosamente.")
    return redirect("warehouse_list")


# ==========================
#  DASHBOARD
# ==========================


@login_required
@user_passes_test(has_valid_role)
def dashboard(request):
    """Dashboard principal con gráficos adaptados al grupo del usuario."""
    from users.utils import (
        is_administrador,
        is_cajero,
        is_cocinero,
        is_servicio,
        is_supervisor,
        user_can_view_inventory,
        user_can_view_sales_report,
    )

    # Obtener fecha actual
    today = timezone.localdate()
    start_of_day, end_of_day = get_local_day_range(today)

    # Datos disponibles para todos los grupos
    context = {
        "is_admin": is_administrador(request.user),
        "is_supervisor": is_supervisor(request.user),
        "is_cajero": is_cajero(request.user),
        "is_cocinero": is_cocinero(request.user),
        "is_servicio": is_servicio(request.user),
    }

    # Ventas del día (si puede ver reporte de ventas)
    if user_can_view_sales_report(request.user):
        # Total ventas hoy
        sales_today = OrderItem.objects.filter(
            order__is_paid=True, order__created_at__range=(start_of_day, end_of_day)
        ).aggregate(total=Sum(F("quantity") * F("product__price")))
        context["sales_today"] = sales_today["total"] or 0

        # Ventas por área de despacho hoy
        sales_by_area = (
            OrderItem.objects.filter(
                order__is_paid=True,
                order__created_at__range=(start_of_day, end_of_day),
                product__dispatch_area__name__isnull=False,
            )
            .values("product__dispatch_area__name")
            .annotate(total=Sum(F("quantity") * F("product__price")))
            .order_by("product__dispatch_area__name")
        )
        sales_by_area_list = list(sales_by_area)
        context["sales_by_area"] = sales_by_area_list
        # Preparar datos para gráfico de áreas
        area_labels = [
            item["product__dispatch_area__name"] for item in sales_by_area_list
        ]
        area_data = [float(item["total"] or 0) for item in sales_by_area_list]
        context["area_labels"] = area_labels
        context["area_data"] = area_data

        # Ventas últimos 7 días (una sola consulta)
        start_7d = timezone.make_aware(
            datetime.combine(today - timedelta(days=6), time.min)
        )
        daily_sales = (
            OrderItem.objects.filter(
                order__is_paid=True, order__created_at__gte=start_7d
            )
            .annotate(day=TruncDate("order__created_at"))
            .values("day")
            .annotate(total=Sum(F("quantity") * F("product__price")))
        )
        totals_by_day = {row["day"]: float(row["total"] or 0) for row in daily_sales}
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        context["sales_labels"] = [day.strftime("%d/%m") for day in days]
        context["sales_data"] = [totals_by_day.get(day, 0) for day in days]

    # Inventario (si puede ver inventario)
    if user_can_view_inventory(request.user):
        # Ingredientes con stock bajo (menor a 5 unidades)
        low_stock_qs = Ingredient.objects.filter(stock_quantity__lt=5)
        context["low_stock_count"] = low_stock_qs.count()

        # Top 10 ingredientes con menor stock para el gráfico
        low_stock = low_stock_qs.values("name", "stock_quantity", "unit").order_by(
            "stock_quantity"
        )[:10]
        low_stock_list = list(low_stock)
        context["low_stock"] = low_stock_list
        # Preparar datos para gráfico de stock
        stock_labels = [item["name"] for item in low_stock_list]
        stock_data = [float(item["stock_quantity"]) for item in low_stock_list]
        context["stock_labels"] = stock_labels
        context["stock_data"] = stock_data

    # Órdenes pendientes (si puede ver órdenes)
    if request.user.has_perm("orders.view_order"):

        pending_orders = Order.objects.filter(is_paid=False).count()
        context["pending_orders"] = pending_orders

        # Órdenes pendientes por mesa
        pending_by_table = (
            Order.objects.filter(is_paid=False, table__name__isnull=False)
            .values("table__name")
            .annotate(count=Count("id"))
            .order_by("table__name")
        )
        pending_by_table_list = list(pending_by_table)
        context["pending_by_table"] = pending_by_table_list
        # Preparar datos para gráfico de órdenes pendientes
        orders_labels = [item["table__name"] for item in pending_by_table_list]
        orders_data = [item["count"] for item in pending_by_table_list]
        context["orders_labels"] = orders_labels
        context["orders_data"] = orders_data

    return render(request, "dashboard.html", context)


# ==========================
# 📡 API GRIDJS - ENDPOINTS JSON
# ==========================


@login_required
def api_products(request):
    """API JSON: Lista de productos con paginación para Grid.js."""
    queryset = Product.objects.select_related("category", "dispatch_area")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search)
            | Q(category__name__icontains=search)
            | Q(dispatch_area__name__icontains=search)
        )

    sort = request.GET.get("sort", "")
    sort_fields = {
        "sort_order": "sort_order",
        "name": "name",
        "category": "category__name",
        "dispatch_area": "dispatch_area__name",
        "price": "price",
    }
    sort_field = None
    if sort:
        try:
            field, direction = sort.split(",")
            if field in sort_fields:
                sort_field = sort_fields[field]
                if direction == "desc":
                    sort_field = f"-{sort_field}"
        except ValueError:
            sort_field = None

    if sort_field:
        queryset = queryset.order_by(sort_field)
    else:
        queryset = queryset.order_by("sort_order", "name")

    def serialize(product):
        return {
            "id": product.id,
            "name": product.name,
            "category": product.category.name if product.category else None,
            "dispatch_area": (
                product.dispatch_area.name if product.dispatch_area else None
            ),
            "price": float(product.price),
            "sort_order": product.sort_order,
        }

    page, limit = parse_pagination(request)

    if limit == 0:
        data = [serialize(product) for product in queryset]
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start = (page - 1) * limit
    end = start + limit
    items = list(queryset[start:end])
    data = [serialize(product) for product in items]

    return JsonResponse({"count": total, "results": data}, safe=False)


@login_required
def api_categories(request):
    """API endpoint que retorna lista de categorías en formato JSON para Grid.js."""
    categories = ProductCategory.objects.all().order_by("name")
    data = [
        {
            "id": c.id,
            "name": c.name,
        }
        for c in categories
    ]
    return JsonResponse(data, safe=False)


@login_required
def api_dispatch_areas(request):
    """API endpoint que retorna lista de áreas de despacho en formato JSON para Grid.js."""
    areas = DispatchArea.objects.all().order_by("name")
    data = [
        {
            "id": a.id,
            "name": a.name,
        }
        for a in areas
    ]
    return JsonResponse(data, safe=False)


@login_required
def api_tables(request):
    """API endpoint que retorna lista de mesas en formato JSON para Grid.js."""
    tables = Table.objects.all().order_by("name")
    data = [
        {
            "id": t.id,
            "name": t.name,
        }
        for t in tables
    ]
    return JsonResponse(data, safe=False)


@login_required
def api_warehouses(request):
    """API JSON: Lista de bodegas con paginación para Grid.js."""
    queryset = Warehouse.objects.all().order_by("name")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(name__icontains=search)

    sort = request.GET.get("sort", "")
    if sort:
        try:
            field, direction = sort.split(",")
        except ValueError:
            field = None
        if field == "name":
            queryset = queryset.order_by("-name" if direction == "desc" else "name")

    page, limit = parse_pagination(request)

    if limit == 0:
        data = list(queryset.values("id", "name"))
        return JsonResponse({"count": len(data), "results": data}, safe=False)

    total = queryset.count()
    start = (page - 1) * limit
    end = start + limit
    data = list(queryset.values("id", "name")[start:end])

    return JsonResponse({"count": total, "results": data}, safe=False)


# ==========================
# 🧾 FACTURACIÓN
# ==========================


def parse_cash_payment(request, total):
    """
    Valida el pago en efectivo (C$ o US$) y devuelve los datos normalizados.

    El monto recibido en dólares se convierte a córdobas con el tipo de cambio
    indicado; el vuelto siempre se calcula y entrega en córdobas.
    """
    currency = request.POST.get("received_currency", "NIO")
    if currency not in ("NIO", "USD"):
        return None, " Moneda recibida invalida."

    amount_str = request.POST.get("amount_received", "").strip()
    if not amount_str:
        return None, " Debe ingresar el monto recibido."

    try:
        amount = Decimal(amount_str)
    except (InvalidOperation, TypeError, ValueError):
        return None, " Monto recibido invalido."

    if not amount.is_finite() or amount <= 0:
        return None, " Monto recibido invalido."
    amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    foreign_amount = None
    exchange_rate = None
    if currency == "USD":
        exchange_rate = BusinessProfile.get_solo().exchange_rate
        if exchange_rate is None or exchange_rate <= 0:
            return None, " Tipo de cambio no configurado."
        exchange_rate = exchange_rate.quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        if exchange_rate <= 0:
            return None, " Tipo de cambio no configurado."
        foreign_amount = amount
        amount_received = (amount * exchange_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        amount_received = amount

    if amount_received < total:
        if currency == "USD":
            return (
                None,
                f" El monto recibido (US$ {foreign_amount:.2f} = C$ "
                f"{amount_received:.2f}) es menor que el total de la factura "
                f"(C$ {total:.2f}).",
            )
        return (
            None,
            f" El monto recibido (C$ {amount_received:.2f}) es menor "
            f"que el total de la factura (C$ {total:.2f}).",
        )

    return {
        "currency": currency,
        "foreign_amount": foreign_amount,
        "exchange_rate": exchange_rate,
        "amount_received": amount_received,
    }, None


@login_required
@user_passes_test(user_can_invoice)
def invoice_table(request, table_id):
    """Genera una factura para todos los items de una mesa."""
    table = get_object_or_404(Table, id=table_id)
    is_cashier = user_can_cashier(request.user)

    def consolidate(orders):
        consolidated = {}
        for order in orders:
            for item in order.orderitem_set.all():
                key = item.product.id
                if key in consolidated:
                    consolidated[key]["quantity"] += item.quantity
                    consolidated[key]["total"] += item.quantity * item.product.price
                else:
                    consolidated[key] = {
                        "product": item.product,
                        "quantity": item.quantity,
                        "unit_price": item.product.price,
                        "total": item.quantity * item.product.price,
                    }
        items = list(consolidated.values())
        return items, sum((item["total"] for item in items), Decimal("0"))

    if request.method != "POST":
        orders = Order.objects.filter(table=table, is_paid=False).prefetch_related(
            "orderitem_set__product"
        )

        if not orders.exists():
            messages.info(request, f" No hay comandas pendientes para {table.name}.")
            return redirect("table_orders", table_id=table.id)

        items_list, total = consolidate(orders)
        return render(
            request,
            "invoices/invoice_form.html",
            {
                "table": table,
                "items": items_list,
                "total": total,
                "is_cashier": is_cashier,
                "default_exchange_rate": BusinessProfile.get_solo().exchange_rate,
            },
        )

    payment_type = request.POST.get("payment_type", "PENDIENTE")
    if payment_type not in dict(Invoice.PAYMENT_TYPES):
        messages.error(request, " Tipo de pago inválido.")
        return redirect("table_orders", table_id=table.id)

    if not is_cashier and payment_type != "PENDIENTE":
        messages.error(request, " Solo un cajero puede procesar el cobro.")
        return redirect("table_orders", table_id=table.id)

    with transaction.atomic():
        table = Table.objects.select_for_update().get(pk=table.pk)
        orders = list(
            Order.objects.select_for_update()
            .filter(table=table, is_paid=False)
            .prefetch_related("orderitem_set__product")
        )

        if not orders:
            messages.info(request, f" No hay comandas pendientes para {table.name}.")
            return redirect("table_orders", table_id=table.id)

        items_list, total = consolidate(orders)
        subtotal = Decimal("0")
        items_data = []

        for order in orders:
            for item in order.orderitem_set.all():
                line_total = item.quantity * item.product.price
                subtotal += line_total
                items_data.append(
                    {
                        "product": item.product,
                        "quantity": item.quantity,
                        "unit_price": item.product.price,
                        "total": line_total,
                    }
                )

        if not items_data:
            messages.warning(request, " No hay productos para facturar.")
            return redirect("table_orders", table_id=table.id)

        active_register = CashRegister.get_active()
        if not active_register:
            messages.error(
                request,
                " No hay una caja abierta. Abre un turno en 'Caja' antes de facturar.",
            )
            return redirect("table_orders", table_id=table.id)

        amount_received = None
        received_currency = "NIO"
        received_foreign_amount = None
        exchange_rate = None
        if payment_type == "EFECTIVO":
            cash_payment, payment_error = parse_cash_payment(request, subtotal)
            if payment_error:
                messages.error(request, payment_error)
                return render(
                    request,
                    "invoices/invoice_form.html",
                    {
                        "table": table,
                        "items": items_list,
                        "total": total,
                        "is_cashier": is_cashier,
                        "default_exchange_rate": BusinessProfile.get_solo().exchange_rate,
                    },
                )
            amount_received = cash_payment["amount_received"]
            received_currency = cash_payment["currency"]
            received_foreign_amount = cash_payment["foreign_amount"]
            exchange_rate = cash_payment["exchange_rate"]

        # La actualización condicional evita facturar dos veces las mismas comandas.
        updated = Order.objects.filter(
            pk__in=[order.pk for order in orders], is_paid=False
        ).update(is_paid=True)
        if updated != len(orders):
            transaction.set_rollback(True)
            messages.error(
                request,
                " Las comandas de esta mesa ya fueron facturadas. Intenta de nuevo.",
            )
            return redirect("table_orders", table_id=table.id)

        manual_notes = request.POST.get("notes", "").strip()
        auto_notes = ""
        if payment_type == "PENDIENTE":
            auto_notes = (
                f"Factura creada como pendiente el "
                f"{timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M:%S')}"
            )
        combined_notes = (
            f"{manual_notes}\n{auto_notes}".strip() if manual_notes else auto_notes
        )

        invoice = Invoice.objects.create(
            table=table,
            user=request.user,
            cashier=request.user,
            cash_register=active_register,
            subtotal=subtotal,
            total=subtotal,
            payment_type=payment_type,
            amount_received=amount_received,
            received_currency=received_currency,
            received_foreign_amount=received_foreign_amount,
            exchange_rate=exchange_rate,
            notes=combined_notes,
        )

        for item_data in items_data:
            InvoiceItem.objects.create(
                invoice=invoice,
                product=item_data["product"],
                quantity=item_data["quantity"],
                unit_price=item_data["unit_price"],
                total=item_data["total"],
            )

        field_by_payment = {
            "PENDIENTE": "total_pendiente",
            "EFECTIVO": "total_contado",
            "TARJETA": "total_tarjeta_credito",
            "TARJETA_CREDITO": "total_tarjeta_credito",
            "TARJETA_DEBITO": "total_tarjeta_debito",
            "TRANSFERENCIA": "total_transferencia",
        }
        payment_field = field_by_payment.get(payment_type, "total_otros")
        CashRegister.objects.filter(pk=active_register.pk).update(
            total_sales=F("total_sales") + subtotal,
            **{payment_field: F(payment_field) + subtotal},
        )

        if payment_type == "PENDIENTE":
            messages.success(
                request,
                f" Factura #{invoice.invoice_number} guardada como credito - "
                f"Pendiente de cobro.",
            )
        else:
            messages.success(
                request,
                f" Factura #{invoice.invoice_number} cobrada por C$ {subtotal:.2f}",
            )

        return redirect("print_invoice", invoice_id=invoice.id)


@login_required
@user_passes_test(user_can_invoice)
def pre_invoice_table(request, table_id):
    """Muestra una pre-factura imprimible (no fiscal) de una mesa.

    No crea factura, no marca las ordenes como pagadas ni afecta la caja.
    Sirve para cobrar al cliente antes de generar la factura definitiva.
    """
    table = get_object_or_404(Table, id=table_id)
    orders = Order.objects.filter(table=table, is_paid=False).prefetch_related(
        "orderitem_set__product"
    )

    if not orders.exists():
        messages.info(request, f" No hay comandas pendientes para {table.name}.")
        return redirect("table_orders", table_id=table.id)

    consolidated = {}
    waiter = None
    for order in orders:
        if waiter is None:
            waiter = order.user
        for item in order.orderitem_set.all():
            key = item.product.id
            if key in consolidated:
                consolidated[key]["quantity"] += item.quantity
                consolidated[key]["total"] += item.quantity * item.product.price
            else:
                consolidated[key] = {
                    "product": item.product,
                    "quantity": item.quantity,
                    "unit_price": item.product.price,
                    "total": item.quantity * item.product.price,
                }

    items_list = list(consolidated.values())
    total = sum(item["total"] for item in items_list)

    return render(
        request,
        "invoices/print_pre_invoice.html",
        {
            "table": table,
            "items": items_list,
            "total": total,
            "company": BusinessProfile.get_solo(),
            "generated_at": timezone.localtime(timezone.now()),
            "waiter": waiter,
            "back_url": reverse("invoice_table", args=[table.id]),
        },
    )


@login_required
@user_passes_test(user_can_cashier)
def update_invoice_payment(request, invoice_id):
    """Actualiza el tipo de pago de una factura PENDIENTE y la marca como cobrada."""
    invoice = get_object_or_404(Invoice, id=invoice_id)

    if invoice.payment_type != "PENDIENTE":
        messages.error(request, " Esta factura ya fue cobrada.")
        return redirect("cash_register_list")

    if not invoice.table:
        messages.error(request, " La factura no tiene mesa asociada.")
        return redirect("cash_register_list")

    active_register = CashRegister.get_active()
    if not active_register:
        messages.error(
            request,
            " No hay una caja abierta. Abre un turno en 'Caja' antes de cobrar.",
        )
        return redirect("cash_register_list")

    if request.method == "POST":
        payment_type = request.POST.get("payment_type", "EFECTIVO")

        if (
            payment_type not in dict(Invoice.PAYMENT_TYPES)
            or payment_type == "PENDIENTE"
        ):
            messages.error(request, " Debe seleccionar un tipo de pago valido.")
            return redirect("update_invoice_payment", invoice_id=invoice_id)

        amount_received = None
        received_currency = "NIO"
        received_foreign_amount = None
        exchange_rate = None
        if payment_type == "EFECTIVO":
            cash_payment, payment_error = parse_cash_payment(request, invoice.total)
            if payment_error:
                messages.error(request, payment_error)
                return redirect("update_invoice_payment", invoice_id=invoice_id)
            amount_received = cash_payment["amount_received"]
            received_currency = cash_payment["currency"]
            received_foreign_amount = cash_payment["foreign_amount"]
            exchange_rate = cash_payment["exchange_rate"]

        manual_notes = request.POST.get("notes", "").strip()
        payment_datetime = timezone.localtime(timezone.now()).strftime(
            "%d/%m/%Y %H:%M:%S"
        )
        payment_label = dict(Invoice.PAYMENT_TYPES).get(payment_type, payment_type)
        auto_notes = (
            f"Pagado el {payment_datetime} via {payment_label} - "
            f"Cajero: {request.user.username}"
        )
        combined_notes = (
            f"{manual_notes}\n{auto_notes}".strip() if manual_notes else auto_notes
        )

        payment_field = {
            "EFECTIVO": "total_contado",
            "TARJETA": "total_tarjeta_credito",
            "TARJETA_CREDITO": "total_tarjeta_credito",
            "TARJETA_DEBITO": "total_tarjeta_debito",
            "TRANSFERENCIA": "total_transferencia",
        }.get(payment_type, "total_otros")

        with transaction.atomic():
            previous_register_id = (
                Invoice.objects.filter(pk=invoice.pk)
                .values_list("cash_register_id", flat=True)
                .first()
            )
            payment_date = timezone.now()
            updated = Invoice.objects.filter(
                pk=invoice.pk, payment_type="PENDIENTE"
            ).update(
                payment_type=payment_type,
                amount_received=amount_received,
                received_currency=received_currency,
                received_foreign_amount=received_foreign_amount,
                exchange_rate=exchange_rate,
                payment_date=payment_date,
                notes=combined_notes,
                cash_register=active_register,
            )
            if not updated:
                transaction.set_rollback(True)
                messages.error(request, " Esta factura ya fue cobrada.")
                return redirect("cash_register_list")

            if previous_register_id == active_register.pk:
                CashRegister.objects.filter(pk=active_register.pk).update(
                    total_pendiente=F("total_pendiente") - invoice.total,
                    **{payment_field: F(payment_field) + invoice.total},
                )
            else:
                if previous_register_id:
                    CashRegister.objects.filter(pk=previous_register_id).update(
                        total_sales=F("total_sales") - invoice.total,
                        total_pendiente=F("total_pendiente") - invoice.total,
                    )
                CashRegister.objects.filter(pk=active_register.pk).update(
                    total_sales=F("total_sales") + invoice.total,
                    **{payment_field: F(payment_field) + invoice.total},
                )

        messages.success(
            request,
            f" Factura #{invoice.invoice_number} cobrada por C$ {invoice.total:.2f}",
        )
        return redirect("print_invoice", invoice_id=invoice.id)

    return render(
        request,
        "invoices/update_payment.html",
        {
            "invoice": invoice,
            "default_exchange_rate": BusinessProfile.get_solo().exchange_rate,
        },
    )


@login_required
@user_passes_test(user_can_view_invoices)
def invoice_list(request):
    """Reporte de facturas con filtros por rango de fechas."""
    start, end = parse_date_range(request)
    context = {"start": start, "end": end}
    return render(request, "invoices/invoice_list.html", context)


@login_required
@user_passes_test(user_can_view_invoices)
def api_invoices(request):
    """API JSON: Lista de facturas con paginación y filtros."""
    start, end = parse_date_range(request)

    invoices = Invoice.objects.select_related("table", "user", "cashier").filter(
        created_at__gte=start, created_at__lte=end
    )

    search = request.GET.get("search", "").strip()
    if search:
        invoices = invoices.filter(
            Q(invoice_number__icontains=search)
            | Q(table__name__icontains=search)
            | Q(user__username__icontains=search)
            | Q(cashier__username__icontains=search)
        )

    sort = request.GET.get("sort", "")
    sort_field_map = {
        "invoice_number": "invoice_number",
        "created_at": "created_at",
        "table": "table__name",
        "user": "user__username",
        "cashier": "cashier__username",
        "total": "total",
        "payment_type": "payment_type",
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
    invoices = invoices.order_by(sort_field or "-created_at")

    page, limit = parse_pagination(request)

    if limit == 0:
        items = list(
            invoices.values(
                "id",
                "invoice_number",
                "table__name",
                "user__username",
                "cashier__username",
                "total",
                "payment_type",
                "created_at",
            )
        )
        for item in items:
            item["table"] = item.pop("table__name") or "Sin mesa"
            item["user"] = item.pop("user__username") or "—"
            item["cashier"] = item.pop("cashier__username") or "—"
            item["created_at"] = (
                item["created_at"].strftime("%d/%m/%Y %H:%M")
                if item["created_at"]
                else ""
            )
        return JsonResponse({"count": len(items), "results": items})

    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    items = list(
        invoices.values(
            "id",
            "invoice_number",
            "table__name",
            "user__username",
            "cashier__username",
            "total",
            "payment_type",
            "created_at",
        )[start_idx:end_idx]
    )

    for item in items:
        item["table"] = item.pop("table__name") or "Sin mesa"
        item["user"] = item.pop("user__username") or "—"
        item["cashier"] = item.pop("cashier__username") or "—"
        item["created_at"] = (
            item["created_at"].strftime("%d/%m/%Y %H:%M") if item["created_at"] else ""
        )

    return JsonResponse({"count": invoices.count(), "results": items})


@login_required
@user_passes_test(user_can_view_invoices)
def print_invoice(request, invoice_id):
    """Imprime una factura en formato térmico."""
    invoice = get_object_or_404(Invoice, id=invoice_id)
    items = invoice.get_items()
    company = BusinessProfile.get_solo()

    return render(
        request,
        "invoices/print_invoice.html",
        {
            "invoice": invoice,
            "items": items,
            "company": company,
            # Al terminar de imprimir se vuelve a la lista de mesas,
            # igual que el boton "Cambiar Mesa" de la vista de comanda.
            "back_url": reverse("table_list"),
        },
    )


@login_required
@user_passes_test(user_can_manage_cash_register)
def print_cash_register(request, register_id):
    """Imprime el arqueo de caja en formato térmico."""
    cash_register = get_object_or_404(CashRegister, id=register_id)
    company = BusinessProfile.get_solo()

    expected = cash_register.opening_amount + cash_register.total_contado
    total_cobrado = (
        cash_register.total_contado
        + cash_register.total_tarjeta_credito
        + cash_register.total_tarjeta_debito
        + cash_register.total_transferencia
        + cash_register.total_otros
    )

    return render(
        request,
        "cash/print_cash_register.html",
        {
            "register": cash_register,
            "company": company,
            "expected": expected,
            "total_cobrado": total_cobrado,
            "foreign_cash": get_foreign_cash_summary(cash_register),
            "back_url": reverse("cash_register_list"),
        },
    )


def get_foreign_cash_summary(cash_register):
    """
    Resumen informativo de los pagos en dólares del turno.

    La venta se contabiliza en C$; aquí solo se muestran los dólares recibidos
    y el vuelto entregado en córdobas para el conteo físico de caja.
    """
    invoices = Invoice.objects.filter(
        cash_register=cash_register,
        payment_type="EFECTIVO",
        received_currency="USD",
    )
    usd_total = Decimal("0")
    change_total = Decimal("0")
    count = 0
    for invoice in invoices:
        usd_total += invoice.received_foreign_amount or Decimal("0")
        change_total += invoice.change_amount or Decimal("0")
        count += 1
    if not count:
        return None
    return {"count": count, "usd_total": usd_total, "change_total": change_total}


# ==========================
# 💰 ARQUEO DE CAJA
# ==========================


@login_required
@user_passes_test(user_can_manage_cash_register)
def cash_register_list(request):
    """Lista todos los arqueos de caja con paginacion."""
    from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator

    cash_registers = CashRegister.objects.select_related("user").order_by("-id")
    paginator = Paginator(cash_registers, 25)
    page = request.GET.get("page", 1)

    try:
        registers_page = paginator.page(page)
    except (PageNotAnInteger, EmptyPage):
        registers_page = paginator.page(1)

    active = CashRegister.get_active()
    active_expected = None
    if active:
        active_expected = active.opening_amount + active.total_contado

    return render(
        request,
        "cash/register_list.html",
        {
            "cash_registers": registers_page,
            "active_register": active,
            "active_expected": active_expected,
        },
    )


@login_required
@user_passes_test(user_can_manage_cash_register)
def cash_pending_invoices(request):
    """Lista todas las facturas pendientes de cobro."""
    pending = (
        Invoice.objects.filter(payment_type="PENDIENTE")
        .select_related("table", "user", "cashier")
        .order_by("-created_at")
    )
    total_pending = sum(inv.total for inv in pending)
    return render(
        request,
        "cash/pending_invoices.html",
        {"invoices": pending, "total_pending": total_pending},
    )


@login_required
@user_passes_test(user_can_manage_cash_register)
def cash_register_open(request):
    """Abre un nuevo turno de caja."""
    if request.method == "POST":
        try:
            opening_amount = parse_finite_decimal(
                request.POST.get("opening_amount", "0")
            )
        except ValueError:
            messages.error(request, " Monto de apertura inválido.")
            return redirect("cash_register_open")
        if opening_amount < 0:
            messages.error(request, " El monto de apertura no puede ser negativo.")
            return redirect("cash_register_open")

        try:
            with transaction.atomic():
                active = (
                    CashRegister.objects.select_for_update()
                    .filter(closing_time__isnull=True)
                    .order_by("-created_at", "-id")
                    .first()
                )
                if active:
                    messages.info(
                        request,
                        f" Ya hay un turno abierto desde {active.created_at.strftime('%H:%M')}",
                    )
                    return redirect("cash_register_detail", register_id=active.id)

                cash_register = CashRegister.objects.create(
                    user=request.user,
                    opening_amount=opening_amount,
                )
        except IntegrityError:
            active = CashRegister.get_active()
            if active:
                messages.info(
                    request,
                    f" Ya hay un turno abierto desde {active.created_at.strftime('%H:%M')}",
                )
                return redirect("cash_register_detail", register_id=active.id)
            messages.error(request, " No se pudo abrir el turno. Intenta de nuevo.")
            return redirect("cash_register_open")

        messages.success(
            request, f" Turno #{cash_register.id} abierto con C$ {opening_amount:.2f}"
        )
        return redirect("cash_register_detail", register_id=cash_register.id)

    active = CashRegister.get_active()
    if active:
        messages.info(
            request,
            f" Ya hay un turno abierto desde {active.created_at.strftime('%H:%M')}",
        )
        return redirect("cash_register_detail", register_id=active.id)

    return render(request, "cash/register_open.html")


@login_required
@user_passes_test(user_can_manage_cash_register)
def cash_register_detail(request, register_id):
    """Muestra el detalle del arqueo actual."""
    cash_register = get_object_or_404(CashRegister, id=register_id)

    end_time = (
        cash_register.closing_time if cash_register.closing_time else timezone.now()
    )
    # Las facturas históricas no tienen turno; se ubican por fecha.
    invoices = (
        Invoice.objects.filter(
            Q(cash_register=cash_register)
            | Q(
                cash_register__isnull=True,
                created_at__gte=cash_register.created_at,
                created_at__lte=end_time,
            )
        )
        .select_related("table", "cashier")
        .order_by("-created_at")
    )

    expected = cash_register.opening_amount + cash_register.total_contado
    total_cobrado = (
        cash_register.total_contado
        + cash_register.total_tarjeta_credito
        + cash_register.total_tarjeta_debito
        + cash_register.total_transferencia
        + cash_register.total_otros
    )

    return render(
        request,
        "cash/register_detail.html",
        {
            "register": cash_register,
            "invoices": invoices,
            "expected": expected,
            "total_cobrado": total_cobrado,
            "foreign_cash": get_foreign_cash_summary(cash_register),
        },
    )


@login_required
@user_passes_test(user_can_manage_cash_register)
def cash_register_close(request, register_id):
    """Cierra un turno de caja."""
    cash_register = get_object_or_404(CashRegister, id=register_id)

    if cash_register.closing_time:
        messages.info(request, " Este turno ya está cerrado.")
        return redirect("cash_register_list")

    if request.method == "POST":
        try:
            closing_amount = parse_finite_decimal(
                request.POST.get("closing_amount", "0")
            )
        except ValueError:
            messages.error(request, " Monto de cierre inválido.")
            return redirect("cash_register_close", register_id=register_id)
        if closing_amount < 0:
            messages.error(request, " El monto de cierre no puede ser negativo.")
            return redirect("cash_register_close", register_id=register_id)

        notes = request.POST.get("notes", "").strip()

        cash_register.closing_amount = closing_amount
        cash_register.closing_time = timezone.now()
        cash_register.notes = notes
        cash_register.save()

        expected = cash_register.opening_amount + cash_register.total_contado
        difference = closing_amount - expected

        if difference == 0:
            messages.success(request, " Turno cerrado. ¡Caja cuadrada!")
        elif difference > 0:
            messages.warning(request, f" Sobran C$ {difference:.2f} en caja.")
        else:
            messages.warning(request, f" Faltan C$ {abs(difference):.2f} en caja.")

        return redirect("cash_register_list")

    expected = cash_register.opening_amount + cash_register.total_contado
    return render(
        request,
        "cash/register_close.html",
        {
            "register": cash_register,
            "expected": expected,
            "foreign_cash": get_foreign_cash_summary(cash_register),
        },
    )


@login_required
def api_cash_register_status(request):
    """API: Retorna si hay un turno activo."""
    active = CashRegister.get_active()
    if active:
        data = {
            "active": True,
            "id": active.id,
            "user": active.user.username if active.user else "—",
            "opening_amount": float(active.opening_amount),
            "total_sales": float(active.total_sales),
            "total_contado": float(active.total_contado),
            "total_pendiente": float(active.total_pendiente),
            "created_at": active.created_at.strftime("%H:%M"),
        }
    else:
        data = {"active": False}
    return JsonResponse(data)


# ==========================
# 🛒 COMPRAS DE INGREDIENTES
# ==========================


@login_required
@user_passes_test(user_can_view_inventory)
def purchase_list(request):
    """Lista todas las compras de ingredientes."""
    suppliers = Supplier.objects.filter(is_deleted=False).order_by("name")
    warehouses = Warehouse.objects.all()
    return render(
        request,
        "inventory/purchase_list.html",
        {
            "suppliers": suppliers,
            "warehouses": warehouses,
        },
    )


@login_required
@user_passes_test(user_can_add_inventory_movement)
def purchase_create(request):
    """Crea una nueva compra de ingredientes."""
    import json

    suppliers = Supplier.objects.filter(is_deleted=False).order_by("name")
    warehouses = Warehouse.objects.all()
    ingredients = Ingredient.objects.all().order_by("name")
    purchase_require_cost = BusinessProfile.get_solo().purchase_require_cost

    if request.method == "POST":
        supplier_id = request.POST.get("supplier")
        warehouse_id = request.POST.get("warehouse")
        purchase_type = request.POST.get("purchase_type", "CASH")
        order_date_str = request.POST.get("order_date", "")
        reference_number = request.POST.get("reference_number", "")
        notes = request.POST.get("notes", "")
        items_json = request.POST.get("items_json", "[]")

        try:
            supplier = Supplier.objects.get(id=supplier_id)
            warehouse = Warehouse.objects.get(id=warehouse_id)
        except (Supplier.DoesNotExist, Warehouse.DoesNotExist):
            messages.error(request, " Proveedor o bodega inválidos.")
            return redirect("purchase_create")

        try:
            items_data = json.loads(items_json)
        except json.JSONDecodeError:
            messages.error(request, " Datos de ingredientes inválidos.")
            return redirect("purchase_create")

        if not items_data:
            messages.error(request, " Debes agregar al menos un ingrediente.")
            return redirect("purchase_create")

        order_date = None
        if order_date_str:
            try:
                order_date = datetime.strptime(order_date_str, "%Y-%m-%d").date()
            except ValueError:
                order_date = timezone.localdate()
        else:
            order_date = timezone.localdate()

        # Valida los items del formulario y reporta todos los errores juntos
        valid_items = []
        errors = []

        for item_data in items_data:
            if not isinstance(item_data, dict):
                continue

            ingredient_id = item_data.get("id")
            if not ingredient_id:
                continue

            item_name = str(item_data.get("name", "")).strip() or "Ingrediente"

            try:
                qty = parse_finite_decimal(item_data.get("qty", "0"))
            except ValueError:
                errors.append(f"{item_name}: cantidad inválida.")
                continue

            if qty <= 0:
                errors.append(f"{item_name}: la cantidad debe ser mayor a cero.")
                continue

            unit_cost = Decimal("0")
            if purchase_require_cost:
                try:
                    unit_cost = parse_finite_decimal(item_data.get("unit_cost", "0"))
                except ValueError:
                    errors.append(f"{item_name}: costo inválido.")
                    continue
                if unit_cost <= 0:
                    errors.append(
                        f"{item_name}: el costo unitario debe ser mayor a cero."
                    )
                    continue

            try:
                ingredient = Ingredient.objects.get(id=ingredient_id, is_deleted=False)
            except (Ingredient.DoesNotExist, ValueError):
                errors.append(f"{item_name}: el ingrediente no existe o fue eliminado.")
                continue

            valid_items.append((ingredient, qty, unit_cost))

        if errors:
            for error in errors:
                messages.error(request, f" {error}")
            return redirect("purchase_create")

        with transaction.atomic():
            purchase = Purchase.objects.create(
                supplier=supplier,
                warehouse=warehouse,
                purchase_type=purchase_type,
                order_date=order_date,
                reference_number=reference_number,
                notes=notes,
                created_by=request.user,
            )

            item_count = 0
            total = Decimal("0")

            for ingredient, qty, unit_cost in valid_items:
                subtotal_item = qty * unit_cost

                PurchaseItem.objects.create(
                    purchase=purchase,
                    ingredient=ingredient,
                    quantity=qty,
                    unit_cost=unit_cost,
                )

                IngredientMovement.objects.create(
                    ingredient=ingredient,
                    quantity=qty,
                    user=request.user,
                    reason=f"Compra #{purchase.id} - {supplier.name}",
                )

                total += subtotal_item
                item_count += 1

            if item_count == 0:
                purchase.delete()
                messages.error(
                    request,
                    " Debes agregar al menos un ingrediente con cantidad.",
                )
                return redirect("purchase_create")

            purchase.subtotal = total
            purchase.total_amount = total
            purchase.save()

        messages.success(
            request, f" Compra #{purchase.id} registrada con {item_count} ingredientes."
        )
        return redirect("purchase_detail", purchase_id=purchase.id)

    return render(
        request,
        "inventory/purchase_form.html",
        {
            "suppliers": suppliers,
            "warehouses": warehouses,
            "ingredient_types": Ingredient.INGREDIENT_TYPES,
            "ingredients": ingredients,
            "ingredients_without_warehouse": ingredients.filter(warehouse__isnull=True),
            "purchase_require_cost": purchase_require_cost,
        },
    )


@login_required
@user_passes_test(user_can_add_inventory_movement)
def purchase_edit(request, purchase_id):
    """Edita los costos unitarios de una compra sin cambiar cantidades."""
    purchase = get_object_or_404(Purchase, id=purchase_id)

    if purchase.status == "CANCELED":
        messages.warning(request, " No se puede editar una compra cancelada.")
        return redirect("purchase_detail", purchase_id=purchase.id)

    items = list(purchase.items.select_related("ingredient").all())
    purchase_require_cost = BusinessProfile.get_solo().purchase_require_cost

    if request.method == "POST":
        errors = []
        new_costs = {}

        for item in items:
            raw_cost = request.POST.get(f"unit_cost_{item.id}", "").strip()
            try:
                unit_cost = parse_finite_decimal(raw_cost)
            except ValueError:
                errors.append(f"{item.ingredient.name}: costo inválido.")
                continue

            if unit_cost < 0 or (purchase_require_cost and unit_cost == 0):
                if purchase_require_cost:
                    errors.append(
                        f"{item.ingredient.name}: el costo unitario debe ser mayor a cero."
                    )
                else:
                    errors.append(
                        f"{item.ingredient.name}: el costo no puede ser negativo."
                    )
                continue

            new_costs[item.id] = unit_cost

        if errors:
            for error in errors:
                messages.error(request, f" {error}")
        else:
            with transaction.atomic():
                total = Decimal("0")
                for item in items:
                    item.unit_cost = new_costs[item.id]
                    item.save()
                    total += item.subtotal

                purchase.subtotal = total
                purchase.total_amount = total
                purchase.save()

            messages.success(
                request, f" Compra #{purchase.id} actualizada correctamente."
            )
            return redirect("purchase_detail", purchase_id=purchase.id)

    return render(
        request,
        "inventory/purchase_edit.html",
        {
            "purchase": purchase,
            "items": items,
            "purchase_require_cost": purchase_require_cost,
        },
    )


@login_required
@user_passes_test(user_can_view_inventory)
def purchase_detail(request, purchase_id):
    """Muestra el detalle de una compra."""
    purchase = get_object_or_404(Purchase, id=purchase_id)
    items = purchase.items.select_related("ingredient").all()
    movements = IngredientMovement.objects.filter(
        reason__startswith=f"Compra #{purchase.id} "
    ).order_by("-created_at")
    return render(
        request,
        "inventory/purchase_detail.html",
        {
            "purchase": purchase,
            "items": items,
            "movements": movements,
        },
    )


@login_required
@user_passes_test(user_can_add_inventory_movement)
@require_POST
def purchase_cancel(request, purchase_id):
    """Cancela una compra y revierte los movimientos de inventario."""
    purchase = get_object_or_404(Purchase, id=purchase_id)

    if purchase.status == "CANCELED":
        messages.warning(request, " Esta compra ya está cancelada.")
        return redirect("purchase_detail", purchase_id=purchase.id)

    if purchase.status == "COMPLETED":
        messages.warning(request, " No se puede cancelar una compra completada.")
        return redirect("purchase_detail", purchase_id=purchase.id)

    with transaction.atomic():
        for item in purchase.items.all():
            IngredientMovement.objects.create(
                ingredient=item.ingredient,
                quantity=-item.quantity,
                user=request.user,
                reason=f"Cancelación de Compra #{purchase.id}",
            )

        purchase.cancel()

    messages.success(
        request, f" Compra #{purchase.id} cancelada. Inventario revertido."
    )
    return redirect("purchase_list")


@login_required
@user_passes_test(user_can_add_inventory_movement)
@require_POST
def purchase_mark_paid(request, purchase_id):
    """Marca una compra a crédito como pagada (cambia a contado)."""
    purchase = get_object_or_404(Purchase, id=purchase_id)

    if purchase.purchase_type != "CREDIT":
        messages.warning(request, " Esta compra no es a crédito.")
        return redirect("purchase_detail", purchase_id=purchase.id)

    with transaction.atomic():
        purchase.purchase_type = "CASH"
        purchase.status = "COMPLETED"
        purchase.save()

    messages.success(request, f" Compra #{purchase.id} marcada como pagada.")
    return redirect("purchase_list")


@login_required
@user_passes_test(user_can_view_inventory)
def api_purchases(request):
    """API endpoint para listar compras con GridJS."""
    queryset = Purchase.objects.select_related("supplier", "warehouse", "created_by")

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(supplier__name__icontains=search) | Q(reference_number__icontains=search)
        )

    supplier_id = request.GET.get("supplier", "").strip()
    if supplier_id:
        queryset = queryset.filter(supplier_id=supplier_id)

    status = request.GET.get("status", "").strip()
    if status:
        queryset = queryset.filter(status=status)

    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            date_from_parsed = datetime.strptime(date_from, "%Y-%m-%d").date()
            queryset = queryset.filter(order_date__gte=date_from_parsed)
        except ValueError:
            pass

    sort = request.GET.get("sort", "")
    sort_field_map = {
        "order_date": "order_date",
        "supplier__name": "supplier__name",
        "warehouse__name": "warehouse__name",
        "purchase_type": "purchase_type",
        "total_amount": "total_amount",
    }
    if sort:
        try:
            field, direction = sort.split(",")
        except ValueError:
            field = None
        if field in sort_field_map:
            sort_field = sort_field_map[field]
            if direction == "desc":
                sort_field = f"-{sort_field}"
            queryset = queryset.order_by(sort_field)

    page, limit = parse_pagination(request)
    start = (page - 1) * limit
    end = start + limit
    items = list(
        queryset.values(
            "id",
            "supplier__name",
            "warehouse__name",
            "purchase_type",
            "total_amount",
            "status",
            "order_date",
            "created_at",
        )[start:end]
    )

    return JsonResponse({"count": queryset.count(), "results": items})


@login_required
@user_passes_test(user_can_view_inventory)
def api_suppliers(request):
    """API endpoint para listar proveedores."""
    queryset = Supplier.objects.all()

    search = request.GET.get("search", "").strip()
    if search:
        queryset = queryset.filter(name__icontains=search)

    items = list(queryset.values("id", "name", "contact_name", "phone", "email"))
    return JsonResponse({"count": queryset.count(), "results": items})


# ==========================
# 📦 GESTIÓN DE PROVEEDORES
# ==========================


@login_required
@user_passes_test(user_can_add_inventory_movement)
def supplier_list(request):
    """Lista todos los proveedores."""
    suppliers = Supplier.objects.all().order_by("name")
    return render(request, "inventory/supplier_list.html", {"suppliers": suppliers})


@login_required
@user_passes_test(user_can_add_inventory_movement)
def supplier_create(request):
    """Crea un nuevo proveedor."""
    if request.method == "POST":
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        name = request.POST.get("name", "").strip()
        contact_name = request.POST.get("contact_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        email = request.POST.get("email", "").strip()
        address = request.POST.get("address", "").strip()

        if not name:
            error = "El nombre del proveedor es requerido."
            if is_ajax:
                return JsonResponse({"success": False, "error": error}, status=400)
            messages.error(request, f" {error}")
            return redirect("supplier_create")

        if Supplier.objects.filter(name__iexact=name).exists():
            error = "Ya existe un proveedor con ese nombre."
            if is_ajax:
                return JsonResponse({"success": False, "error": error}, status=400)
            messages.error(request, f" {error}")
            return redirect("supplier_create")

        try:
            supplier = Supplier.objects.create(
                name=name,
                contact_name=contact_name,
                phone=phone,
                email=email,
                address=address,
            )
        except IntegrityError:
            error = "Ya existe un proveedor con ese nombre."
            if is_ajax:
                return JsonResponse({"success": False, "error": error}, status=400)
            messages.error(request, f" {error}")
            return redirect("supplier_create")

        if is_ajax:
            return JsonResponse(
                {
                    "success": True,
                    "supplier": {
                        "id": supplier.id,
                        "name": supplier.name,
                        "contact_name": supplier.contact_name,
                        "phone": supplier.phone,
                        "email": supplier.email,
                    },
                }
            )

        messages.success(request, f" Proveedor '{supplier.name}' creado exitosamente.")
        return redirect("supplier_list")

    return render(request, "inventory/supplier_form.html", {"supplier": None})


@login_required
@user_passes_test(user_can_add_inventory_movement)
def supplier_edit(request, supplier_id):
    """Edita un proveedor existente."""
    supplier = get_object_or_404(Supplier, id=supplier_id)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        contact_name = request.POST.get("contact_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        email = request.POST.get("email", "").strip()
        address = request.POST.get("address", "").strip()

        if not name:
            messages.error(request, " El nombre del proveedor es requerido.")
            return redirect("supplier_edit", supplier_id=supplier_id)

        if Supplier.objects.filter(name__iexact=name).exclude(id=supplier_id).exists():
            messages.error(request, " Ya existe un proveedor con ese nombre.")
            return redirect("supplier_edit", supplier_id=supplier_id)

        supplier.name = name
        supplier.contact_name = contact_name
        supplier.phone = phone
        supplier.email = email
        supplier.address = address
        try:
            supplier.save()
        except IntegrityError:
            messages.error(request, " Ya existe un proveedor con ese nombre.")
            return redirect("supplier_edit", supplier_id=supplier_id)

        messages.success(
            request, f" Proveedor '{supplier.name}' actualizado exitosamente."
        )
        return redirect("supplier_list")

    return render(request, "inventory/supplier_form.html", {"supplier": supplier})


@login_required
@user_passes_test(user_can_add_inventory_movement)
def supplier_delete(request, supplier_id):
    """Elimina un proveedor (soft delete)."""
    supplier = get_object_or_404(Supplier, id=supplier_id)

    if request.method == "POST":
        supplier.soft_delete()
        messages.success(request, f" Proveedor '{supplier.name}' eliminado.")
        return redirect("supplier_list")

    return render(
        request,
        "inventory/supplier_confirm_delete.html",
        {"supplier": supplier},
    )


@login_required
@user_passes_test(user_can_add_inventory_movement)
@require_POST
def supplier_restore(request, supplier_id):
    """Restaura un proveedor eliminado."""
    supplier = get_object_or_404(Supplier.all_objects, id=supplier_id)
    if Supplier.objects.filter(name__iexact=supplier.name).exists():
        messages.error(
            request,
            " Ya existe un proveedor activo con ese nombre; renómbralo antes de restaurar.",
        )
        return redirect("supplier_list")
    try:
        supplier.restore()
    except IntegrityError:
        messages.error(
            request,
            " Ya existe un proveedor activo con ese nombre; renómbralo antes de restaurar.",
        )
        return redirect("supplier_list")
    messages.success(request, f" Proveedor '{supplier.name}' restaurado.")
    return redirect("supplier_list")
