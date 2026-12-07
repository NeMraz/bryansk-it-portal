from django.apps import AppConfig, apps
from django.contrib.auth.management import create_permissions
from django.db.models.signals import m2m_changed, post_delete, post_migrate, post_save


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


def _connect_search_signals():
    from django.contrib.auth import get_user_model

    from accounts.models import Profile, Skill
    from events.models import Event
    from portfolio.models import Project
    from team_board.models import TeamPost

    from .search import (
        delete_document,
        sync_event,
        sync_project,
        sync_skill,
        sync_team_post,
        sync_user,
    )

    User = get_user_model()

    post_save.connect(
        lambda sender, instance, **kw: sync_project(instance),
        sender=Project,
        weak=False,
        dispatch_uid="search.project.save",
    )
    post_delete.connect(
        lambda sender, instance, **kw: delete_document("project", instance.pk),
        sender=Project,
        weak=False,
        dispatch_uid="search.project.delete",
    )
    m2m_changed.connect(
        lambda sender, instance, action, **kw: (
            sync_project(instance)
            if action in ("post_add", "post_remove", "post_clear") and isinstance(instance, Project)
            else None
        ),
        sender=Project.tags.through,
        weak=False,
        dispatch_uid="search.project.tags",
    )

    post_save.connect(
        lambda sender, instance, **kw: sync_team_post(instance),
        sender=TeamPost,
        weak=False,
        dispatch_uid="search.team_post.save",
    )
    post_delete.connect(
        lambda sender, instance, **kw: delete_document("team_post", instance.pk),
        sender=TeamPost,
        weak=False,
        dispatch_uid="search.team_post.delete",
    )

    post_save.connect(
        lambda sender, instance, **kw: sync_event(instance),
        sender=Event,
        weak=False,
        dispatch_uid="search.event.save",
    )
    post_delete.connect(
        lambda sender, instance, **kw: delete_document("event", instance.pk),
        sender=Event,
        weak=False,
        dispatch_uid="search.event.delete",
    )

    post_save.connect(
        lambda sender, instance, **kw: sync_user(instance),
        sender=User,
        weak=False,
        dispatch_uid="search.user.save",
    )
    post_delete.connect(
        lambda sender, instance, **kw: delete_document("user", instance.pk),
        sender=User,
        weak=False,
        dispatch_uid="search.user.delete",
    )
    post_save.connect(
        lambda sender, instance, **kw: sync_user(instance.user),
        sender=Profile,
        weak=False,
        dispatch_uid="search.profile.save",
    )

    post_save.connect(
        lambda sender, instance, **kw: sync_skill(instance),
        sender=Skill,
        weak=False,
        dispatch_uid="search.skill.save",
    )
    post_delete.connect(
        lambda sender, instance, **kw: delete_document("skill", instance.pk),
        sender=Skill,
        weak=False,
        dispatch_uid="search.skill.delete",
    )


def _connect_media_cleanup_signals():
    from accounts.models import Profile
    from portfolio.models import Project, ProjectUpdate

    from .images import delete_stored_file

    def _cleanup(instance, field_name):
        field_file = getattr(instance, field_name, None)
        if field_file and field_file.name:
            delete_stored_file(field_file.storage, field_file.name)

    post_delete.connect(
        lambda sender, instance, **kw: _cleanup(instance, "avatar"),
        sender=Profile,
        weak=False,
        dispatch_uid="media.profile.avatar.delete",
    )
    post_delete.connect(
        lambda sender, instance, **kw: _cleanup(instance, "image"),
        sender=Project,
        weak=False,
        dispatch_uid="media.project.image.delete",
    )
    post_delete.connect(
        lambda sender, instance, **kw: _cleanup(instance, "image"),
        sender=ProjectUpdate,
        weak=False,
        dispatch_uid="media.project_update.image.delete",
    )


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        post_migrate.connect(
            create_roles,
            sender=self,
            dispatch_uid="core.create_roles",
        )
        _connect_search_signals()
        _connect_media_cleanup_signals()
