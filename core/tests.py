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
from .models import AuditLog, Notification, Report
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
        from events.models import EventAttendance
        from portfolio.models import BoardTask, ChatMessage, MentorReview, ProjectMember, ProjectUpdate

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
                first_task_count = BoardTask.objects.count()
                first_update_count = ProjectUpdate.objects.count()
                first_attendance_count = EventAttendance.objects.count()
                first_review_count = MentorReview.objects.count()
                first_member_count = ProjectMember.objects.count()
                first_chat_count = ChatMessage.objects.count()

                self.assertEqual(first_project_count, 15)
                self.assertEqual(first_post_count, 10)
                self.assertEqual(first_response_count, 8)
                self.assertEqual(first_event_count, 11)
                self.assertEqual(first_report_count, 1)
                self.assertEqual(first_task_count, 22)
                self.assertGreater(first_update_count, 10)
                self.assertGreater(first_attendance_count, 25)
                self.assertEqual(first_review_count, 5)
                self.assertGreater(first_member_count, 8)
                self.assertGreater(first_chat_count, 6)
                self.assertGreater(PortfolioItem.objects.count(), 8)
                self.assertGreater(ProfileComment.objects.count(), 6)
                self.assertEqual(
                    Project.objects.filter(
                        author__username__startswith="demo_",
                        status=Project.Status.APPROVED,
                    ).count(),
                    12,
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
                self.assertEqual(len(cover_paths), 27)

                call_command("seed_demo", "--yes", stdout=StringIO())
                self.assertEqual(Project.objects.count(), first_project_count)
                self.assertEqual(TeamPost.objects.count(), first_post_count)
                self.assertEqual(Response.objects.count(), first_response_count)
                self.assertEqual(Event.objects.count(), first_event_count)
                self.assertEqual(Report.objects.count(), first_report_count)
                self.assertEqual(BoardTask.objects.count(), first_task_count)
                self.assertEqual(ProjectUpdate.objects.count(), first_update_count)
                self.assertEqual(EventAttendance.objects.count(), first_attendance_count)
                self.assertEqual(MentorReview.objects.count(), first_review_count)
                self.assertEqual(len(list(Path(media_dir).rglob("*.png"))), 27)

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
                self.assertEqual(BoardTask.objects.count(), 0)
                self.assertEqual(ProjectUpdate.objects.count(), 0)
                self.assertEqual(EventAttendance.objects.count(), 0)
                self.assertEqual(MentorReview.objects.count(), 0)
                self.assertEqual(PortfolioItem.objects.count(), 0)
                self.assertEqual(ProfileComment.objects.count(), 0)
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


class RegressionFixTests(TestCase):
    def test_project_owner_can_report_team_application_and_delete_when_missing(self):
        from portfolio.models import ProjectMember

        owner = make_user("app_owner")
        applicant = make_user("app_applicant")
        moderator = make_user("app_mod", role="moderator")
        project = make_project(owner)
        application = ProjectMember.objects.create(
            project=project,
            user=applicant,
            status=ProjectMember.Status.APPLIED,
            message="Спам-заявка",
        )

        self.client.force_login(applicant)
        denied = self.client.post(
            reverse("core:report", args=["team_application", application.pk]),
            {"reason": Report.Reason.SPAM, "details": ""},
        )
        self.assertEqual(denied.status_code, 404)

        self.client.force_login(owner)
        allowed = self.client.post(
            reverse("core:report", args=["team_application", application.pk]),
            {"reason": Report.Reason.SPAM, "details": ""},
        )
        self.assertEqual(allowed.status_code, 302)
        report = Report.objects.get(
            kind=Report.Kind.TEAM_APPLICATION,
            object_id=application.pk,
        )

        application.delete()
        self.client.force_login(moderator)
        response = self.client.post(
            reverse("core:report_handle", args=[report.pk]),
            {"action": "delete"},
        )
        self.assertRedirects(response, reverse("core:reports"))
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.RESOLVED)

    def test_staff_bar_visibility_uses_permissions_not_is_staff(self):
        organizer = make_user("bar_organizer", role="organizer", is_staff=True)
        self.client.force_login(organizer)
        organizer_home = self.client.get(reverse("home"))
        self.assertNotContains(organizer_home, reverse("core:reports"))
        self.assertContains(
            organizer_home,
            reverse("admin:events_event_changelist"),
        )

        moderator = make_user("bar_moderator", role="moderator", is_staff=False)
        self.client.force_login(moderator)
        moderator_home = self.client.get(reverse("home"))
        self.assertContains(moderator_home, reverse("core:reports"))
        self.assertContains(moderator_home, reverse("portfolio:moderation"))

    def test_forms_render_stage_project_and_allow_comments_fields(self):
        user = make_user("form_user")
        self.client.force_login(user)

        project_form = self.client.get(reverse("portfolio:create"))
        self.assertContains(project_form, 'name="stage"')

        post_form = self.client.get(reverse("team_board:create"))
        self.assertContains(post_form, 'name="project"')

        profile_form = self.client.get(reverse("accounts:profile_edit"))
        self.assertContains(profile_form, 'name="allow_comments"')

    def test_home_prototype_renders_cosmic_hero_and_hides_pending_tags(self):
        from portfolio.models import Tag

        author = make_user("proto_author")
        public_tag = Tag.objects.create(name="WebProto")
        secret_tag = Tag.objects.create(name="SecretPendingTag")
        pub_project = make_project(author, title="Публичный прототип")
        pub_project.tags.add(public_tag)
        hidden_project = make_project(author, approved=False, title="Скрытый прототип")
        hidden_project.tags.add(secret_tag)

        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="nebula-canvas"')
        self.assertContains(response, 'id="process-demo"')
        self.assertContains(response, 'id="skill-tree-demo"')
        self.assertContains(response, "WebProto")
        self.assertNotContains(response, "SecretPendingTag")

    def test_skill_graph_links_skills_to_approved_projects_and_mentors(self):
        import json
        from django.contrib.auth.models import Group
        from accounts.models import Skill, UserSkill
        from core.roles import MENTOR_GROUP
        from portfolio.models import Tag

        mentor = make_user("graph_mentor")
        mentor.groups.add(Group.objects.get(name=MENTOR_GROUP))
        skill = Skill.objects.get(name="Python")
        UserSkill.objects.create(
            user=mentor,
            skill=skill,
            level=UserSkill.Level.ADVANCED,
        )

        tag = Tag.objects.create(name="Python")
        pub = make_project(mentor, title="Граф-проект")
        pub.tags.add(tag)
        pending = make_project(mentor, approved=False, title="Секретный граф-проект")
        pending.tags.add(tag)

        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="skill-graph-data"')
        self.assertContains(response, 'id="skill-graph-svg"')

        graph = response.context["skill_graph"]
        python_node = next(s for s in graph["skills"] if s["name"] == "Python")
        proj_titles = [p["title"] for p in python_node["projects"]]
        self.assertIn("Граф-проект", proj_titles)
        self.assertNotIn("Секретный граф-проект", proj_titles)
        self.assertTrue(
            any(
                u["username"] == "graph_mentor" and u["is_mentor"] is True
                for u in python_node["users"]
            )
        )
        # Проверяем, что JSON сериализуется без ошибок
        self.assertTrue(json.dumps(graph))


