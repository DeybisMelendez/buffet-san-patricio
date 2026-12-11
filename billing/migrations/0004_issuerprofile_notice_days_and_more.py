# Separación de los días de aviso respecto a la fecha de vencimiento:
# - La factura vence al finalizar el periodo contratado (period_end).
# - `notice_days` define cuántos días antes se comienza a recordar el pago.

from django.db import migrations, models
from django.utils import timezone


def sync_due_dates(apps, schema_editor):
    """Alinea la fecha de vencimiento con el fin del periodo contratado."""
    BillingInvoice = apps.get_model("billing", "BillingInvoice")

    for invoice in BillingInvoice.objects.filter(period_end__isnull=False):
        if invoice.due_date != invoice.period_end:
            invoice.due_date = invoice.period_end
            invoice.save(update_fields=["due_date"])


def restore_due_dates(apps, schema_editor):
    """Deshace el ajuste devolviendo el vencimiento a su valor original."""
    BillingInvoice = apps.get_model("billing", "BillingInvoice")
    IssuerProfile = apps.get_model("billing", "IssuerProfile")

    issuer = IssuerProfile.objects.filter(pk=1).first()
    days = issuer.payment_days if issuer else 30

    for invoice in BillingInvoice.objects.filter(period_start__isnull=False):
        invoice.due_date = invoice.issue_date + timezone.timedelta(days=days)
        invoice.save(update_fields=["due_date"])


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0003_remove_billinginvoice_client_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="issuerprofile",
            name="notice_days",
            field=models.PositiveIntegerField(
                default=5,
                help_text="Días antes del vencimiento en que se comienza a recordar el pago.",
                verbose_name="Días de aviso",
            ),
        ),
        migrations.AlterField(
            model_name="issuerprofile",
            name="payment_days",
            field=models.PositiveIntegerField(
                default=30,
                help_text=(
                    "Duración en días del periodo de servicio contratado. "
                    "La factura vence al finalizar el periodo."
                ),
                verbose_name="Días del periodo",
            ),
        ),
        migrations.RunPython(sync_due_dates, restore_due_dates),
    ]
