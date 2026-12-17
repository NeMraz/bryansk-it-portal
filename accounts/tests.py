from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from datetime import timedelta

from django.utils import timezone

from core.editing import EDIT_WINDOW_MINUTES
from core.models import Notification

from .models import PortfolioItem, ProfileComment
from .views import MAX_PORTFOLIO_ITEMS

from core.factories import PASSWORD, make_project, make_user
from core.models import AuditLog
from portfolio.models import Comment, Vote

from .models import Profile, Skill, UserSkill
from .stats import profile_stats
from .views import MAX_SKILLS

from tempfile import TemporaryDirectory

from django.contrib import admin
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from io import BytesIO
from PIL import Image

User = get_user_model()

NEW_PASSWORD = 'Another-Str0ng-Pass-2027'


class AccountsFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.media_directory = TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

    def test_profile_is_registered_in_admin(self):
        self.assertIn(Profile, admin.site._registry)

    def test_registration_creates_profile_and_logs_user_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "bryansk_student",
                "email": "student_private@example.com",
                "birth_year": "2009",
                "guardian_consent": "on",
                "password1": "strong-password-97",
                "password2": "strong-password-97",
                "agree": "on",
            },
        )

        user = get_user_model().objects.get(username="bryansk_student")
        self.assertRedirects(
            response,
            reverse("accounts:profile", kwargs={"user_id": user.id}),
        )
        self.assertTrue(hasattr(user, "profile"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.id)

    def test_profile_can_be_edited_with_avatar(self):
        user = get_user_model().objects.create_user(
            username="student",
            password="test-password-97",
        )
        profile = Profile.objects.create(user=user)
        self.client.force_login(user)

        image_bytes = BytesIO()
        image = Image.new("RGB", (1, 1), "white")
        image.save(image_bytes, format="PNG")
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {
                "school": "Школа № 1",
                "city": "Брянск",
                "interests": "Python",
                "about": "Изучаю Django",
                "avatar": SimpleUploadedFile(
                    "avatar.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            },
        )

        profile.refresh_from_db()
        self.assertRedirects(
            response,
            reverse("accounts:profile", kwargs={"user_id": user.id}),
        )
        self.assertEqual(profile.city, "Брянск")
        self.assertTrue(profile.avatar)
        self.assertTrue(profile.avatar.storage.exists(profile.avatar.name))

    def test_login_logout_and_private_edit_access(self):
        get_user_model().objects.create_user(
            username="student",
            password="test-password-97",
        )

        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": "test-password-97"},
        )
        self.assertRedirects(response, reverse("home"))

        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("home"))

        response = self.client.get(reverse("accounts:profile_edit"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:profile_edit')}",
        )


class AccountAvatarTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.media_directory = TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

    def test_avatar_must_be_a_real_image(self):
        user = get_user_model().objects.create_user(
            username="student",
            password="test-password-97",
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:profile_edit"),
            {
                "school": "Школа № 1",
                "city": "Брянск",
                "interests": "Python",
                "about": "Изучаю Django",
                "avatar": SimpleUploadedFile(
                    "avatar.png",
                    b"<?php echo 'hacked'; ?>",
                    content_type="image/png",
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertTrue(
            any("изображение" in error for error in form.errors["avatar"]),
            form.errors["avatar"],
        )
        user.profile.refresh_from_db()
        self.assertFalse(user.profile.avatar)


class AccountRegressionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_registration_rejects_weak_password_and_duplicate_username(self):
        weak_response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "new_student",
                "birth_year": "2009",
                "guardian_consent": "on",
                "password1": "12345",
                "password2": "12345",
                "agree": "on",
            },
        )
        self.assertEqual(weak_response.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(username="new_student").exists()
        )

        make_user("existing_student")
        duplicate_response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "existing_student",
                "birth_year": "2009",
                "guardian_consent": "on",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertEqual(
            get_user_model().objects.filter(username="existing_student").count(),
            1,
        )

    def test_registration_requires_consent(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "no_consent_student",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(username="no_consent_student").exists()
        )
        self.assertContains(response, "Без согласия регистрация невозможна.")

    def test_login_rejects_wrong_password_and_unknown_profile_is_404(self):
        make_user("student")
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(
            self.client.get(reverse("accounts:profile", args=[999999])).status_code,
            404,
        )

    def test_user_can_update_public_profile(self):
        user = make_user("profile_student")
        self.client.force_login(user)
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {
                "school": "Лицей № 1",
                "city": "Брянск",
                "interests": "Python",
                "about": "Изучаю программирование",
            },
        )

        self.assertRedirects(response, reverse("accounts:profile", args=[user.pk]))
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.city, "Брянск")
        self.assertEqual(user.profile.about, "Изучаю программирование")


class ProfileProjectsTests(TestCase):
    def test_profile_shows_only_published_projects_and_stats(self):
        author = make_user("profile_projects_author")
        visible = make_project(author, title="Видимый проект")
        make_project(author, approved=False, title="Скрытый проект")
        Vote.objects.create(project=visible, user=make_user("profile_projects_fan"))

        response = self.client.get(
            reverse("accounts:profile", args=[author.pk])
        )

        self.assertContains(response, "Видимый проект")
        self.assertNotContains(response, "Скрытый проект")
        self.assertEqual(response.context['stats']['projects'], 1)
        self.assertEqual(response.context['stats']['votes_received'], 1)
        self.assertEqual(response.context['stats']['votes_received'], 1)


class PasswordChangeTests(TestCase):
    def test_password_change_requires_login(self):
        response = self.client.get(reverse("accounts:password_change"))
        self.assertEqual(response.status_code, 302)

    def test_user_can_change_own_password_and_remains_logged_in(self):
        user = make_user("password_change_user")
        Profile.objects.create(user=user)
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": PASSWORD,
                "new_password1": NEW_PASSWORD,
                "new_password2": NEW_PASSWORD,
            },
        )

        self.assertRedirects(response, reverse("home"))
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertFalse(Profile.objects.get(user=user).must_change_password)
        self.assertEqual(self.client.get(reverse("portfolio:list")).status_code, 200)

    def test_wrong_old_password_is_rejected(self):
        user = make_user("password_wrong_old")
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": "incorrect-password",
                "new_password1": NEW_PASSWORD,
                "new_password2": NEW_PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))


class PasswordResetByAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="password_reset_admin",
            password=PASSWORD,
        )
        self.student = make_user("password_reset_student")
        self.reset_url = reverse(
            "accounts:password_reset_do",
            args=[self.student.pk],
        )

    def reset_as_admin(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.reset_url, follow=True)
        self.client.logout()
        return response

    def test_admin_reset_requires_password_change_and_creates_audit_record(self):
        response = self.reset_as_admin()

        self.assertEqual(response.status_code, 200)
        temporary_password = response.context["password"]
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password(temporary_password))
        self.assertFalse(self.student.check_password(PASSWORD))
        self.assertTrue(self.student.profile.must_change_password)
        self.assertIn("no-store", response["Cache-Control"])

        audit_entry = AuditLog.objects.get()
        self.assertEqual(
            (
                audit_entry.actor,
                audit_entry.action,
                audit_entry.target,
            ),
            (self.admin, "password_reset", self.student.username),
        )

    def test_temporary_password_reveal_is_single_use(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.reset_url, follow=True)
        reveal_url = response.request["PATH_INFO"]
        self.assertContains(response, response.context["password"])

        repeated_response = self.client.get(reveal_url)

        self.assertEqual(repeated_response.status_code, 404)

    def test_regular_users_and_staff_moderators_cannot_reset_password(self):
        users = (
            make_user("password_reset_regular"),
            make_user("password_reset_moderator", is_staff=True),
        )
        for user in users:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.post(self.reset_url)
                self.assertEqual(response.status_code, 403)

        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password(PASSWORD))
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_cannot_reset_another_superuser_or_self(self):
        other_admin = get_user_model().objects.create_superuser(
            username="password_reset_admin_other",
            password=PASSWORD,
        )
        self.client.force_login(self.admin)

        for target in (other_admin, self.admin):
            with self.subTest(user=target.username):
                response = self.client.post(
                    reverse(
                        "accounts:password_reset_do",
                        args=[target.pk],
                    )
                )
                self.assertEqual(response.status_code, 403)

        other_admin.refresh_from_db()
        self.assertTrue(other_admin.check_password(PASSWORD))

    def test_reset_endpoint_requires_post(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.reset_url)
        self.assertEqual(response.status_code, 405)

    def test_search_is_available_to_support_and_superusers(self):
        search_url = reverse("accounts:password_reset_tool")
        self.client.force_login(make_user("password_search_regular"))
        self.assertEqual(self.client.get(search_url).status_code, 403)

        self.client.force_login(
            make_user("password_search_support", role="support")
        )
        support_response = self.client.get(
            search_url,
            {"q": "password_reset_stud"},
        )
        self.assertContains(support_response, self.student.username)

        self.client.force_login(self.admin)
        response = self.client.get(search_url, {"q": "password_reset_stud"})
        self.assertContains(response, self.student.username)

    def test_support_can_reset_students_but_not_staff_or_other_role_accounts(self):
        support = make_user("password_reset_support", role="support")
        protected_targets = (
            make_user("password_reset_other_moderator", role="moderator"),
            make_user(
                "password_reset_other_organizer",
                role="organizer",
                is_staff=True,
            ),
            make_user("password_reset_other_support", role="support"),
        )
        self.client.force_login(support)

        for target in protected_targets:
            with self.subTest(target=target.username):
                response = self.client.post(
                    reverse("accounts:password_reset_do", args=[target.pk])
                )
                self.assertEqual(response.status_code, 403)

        response = self.client.post(self.reset_url)
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertTrue(self.student.profile.must_change_password)

    def test_temporary_password_requires_change_before_access(self):
        reset_response = self.reset_as_admin()
        temporary_password = reset_response.context["password"]
        login_response = self.client.post(
            reverse("accounts:login"),
            {
                "username": self.student.username,
                "password": temporary_password,
            },
        )
        self.assertEqual(login_response.status_code, 302)

        blocked_response = self.client.get(reverse("portfolio:list"))
        self.assertRedirects(
            blocked_response,
            reverse("accounts:password_change"),
        )

        change_response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": temporary_password,
                "new_password1": NEW_PASSWORD,
                "new_password2": NEW_PASSWORD,
            },
        )

        self.assertRedirects(change_response, reverse("home"))
        self.assertFalse(self.student.profile.must_change_password)
        self.assertEqual(self.client.get(reverse("portfolio:list")).status_code, 200)

    def test_user_can_log_out_before_changing_temporary_password(self):
        temporary_password = self.reset_as_admin().context["password"]
        self.client.post(
            reverse("accounts:login"),
            {
                "username": self.student.username,
                "password": temporary_password,
            },
        )

        response = self.client.post(reverse("accounts:logout"))

        self.assertRedirects(
            response,
            reverse("home"),
            fetch_redirect_response=False,
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_reset_invalidates_an_existing_student_session(self):
        student_client = self.client_class()
        student_client.force_login(self.student)
        self.client.force_login(self.admin)
        self.client.post(self.reset_url)

        response = student_client.get(reverse("portfolio:list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", student_client.session)

    def test_audit_log_is_read_only_in_admin(self):
        entry = AuditLog.objects.create(
            actor=self.admin,
            action="password_reset",
            target=self.student.username,
        )
        audit_admin = admin.site._registry[AuditLog]
        request = type("Request", (), {"user": self.admin})()

        self.assertFalse(audit_admin.has_add_permission(request))
        self.assertTrue(audit_admin.has_view_permission(request, entry))
        self.assertFalse(audit_admin.has_change_permission(request, entry))
        self.assertFalse(audit_admin.has_delete_permission(request, entry))

class SkillsTests(TestCase):
    def setUp(self):
        self.user = make_user('anna')
        self.python = Skill.objects.get(name='Python')
        self.url = reverse('accounts:skills')

    def test_catalog_is_loaded(self):
        """Каталог навыков загружен автоматически"""
        self.assertGreaterEqual(Skill.objects.count(), 20)

    def test_skills_page_requires_login(self):
        """Страница навыков только для вошедших"""
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_user_adds_skill_with_level(self):
        """Пользователь добавляет навык с уровнем"""
        self.client.force_login(self.user)
        response = self.client.post(self.url, {'skill': self.python.pk, 'level': 'beginner'})
        self.assertRedirects(response, self.url)
        item = UserSkill.objects.get()
        self.assertEqual((item.user, item.skill, item.level),
                         (self.user, self.python, 'beginner'))

    def test_adding_same_skill_updates_level(self):
        """Повторное добавление навыка меняет уровень, а не создаёт дубль"""
        self.client.force_login(self.user)
        self.client.post(self.url, {'skill': self.python.pk, 'level': 'beginner'})
        self.client.post(self.url, {'skill': self.python.pk, 'level': 'advanced'})
        self.assertEqual(UserSkill.objects.count(), 1)
        self.assertEqual(UserSkill.objects.get().level, 'advanced')

    def test_invalid_level_is_rejected(self):
        """Несуществующий уровень не принимается"""
        self.client.force_login(self.user)
        self.client.post(self.url, {'skill': self.python.pk, 'level': 'guru'})
        self.assertEqual(UserSkill.objects.count(), 0)

    def test_skill_limit(self):
        """Больше 15 навыков указать нельзя"""
        skills = [
            Skill.objects.get_or_create(name=f'Тестовый навык {n}')[0]
            for n in range(MAX_SKILLS + 1)
        ]
        for skill in skills[:MAX_SKILLS]:
            UserSkill.objects.create(user=self.user, skill=skill)
        self.client.force_login(self.user)
        self.client.post(self.url, {'skill': skills[MAX_SKILLS].pk, 'level': 'beginner'})
        self.assertEqual(UserSkill.objects.filter(user=self.user).count(), MAX_SKILLS)

    def test_user_deletes_only_own_skill(self):
        """Удалить можно только свой навык"""
        mine = UserSkill.objects.create(user=self.user, skill=self.python)
        other = UserSkill.objects.create(user=make_user('boris'), skill=self.python)
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.post(reverse('accounts:skill_delete', args=[other.pk])).status_code, 404
        )
        self.assertTrue(UserSkill.objects.filter(pk=other.pk).exists())
        self.client.post(reverse('accounts:skill_delete', args=[mine.pk]))
        self.assertFalse(UserSkill.objects.filter(pk=mine.pk).exists())

    def test_skills_are_public_on_profile(self):
        """Навыки и уровни видны всем в профиле"""
        UserSkill.objects.create(user=self.user, skill=self.python, level='intermediate')
        response = self.client.get(reverse('accounts:profile', args=[self.user.id]))
        self.assertContains(response, 'Python')
        self.assertContains(response, 'Средний')


class ProfileStatsTests(TestCase):
    def test_stats_count_only_public_activity(self):
        """В статистику идут только опубликованные проекты и их комментарии"""
        author = make_user('author')
        fan = make_user('fan')
        project = make_project(author)
        make_project(author, approved=False)   # скрытый проект не учитывается
        Vote.objects.create(project=project, user=fan)
        Comment.objects.create(project=project, author=fan, text='Класс!')
        Comment.objects.create(project=project, author=author, text='Спасибо')

        stats, badges = profile_stats(author)
        self.assertEqual(stats['projects'], 1)
        self.assertEqual(stats['votes_received'], 1)
        self.assertEqual(stats['comments_received'], 1)   # свой комментарий не считается
        self.assertEqual(stats['comments_written'], 1)
        self.assertIn('Первый проект', [name for _, name in badges])

    def test_three_projects_badge(self):
        """Три проекта дают достижение"""
        author = make_user('author')
        for number in range(3):
            make_project(author, title=f'Проект {number}')
        _, badges = profile_stats(author)
        self.assertIn('Автор трёх проектов', [name for _, name in badges])

    def test_profile_page_shows_stats_and_badges(self):
        """Профиль показывает плитки статистики и достижения"""
        author = make_user('author')
        make_project(author)
        response = self.client.get(reverse('accounts:profile', args=[author.id]))
        self.assertContains(response, 'Голосов получено')
        self.assertContains(response, 'Первый проект')


class MiniPortfolioTests(TestCase):
    def setUp(self):
        self.user = make_user('anna')
        self.url = reverse('accounts:portfolio')
        self.data = {
            'kind': 'contest', 'title': 'Школьный хакатон', 'year': 2026,
            'description': 'Заняла второе место', 'url': 'https://example.com/diploma',
        }

    def test_requires_login(self):
        """Управление портфолио только для вошедших"""
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_user_adds_item(self):
        """Пользователь добавляет запись"""
        self.client.force_login(self.user)
        response = self.client.post(self.url, self.data)
        self.assertRedirects(response, self.url)
        item = PortfolioItem.objects.get()
        self.assertEqual((item.user, item.title, item.year), (self.user, 'Школьный хакатон', 2026))

    def test_only_http_links_are_allowed(self):
        """Принимаются только ссылки http и https"""
        self.client.force_login(self.user)
        for bad in ('javascript:alert(1)', 'ftp://example.com/file'):
            with self.subTest(url=bad):
                self.client.post(self.url, {**self.data, 'url': bad})
        self.assertEqual(PortfolioItem.objects.count(), 0)

    def test_link_without_scheme_gets_http(self):
        """Ссылка без http:// дополняется автоматически"""
        self.client.force_login(self.user)
        self.client.post(self.url, {**self.data, 'url': 'example.com/diploma'})
        self.assertEqual(PortfolioItem.objects.get().url, 'http://example.com/diploma')

    def test_year_must_be_reasonable(self):
        """Нереальный год не принимается"""
        self.client.force_login(self.user)
        self.client.post(self.url, {**self.data, 'year': 1990})
        self.assertEqual(PortfolioItem.objects.count(), 0)

    def test_item_limit(self):
        """Больше 10 записей добавить нельзя"""
        for number in range(MAX_PORTFOLIO_ITEMS):
            PortfolioItem.objects.create(user=self.user, title=f'Запись {number}', year=2025)
        self.client.force_login(self.user)
        self.client.post(self.url, self.data)
        self.assertEqual(PortfolioItem.objects.count(), MAX_PORTFOLIO_ITEMS)

    def test_user_edits_and_deletes_only_own_item(self):
        """Изменить и удалить можно только свою запись"""
        mine = PortfolioItem.objects.create(user=self.user, title='Моя запись', year=2025)
        other = PortfolioItem.objects.create(
            user=make_user('boris'), title='Чужая запись', year=2025
        )
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.get(reverse('accounts:portfolio_edit', args=[other.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse('accounts:portfolio_delete', args=[other.pk])).status_code, 404
        )
        self.client.post(
            reverse('accounts:portfolio_edit', args=[mine.pk]),
            {**self.data, 'title': 'Новое название'},
        )
        mine.refresh_from_db()
        self.assertEqual(mine.title, 'Новое название')
        self.client.post(reverse('accounts:portfolio_delete', args=[mine.pk]))
        self.assertFalse(PortfolioItem.objects.filter(pk=mine.pk).exists())

    def test_items_are_public_with_safe_external_links(self):
        """Записи видны всем при наличии согласия на распространение, ссылки безопасны"""
        Profile.objects.update_or_create(
            user=self.user,
            defaults={"show_portfolio": True, "distribution_consent_at": timezone.now()},
        )
        PortfolioItem.objects.create(
            user=self.user, title='Диплом хакатона', year=2026, url='https://example.com/d'
        )
        response = self.client.get(reverse('accounts:profile', args=[self.user.id]))
        self.assertContains(response, 'Диплом хакатона')
        self.assertContains(response, 'example.com')
        self.assertContains(response, 'rel="nofollow noopener noreferrer"')


class WallTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        Profile.objects.update_or_create(
            user=self.owner,
            defaults={"show_wall": True, "distribution_consent_at": timezone.now()},
        )
        self.guest = make_user('guest')
        self.moderator = make_user('mod', role='moderator')
        self.create_url = reverse('accounts:wall_create', args=[self.owner.pk])

    def make_comment(self, text='Привет'):
        return ProfileComment.objects.create(owner=self.owner, author=self.guest, text=text)

    def test_guest_comments_and_owner_is_notified(self):
        """Гость пишет на стене, владелец получает уведомление"""
        self.client.force_login(self.guest)
        self.client.post(self.create_url, {'text': 'Классный профиль!'})
        comment = ProfileComment.objects.get()
        self.assertEqual((comment.owner, comment.author), (self.owner, self.guest))
        self.assertEqual(Notification.objects.filter(recipient=self.owner).count(), 1)

    def test_anonymous_cannot_comment(self):
        """Аноним не может писать на стене"""
        response = self.client.post(self.create_url, {'text': 'Привет'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ProfileComment.objects.count(), 0)

    def test_comments_can_be_disabled(self):
        """Владелец может отключить комментарии"""
        Profile.objects.update_or_create(user=self.owner, defaults={'allow_comments': False})
        self.client.force_login(self.guest)
        self.client.post(self.create_url, {'text': 'Привет'})
        self.assertEqual(ProfileComment.objects.count(), 0)

    def test_text_is_escaped_and_limited(self):
        """Код в тексте не выполняется, а длинный текст отклоняется"""
        self.client.force_login(self.guest)
        self.client.post(self.create_url, {'text': '<b>жирный</b>'})
        self.client.post(self.create_url, {'text': 'а' * 501})
        self.assertEqual(ProfileComment.objects.count(), 1)
        response = self.client.get(reverse('accounts:profile', args=[self.owner.pk]))
        self.assertNotContains(response, '<b>жирный</b>')
        self.assertContains(response, '&lt;b&gt;')

    def test_comments_are_throttled(self):
        """Не больше 5 комментариев в минуту"""
        self.client.force_login(self.guest)
        for number in range(7):
            self.client.post(self.create_url, {'text': f'Комментарий {number}'})
        self.assertEqual(ProfileComment.objects.filter(author=self.guest).count(), 5)

    def test_who_can_delete(self):
        """Удалить могут автор, владелец профиля и модератор, но не посторонний"""
        stranger = make_user('stranger')
        comment = self.make_comment()
        self.client.force_login(stranger)
        url = reverse('accounts:wall_delete', args=[comment.pk])
        self.assertEqual(self.client.post(url).status_code, 403)

        for user in (self.guest, self.owner, self.moderator):
            with self.subTest(user=user.username):
                comment = self.make_comment()
                self.client.force_login(user)
                self.client.post(reverse('accounts:wall_delete', args=[comment.pk]))
                self.assertFalse(ProfileComment.objects.filter(pk=comment.pk).exists())

    def test_author_edits_comment_within_window(self):
        """Автор исправляет комментарий в течение 15 минут, появляется пометка"""
        comment = self.make_comment()
        self.client.force_login(self.guest)
        self.client.post(
            reverse('accounts:wall_edit', args=[comment.pk]), {'text': 'Привет, исправил'}
        )
        comment.refresh_from_db()
        self.assertEqual(comment.text, 'Привет, исправил')
        self.assertIsNotNone(comment.edited_at)
        response = self.client.get(reverse('accounts:profile', args=[self.owner.pk]))
        self.assertContains(response, 'изменён')

    def test_edit_window_is_limited(self):
        """Через 15 минут комментарий изменить нельзя"""
        comment = self.make_comment()
        ProfileComment.objects.filter(pk=comment.pk).update(
            created_at=timezone.now() - timedelta(minutes=EDIT_WINDOW_MINUTES + 1)
        )
        self.client.force_login(self.guest)
        self.client.post(reverse('accounts:wall_edit', args=[comment.pk]), {'text': 'Поздно'})
        comment.refresh_from_db()
        self.assertEqual(comment.text, 'Привет')

    def test_only_author_can_edit(self):
        """Чужой комментарий изменить нельзя, даже владельцу профиля"""
        comment = self.make_comment()
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse('accounts:wall_edit', args=[comment.pk]), {'text': 'Подделка'}
        )
        self.assertEqual(response.status_code, 403)


class ProfileInteractiveMenuTests(TestCase):
    def test_profile_and_cabinet_menu_render_accessible_tabs_and_controls(self):
        user = make_user("prof_menu_user")
        self.client.force_login(user)

        resp = self.client.get(reverse("accounts:profile", args=[user.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f"CABINET // {user.username}")
        self.assertContains(resp, 'role="tablist"')
        self.assertContains(resp, 'id="prof-tab-overview"')
        self.assertContains(resp, 'id="prof-tab-projects"')
        self.assertContains(resp, 'id="prof-tab-portfolio"')
        self.assertContains(resp, 'id="prof-tab-wall"')
        self.assertContains(resp, 'id="prof-orbit-toggle"')
        self.assertContains(resp, "profile-menu.js")

    def test_skill_radar_payload_comparison_and_passport_data(self):
        owner = make_user("radar_owner")
        Profile.objects.update_or_create(
            user=owner,
            defaults={
                "school": "Лицей №1",
                "city": "Брянск",
                "show_school_city": True,
                "distribution_consent_at": timezone.now(),
            },
        )
        py, _ = Skill.objects.get_or_create(name="Python", defaults={"category": Skill.Category.LANGUAGE})
        dj, _ = Skill.objects.get_or_create(name="Django", defaults={"category": Skill.Category.TECH})
        UserSkill.objects.create(user=owner, skill=py, level=UserSkill.Level.ADVANCED)
        UserSkill.objects.create(user=owner, skill=dj, level=UserSkill.Level.INTERMEDIATE)

        viewer = make_user("radar_viewer")
        iot, _ = Skill.objects.get_or_create(name="Arduino", defaults={"category": Skill.Category.HARDWARE})
        UserSkill.objects.create(user=viewer, skill=iot, level=UserSkill.Level.ADVANCED)

        self.client.force_login(viewer)
        resp = self.client.get(reverse("accounts:profile", args=[owner.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="prof-radar-svg"')
        self.assertContains(resp, 'id="prof-radar-expand"')
        self.assertContains(resp, 'id="prof-pass-dialog"')
        self.assertContains(resp, 'id="prof-pass-canvas"')
        self.assertContains(resp, 'id="prof-radar-compare"')

        radar = resp.context["radar_payload"]
        axes = {a["id"]: a for a in radar["axes"]}
        self.assertEqual(axes[py.category]["score"], 33)
        self.assertEqual(axes[py.category]["skills"][0]["name"], "Python")
        self.assertEqual(axes[dj.category]["score"], 22)
        self.assertEqual(radar["viewer_name"], viewer.username)
        viewer_axes = {a["id"]: a for a in radar["viewer"]}
        self.assertEqual(viewer_axes[iot.category]["score"], 33)

        passport = resp.context["passport_data"]
        self.assertEqual(passport["username"], owner.username)
        self.assertEqual(passport["school"], "Лицей №1")
        self.assertEqual(passport["city"], "Брянск")
        self.assertEqual(passport["role"], "Участник")

        self.client.force_login(owner)
        self_resp = self.client.get(reverse("accounts:profile", args=[owner.pk]))
        self.assertIsNone(self_resp.context["radar_payload"]["viewer"])


class AccountPrivacySafetyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_registration_enforces_age_and_guardian_consent(self):
        now_year = timezone.now().year
        too_young = self.client.post(
            reverse("accounts:register"),
            {
                "username": "too_young_kid",
                "birth_year": str(now_year - 5),
                "guardian_consent": "on",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(too_young.status_code, 200)
        self.assertFalse(User.objects.filter(username="too_young_kid").exists())

        minor_no_guardian = self.client.post(
            reverse("accounts:register"),
            {
                "username": "minor_no_consent",
                "birth_year": str(now_year - 14),
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(minor_no_guardian.status_code, 200)
        self.assertContains(minor_no_guardian, "согласия родителя")
        self.assertFalse(User.objects.filter(username="minor_no_consent").exists())

        adult_ok = self.client.post(
            reverse("accounts:register"),
            {
                "username": "adult_mentor",
                "birth_year": str(now_year - 22),
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(adult_ok.status_code, 302)
        self.assertTrue(User.objects.filter(username="adult_mentor").exists())

    def test_profile_privacy_hides_school_city_bio_and_inactive_users(self):
        owner = make_user("priv_owner")
        Profile.objects.update_or_create(
            user=owner,
            defaults={
                "school": "Тайная школа №9",
                "city": "Тайный город",
                "interests": "Тайные интересы",
                "about": "Секретное описание",
            },
        )
        PortfolioItem.objects.create(user=owner, title="Секретная работа", year=2026)

        # Гость не видит скрытые по умолчанию школу/город/био
        anon = self.client.get(reverse("accounts:profile", args=[owner.pk]))
        self.assertEqual(anon.status_code, 200)
        self.assertNotContains(anon, "Тайная школа №9")
        self.assertNotContains(anon, "Тайный город")
        self.assertNotContains(anon, "Секретное описание")

        # Деактивированный пользователь недоступен обычным посетителям и гостям
        owner.is_active = False
        owner.save(update_fields=["is_active"])
        self.assertEqual(
            self.client.get(reverse("accounts:profile", args=[owner.pk])).status_code,
            404,
        )

    def test_profile_and_portfolio_forms_reject_personal_contacts(self):
        user = make_user("contact_form_user")
        self.client.force_login(user)

        bad_prof = self.client.post(
            reverse("accounts:profile_edit"),
            {"school": "Школа", "about": "Звоните +7 910 555-44-33"},
        )
        self.assertEqual(bad_prof.status_code, 200)
        self.assertContains(bad_prof, "личные контакты запрещены")

        bad_item = self.client.post(
            reverse("accounts:portfolio"),
            {
                "kind": PortfolioItem.Kind.WORK,
                "title": "Работа",
                "year": "2026",
                "description": "Почта test@example.com",
            },
        )
        self.assertEqual(bad_item.status_code, 200)
        self.assertContains(bad_item, "личные контакты запрещены")

    def test_data_export_and_self_delete_account(self):
        import json

        user = make_user("gdpr_user")
        Profile.objects.update_or_create(user=user, defaults={"city": "Брянск"})
        make_project(user, title="Проект перед удалением")
        self.client.force_login(user)

        export_resp = self.client.get(reverse("accounts:data_export"))
        self.assertEqual(export_resp.status_code, 200)
        self.assertIn("application/json", export_resp["Content-Type"])
        exported = json.loads(export_resp.content.decode("utf-8"))
        self.assertEqual(exported["username"], "gdpr_user")
        self.assertEqual(exported["projects"][0]["title"], "Проект перед удалением")

        wrong_pw = self.client.post(
            reverse("accounts:delete_account"),
            {"password": "wrong", "confirm": "on"},
        )
        self.assertEqual(wrong_pw.status_code, 200)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        ok_del = self.client.post(
            reverse("accounts:delete_account"),
            {"password": PASSWORD, "confirm": "on"},
        )
        self.assertRedirects(ok_del, reverse("home"))
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_and_registration_rate_limits_and_cache_password_reset(self):
        from django.contrib.auth.models import Group
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)

        user = make_user("throttle_target")
        login_url = reverse("accounts:login")
        for _ in range(8):
            r = self.client.post(login_url, {"username": "throttle_target", "password": "wrong"})
            self.assertEqual(r.status_code, 200)
        locked = self.client.post(login_url, {"username": "throttle_target", "password": PASSWORD})
        self.assertEqual(locked.status_code, 429)

        reg_url = reverse("accounts:register")
        for i in range(5):
            self.client.post(
                reg_url,
                {
                    "username": f"reg_spam_{i}",
                    "birth_year": "1995",
                    "password1": PASSWORD,
                    "password2": PASSWORD,
                    "agree": "on",
                },
            )
        reg_locked = self.client.post(
            reg_url,
            {
                "username": "reg_spam_extra",
                "birth_year": "1995",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(reg_locked.status_code, 429)

        support = make_user("support_cache_actor")
        support.groups.add(Group.objects.get(name="Поддержка"))
        self.client.force_login(support)
        reset_resp = self.client.post(reverse("accounts:password_reset_do", args=[user.pk]))
        self.assertEqual(reset_resp.status_code, 302)
        self.assertNotIn("_password_reset_reveals", self.client.session)
        done_resp = self.client.get(reset_resp["Location"])
        self.assertEqual(done_resp.status_code, 200)
        self.assertEqual(self.client.get(reset_resp["Location"]).status_code, 404)

    def test_profile_about_max_length_enforced(self):
        user = make_user("about_len_user")
        self.client.force_login(user)
        resp = self.client.post(
            reverse("accounts:profile_edit"),
            {"school": "Школа", "about": "a" * 2001},
        )
        self.assertEqual(resp.status_code, 200)

    def test_register_rejects_email_or_phone_as_username(self):
        for bad_username in ("kid@example.com", "+79101234567"):
            resp = self.client.post(
                reverse("accounts:register"),
                {
                    "username": bad_username,
                    "birth_year": "2008",
                    "guardian_consent": "on",
                    "password1": PASSWORD,
                    "password2": PASSWORD,
                    "agree": "on",
                },
            )
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "личные контакты запрещены")
            self.assertFalse(User.objects.filter(username=bad_username).exists())

    def test_trusted_proxy_client_ip_and_account_captcha_and_email_verify(self):
        from django.core import mail
        from django.test import RequestFactory
        from core.throttle import client_ip

        rf = RequestFactory()
        untrusted_req = rf.get("/", REMOTE_ADDR="198.51.100.5", HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual(client_ip(untrusted_req), "198.51.100.5")

        with override_settings(TRUSTED_PROXY_IPS=["10.0.0.1"]):
            proxied_req = rf.get(
                "/",
                REMOTE_ADDR="10.0.0.1",
                HTTP_X_FORWARDED_FOR="9.9.9.9, 203.0.113.42, 10.0.0.1",
            )
            self.assertEqual(client_ip(proxied_req), "203.0.113.42")

        # 3 неудачи запускают CAPTCHA, а верный ответ с правильным паролем пускает пользователя
        target = make_user("captcha_user")
        login_url = reverse("accounts:login")
        for _ in range(3):
            r = self.client.post(login_url, {"username": "captcha_user", "password": "bad"})
            self.assertEqual(r.status_code, 200)
        self.assertIn("captcha_question", r.context)

        blocked_no_captcha = self.client.post(
            login_url, {"username": "captcha_user", "password": PASSWORD}
        )
        self.assertEqual(blocked_no_captcha.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

        a, b = self.client.session["_login_captcha_q"].split("+")
        ok_login = self.client.post(
            login_url,
            {
                "username": "captcha_user",
                "password": PASSWORD,
                "captcha_answer": str(int(a) + int(b)),
            },
        )
        self.assertEqual(ok_login.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), target.pk)

        # Распределённые попытки с разных IP требуют CAPTCHA и шлют уведомление, но не вызывают DoS жертвы
        self.client.logout()
        acct_target = make_user("rotating_ip_target")
        with override_settings(TRUSTED_PROXY_IPS=["127.0.0.1"]):
            for i in range(12):
                self.client.post(
                    login_url,
                    {"username": "rotating_ip_target", "password": "wrong"},
                    HTTP_X_FORWARDED_FOR=f"198.51.100.{10 + i}",
                )
            # Без CAPTCHA вход отклонён (200), даже если пароль верный
            blocked_need_cap = self.client.post(
                login_url,
                {"username": "rotating_ip_target", "password": PASSWORD},
                HTTP_X_FORWARDED_FOR="198.51.100.99",
            )
            self.assertEqual(blocked_need_cap.status_code, 200)
            self.assertIn("captcha_question", blocked_need_cap.context)
            # Владелец со своего IP и верной CAPTCHA входит без 429 DoS-блокировки
            a2, b2 = self.client.session["_login_captcha_q"].split("+")
            ok_victim = self.client.post(
                login_url,
                {
                    "username": "rotating_ip_target",
                    "password": PASSWORD,
                    "captcha_answer": str(int(a2) + int(b2)),
                },
                HTTP_X_FORWARDED_FOR="198.51.100.99",
            )
            self.assertEqual(ok_victim.status_code, 302)
            self.assertEqual(int(self.client.session["_auth_user_id"]), acct_target.pk)
            self.assertTrue(
                acct_target.notifications.filter(text__icontains="неудачных попыток входа").exists()
            )
        self.client.logout()

        # Одноразовое подтверждение email без автовхода и с проверкой повторного использования
        with override_settings(EMAIL_VERIFICATION_REQUIRED=True):
            reg_resp = self.client.post(
                reverse("accounts:register"),
                {
                    "username": "smtp_kid",
                    "email": "parent_check@example.com",
                    "birth_year": "2008",
                    "guardian_consent": "on",
                    "password1": PASSWORD,
                    "password2": PASSWORD,
                    "agree": "on",
                },
            )
            self.assertRedirects(reg_resp, reverse("accounts:login"))
            new_user = User.objects.get(username="smtp_kid")
            self.assertFalse(new_user.is_active)
            self.assertEqual(len(mail.outbox), 1)
            verify_line = next(
                line for line in mail.outbox[0].body.splitlines() if "/verify-email/" in line
            )
            verify_path = verify_line.split("http://testserver", 1)[-1]
            v_resp = self.client.get(verify_path)
            self.assertRedirects(v_resp, reverse("accounts:login"))
            self.assertNotIn("_auth_user_id", self.client.session)
            new_user.refresh_from_db()
            self.assertTrue(new_user.is_active)
            self.assertTrue(new_user.profile.email_verified)
            # Повторное открытие одноразовой ссылки не проходит
            reuse_resp = self.client.get(verify_path, follow=True)
            self.assertContains(reuse_resp, "недействительна")

    def test_minor_152fz_consent_audit_messenger_links_and_privacy_controls(self):
        from django.conf import settings
        from django.core.cache import cache
        from django.utils import timezone
        from core.models import AuditLog, Report
        from portfolio.chat_forms import ChatMessageForm, TeamRoleForm

        cache.clear()
        self.addCleanup(cache.clear)
        now_year = timezone.now().year

        # До 14 лет (ст. 28 ГК РФ) и 14-17 лет (ст. 26 ГК РФ) без согласия законного представителя блокируются
        reg_url = reverse("accounts:register")
        for username, year, expected_article in (
            ("young_kid_12", now_year - 12, "28"),
            ("teen_kid_15", now_year - 15, "26"),
        ):
            r = self.client.post(
                reg_url,
                {
                    "username": username,
                    "birth_year": str(year),
                    "password1": PASSWORD,
                    "password2": PASSWORD,
                    "agree": "on",
                },
            )
            self.assertEqual(r.status_code, 200)
            self.assertIn("guardian_consent", r.context["form"].errors)
            self.assertIn(expected_article, " ".join(r.context["form"].errors["guardian_consent"]))

        # Успешная регистрация школьника сохраняет отметки времени согласия и версию политики
        ok_reg = self.client.post(
            reg_url,
            {
                "username": "legal_teen_15",
                "birth_year": str(now_year - 15),
                "guardian_consent": "on",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(ok_reg.status_code, 302)
        kid = User.objects.get(username="legal_teen_15")
        self.assertIsNotNone(kid.profile.consent_given_at)
        self.assertIsNotNone(kid.profile.guardian_consent_at)
        self.assertEqual(kid.profile.policy_version, settings.PRIVACY_POLICY_VERSION)

        # Согласие на распространение (ст. 10.1 152-ФЗ) фиксируется при включении и сбрасывается при отзыве
        edit_url = reverse("accounts:profile_edit")
        r_enable = self.client.post(
            edit_url,
            {
                "school": "Школа № 1",
                "city": "Брянск",
                "interests": "Секретные интересы олимпиады",
                "about": "Секретное описание для авторизованных",
                "show_school_city": "on",
                "show_bio": "on",
                "show_portfolio": "on",
                "show_wall": "on",
            },
        )
        self.assertEqual(r_enable.status_code, 302)
        kid.profile.refresh_from_db()
        self.assertIsNotNone(kid.profile.distribution_consent_at)

        # Мессенджер-ссылки блокируются в профиле, чате и названии роли
        for bad_link in (
            "Связь https://t.me/kid_channel",
            "https://wa.me/79001112233",
            "discord.gg/schoolinvite",
        ):
            r_bad_prof = self.client.post(edit_url, {"about": bad_link})
            self.assertEqual(r_bad_prof.status_code, 200)
            self.assertFalse(r_bad_prof.context["form"].is_valid())
            self.assertFalse(ChatMessageForm({"text": bad_link}).is_valid())
            self.assertFalse(TeamRoleForm({"name": bad_link}).is_valid())

        # Аноним не видит «О себе», «Интересы» и стену даже при включённых флагах
        ProfileComment = kid.wall_comments.model
        ProfileComment.objects.create(owner=kid, author=kid, text="Секретная запись стены")
        self.client.logout()
        anon_prof = self.client.get(reverse("accounts:profile", args=[kid.pk]))
        self.assertEqual(anon_prof.status_code, 200)
        self.assertNotContains(anon_prof, "Секретные интересы олимпиады")
        self.assertNotContains(anon_prof, "Секретное описание для авторизованных")
        self.assertNotContains(anon_prof, "Секретная запись стены")

        viewer = make_user("school_peer")
        self.client.force_login(viewer)
        auth_prof = self.client.get(reverse("accounts:profile", args=[kid.pk]))
        self.assertContains(auth_prof, "Секретные интересы олимпиады")
        self.assertContains(auth_prof, "Секретная запись стены")

        # Снятие всех флагов приватности отзывает согласие на распространение (distribution_consent_at = None)
        self.client.force_login(kid)
        r_revoke = self.client.post(edit_url, {"school": "Школа № 1"})
        self.assertEqual(r_revoke.status_code, 302)
        kid.profile.refresh_from_db()
        self.assertIsNone(kid.profile.distribution_consent_at)

        # Выгрузка JSON содержит правовые отметки и расширенные разделы активности
        export_resp = self.client.get(reverse("accounts:data_export"))
        self.assertEqual(export_resp.status_code, 200)
        payload = export_resp.json()
        for key in (
            "consent_given_at",
            "guardian_consent_at",
            "distribution_consent_at",
            "policy_version",
        ):
            self.assertIn(key, payload["profile"])
        for key in (
            "team_memberships",
            "team_responses",
            "chat_messages",
            "notifications",
            "reports",
        ):
            self.assertIn(key, payload)

        # Удаление аккаунта удаляет жалобы на профиль и обезличивает AuditLog
        kid_uid = kid.pk
        kid_pid = kid.profile.pk
        Report.objects.create(
            reporter=viewer,
            kind="profile",
            object_id=kid_pid,
            reason="Тестовая жалоба на профиль",
        )
        AuditLog.objects.create(actor=viewer, action="test_action", target="legal_teen_15")
        del_resp = self.client.post(
            reverse("accounts:delete_account"),
            {"password": PASSWORD, "confirm": "on"},
        )
        self.assertRedirects(del_resp, reverse("home"))
        self.assertFalse(Report.objects.filter(kind="profile", object_id=kid_pid).exists())
        self.assertFalse(AuditLog.objects.filter(target="legal_teen_15").exists())
        self.assertTrue(AuditLog.objects.filter(target=f"deleted-user-{kid_uid}").exists())

    def test_audit_forged_token_unique_email_enumeration_and_event_privacy(self):
        from datetime import timedelta
        from django.core.cache import cache
        from django.core.signing import TimestampSigner
        from django.utils import timezone
        from events.models import Event, EventAttendance

        cache.clear()
        self.addCleanup(cache.clear)

        victim = make_user("victim_no_email")
        victim.is_active = False
        victim.save(update_fields=["is_active"])
        forged = TimestampSigner(salt="accounts.verify_email").sign(f"{victim.pk}:")
        forged_resp = self.client.get(reverse("accounts:verify_email", args=[forged]), follow=True)
        self.assertContains(forged_resp, "недействительна")
        victim.refresh_from_db()
        self.assertFalse(victim.is_active)
        self.assertNotIn("_auth_user_id", self.client.session)

        # Защита от user enumeration на username и email при регистрации
        existing = make_user("enum_user")
        existing.email = "taken@example.com"
        existing.save(update_fields=["email"])
        reg_url = reverse("accounts:register")
        r_dup_user = self.client.post(
            reg_url,
            {
                "username": "enum_user",
                "email": "fresh@example.com",
                "birth_year": "1995",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        r_dup_email = self.client.post(
            reg_url,
            {
                "username": "fresh_enum_user",
                "email": "TAKEN@example.com",
                "birth_year": "1995",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "agree": "on",
            },
        )
        self.assertEqual(r_dup_user.status_code, 200)
        self.assertEqual(r_dup_email.status_code, 200)
        self.assertEqual(r_dup_user.context["form"].non_field_errors(), r_dup_email.context["form"].non_field_errors())
        self.assertFalse(User.objects.filter(username="fresh_enum_user").exists())

        # Событие: аноним и не давший согласия не раскрывают список участников, но счётчик виден
        ev = Event.objects.create(
            title="Закрытый список участников",
            event_type=Event.Type.COMPETITION,
            starts_at=timezone.now() + timedelta(days=5),
            place="Брянск",
            description="Описание события",
            is_published=True,
        )
        quiet_user = make_user("quiet_attendee")
        Profile.objects.get_or_create(user=quiet_user)
        public_user = make_user("public_attendee")
        Profile.objects.update_or_create(user=public_user, defaults={"show_event_attendance": True})
        EventAttendance.objects.create(event=ev, user=quiet_user)
        EventAttendance.objects.create(event=ev, user=public_user)

        ev_url = ev.get_absolute_url()
        anon_ev = self.client.get(ev_url)
        self.assertContains(anon_ev, "Участников: 2")
        self.assertNotContains(anon_ev, "quiet_attendee")
        self.assertNotContains(anon_ev, "public_attendee")

        observer = make_user("event_observer")
        self.client.force_login(observer)
        auth_ev = self.client.get(ev_url)
        self.assertContains(auth_ev, "Участников: 2")
        self.assertNotContains(auth_ev, "quiet_attendee")
        self.assertContains(auth_ev, "public_attendee")

    def test_privacy_defaults_require_distribution_consent_and_email_rollback_and_resend(self):
        import smtplib
        from unittest.mock import patch
        from django.core import mail
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)

        # 1. Закрытые дефолты и обязательность distribution_consent_at
        closed_owner = make_user("closed_default_owner")
        Profile.objects.update_or_create(
            user=closed_owner,
            defaults={"show_portfolio": True, "show_wall": True, "distribution_consent_at": None},
        )
        PortfolioItem.objects.create(user=closed_owner, title="Неопубликованный диплом", year=2026)
        ProfileComment.objects.create(owner=closed_owner, author=closed_owner, text="Скрытая стена без согласия")

        peer = make_user("closed_viewer")
        self.client.force_login(peer)
        prof_resp = self.client.get(reverse("accounts:profile", args=[closed_owner.pk]))
        self.assertNotContains(prof_resp, "Неопубликованный диплом")
        self.assertNotContains(prof_resp, "Скрытая стена без согласия")
        self.client.logout()

        # 2. Сбой send_mail откатывает создание пользователя (не оставляет inactive-сироту)
        with override_settings(EMAIL_VERIFICATION_REQUIRED=True):
            with patch("accounts.views.send_mail", side_effect=smtplib.SMTPException("SMTP down")):
                fail_resp = self.client.post(
                    reverse("accounts:register"),
                    {
                        "username": "smtp_fail_kid",
                        "email": "rollback_check@example.com",
                        "birth_year": "1995",
                        "password1": PASSWORD,
                        "password2": PASSWORD,
                        "agree": "on",
                    },
                )
            self.assertEqual(fail_resp.status_code, 503)
            self.assertFalse(User.objects.filter(username="smtp_fail_kid").exists())
            self.assertFalse(User.objects.filter(email="rollback_check@example.com").exists())

            # 3. Успешная регистрация + resend_verification с нейтральным ответом и рабочим токеном
            ok_resp = self.client.post(
                reverse("accounts:register"),
                {
                    "username": "resend_kid",
                    "email": "resend_check@example.com",
                    "birth_year": "1995",
                    "password1": PASSWORD,
                    "password2": PASSWORD,
                    "agree": "on",
                },
            )
            self.assertRedirects(ok_resp, reverse("accounts:login"))
            self.assertEqual(len(mail.outbox), 1)

            resend_url = reverse("accounts:resend_verification")
            r_missing = self.client.post(resend_url, {"email": "unknown_nobody@example.com"}, follow=True)
            self.assertContains(r_missing, "Если учётная запись с этим адресом ожидает подтверждения")
            self.assertEqual(len(mail.outbox), 1)

            r_real = self.client.post(resend_url, {"email": "resend_check@example.com"}, follow=True)
            self.assertContains(r_real, "Если учётная запись с этим адресом ожидает подтверждения")
            self.assertEqual(len(mail.outbox), 2)

            new_link = next(
                line for line in mail.outbox[1].body.splitlines() if "/verify-email/" in line
            )
            v_resp = self.client.get(new_link.split("http://testserver", 1)[-1])
            self.assertRedirects(v_resp, reverse("accounts:login"))
            self.assertTrue(User.objects.get(username="resend_kid").is_active)