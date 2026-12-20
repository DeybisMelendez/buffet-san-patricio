from django.apps import AppConfig


class UsersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "users"

    def ready(self):
        from django.db.models.signals import post_migrate

        post_migrate.connect(
            self._seed_default_roles,
            sender=self,
            dispatch_uid="users.seed_default_roles_and_groups",
        )

    @staticmethod
    def _seed_default_roles(sender, **kwargs):
        from users.permissions import seed_default_roles_and_groups

        seed_default_roles_and_groups()
