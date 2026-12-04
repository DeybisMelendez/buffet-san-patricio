from django.db import migrations, models


def assign_sort_order(apps, schema_editor):
    """Asigna un índice inicial de 10 en 10 a los productos existentes."""
    Product = apps.get_model("orders", "Product")
    sort_order = 10
    for product in Product.objects.order_by("name"):
        product.sort_order = sort_order
        product.save(update_fields=["sort_order"])
        sort_order += 10


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0015_add_recipe_execution_report"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="sort_order",
            field=models.PositiveIntegerField(
                db_index=True, default=0, verbose_name="Índice"
            ),
        ),
        migrations.AlterModelOptions(
            name="product",
            options={"ordering": ["sort_order", "name"]},
        ),
        migrations.RunPython(assign_sort_order, migrations.RunPython.noop),
    ]
