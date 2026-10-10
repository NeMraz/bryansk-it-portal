from django.apps import AppConfig, apps
from django.contrib.auth.management import create_permissions
from django.db.models.signals import post_migrate


def create_roles(sender, using, **kwargs):
    """Создаёт роли и каждый раз восстанавливает их права из roles.py."""
    from django.contrib.auth.models import Group, Permission

    from .roles import ROLES

    for app_config in apps.get_app_configs():
        create_permissions(
            app_config,
            verbosity=0,
            interactive=False,
            using=using,
        )

    for group_name, permission_names in ROLES.items():
        group, _ = Group.objects.using(using).get_or_create(name=group_name)
        permissions = []
        for permission_name in permission_names:
            app_label, codename = permission_name.split(".", 1)
            permissions.append(
                Permission.objects.using(using).get(
                    content_type__app_label=app_label,
                    codename=codename,
                )
            )
        group.permissions.set(permissions)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        post_migrate.connect(
            create_roles,
            sender=self,
            dispatch_uid="core.create_roles",
        )