class SafeMarkdownTests(SimpleTestCase):
    def test_escapes_raw_html_and_blocks_javascript_links(self):
        from core.markdown_safe import render_safe_markdown

        raw = (
            "## Заголовок\n\n"
            "<script>alert(1)</script> **жирный** *курсив* `a < b`\n\n"
            "- [Безопасная](https://example.com/demo)\n"
            "- [Опасная](javascript:alert(1))\n\n"
            "```python\nprint('ok')\n```"
        )
        rendered = render_safe_markdown(raw)
        self.assertIn("<h3>Заголовок</h3>", rendered)
        self.assertIn("<strong>жирный</strong>", rendered)
        self.assertIn("<em>курсив</em>", rendered)
        self.assertIn("<code>a &lt; b</code>", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertIn('href="https://example.com/demo"', rendered)
        self.assertNotIn('href="javascript:', rendered)
        self.assertIn('<pre class="md-code" data-lang="python"><code>print(&#x27;ok&#x27;)</code></pre>', rendered)


class ImageOptimizationTests(SimpleTestCase):
    def test_resizes_converts_and_strips_exif_metadata(self):
        from io import BytesIO
        from PIL import Image
        from core.images import optimize_uploaded_image

        img = Image.new("RGB", (2400, 1600), (30, 120, 210))
        exif = Image.Exif()
        exif[0x010F] = "SecretPhoneMaker"
        exif[0x0110] = "SecretPhoneModel"
        buf = BytesIO()
        img.save(buf, format="JPEG", exif=exif.tobytes())

        uploaded = SimpleUploadedFile(
            "photo.jpg",
            buf.getvalue(),
            content_type="image/jpeg",
        )
        optimized = optimize_uploaded_image(uploaded, max_size=(512, 512))
        self.assertTrue(optimized.name.endswith((".webp", ".jpg")))

        with Image.open(optimized) as clean_img:
            self.assertLessEqual(clean_img.width, 512)
            self.assertLessEqual(clean_img.height, 512)
            self.assertEqual(len(clean_img.getexif()), 0)


class UnifiedSearchFTSTests(TestCase):
    def test_fts5_searches_cyrillic_across_entities_and_hides_unpublished(self):
        from portfolio.models import Project

        author = make_user("квант_ученик")
        approved = make_project(author, title="Квантовый бот на Python")
        pending = make_project(author, approved=False, title="Квантовый черновик")
        make_post(author, title="Квантовая команда")
        make_event(days=4, title="Квантовый хакатон")

        resp = self.client.get(reverse("search"), {"q": "квантов"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, approved.title)
        self.assertContains(resp, "Квантовая команда")
        self.assertContains(resp, "Квантовый хакатон")
        self.assertNotContains(resp, pending.title)

        # Фильтр по типу сущности
        only_projects = self.client.get(reverse("search"), {"q": "квантов", "kind": "project"})
        self.assertContains(only_projects, approved.title)
        self.assertNotContains(only_projects, "Квантовая команда")

        # После одобрения проект автоматически индексируется сигналом
        pending.status = Project.Status.APPROVED
        pending.save()
        after_approve = self.client.get(reverse("search"), {"q": "черновик"})
        self.assertContains(after_approve, pending.title)

    def test_non_sqlite_orm_fallback_returns_matching_entities(self):
        from unittest.mock import patch
        from core.search import search_all, search_ids

        author = make_user("pg_fallback_user")
        approved = make_project(author, title="PostgreSQL навигатор")
        make_project(author, approved=False, title="PostgreSQL скрытый")

        with patch("core.search._is_sqlite", return_value=False):
            ids = search_ids("project", "PostgreSQL")
            self.assertEqual(ids, [approved.pk])
            items = search_all("PostgreSQL")
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["title"], approved.title)


class NotificationsPaginationAndPasswordLinkTests(TestCase):
    def test_notifications_paginated_highlight_new_and_mark_read(self):
        user = make_user("notif_paginated_user")
        for i in range(23):
            Notification.objects.create(recipient=user, text=f"Прочитанное #{i}", is_read=True)
        unread = Notification.objects.create(recipient=user, text="Свежее уведомление", is_read=False)

        self.client.force_login(user)
        page1 = self.client.get(reverse("notifications"))
        self.assertEqual(page1.status_code, 200)
        self.assertContains(page1, "Свежее уведомление")
        self.assertContains(page1, "Новое")
        self.assertContains(page1, "?page=2")
        self.assertEqual(len(page1.context["items"]), 20)

        unread.refresh_from_db()
        self.assertTrue(unread.is_read)

        page2 = self.client.get(reverse("notifications"), {"page": 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["items"]), 4)

    def test_password_change_link_visible_in_menu_and_profile(self):
        user = make_user("pw_link_user")
        self.client.force_login(user)
        pw_url = reverse("accounts:password_change")

        for url in (
            reverse("home"),
            reverse("accounts:profile", args=[user.pk]),
            reverse("accounts:profile_edit"),
        ):
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, pw_url)


