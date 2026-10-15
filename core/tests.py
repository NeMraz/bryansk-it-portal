import os
import sqlite3
import tempfile
import zipfile
from io import StringIO
from pathlib import Path
from unittest import mock
from accounts.models import PortfolioItem, ProfileComment

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from events.models import Event
from portfolio.models import Comment, Project
from team_board.models import Response, TeamPost

from .factories import make_event, make_post, make_project, make_user
from .management.commands.backup import make_backup, prune_old_backups
from .models import Notification, Report
from .validators import MAX_IMAGE_SIZE, validate_image_size


User = get_user_model()


class ReportTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pass12345")
        self.reporter = User.objects.create_user(username="reporter", password="pass12345")
        self.other_user = User.objects.create_user(username="other", password="pass12345")
        self.moderator = User.objects.create_user(
            username="moderator",
            password="pass12345",
            is_staff=True,
        )
        self.moderator.groups.add(Group.objects.get(name="Модераторы"))
        self.project = Project.objects.create(
            title="Проект",
            description="Описание",
            author=self.owner,
            status=Project.Status.APPROVED,
        )
        self.comment = Comment.objects.create(
            project=self.project,
            author=self.owner,
            text="Комментарий",
        )
        self.post = TeamPost.objects.create(
            title="Объявление",
            looking_for="Участника",
            description="Описание объявления",
            author=self.owner,
            status=TeamPost.Status.APPROVED,
        )
        self.response = Response.objects.create(
            post=self.post,
            author=self.reporter,
            message="Отклик",
        )

    def report_url(self, kind, obj):
        return reverse("core:report", args=[kind, obj.pk])

    def submit_report(self, kind, obj, user=None):
        self.client.force_login(user or self.reporter)
        return self.client.post(
            self.report_url(kind, obj),
            {"reason": Report.Reason.SPAM, "details": "Проверить"},
        )

    def test_user_can_report_published_project_only_once(self):
        self.client.force_login(self.reporter)
        form_response = self.client.get(self.report_url("project", self.project))
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, "csrfmiddlewaretoken")

        first_response = self.submit_report("project", self.project)
        second_response = self.submit_report("project", self.project)

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(
            Report.objects.filter(
                reporter=self.reporter,
                kind=Report.Kind.PROJECT,
                object_id=self.project.pk,
            ).count(),
            1,
        )

    def test_user_cannot_report_own_or_unpublished_material(self):
        self.submit_report("project", self.project, user=self.owner)
        self.assertFalse(Report.objects.exists())

        self.project.status = Project.Status.PENDING
        self.project.save(update_fields=["status"])
        response = self.submit_report("project", self.project)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Report.objects.exists())

    def test_only_post_owner_can_report_response(self):
        denied = self.submit_report("response", self.response, user=self.other_user)
        self.assertEqual(denied.status_code, 404)

        allowed = self.submit_report("response", self.response, user=self.owner)
        self.assertEqual(allowed.status_code, 302)
        self.assertTrue(
            Report.objects.filter(
                reporter=self.owner,
                kind=Report.Kind.RESPONSE,
                object_id=self.response.pk,
            ).exists()
        )

    def test_report_links_render_on_project_and_team_pages(self):
        self.client.force_login(self.reporter)
        project_page = self.client.get(self.project.get_absolute_url())
        post_page = self.client.get(self.post.get_absolute_url())

        self.assertEqual(project_page.status_code, 200)
        self.assertContains(
            project_page,
            reverse("core:report", args=["project", self.project.pk]),
        )
        self.assertContains(
            project_page,
            reverse("core:report", args=["comment", self.comment.pk]),
        )
        self.assertEqual(post_page.status_code, 200)
        self.assertContains(
            post_page,
            reverse("core:report", args=["team_post", self.post.pk]),
        )

        self.client.force_login(self.owner)
        owner_page = self.client.get(self.post.get_absolute_url())
        self.assertContains(
            owner_page,
            reverse("core:report", args=["response", self.response.pk]),
        )

    def test_only_moderator_can_open_report_queue(self):
        report = Report.objects.create(
            reporter=self.reporter,
            kind=Report.Kind.PROJECT,
            object_id=self.project.pk,
            reason=Report.Reason.SPAM,
        )
        response = self.client.get(reverse("core:reports"))
        self.assertEqual(response.status_code, 302)

        self.client.force_login(self.reporter)
        response = self.client.get(reverse("core:reports"))
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.moderator)
        response = self.client.get(reverse("core:reports"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.project.title)
        self.assertContains(
            response,
            reverse("portfolio:moderate", args=[self.project.pk]),
        )

    def test_deleting_reported_comment_closes_all_new_reports(self):
        first_report = Report.objects.create(
            reporter=self.reporter,
            kind=Report.Kind.COMMENT,
            object_id=self.comment.pk,
            reason=Report.Reason.SPAM,
        )
        second_report = Report.objects.create(
            reporter=self.other_user,
            kind=Report.Kind.COMMENT,
            object_id=self.comment.pk,
            reason=Report.Reason.ABUSE,
        )

        self.client.force_login(self.moderator)
        response = self.client.post(
            reverse("core:report_handle", args=[first_report.pk]),
            {"action": "delete"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())
        self.assertEqual(
            set(
                Report.objects.filter(pk__in=[first_report.pk, second_report.pk])
                .values_list("status", flat=True)
            ),
            {Report.Status.RESOLVED},
        )

    def test_unknown_report_action_is_rejected(self):
        report = Report.objects.create(
            reporter=self.reporter,
            kind=Report.Kind.PROJECT,
            object_id=self.project.pk,
            reason=Report.Reason.OTHER,
        )
        self.client.force_login(self.moderator)
        response = self.client.post(
            reverse("core:report_handle", args=[report.pk]),
            {"action": "delete"},
        )
        self.assertEqual(response.status_code, 400)


class ImageSizeValidatorTests(TestCase):
    def test_rejects_files_larger_than_five_megabytes(self):
        image = SimpleUploadedFile("large.jpg", b"x" * (MAX_IMAGE_SIZE + 1))
        with self.assertRaises(ValidationError):
            validate_image_size(image)


class HomePageTests(TestCase):
    def test_home_page_shows_only_public_content(self):
        author = make_user("home_author")
        make_project(author, title="Опубликованный проект")
        make_project(author, approved=False, title="Скрытый проект")
        make_post(author, title="Открытый набор")
        make_post(author, title="Закрытый набор", is_open=False)
        make_event(days=3, title="Ближайшее событие")
        make_event(days=-3, title="Прошедшее событие")
        make_event(days=2, title="Скрытое событие", is_published=False)

        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        for visible_text in (
            "Опубликованный проект",
            "Открытый набор",
            "Ближайшее событие",
        ):
            with self.subTest(text=visible_text):
                self.assertContains(response, visible_text)
        for hidden_text in (
            "Скрытый проект",
            "Закрытый набор",
            "Прошедшее событие",
            "Скрытое событие",
        ):
            with self.subTest(text=hidden_text):
                self.assertNotContains(response, hidden_text)


class AccessMatrixTests(TestCase):
    def test_private_pages_redirect_anonymous_users_to_login(self):
        author = make_user("access_author")
        project = make_project(author)
        protected_urls = (
            reverse("portfolio:create"),
            reverse("portfolio:my"),
            reverse("portfolio:edit", args=[project.pk]),
            reverse("team_board:create"),
            reverse("team_board:my"),
            reverse("accounts:profile_edit"),
            reverse("notifications"),
            reverse("core:reports"),
        )

        for url in protected_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(
                    response.url.startswith(reverse("accounts:login"))
                )

    def test_moderator_pages_return_forbidden_to_regular_users(self):
        user = make_user("access_regular")
        self.client.force_login(user)

        for url in (
            reverse("portfolio:moderation"),
            reverse("team_board:moderation"),
            reverse("core:reports"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_post_only_actions_reject_get_requests(self):
        user = make_user("access_staff", is_staff=True)
        project = make_project(user)
        post = make_post(user)
        comment = Comment.objects.create(
            project=project,
            author=user,
            text="Комментарий",
        )
        report = Report.objects.create(
            reporter=user,
            kind=Report.Kind.PROJECT,
            object_id=project.pk,
            reason=Report.Reason.SPAM,
        )
        self.client.force_login(user)

        post_only_urls = (
            reverse("portfolio:vote", args=[project.pk]),
            reverse("portfolio:comment_create", args=[project.pk]),
            reverse("portfolio:comment_delete", args=[comment.pk]),
            reverse("team_board:respond", args=[post.pk]),
            reverse("team_board:toggle", args=[post.pk]),
            reverse("core:report_handle", args=[report.pk]),
        )

        for url in post_only_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)


class RolePermissionTests(TestCase):
    def test_role_groups_have_only_their_declared_permissions(self):
        expected = {
            "Модераторы": {("core", "moderate_content")},
            "Организаторы событий": {
                ("events", "view_event"),
                ("events", "add_event"),
                ("events", "change_event"),
                ("events", "delete_event"),
            },
            "Поддержка": {("core", "reset_passwords")},
        }
        for name, permissions in expected.items():
            with self.subTest(role=name):
                group = Group.objects.get(name=name)
                actual = set(
                    group.permissions.values_list(
                        "content_type__app_label",
                        "codename",
                    )
                )
                self.assertEqual(actual, permissions)

    def test_roles_grant_separate_site_capabilities(self):
        moderator = make_user("role_moderator", role="moderator")
        organizer = make_user("role_organizer", role="organizer")
        support = make_user("role_support", role="support")

        self.assertTrue(moderator.has_perm("core.moderate_content"))
        self.assertFalse(moderator.has_perm("events.change_event"))
        self.assertFalse(moderator.has_perm("core.reset_passwords"))
        self.assertTrue(organizer.has_perm("events.change_event"))
        self.assertFalse(organizer.has_perm("core.moderate_content"))
        self.assertFalse(organizer.has_perm("core.reset_passwords"))
        self.assertTrue(support.has_perm("core.reset_passwords"))
        self.assertFalse(support.has_perm("core.moderate_content"))
        self.assertFalse(support.has_perm("events.change_event"))

    def test_staff_flag_alone_does_not_grant_site_permissions(self):
        user = User.objects.create_user(username="plain_staff", is_staff=True)

        self.assertFalse(user.has_perm("core.moderate_content"))
        self.assertFalse(user.has_perm("core.reset_passwords"))
        self.assertFalse(user.has_perm("events.change_event"))

    def test_home_service_links_match_role_permissions(self):
        moderator = make_user("menu_moderator", role="moderator")
        self.client.force_login(moderator)
        moderator_home = self.client.get(reverse("home"))
        self.assertContains(moderator_home, reverse("core:reports"))
        self.assertNotContains(
            moderator_home,
            reverse("accounts:password_reset_tool"),
        )

        support = make_user("menu_support", role="support")
        self.client.force_login(support)
        support_home = self.client.get(reverse("home"))
        self.assertContains(
            support_home,
            reverse("accounts:password_reset_tool"),
        )
        self.assertNotContains(support_home, reverse("core:reports"))


class StaticPagesTests(TestCase):
    def test_privacy_page_is_public_and_linked_from_registration(self):
        response = self.client.get(reverse("privacy"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Политика обработки персональных данных")
        self.assertContains(
            self.client.get(reverse("accounts:register")),
            reverse("privacy"),
        )

    @override_settings(DEBUG=False)
    def test_custom_404_page_is_rendered(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Страница не найдена", status_code=404)

    @override_settings(DEBUG=False)
    def test_custom_403_page_is_rendered(self):
        self.client.force_login(make_user("forbidden_regular"))
        response = self.client.get(reverse("portfolio:moderation"))

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Доступ запрещён", status_code=403)


class SeedDemoTests(TestCase):
    def test_seed_is_repeatable_and_reset_removes_only_demo_data(self):
        ordinary_user = make_user("ordinary_user")
        ordinary_project = make_project(
            ordinary_user,
            title="Собственный тестовый проект",
        )
        ordinary_event = make_event(title="Обычное событие")

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                call_command("seed_demo", "--yes", stdout=StringIO())
                first_project_count = Project.objects.count()
                first_post_count = TeamPost.objects.count()
                first_response_count = Response.objects.count()
                first_event_count = Event.objects.count()
                first_report_count = Report.objects.count()

                self.assertEqual(first_project_count, 9)
                self.assertEqual(first_post_count, 5)
                self.assertEqual(first_response_count, 2)
                self.assertEqual(first_event_count, 7)
                self.assertEqual(first_report_count, 1)
                self.assertEqual(
                    Project.objects.filter(
                        author__username__startswith="demo_",
                        status=Project.Status.APPROVED,
                    ).count(),
                    6,
                )
                self.assertEqual(
                    Project.objects.filter(
                        author__username__startswith="demo_",
                        status=Project.Status.PENDING,
                    ).count(),
                    1,
                )
                self.assertEqual(
                    Project.objects.filter(
                        author__username__startswith="demo_",
                        status=Project.Status.REJECTED,
                    ).count(),
                    1,
                )
                self.assertTrue(
                    Project.objects.filter(
                        title="Мой первый проект",
                        status=Project.Status.REJECTED,
                    ).exists()
                )
                self.assertTrue(
                    Project.objects.filter(
                        title="Приложение для учёта оценок",
                        status=Project.Status.PENDING,
                    ).exists()
                )
                cover_paths = list(Path(media_dir).rglob("*.png"))
                self.assertEqual(len(cover_paths), 8)

                call_command("seed_demo", "--yes", stdout=StringIO())
                self.assertEqual(Project.objects.count(), first_project_count)
                self.assertEqual(TeamPost.objects.count(), first_post_count)
                self.assertEqual(Response.objects.count(), first_response_count)
                self.assertEqual(Event.objects.count(), first_event_count)
                self.assertEqual(Report.objects.count(), first_report_count)
                self.assertEqual(len(list(Path(media_dir).rglob("*.png"))), 8)

                call_command(
                    "seed_demo",
                    "--reset",
                    "--yes",
                    stdout=StringIO(),
                )

                self.assertEqual(Project.objects.count(), 1)
                self.assertEqual(TeamPost.objects.count(), 0)
                self.assertEqual(Response.objects.count(), 0)
                self.assertEqual(Event.objects.count(), 1)
                self.assertEqual(Report.objects.count(), 0)
                self.assertTrue(
                    get_user_model().objects.filter(pk=ordinary_user.pk).exists()
                )
                self.assertTrue(
                    Project.objects.filter(pk=ordinary_project.pk).exists()
                )
                self.assertTrue(Event.objects.filter(pk=ordinary_event.pk).exists())
                self.assertEqual(list(Path(media_dir).rglob("*.png")), [])


class NotificationTests(TestCase):
    def setUp(self):
        self.author = make_user("notification_author")
        self.user = make_user("notification_user")
        self.moderator = make_user("notification_mod", is_staff=True)

    def test_publication_notifies_project_author(self):
        project = make_project(self.author, approved=False)
        self.client.force_login(self.moderator)

        self.client.post(
            reverse("portfolio:moderate", args=[project.pk]),
            {"action": "approve", "comment": ""},
        )

        note = Notification.objects.get(recipient=self.author)
        self.assertIn("опубликован", note.text)
        self.assertEqual(note.url, project.get_absolute_url())

    def test_rejection_notification_contains_reason(self):
        project = make_project(self.author, approved=False)
        self.client.force_login(self.moderator)

        self.client.post(
            reverse("portfolio:moderate", args=[project.pk]),
            {"action": "reject", "comment": "Нет описания"},
        )

        note = Notification.objects.get(recipient=self.author)
        self.assertIn("Нет описания", note.text)

    def test_team_post_moderation_notifies_author(self):
        post = make_post(self.author, approved=False)
        self.client.force_login(self.moderator)

        self.client.post(
            reverse("team_board:moderate", args=[post.pk]),
            {"action": "approve", "comment": ""},
        )

        note = Notification.objects.get(recipient=self.author)
        self.assertIn("опубликовано", note.text)
        self.assertEqual(note.url, post.get_absolute_url())

    def test_comment_notifies_project_author_but_not_self(self):
        project = make_project(self.author)
        url = reverse("portfolio:comment_create", args=[project.pk])
        self.client.force_login(self.user)
        self.client.post(url, {"text": "Здорово!"})
        self.assertEqual(
            Notification.objects.filter(recipient=self.author).count(),
            1,
        )

        self.client.force_login(self.author)
        self.client.post(url, {"text": "Спасибо!"})
        self.assertEqual(
            Notification.objects.filter(recipient=self.author).count(),
            1,
        )

    def test_response_notifies_post_author(self):
        post = make_post(self.author)
        self.client.force_login(self.user)

        self.client.post(
            reverse("team_board:respond", args=[post.pk]),
            {"message": "Хочу помочь"},
        )

        note = Notification.objects.get(recipient=self.author)
        self.assertIn("отклик", note.text)
        self.assertEqual(note.url, post.get_absolute_url() + "#responses")

    def test_list_marks_own_notifications_read(self):
        Notification.objects.create(
            recipient=self.user,
            text="Моё уведомление",
            url="/",
        )
        Notification.objects.create(
            recipient=self.author,
            text="Чужое уведомление",
            url="/",
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("notifications"))

        self.assertContains(response, "Моё уведомление")
        self.assertNotContains(response, "Чужое уведомление")
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.user,
                is_read=False,
            ).exists()
        )

    def test_unread_count_is_available_in_shared_templates(self):
        Notification.objects.create(
            recipient=self.user,
            text="Привет",
            url="/",
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        self.assertEqual(response.context["unread_count"], 1)
        self.assertContains(response, '<span class="count">1</span>')

    def test_clear_deletes_only_current_users_notifications(self):
        Notification.objects.create(
            recipient=self.user,
            text="Удалить",
            url="/",
        )
        Notification.objects.create(
            recipient=self.author,
            text="Оставить",
            url="/",
        )
        self.client.force_login(self.user)

        response = self.client.post(reverse("notifications_clear"))

        self.assertRedirects(response, reverse("notifications"))
        self.assertFalse(
            Notification.objects.filter(recipient=self.user).exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.author).exists()
        )

    def test_notifications_require_login(self):
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 302)


class ThrottleTests(TestCase):
    def test_comments_are_limited_to_five_per_minute(self):
        user = make_user("throttle_comment_user")
        project = make_project(make_user("throttle_comment_author"))
        self.client.force_login(user)
        url = reverse("portfolio:comment_create", args=[project.pk])

        for number in range(7):
            self.client.post(url, {"text": f"Комментарий {number}"})

        self.assertEqual(Comment.objects.filter(author=user).count(), 5)

    def test_projects_are_limited_to_five_per_hour(self):
        user = make_user("throttle_project_user")
        self.client.force_login(user)

        for number in range(7):
            self.client.post(
                reverse("portfolio:create"),
                {"title": f"Проект {number}", "description": "Описание"},
            )

        self.assertEqual(Project.objects.filter(author=user).count(), 5)

    def test_posts_are_limited_to_five_per_hour(self):
        user = make_user("throttle_post_user")
        self.client.force_login(user)

        for number in range(7):
            self.client.post(
                reverse("team_board:create"),
                {
                    "title": f"Объявление {number}",
                    "looking_for": "Участник",
                    "description": "Описание",
                },
            )

        self.assertEqual(TeamPost.objects.filter(author=user).count(), 5)

    def test_responses_are_limited_to_five_per_ten_minutes(self):
        user = make_user("throttle_response_user")
        posts = [
            make_post(make_user(f"throttle_response_author_{number}"))
            for number in range(7)
        ]
        self.client.force_login(user)

        for post in posts:
            self.client.post(
                reverse("team_board:respond", args=[post.pk]),
                {"message": "Привет"},
            )

        self.assertEqual(Response.objects.filter(author=user).count(), 5)

    def test_reports_are_limited_to_five_per_ten_minutes(self):
        user = make_user("throttle_report_user")
        author = make_user("throttle_report_author")
        projects = [
            make_project(author, title=f"Жалоба проект {number}")
            for number in range(6)
        ]
        self.client.force_login(user)

        for project in projects:
            self.client.post(
                reverse("core:report", args=["project", project.pk]),
                {"reason": Report.Reason.SPAM, "details": "Проверить"},
            )

        self.assertEqual(Report.objects.filter(reporter=user).count(), 5)


class BackupTests(SimpleTestCase):
    def test_prune_keeps_the_newest_archives(self):
        archive_names = [
            "backup-2026-01-01_10-00-00_000000.zip",
            "backup-2026-01-02_10-00-00_000000.zip",
            "backup-2026-01-03_10-00-00_000000.zip",
        ]
        with tempfile.TemporaryDirectory() as folder:
            for name in archive_names:
                (Path(folder) / name).write_bytes(b"test")

            removed = prune_old_backups(folder, keep=2)
            remaining = sorted(path.name for path in Path(folder).iterdir())

        self.assertEqual(removed, 1)
        self.assertEqual(remaining, archive_names[1:])

    def test_backup_contains_sqlite_database_and_media_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db_path = root / "source.sqlite3"
            connection = sqlite3.connect(db_path)
            connection.execute("CREATE TABLE example (value TEXT)")
            connection.execute("INSERT INTO example VALUES ('backup data')")
            connection.commit()
            connection.close()

            media_dir = root / "media"
            image_path = media_dir / "projects" / "cover.png"
            image_path.parent.mkdir(parents=True)
            image_path.write_bytes(b"image bytes")

            archive_path = make_backup(db_path, media_dir, root / "backups")

            with zipfile.ZipFile(archive_path) as archive:
                self.assertIn("db.sqlite3", archive.namelist())
                self.assertIn("media/projects/cover.png", archive.namelist())
                extracted_db = root / "extracted.sqlite3"
                extracted_db.write_bytes(archive.read("db.sqlite3"))
                self.assertEqual(
                    archive.read("media/projects/cover.png"),
                    b"image bytes",
                )

            connection = sqlite3.connect(extracted_db)
            try:
                value = connection.execute(
                    "SELECT value FROM example"
                ).fetchone()[0]
            finally:
                connection.close()

        self.assertEqual(value, "backup data")

    def test_prune_requires_at_least_one_kept_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                prune_old_backups(folder, keep=0)

    def test_backup_command_rejects_zero_retention(self):
        with self.assertRaises(CommandError):
            call_command("backup", "--keep=0", stdout=StringIO())

    def test_backup_command_creates_archive_and_reports_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db_path = root / "project.sqlite3"
            connection = sqlite3.connect(db_path)
            connection.execute("CREATE TABLE example (value TEXT)")
            connection.commit()
            connection.close()

            output = StringIO()
            with override_settings(
                DATABASES={
                    "default": {
                        "ENGINE": "django.db.backends.sqlite3",
                        "NAME": db_path,
                    }
                },
                MEDIA_ROOT=root / "media",
            ):
                call_command(
                    "backup",
                    "--output",
                    str(root / "backups"),
                    "--keep=2",
                    stdout=output,
                )

            archives = list((root / "backups").glob("backup-*.zip"))
            self.assertEqual(len(archives), 1)
            self.assertIn("Готово:", output.getvalue())


class RobotsTests(TestCase):
    def test_site_is_disallowed_for_search_engines_by_default(self):
        with mock.patch.dict(os.environ, {"DJANGO_ALLOW_INDEXING": "0"}):
            response = self.client.get(reverse("robots"))

        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertContains(response, "Disallow: /\n")

    def test_indexing_allowlist_keeps_private_routes_disallowed(self):
        with mock.patch.dict(os.environ, {"DJANGO_ALLOW_INDEXING": "1"}):
            response = self.client.get(reverse("robots"))

        self.assertContains(response, "Disallow: /complaints/")
        self.assertContains(response, "Disallow: /projects/favorites/")
        self.assertNotContains(response, "Disallow: /\n")


class NewReportKindsTests(TestCase):
    def test_moderator_removes_reported_portfolio_item_and_wall_comment(self):
        """Жалобы на запись портфолио и комментарий профиля, удаление модератором"""
        owner = make_user('owner')
        reporter = make_user('reporter')
        moderator = make_user('mod', is_staff=True)
        item = PortfolioItem.objects.create(user=owner, title='Запись', year=2025)
        comment = ProfileComment.objects.create(
            owner=owner, author=make_user('rude'), text='Грубый комментарий'
        )

        self.client.force_login(reporter)
        for kind, target in (('portfolio_item', item), ('profile_comment', comment)):
            self.client.post(
                reverse('core:report', args=[kind, target.pk]),
                {'reason': 'spam', 'details': ''},
            )
        self.assertEqual(Report.objects.count(), 2)

        self.client.force_login(moderator)
        queue = self.client.get(reverse('core:reports'))
        self.assertContains(queue, 'Грубый комментарий')
        for report in Report.objects.all():
            self.client.post(
                reverse('core:report_handle', args=[report.pk]), {'action': 'delete'}
            )
        self.assertFalse(PortfolioItem.objects.exists())
        self.assertFalse(ProfileComment.objects.exists())

    def test_cannot_report_own_portfolio_item(self):
        """На свою запись портфолио пожаловаться нельзя"""
        owner = make_user('owner')
        item = PortfolioItem.objects.create(user=owner, title='Запись', year=2025)
        self.client.force_login(owner)
        self.client.post(
            reverse('core:report', args=['portfolio_item', item.pk]),
            {'reason': 'spam', 'details': ''},
        )
        self.assertEqual(Report.objects.count(), 0)