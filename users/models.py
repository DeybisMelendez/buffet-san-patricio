"""
Modelos para gestión de roles y permisos configurables.
"""

from django.contrib.auth.models import Group, Permission
from django.db import models


class Role(models.Model):
    """
    Rol configurable con permisos personalizados.
    Sincroniza con Django Groups para compatibilidad con el sistema de auth.
    """

    name = models.CharField(
        max_length=150,
        unique=True,
        verbose_name="Nombre del rol",
    )
    description = models.TextField(
        blank=True,
        verbose_name="Descripción",
    )
    permissions = models.ManyToManyField(
        Permission,
        blank=True,
        verbose_name="Permisos",
        related_name="roles",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Activo",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Rol"
        verbose_name_plural = "Roles"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        old_name = None
        if not is_new:
            old_name = (
                Role.objects.filter(pk=self.pk).values_list("name", flat=True).first()
            )
        super().save(*args, **kwargs)

        if not is_new and old_name and old_name != self.name:
            # Renombra el grupo existente para no dejar a sus usuarios colgados.
            Group.objects.filter(name=old_name).update(name=self.name)

        group, _ = Group.objects.get_or_create(name=self.name)
        group.permissions.set(self.permissions.all())

    def delete(self):
        self.is_active = False
        self.save()

        try:
            group = Group.objects.get(name=self.name)
            group.delete()
        except Group.DoesNotExist:
            pass

    def hard_delete(self):
        super().delete()
        try:
            group = Group.objects.get(name=self.name)
            group.delete()
        except Group.DoesNotExist:
            pass

    @classmethod
    def sync_all_with_groups(cls):
        """Sincroniza todos los roles activos con sus grupos correspondientes."""
        for role in cls.objects.filter(is_active=True):
            role.save()

    @classmethod
    def get_all_permissions(cls):
        """Devuelve todos los permisos disponibles agrupados por modelo."""
        from django.contrib.contenttypes.models import ContentType

        all_permissions = {}
        content_types = ContentType.objects.filter(
            app_label__in=["orders", "auth"]
        ).order_by("app_label", "model")

        for ct in content_types:
            # En auth solo interesan User y Group, no los modelos internos de Django.
            if ct.app_label == "auth" and ct.model not in ("user", "group"):
                continue
            model = ct.model_class()
            if model is None:
                continue
            perms = list(
                Permission.objects.filter(content_type=ct).order_by("codename")
            )
            if perms:
                all_permissions[f"{ct.app_label}.{model.__name__}"] = perms

        return all_permissions
