# Simplificación de la facturación del servidor:
# - El cliente único y la configuración del cobro mensual pasan a IssuerProfile.
# - Se elimina el modelo BillingClient y las condiciones de pago duplicadas.

from django.db import migrations, models


def copy_client_to_issuer(apps, schema_editor):
    """Copia los datos del cliente existente al perfil del emisor."""
    BillingClient = apps.get_model("billing", "BillingClient")
    IssuerProfile = apps.get_model("billing", "IssuerProfile")

    client = BillingClient.objects.order_by("id").first()
    if client is None:
        return

    issuer, _created = IssuerProfile.objects.get_or_create(pk=1)
    issuer.client_name = client.name
    issuer.client_contact_name = client.contact_name
    issuer.client_ruc = client.ruc
    issuer.client_address = client.address
    issuer.client_phone = client.phone
    issuer.client_email = client.email
    issuer.system_name = client.system_name
    issuer.service_description = client.service_description
    issuer.monthly_amount = client.monthly_amount
    issuer.save()


def restore_issuer_to_client(apps, schema_editor):
    """Deshace la copia creando un cliente a partir del perfil del emisor."""
    BillingClient = apps.get_model("billing", "BillingClient")
    IssuerProfile = apps.get_model("billing", "IssuerProfile")

    issuer = IssuerProfile.objects.filter(pk=1).first()
    if issuer is None or not issuer.client_name:
        return

    BillingClient.objects.create(
        name=issuer.client_name,
        contact_name=issuer.client_contact_name,
        ruc=issuer.client_ruc,
        address=issuer.client_address,
        phone=issuer.client_phone,
        email=issuer.client_email,
        system_name=issuer.system_name,
        service_description=issuer.service_description,
        monthly_amount=issuer.monthly_amount,
        is_active=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0002_seed_profiles"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="billinginvoice",
            name="client",
        ),
        migrations.RemoveField(
            model_name="billinginvoice",
            name="payment_terms",
        ),
        migrations.RemoveField(
            model_name="issuerprofile",
            name="contado_days",
        ),
        migrations.RemoveField(
            model_name="issuerprofile",
            name="credito_days",
        ),
        migrations.RemoveField(
            model_name="issuerprofile",
            name="next_number",
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_address",
            field=models.TextField(
                blank=True, default="", verbose_name="Dirección del cliente"
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_contact_name",
            field=models.CharField(
                blank=True,
                default="",
                max_length=255,
                verbose_name="Persona de contacto",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_email",
            field=models.EmailField(
                blank=True,
                default="",
                max_length=254,
                verbose_name="Correo del cliente",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_name",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Empresa a la que se le factura el mantenimiento del sistema.",
                max_length=255,
                verbose_name="Cliente",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_phone",
            field=models.CharField(
                blank=True,
                default="",
                max_length=64,
                verbose_name="Teléfono del cliente",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="client_ruc",
            field=models.CharField(
                blank=True, default="", max_length=64, verbose_name="RUC del cliente"
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="monthly_amount",
            field=models.DecimalField(
                decimal_places=2, default=0, max_digits=12, verbose_name="Monto mensual"
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="payment_days",
            field=models.PositiveIntegerField(
                default=2,
                help_text="Días entre la emisión y el vencimiento de cada factura.",
                verbose_name="Días para pagar",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="service_description",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Texto base de la línea de la factura. Ejemplo: 'Mantenimiento Sistema'.",
                max_length=255,
                verbose_name="Descripción del servicio",
            ),
        ),
        migrations.AddField(
            model_name="issuerprofile",
            name="system_name",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Nombre del sistema del cliente. Ejemplo: 'Buffet San Patricio'.",
                max_length=255,
                verbose_name="Sistema facturado",
            ),
        ),
        # Copia los datos del cliente antes de eliminar el modelo.
        migrations.RunPython(copy_client_to_issuer, restore_issuer_to_client),
        migrations.DeleteModel(
            name="BillingClient",
        ),
    ]
