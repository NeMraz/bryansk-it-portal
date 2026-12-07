from django.db import migrations


def create_fts(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS core_search_fts "
            "USING fts5(kind UNINDEXED, object_id UNINDEXED, title, body, tokenize='unicode61')"
        )
    from core.search import rebuild_search_index

    rebuild_search_index()


def drop_fts(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    with schema_editor.connection.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS core_search_fts")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0008_alter_report_kind"),
        ("accounts", "0005_profile_allow_comments_portfolioitem_profilecomment"),
        ("portfolio", "0011_project_mentor_mentorreview_and_more"),
        ("team_board", "0003_teampost_event"),
        ("events", "0002_eventattendance_and_more"),
    ]

    operations = [
        migrations.RunPython(create_fts, reverse_code=drop_fts),
    ]
