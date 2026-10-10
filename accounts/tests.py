from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.factories import PASSWORD, make_project, make_user
from core.models import AuditLog
from portfolio.models import Vote

from .models import Profile

NEW_PASSWORD = "Another-Str0ng-Pass-2027"


class AccountsFlowTests(TestCase):
    def setUp(self):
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
        Image.new("RGB", (1, 1), color="blue").save(image_bytes, format="PNG")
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


class AccountRegressionTests(TestCase):
    def test_registration_rejects_weak_password_and_duplicate_username(self):
        weak_response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "new_student",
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
        self.assertEqual(response.context["stats"], {"projects": 1, "votes": 1})
        self.assertContains(response, "Получено голосов: 1")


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
