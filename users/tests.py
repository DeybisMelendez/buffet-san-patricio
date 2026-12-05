from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase

from .models import Role


class RoleRenameTests(TestCase):
    def test_rename_keeps_group_users(self):
        role = Role.objects.create(name="Cajero")
        group = Group.objects.get(name="Cajero")
        user = get_user_model().objects.create_user(username="c1", password="x")
        user.groups.add(group)

        role.name = "Caja"
        role.save()

        self.assertFalse(Group.objects.filter(name="Cajero").exists())
        self.assertTrue(Group.objects.filter(name="Caja").exists())
        new_group = Group.objects.get(name="Caja")
        self.assertTrue(new_group.user_set.filter(username="c1").exists())