class SchoolsAtlasTests(TestCase):
    def test_schools_atlas_ranking_and_filters(self):
        from accounts.models import Profile, Skill, UserSkill
        from portfolio.models import ProjectUpdate, Vote

        mentor_user = make_user("atlas_mentor")
        mentor_user.groups.add(Group.objects.get(name="Наставники"))
        Profile.objects.update_or_create(
            user=mentor_user,
            defaults={"school": "  IT-Куб  Брянск ", "city": "Брянск", "show_school_city": True},
        )
        itcube_peer = make_user("atlas_itcube_peer")
        Profile.objects.update_or_create(
            user=itcube_peer,
            defaults={"school": "IT-Куб Брянск", "city": "Брянск", "show_school_city": True},
        )
        py, _ = Skill.objects.get_or_create(name="Python", defaults={"category": Skill.Category.LANGUAGE})
        UserSkill.objects.create(user=mentor_user, skill=py, level=UserSkill.Level.ADVANCED)
        proj1 = make_project(mentor_user, title="Умная теплица")
        voter = make_user("atlas_voter")
        Vote.objects.create(project=proj1, user=voter)
        ProjectUpdate.objects.create(project=proj1, author=mentor_user, title="v1", body="Старт")

        student_user = make_user("atlas_student")
        Profile.objects.update_or_create(
            user=student_user,
            defaults={"school": "Кванториум", "city": "Клинцы", "show_school_city": True},
        )
        kv_peer = make_user("atlas_kv_peer")
        Profile.objects.update_or_create(
            user=kv_peer,
            defaults={"school": "Кванториум", "city": "Клинцы", "show_school_city": True},
        )
        make_project(student_user, title="Робот-разведчик")

        # Одиночная школа (k < 2) и школа со скрытым профилем не должны попадать в атлас
        single_user = make_user("atlas_single")
        Profile.objects.update_or_create(
            user=single_user,
            defaults={"school": "Одиночная школа", "city": "Унеча", "show_school_city": True},
        )
        hidden_u1 = make_user("atlas_hidden1")
        hidden_u2 = make_user("atlas_hidden2")
        Profile.objects.update_or_create(
            user=hidden_u1,
            defaults={"school": "Приватная школа", "city": "Дятьково", "show_school_city": False},
        )
        Profile.objects.update_or_create(
            user=hidden_u2,
            defaults={"school": "Приватная школа", "city": "Дятьково", "show_school_city": False},
        )
        inactive = make_user("atlas_inactive")
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        Profile.objects.update_or_create(
            user=inactive,
            defaults={"school": "Кванториум", "city": "Клинцы", "show_school_city": True},
        )

        resp = self.client.get(reverse("schools"))
        self.assertEqual(resp.status_code, 200)
        centers = resp.context["centers"]
        self.assertEqual([c["name"] for c in centers], ["IT-Куб Брянск", "Кванториум"])
        self.assertEqual(centers[0]["rank"], 1)
        self.assertEqual(centers[0]["score"], 28)
        self.assertEqual(centers[1]["rank"], 2)
        self.assertEqual(centers[1]["score"], 18)
        self.assertNotContains(resp, "Одиночная школа")
        self.assertNotContains(resp, "Приватная школа")
        self.assertEqual(len(resp.context["top_chart"]), 2)

        by_city = self.client.get(reverse("schools"), {"city": "Клинцы"})
        self.assertEqual([c["name"] for c in by_city.context["centers"]], ["Кванториум"])

        by_skill = self.client.get(reverse("schools"), {"q": "Python"})
        self.assertEqual([c["name"] for c in by_skill.context["centers"]], ["IT-Куб Брянск"])


