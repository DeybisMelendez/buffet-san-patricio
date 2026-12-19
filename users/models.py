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

        self.sync_group()

    def sync_group(self):
        """Sincroniza el grupo de Django con los permisos actuales del rol."""
        group, _ = Group.objects.get_or_create(name=self.name)
        group.permissions.set(self.permissions.all())
        return group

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
        grouped = {}
        permissions = (
            Permission.objects.select_related("content_type")
            .filter(content_type__app_label__in=["orders", "auth"])
            .exclude(content_type__model="permission")
            .order_by("content_type__app_label", "content_type__model", "codename")
        )
        for perm in permissions:
            label = f"{perm.content_type.app_label}.{perm.content_type.model}"
            grouped.setdefault(label, []).append(perm)
        return grouped
