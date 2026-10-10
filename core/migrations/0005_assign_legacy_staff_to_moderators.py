from django.conf import settings
from django.db import migrations


def assign_legacy_staff_to_moderators(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Group = apps.get_model("auth", "Group")
    database = schema_editor.connection.alias
    group, _ = Group.objects.using(database).get_or_create(name="Модераторы")
    legacy_staff = User.objects.using(database).filter(
        is_staff=True,
        is_superuser=False,
    )
    for user in legacy_staff.iterator():
        user.groups.add(group)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_alter_report_options"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(
            assign_legacy_staff_to_moderators,
            migrations.RunPython.noop,
        ),
    ]
