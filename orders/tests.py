from decimal import Decimal

from django.test import TestCase

from .models import (
    Ingredient,
    IngredientMovement,
    Invoice,
    Order,
    OrderItem,
    Product,
    ProductIngredient,
    Table,
)


class OrderItemInventoryTests(TestCase):
    """El inventario se ajusta una sola vez y se revierte al borrar."""

    def setUp(self):
        self.ingredient = Ingredient.objects.create(
            name="Harina", stock_quantity=Decimal("100"), unit="kg"
        )
        self.product = Product.objects.create(name="Pan", price=Decimal("5"))
        ProductIngredient.objects.create(
            product=self.product, ingredient=self.ingredient, quantity=Decimal("2")
        )
        self.table = Table.objects.create(name="M1")
        self.order = Order.objects.create(table=self.table)

    def test_create_deducts_once_edit_applies_delta_delete_restores(self):
        item = OrderItem.objects.create(
            order=self.order, product=self.product, quantity=3
        )
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock_quantity, Decimal("94"))

        item.save()  # re-guardar sin cambios: no debe descontar de nuevo
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock_quantity, Decimal("94"))

        item.quantity = 5  # delta +2 -> descuenta 4
        item.save()
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock_quantity, Decimal("90"))

        item.delete()  # restaura 10
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock_quantity, Decimal("100"))


class IngredientMovementTests(TestCase):
    def test_movement_updates_stock(self):
        ing = Ingredient.objects.create(
            name="Arroz", stock_quantity=Decimal("10"), unit="kg"
        )
        IngredientMovement.objects.create(ingredient=ing, quantity=Decimal("5"))
        ing.refresh_from_db()
        self.assertEqual(ing.stock_quantity, Decimal("15"))


class InvoiceNumberTests(TestCase):
    def test_sequential_unique_numbers(self):
        first = Invoice.objects.create(total=Decimal("10"))
        second = Invoice.objects.create(total=Decimal("20"))
        self.assertEqual(first.invoice_number, 1)
        self.assertEqual(second.invoice_number, 2)
