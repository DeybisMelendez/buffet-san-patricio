"""
Siembra los perfiles iniciales (negocio y emisor) con los valores por defecto.
"""

from django.db import migrations

from core.config import DEFAULT_BUSINESS_INFO


def seed_profiles(apps, schema_editor):
    """Crea el perfil del negocio y el del emisor si no existen."""
    BusinessProfile = apps.get_model("billing", "BusinessProfile")
    IssuerProfile = apps.get_model("billing", "IssuerProfile")

    if not BusinessProfile.objects.filter(pk=1).exists():
        BusinessProfile.objects.create(pk=1, **DEFAULT_BUSINESS_INFO)

    if not IssuerProfile.objects.filter(pk=1).exists():
        IssuerProfile.objects.create(
            pk=1,
            name=DEFAULT_BUSINESS_INFO["name"],
            ruc=DEFAULT_BUSINESS_INFO["ruc"],
            address=DEFAULT_BUSINESS_INFO["address"],
            phone=DEFAULT_BUSINESS_INFO["phone"],
            email=DEFAULT_BUSINESS_INFO["email"],
            slogan=DEFAULT_BUSINESS_INFO["slogan"],
        )


def unseed_profiles(apps, schema_editor):
    """Elimina los perfiles sembrados."""
    BusinessProfile = apps.get_model("billing", "BusinessProfile")
    IssuerProfile = apps.get_model("billing", "IssuerProfile")
    BusinessProfile.objects.filter(pk=1).delete()
    IssuerProfile.objects.filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_profiles, unseed_profiles),
    ]
