import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0016_alter_product_options_product_sort_order"),
    ]

    operations = [
        migrations.AddField(
            model_name="invoice",
            name="cash_register",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="invoices",
                to="orders.cashregister",
                verbose_name="Turno de caja",
            ),
        ),
    ]