class SearchPrivacyAndProfileReportTests(TestCase):
    def test_search_does_not_expose_users_to_guests_or_personal_school_city(self):
        from accounts.models import Profile

        kid = make_user("ivan_br_kid")
        Profile.objects.update_or_create(
            user=kid,
            defaults={
                "school": "Гимназия №777",
                "city": "Жуковка",
                "interests": "Роботы",
                "about": "Живу на улице Ленина",
                "show_school_city": True,
                "show_bio": False,
            },
        )

        # Анонимный поиск по логину/школе/городу не находит ребёнка
        anon_by_name = self.client.get(reverse("search"), {"q": "ivan_br_kid"})
        self.assertEqual(anon_by_name.context["results"], [])
        anon_by_school = self.client.get(reverse("search"), {"q": "Гимназия №777"})
        self.assertEqual(anon_by_school.context["results"], [])

        # Даже авторизованный поиск не ищет по школе, городу и «о себе»
        viewer = make_user("search_auth_viewer")
        self.client.force_login(viewer)
        self.assertEqual(
            self.client.get(reverse("search"), {"q": "Гимназия №777"}).context["results"],
            [],
        )
        self.assertEqual(
            self.client.get(reverse("search"), {"q": "Жуковка"}).context["results"],
            [],
        )
        self.assertEqual(
            self.client.get(reverse("search"), {"q": "Ленина"}).context["results"],
            [],
        )
        auth_by_name = self.client.get(reverse("search"), {"q": "ivan_br_kid", "kind": "user"})
        self.assertEqual(len(auth_by_name.context["results"]), 1)
        self.assertEqual(auth_by_name.context["results"][0]["title"], "ivan_br_kid")
        self.assertNotIn("Гимназия", auth_by_name.context["results"][0]["snippet"])

    def test_profile_report_and_moderator_clear_action(self):
        from accounts.models import Profile
        from core.models import AuditLog

        target = make_user("reported_kid")
        prof, _ = Profile.objects.update_or_create(
            user=target,
            defaults={"school": "Школа", "city": "Брянск", "about": "Плохой текст", "show_bio": True},
        )
        reporter = make_user("profile_reporter")
        mod = make_user("profile_moderator")
        mod.groups.add(Group.objects.get(name="Модераторы"))

        self.client.force_login(reporter)
        rep_resp = self.client.post(
            reverse("core:report", args=["profile", prof.pk]),
            {"reason": Report.Reason.PERSONAL, "details": "Указаны лишние данные"},
        )
        self.assertEqual(rep_resp.status_code, 302)
        report = Report.objects.get(kind=Report.Kind.PROFILE, object_id=prof.pk)

        self.client.force_login(mod)
        handle = self.client.post(
            reverse("core:report_handle", args=[report.pk]),
            {"action": "delete"},
        )
        self.assertEqual(handle.status_code, 302)
        prof.refresh_from_db()
        self.assertEqual(prof.school, "")
        self.assertEqual(prof.city, "")
        self.assertEqual(prof.about, "")
        self.assertFalse(prof.show_bio)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.RESOLVED)
        self.assertTrue(
            AuditLog.objects.filter(action="profile_cleared", target=target.username).exists()
        )

    def test_privacy_page_has_no_placeholders_and_links_export_delete(self):
        resp = self.client.get(reverse("privacy"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "[Полное название")
        self.assertNotContains(resp, "[Укажите")
        self.assertNotContains(resp, "[Оператор должен")
        self.assertContains(resp, reverse("accounts:data_export"))
        self.assertContains(resp, reverse("accounts:delete_account"))


class P2P3FixesTests(TestCase):
    def test_re_reporting_allowed_after_previous_report_closed_and_self_handle_forbidden(self):
        author = make_user("rerep_author")
        reporter = make_user("rerep_reporter")
        mod = make_user("rerep_mod")
        mod.groups.add(Group.objects.get(name="Модераторы"))
        proj = make_project(author, title="Проект с повторной жалобой")

        self.client.force_login(reporter)
        rep_url = reverse("core:report", args=["project", proj.pk])
        self.assertEqual(
            self.client.post(rep_url, {"reason": Report.Reason.SPAM, "details": "1"}).status_code,
            302,
        )
        first = Report.objects.get(reporter=reporter, kind=Report.Kind.PROJECT, object_id=proj.pk)

        self.client.force_login(mod)
        self.assertEqual(
            self.client.post(reverse("core:report_handle", args=[first.pk]), {"action": "dismiss"}).status_code,
            302,
        )
        self.assertTrue(
            AuditLog.objects.filter(actor=mod, action="report_dismissed", target=f"project:{proj.pk}").exists()
        )

        # После закрытия первой жалобы можно отправить повторную жалобу на тот же материал
        self.client.force_login(reporter)
        self.assertEqual(
            self.client.post(rep_url, {"reason": Report.Reason.ABUSE, "details": "2"}).status_code,
            302,
        )
        self.assertEqual(
            Report.objects.filter(reporter=reporter, kind=Report.Kind.PROJECT, object_id=proj.pk).count(),
            2,
        )

        # Модератор не может рассматривать жалобу на собственный материал
        mod_proj = make_project(mod, title="Проект самого модератора")
        mod_rep = Report.objects.create(
            reporter=reporter, kind=Report.Kind.PROJECT, object_id=mod_proj.pk, reason=Report.Reason.OTHER
        )
        self.client.force_login(mod)
        self.assertEqual(
            self.client.post(reverse("core:report_handle", args=[mod_rep.pk]), {"action": "dismiss"}).status_code,
            403,
        )

    def test_search_ids_exceeds_200_and_report_queue_paginates(self):
        from core.search import search_ids

        author = make_user("bulk_author")
        mod = make_user("bulk_mod")
        mod.groups.add(Group.objects.get(name="Модераторы"))
        for i in range(25):
            rep_user = make_user(f"bulk_rep_{i}")
            p = make_project(author, title=f"Массовый поиск #{i}")
            Report.objects.create(
                reporter=rep_user, kind=Report.Kind.PROJECT, object_id=p.pk, reason=Report.Reason.OTHER
            )

        self.client.force_login(mod)
        q_p2 = self.client.get(reverse("core:reports"), {"page": 2})
        self.assertEqual(q_p2.status_code, 200)
        self.assertEqual(q_p2.context["page_obj"].paginator.count, 25)
        self.assertEqual(len(q_p2.context["items"]), 5)

        # Больше 200 проектов возвращаются без обрезки
        from unittest.mock import patch
        from portfolio.models import Project

        Project.objects.bulk_create([
            Project(author=author, title=f"ПоискЛимит {i}", description="описание", status=Project.Status.APPROVED)
            for i in range(210)
        ])
        with patch("core.search._is_sqlite", return_value=False):
            ids = search_ids("project", "ПоискЛимит")
            self.assertEqual(len(ids), 210)

    def test_nav_active_not_confused_by_projects_team_subpath(self):
        author = make_user("nav_author")
        proj = make_project(author, title="Навигационный проект")
        self.client.force_login(author)
        resp = self.client.get(reverse("portfolio:team", args=[proj.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'href="/team/" class="active"')
        self.assertContains(resp, 'href="/projects/" class="active"')
        self.assertContains(resp, 'data-theme="auto"')

    def test_notifications_mark_only_current_page_and_mark_all_button(self):
        user = make_user("notif_page_only_user")
        for i in range(25):
            Notification.objects.create(recipient=user, text=f"Новое #{i}", is_read=False)

        self.client.force_login(user)
        p1 = self.client.get(reverse("notifications"))
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(p1.context["unread_on_visit"], 20)
        self.assertEqual(p1.context["remaining_unread"], 5)
        self.assertContains(p1, "Отметить все прочитанными")
        self.assertEqual(user.notifications.filter(is_read=False).count(), 5)

        mark_all = self.client.post(reverse("notifications_read_all"))
        self.assertRedirects(mark_all, reverse("notifications"))
        self.assertEqual(user.notifications.filter(is_read=False).count(), 0)

    def test_search_db_pagination_exceeds_200_and_highlights_safely(self):
        from unittest.mock import patch
        from core.search import rebuild_search_index
        from portfolio.models import Project

        author = make_user("search_bulk_author")
        Project.objects.bulk_create([
            Project(
                author=author,
                title=f"СпутникБрянск #{i}",
                description="Телеметрия <script>alert(1)</script> спутник сигнал",
                status=Project.Status.APPROVED,
            )
            for i in range(215)
        ])
        rebuild_search_index()

        # FTS5 DB-пагинация: 215 совпадений (не обрезаются до 200), 11 страниц
        p11 = self.client.get(reverse("search"), {"q": "спутник", "page": 11})
        self.assertEqual(p11.status_code, 200)
        self.assertEqual(p11.context["page_obj"].paginator.count, 215)
        self.assertEqual(len(p11.context["results"]), 15)
        self.assertContains(p11, '<mark class="search-hl">')
        self.assertNotContains(p11, "<script>alert(1)</script>", html=False)
        self.assertContains(p11, "&lt;script&gt;alert(1)&lt;/script&gt;")

        # ORM fallback DB-пагинация: также без лимита 200
        with patch("core.search._is_sqlite", return_value=False):
            fb11 = self.client.get(reverse("search"), {"q": "спутник", "page": 11})
            self.assertEqual(fb11.status_code, 200)
            self.assertEqual(fb11.context["page_obj"].paginator.count, 215)
            self.assertEqual(len(fb11.context["results"]), 15)

    def test_visual_upgrades_sigils_gravity_hero_and_view_transitions(self):
        from core.templatetags.orbital_sigil import project_sigil, user_sigil
        from portfolio.models import Project

        author = make_user("sigil_pilot")
        project = make_project(author, title="Экзопланета <32>")
        svg1 = project_sigil(project)
        svg2 = project_sigil(project)
        self.assertEqual(svg1, svg2)
        self.assertIn("orbital-sigil-cover", svg1)
        self.assertNotIn("<32>", svg1)
        self.assertIn("&lt;32&gt;", svg1)

        u_svg = user_sigil(author)
        self.assertIn("user-sigil-svg", u_svg)

        home_resp = self.client.get(reverse("home"))
        self.assertContains(home_resp, 'id="gravity-grid-canvas"')
        self.assertContains(home_resp, "hero-geo-hud")
        self.assertContains(home_resp, 'id="edge-space-layer"')
        self.assertContains(home_resp, 'id="edge-page-canvas"')
        self.assertContains(home_resp, 'id="cosmic-warp-veil"')
        self.assertContains(home_resp, "data-warp-toggle")
        self.assertContains(home_resp, "data-warp-toggle-compact")
        self.assertContains(home_resp, "visual-fx.js?v=8")
        self.assertContains(home_resp, "nebula-hero.js?v=3")
        self.assertContains(home_resp, f"view-transition-name: proj-cover-{project.pk}")

        list_resp = self.client.get(reverse("portfolio:list"))
        self.assertContains(list_resp, "orbital-sigil-cover")
        self.assertContains(list_resp, f"view-transition-name: proj-title-{project.pk}")

        detail_resp = self.client.get(project.get_absolute_url())
        self.assertContains(detail_resp, "orbital-sigil-badge")
        self.assertContains(detail_resp, f"view-transition-name: proj-cover-{project.pk}")
        self.assertContains(detail_resp, f"view-transition-name: proj-title-{project.pk}")

        prof_resp = self.client.get(reverse("accounts:profile", args=[author.pk]))
        self.assertContains(prof_resp, "user-sigil-svg")
        self.assertContains(prof_resp, 'id="prof-pass-canvas-wrap"')

    def test_edge_telemetry_and_sector_dock_vary_per_tab(self):
        user = make_user("dock_pilot")
        checks = [
            (reverse("home"), 'data-sector="home"', "IT·32 // 53.24°N · ГЛАВНАЯ"),
            (reverse("portfolio:list"), 'data-sector="projects"', "IT·32 // 53.24°N · ПРОЕКТЫ"),
            (reverse("team_board:list"), 'data-sector="teams"', "IT·32 // 53.24°N · КОМАНДЫ"),
            (reverse("events:list"), 'data-sector="events"', "IT·32 // 53.24°N · АФИША"),
            (reverse("schools"), 'data-sector="schools"', "IT·32 // 53.24°N · АТЛАС ШКОЛ"),
            (reverse("accounts:profile", args=[user.pk]), 'data-sector="profile"', "IT·32 // 53.24°N · ПРОФИЛЬ"),
        ]
        for url, sector_attr, rail_label in checks:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, sector_attr)
            self.assertContains(resp, rail_label)
            self.assertContains(resp, "data-theme-toggle-compact")

        # Для авторизованного пользователя правый док содержит прямую ссылку на профиль
        self.client.force_login(user)
        auth_resp = self.client.get(reverse("portfolio:list"))
        self.assertContains(auth_resp, f'href="{reverse("accounts:profile", args=[user.pk])}"')

    def test_about_page_renders_live_stats_and_interactive_modules(self):
        author = make_user("about_author")
        make_project(author, title="Проект на вкладке О проекте")
        resp = self.client.get(reverse("about"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'data-sector="about"')
        self.assertContains(resp, "about-terminal-card")
        self.assertContains(resp, "about-radar-toggle")
        self.assertContains(resp, "about-dino-btn")
        self.assertContains(resp, "about-flow-tabs")
        self.assertContains(resp, "about-fx.js?v=1")
        self.assertEqual(resp.context["stats"]["projects"], 1)

    def test_privacy_policy_legal_clauses_and_no_external_fonts(self):
        with override_settings(
            OPERATOR_NAME="МАОУ Лицей № 1 Брянска",
            OPERATOR_ADDRESS="241000, г. Брянск, ул. Тестовая, д. 1",
            OPERATOR_EMAIL="dpo@school.local",
        ):
            priv = self.client.get(reverse("privacy"))
        self.assertEqual(priv.status_code, 200)
        self.assertContains(priv, "МАОУ Лицей № 1 Брянска")
        self.assertContains(priv, "241000, г. Брянск, ул. Тестовая, д. 1")
        self.assertContains(priv, "dpo@school.local")
        self.assertContains(priv, "10.1")
        self.assertContains(priv, "ст. 18")
        self.assertContains(priv, "ст. 26 и ст. 28 ГК РФ")
        self.assertContains(priv, "436-ФЗ")

        for url in (reverse("home"), reverse("privacy"), reverse("accounts:register")):
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertNotContains(page, "fonts.googleapis.com")
            self.assertNotContains(page, "fonts.gstatic.com")

        reg_page = self.client.get(reverse("accounts:register"))
        self.assertContains(reg_page, "меньше 14 лет")
        self.assertContains(reg_page, "14–17 лет")

        user = make_user("privacy_ui_user")
        self.client.force_login(user)
        edit_page = self.client.get(reverse("accounts:profile_edit"))
        self.assertContains(edit_page, "ст. 10.1 152-ФЗ")

    def test_svg_icons_replace_emojis_across_pages(self):
        author = make_user("svg_author")
        proj = make_project(author, title="Векторный проект")
        forbidden_emojis = ("🤝", "🚀", "🏆", "⭐", "💬", "🧠", "🎓", "📡", "🦖", "🌙", "☀️", "⚡", "📌", "📋", "⏸", "▶")
        self.client.force_login(author)
        for url in (
            reverse("home"),
            reverse("about"),
            reverse("schools"),
            reverse("accounts:profile", args=[author.pk]),
            reverse("portfolio:board", args=[proj.pk]),
            reverse("portfolio:chat", args=[proj.pk]),
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'class="ui-sprite"')
            self.assertContains(resp, '<svg class="ui-ico"')
            for em in forbidden_emojis:
                self.assertNotContains(resp, em)
        # Проверим конкретные SVG-символы на вкладках «О проекте» и в профиле
        about_resp = self.client.get(reverse("about"))
        self.assertContains(about_resp, "#ico-signal")
        self.assertContains(about_resp, "#ico-dino")
        prof_resp = self.client.get(reverse("accounts:profile", args=[author.pk]))
        self.assertContains(prof_resp, "#ico-rocket")

    def test_security_audit_fixes_csp_admin_throttle_images_secret_and_backup(self):
        from io import BytesIO
        import tempfile
        from pathlib import Path
        from django.conf import settings
        from django.core.cache import cache
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from PIL import Image
        from config.settings import validate_secret_key
        from core.images import optimize_uploaded_image

        cache.clear()
        self.addCleanup(cache.clear)

        # 1. SECRET_KEY validation rejects placeholders and short keys
        for bad_key in (
            "",
            "short-key",
            "dev-only-insecure-key",
            "change-me-in-production-to-a-long-random-50-char-key",
            "a" * 60,
        ):
            with self.assertRaises(RuntimeError):
                validate_secret_key(bad_key)
        validate_secret_key("K9!pX3#vQ7@mZ2^wL8*nR4$tY6&bF5+jD1_hG0~sA9-cV3=eN7")

        # 2. Strict CSP with nonce, Permissions-Policy, COOP, and zero inline event handlers
        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        csp = resp.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self' 'nonce-", csp)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)
        self.assertIn("Permissions-Policy", resp.headers)
        self.assertEqual(resp.headers.get("Cross-Origin-Opener-Policy"), "same-origin")
        nonce = resp.context["csp_nonce"]
        self.assertTrue(nonce)
        self.assertContains(resp, f'<script nonce="{nonce}">')

        # 3. Admin login throttling (429 after repeated failures)
        for _ in range(5):
            r = self.client.post(
                "/admin/login/",
                {"username": "admin_brute", "password": "wrong"},
            )
            self.assertEqual(r.status_code, 200)
        locked_admin = self.client.post(
            "/admin/login/",
            {"username": "admin_brute", "password": "wrong"},
        )
        self.assertEqual(locked_admin.status_code, 429)

        # 4. Image hardening: rejects disallowed format (BMP disguised as .png) and >25MP bomb
        bmp_buf = BytesIO()
        Image.new("RGB", (32, 32), color="red").save(bmp_buf, format="BMP")
        bad_bmp = SimpleUploadedFile("fake.png", bmp_buf.getvalue(), content_type="image/png")
        with self.assertRaises(ValidationError):
            optimize_uploaded_image(bad_bmp)

        bomb_buf = BytesIO()
        Image.new("1", (6000, 6000)).save(bomb_buf, format="PNG")
        bomb_file = SimpleUploadedFile("bomb.png", bomb_buf.getvalue(), content_type="image/png")
        with self.assertRaises(ValidationError):
            optimize_uploaded_image(bomb_file)

        # 5. Backup command blocks writing inside MEDIA_ROOT / STATIC_ROOT
        with tempfile.TemporaryDirectory() as td:
            media_dir = Path(td) / "media"
            media_dir.mkdir()
            with override_settings(MEDIA_ROOT=media_dir):
                with self.assertRaises(CommandError):
                    call_command("backup", f"--output={media_dir / 'dump'}")

        # 6. User enumeration mitigated in team_invite & team_set_mentor
        owner = make_user("enum_proj_owner")
        proj = make_project(owner, title="Проект без утечек")
        self.client.force_login(owner)
        r_inv_missing = self.client.post(
            reverse("portfolio:team_invite", args=[proj.pk]),
            {"username": "nonexistent_kid_xyz"},
            follow=True,
        )
        existing_kid = make_user("real_kid_invitee")
        r_inv_real = self.client.post(
            reverse("portfolio:team_invite", args=[proj.pk]),
            {"username": existing_kid.username},
            follow=True,
        )
        self.assertEqual(
            [str(m) for m in r_inv_missing.context["messages"]],
            [str(m) for m in r_inv_real.context["messages"]],
        )
        r_m_missing = self.client.post(
            reverse("portfolio:team_set_mentor", args=[proj.pk]),
            {"username": "nonexistent_mentor_xyz"},
            follow=True,
        )
        r_m_regular = self.client.post(
            reverse("portfolio:team_set_mentor", args=[proj.pk]),
            {"username": existing_kid.username},
            follow=True,
        )
        self.assertEqual(
            [str(m) for m in r_m_missing.context["messages"]],
            [str(m) for m in r_m_regular.context["messages"]],
        )

    def test_settings_prod_rejects_lingering_debug_without_secret_key(self):
        import os
        import subprocess
        import sys

        env = os.environ.copy()
        env.pop("DJANGO_SECRET_KEY", None)
        env["DJANGO_DEBUG"] = "1"
        env["DJANGO_ALLOWED_HOSTS"] = "example.ru"
        env["DJANGO_ADMIN_URL"] = "panel-x7k2/"
        proc = subprocess.run(
            [sys.executable, "-c", "import config.settings_prod"],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", proc.stderr)
