from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from datetime import timedelta

from django.utils import timezone

from core.editing import EDIT_WINDOW_MINUTES

from core.factories import make_project, make_user

from .models import (
    BoardTask,
    Comment,
    Favorite,
    Project,
    ProjectMember,
    ProjectUpdate,
    Tag,
    Vote,
)


class PortfolioFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="student",
            password="strong-password-99",
        )
        self.other_user = get_user_model().objects.create_user(
            username="other",
            password="strong-password-99",
        )
        self.staff_user = get_user_model().objects.create_user(
            username="moderator",
            password="strong-password-99",
            is_staff=True,
        )
        self.staff_user.groups.add(Group.objects.get(name="Модераторы"))
        self.tag = Tag.objects.create(name="Python")
        self.project = Project.objects.create(
            title="Сайт для школы",
            description="Описание проекта",
            author=self.user,
            github_url="https://github.com/example/project",
            demo_url="https://example.com/demo",
            status=Project.Status.APPROVED,
        )
        self.project.tags.add(self.tag)
        self.pending_project = Project.objects.create(
            title="На проверке",
            description="Проверяемый проект",
            author=self.user,
            status=Project.Status.PENDING,
        )

    def test_project_list_and_detail_pages_render(self):
        response = self.client.get(reverse("portfolio:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Сайт для школы")

        detail_response = self.client.get(reverse("portfolio:detail", kwargs={"pk": self.project.pk}))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "Сайт для школы")
        self.assertContains(detail_response, f"/projects/?tag={self.tag.pk}")

    def test_author_can_edit_and_delete_project(self):
        self.client.login(username="student", password="strong-password-99")
        edit_response = self.client.post(
            reverse("portfolio:edit", kwargs={"pk": self.project.pk}),
            {
                "title": "Новое название",
                "description": "Новое описание",
                "github_url": "https://github.com/example/new",
                "demo_url": "https://example.com/new-demo",
                "tags": [str(self.tag.pk)],
            },
        )
        self.project.refresh_from_db()
        self.assertRedirects(edit_response, reverse("portfolio:my"))
        self.assertEqual(self.project.title, "Новое название")
        self.assertEqual(self.project.status, Project.Status.PENDING)

        delete_response = self.client.post(reverse("portfolio:delete", kwargs={"pk": self.project.pk}))
        self.assertRedirects(delete_response, reverse("portfolio:my"))
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())

    def test_non_author_cannot_edit(self):
        self.client.login(username="other", password="strong-password-99")
        response = self.client.get(reverse("portfolio:edit", kwargs={"pk": self.project.pk}))
        self.assertEqual(response.status_code, 403)

    def test_pending_project_is_hidden_from_public_and_can_be_approved(self):
        public_response = self.client.get(reverse("portfolio:detail", kwargs={"pk": self.pending_project.pk}))
        self.assertEqual(public_response.status_code, 404)

        self.client.login(username="moderator", password="strong-password-99")
        response = self.client.post(
            reverse("portfolio:moderate", kwargs={"pk": self.pending_project.pk}),
            {"comment": "Хорошо, можно публиковать.", "action": "approve"},
        )

        self.pending_project.refresh_from_db()
        self.assertRedirects(response, reverse("portfolio:moderation"))
        self.assertEqual(self.pending_project.status, Project.Status.APPROVED)

    def test_project_search_is_case_insensitive_for_cyrillic_and_hides_pending(self):
        self.project.title = "Робот для школы"
        self.project.save()

        response = self.client.get(reverse("portfolio:list"), {"q": "робот"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Робот для школы")
        self.assertNotContains(response, self.pending_project.title)
        self.assertEqual(response.context["page_obj"].paginator.count, 1)

        description_response = self.client.get(reverse("portfolio:list"), {"q": "описание"})
        self.assertEqual(description_response.context["page_obj"].paginator.count, 1)

    def test_project_list_filters_by_tag_and_renders_clickable_tags(self):
        response = self.client.get(
            reverse("portfolio:list"),
            {"tag": str(self.tag.pk), "sort": "popular"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_tag"], self.tag.pk)
        self.assertEqual(response.context["sort"], "popular")
        self.assertEqual(response.context["page_obj"].paginator.count, 1)
        self.assertContains(response, f"?q=&amp;tag={self.tag.pk}&amp;sort=popular")

    def test_invalid_tag_parameter_does_not_crash_or_filter_projects(self):
        for invalid_tag in ("abc", "99999999999999999999"):
            with self.subTest(tag=invalid_tag):
                response = self.client.get(reverse("portfolio:list"), {"tag": invalid_tag})

                self.assertEqual(response.status_code, 200)
                self.assertIsNone(response.context["selected_tag"])
                self.assertEqual(response.context["page_obj"].paginator.count, 1)

    def test_pagination_keeps_search_tag_and_sort_parameters(self):
        for number in range(9):
            project = Project.objects.create(
                title=f"Проект школы {number}",
                description="Описание",
                author=self.user,
                status=Project.Status.APPROVED,
            )
            project.tags.add(self.tag)

        response = self.client.get(
            reverse("portfolio:list"),
            {"q": "школы", "tag": str(self.tag.pk), "sort": "popular"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["page_obj"].has_next())
        self.assertContains(response, f"tag={self.tag.pk}&amp;sort=popular&amp;page=2")


class PortfolioRegressionTests(TestCase):
    def test_pending_project_is_visible_to_owner_and_staff_only(self):
        owner = make_user("pending_owner")
        visitor = make_user("pending_visitor")
        moderator = make_user("pending_moderator", is_staff=True)
        project = make_project(owner, approved=False, title="Невидимый проект")
        url = reverse("portfolio:detail", args=[project.pk])

        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(visitor)
        self.assertEqual(self.client.get(url).status_code, 404)

        for privileged_user in (owner, moderator):
            with self.subTest(username=privileged_user.username):
                self.client.force_login(privileged_user)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_project_creation_cannot_set_author_or_publication_status(self):
        author = make_user("creation_author")
        attacker = make_user("creation_attacker")
        self.client.force_login(author)

        response = self.client.post(
            reverse("portfolio:create"),
            {
                "title": "Проверяемый проект",
                "description": "Описание",
                "status": Project.Status.APPROVED,
                "author": attacker.pk,
            },
        )

        project = Project.objects.get(title="Проверяемый проект")
        self.assertRedirects(response, reverse("portfolio:my"))
        self.assertEqual(project.author, author)
        self.assertEqual(project.status, Project.Status.PENDING)

    def test_non_owner_cannot_edit_or_delete_project(self):
        author = make_user("protected_author")
        visitor = make_user("protected_visitor")
        project = make_project(author)
        self.client.force_login(visitor)

        for route_name in ("portfolio:edit", "portfolio:delete"):
            with self.subTest(route_name=route_name):
                response = self.client.post(
                    reverse(route_name, args=[project.pk]),
                    {"title": "Подмена", "description": "Подмена"},
                )
                self.assertEqual(response.status_code, 403)

        project.refresh_from_db()
        self.assertEqual(project.title, "Робот-манипулятор")


class VoteAndCommentRegressionTests(TestCase):
    def setUp(self):
        self.author = make_user("vote_author")
        self.voter = make_user("project_voter")
        self.project = make_project(self.author)

    def test_vote_can_be_added_and_removed_but_not_given_to_own_project(self):
        vote_url = reverse("portfolio:vote", args=[self.project.pk])
        self.client.force_login(self.voter)

        first_response = self.client.post(vote_url)
        self.assertEqual(first_response.status_code, 302)
        self.assertTrue(
            Vote.objects.filter(project=self.project, user=self.voter).exists()
        )

        self.client.post(vote_url)
        self.assertFalse(
            Vote.objects.filter(project=self.project, user=self.voter).exists()
        )

        self.client.force_login(self.author)
        self.client.post(vote_url)
        self.assertFalse(Vote.objects.filter(project=self.project).exists())

    def test_database_prevents_duplicate_vote(self):
        Vote.objects.create(project=self.project, user=self.voter)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Vote.objects.create(project=self.project, user=self.voter)

    def test_comment_html_is_rendered_as_text(self):
        comment = Comment.objects.create(
            project=self.project,
            author=self.voter,
            text="<script>alert(1)</script>",
        )

        response = self.client.get(self.project.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, comment.text)
        self.assertContains(response, "&lt;script&gt;")


class StageAndFavoriteTests(TestCase):
    def setUp(self):
        self.author = make_user("stage_favorite_author")
        self.user = make_user("stage_favorite_user")
        self.project = make_project(self.author)

    def test_new_project_defaults_to_in_progress_stage(self):
        self.client.force_login(self.user)

        self.client.post(
            reverse("portfolio:create"),
            {"title": "Новый проект", "description": "Описание"},
        )

        project = Project.objects.get(title="Новый проект")
        self.assertEqual(project.stage, Project.Stage.IN_PROGRESS)

    def test_project_stage_can_be_chosen_on_creation(self):
        self.client.force_login(self.user)

        self.client.post(
            reverse("portfolio:create"),
            {
                "title": "Идея робота",
                "description": "Описание",
                "stage": Project.Stage.IDEA,
            },
        )

        project = Project.objects.get(title="Идея робота")
        self.assertEqual(project.stage, Project.Stage.IDEA)

    def test_project_list_can_filter_by_stage(self):
        idea = make_project(
            self.author,
            title="Только идея",
            stage=Project.Stage.IDEA,
        )

        response = self.client.get(
            reverse("portfolio:list"),
            {"stage": Project.Stage.IDEA},
        )

        self.assertContains(response, idea.title)
        self.assertNotContains(response, self.project.title)
        self.assertEqual(response.context["stage"], Project.Stage.IDEA)

    def test_invalid_stage_is_ignored(self):
        response = self.client.get(reverse("portfolio:list"), {"stage": "unknown"})

        self.assertContains(response, self.project.title)
        self.assertEqual(response.context["stage"], "")

    def test_stage_filter_is_preserved_in_pagination_links(self):
        for number in range(10):
            make_project(
                self.author,
                title=f"Идея {number}",
                stage=Project.Stage.IDEA,
            )

        response = self.client.get(
            reverse("portfolio:list"),
            {"stage": Project.Stage.IDEA},
        )

        self.assertTrue(response.context["page_obj"].has_next())
        self.assertContains(
            response,
            "stage=idea&amp;sort=new&amp;page=2",
        )

    def test_favorite_toggle_adds_and_removes_project(self):
        self.client.force_login(self.user)
        url = reverse("portfolio:favorite", args=[self.project.pk])

        add_response = self.client.post(url)
        self.assertRedirects(add_response, self.project.get_absolute_url())
        self.assertTrue(
            Favorite.objects.filter(user=self.user, project=self.project).exists()
        )

        remove_response = self.client.post(url)
        self.assertRedirects(remove_response, self.project.get_absolute_url())
        self.assertFalse(
            Favorite.objects.filter(user=self.user, project=self.project).exists()
        )

    def test_unpublished_project_cannot_be_favorited(self):
        hidden_project = make_project(
            self.author,
            approved=False,
            title="Скрытый проект",
        )
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("portfolio:favorite", args=[hidden_project.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Favorite.objects.exists())

    def test_anonymous_user_cannot_favorite_project(self):
        response = self.client.post(
            reverse("portfolio:favorite", args=[self.project.pk])
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Favorite.objects.exists())

    def test_favorites_list_contains_only_current_users_published_projects(self):
        own_favorite = make_project(self.author, title="Сохранённый проект")
        another_favorite = make_project(self.author, title="Чужой проект")
        hidden_favorite = make_project(
            self.author,
            approved=False,
            title="Скрытый сохранённый проект",
        )
        Favorite.objects.create(user=self.user, project=own_favorite)
        Favorite.objects.create(user=self.author, project=another_favorite)
        Favorite.objects.create(user=self.user, project=hidden_favorite)
        self.client.force_login(self.user)

        response = self.client.get(reverse("portfolio:favorites"))

        self.assertContains(response, own_favorite.title)
        self.assertNotContains(response, another_favorite.title)
        self.assertNotContains(response, hidden_favorite.title)

    def test_database_prevents_duplicate_favorites(self):
        Favorite.objects.create(user=self.user, project=self.project)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Favorite.objects.create(user=self.user, project=self.project)

    def test_project_page_has_title_and_social_preview_metadata(self):
        response = self.client.get(self.project.get_absolute_url())

        self.assertContains(
            response,
            "<title>Робот-манипулятор · IT-Брянск</title>",
        )
        self.assertContains(
            response,
            '<meta property="og:title" content="Робот-манипулятор">',
        )

class CommentEditTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.user = make_user('user')
        self.project = make_project(self.author)
        self.comment = Comment.objects.create(
            project=self.project, author=self.user, text='Исходный текст'
        )
        self.url = reverse('portfolio:comment_edit', args=[self.comment.pk])

    def test_author_edits_comment_within_window(self):
        """Автор исправляет комментарий, на странице появляется пометка"""
        self.client.force_login(self.user)
        self.client.post(self.url, {'text': 'Исправленный текст'})
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.text, 'Исправленный текст')
        self.assertIsNotNone(self.comment.edited_at)
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, 'изменён')

    def test_edit_window_is_limited(self):
        """Через 15 минут исправить комментарий нельзя"""
        Comment.objects.filter(pk=self.comment.pk).update(
            created_at=timezone.now() - timedelta(minutes=EDIT_WINDOW_MINUTES + 1)
        )
        self.client.force_login(self.user)
        self.client.post(self.url, {'text': 'Поздно'})
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.text, 'Исходный текст')

    def test_other_users_cannot_edit(self):
        """Чужой комментарий изменить нельзя: 403"""
        self.client.force_login(self.author)
        response = self.client.post(self.url, {'text': 'Подделка'})
        self.assertEqual(response.status_code, 403)


class TeamRolesTemplateTests(TestCase):
    def test_project_owner_can_open_roles_page(self):
        author = make_user("roles_author")
        project = make_project(author)
        self.client.force_login(author)

        response = self.client.get(reverse("portfolio:roles", args=[project.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Роли и разрешения")


class TeamChatMessengerTests(TestCase):
    def setUp(self):
        from .models import ProjectMember

        self.author = make_user("chat_author")
        self.member = make_user("chat_member")
        self.outsider = make_user("chat_outsider")
        self.project = make_project(self.author, title="Чат-проект")
        self.pending = make_project(self.author, approved=False, title="Черновик")
        ProjectMember.objects.create(
            project=self.project,
            user=self.member,
            status=ProjectMember.Status.ACCEPTED,
        )

    def test_chat_directory_lists_only_accessible_approved_projects(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("portfolio:chats"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.project.title)
        self.assertNotContains(response, self.pending.title)

        self.client.force_login(self.outsider)
        outsider_resp = self.client.get(reverse("portfolio:chats"))
        self.assertEqual(outsider_resp.status_code, 200)
        self.assertNotContains(outsider_resp, self.project.title)

    def test_chat_ajax_post_and_poll_work_for_team_members_only(self):
        post_url = reverse("portfolio:chat_post", args=[self.project.pk])
        poll_url = reverse("portfolio:chat_poll", args=[self.project.pk])

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(poll_url).status_code, 403)

        self.client.force_login(self.author)
        ajax_resp = self.client.post(
            post_url,
            {"text": "Привет команде!"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_resp.status_code, 200)
        data = ajax_resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["message"]["text"], "Привет команде!")
        msg_id = data["message"]["id"]

        self.client.force_login(self.member)
        poll_resp = self.client.get(poll_url, {"after": 0})
        self.assertEqual(poll_resp.status_code, 200)
        poll_data = poll_resp.json()
        self.assertEqual(len(poll_data["messages"]), 1)
        self.assertEqual(poll_data["messages"][0]["id"], msg_id)
        self.assertEqual(poll_data["latest_id"], msg_id)

        empty_poll = self.client.get(poll_url, {"after": msg_id}).json()
        self.assertEqual(empty_poll["messages"], [])

        # Закрепление и удаление через AJAX без перезагрузки
        pin_url = reverse("portfolio:chat_pin", args=[self.project.pk, msg_id])
        delete_url = reverse("portfolio:chat_delete", args=[self.project.pk, msg_id])

        self.client.force_login(self.author)
        chat_page = self.client.get(reverse("portfolio:chat", args=[self.project.pk]))
        self.assertContains(chat_page, 'id="chat-pinned-strip"')

        pin_resp = self.client.post(pin_url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(pin_resp.status_code, 200)
        pin_json = pin_resp.json()
        self.assertTrue(pin_json["is_pinned"])
        self.assertEqual(len(pin_json["pinned"]), 1)
        self.assertEqual(pin_json["pinned"][0]["id"], msg_id)

        poll_pinned = self.client.get(poll_url, {"after": msg_id}).json()
        self.assertIn(msg_id, poll_pinned["pinned_ids"])
        self.assertEqual(poll_pinned["pinned"][0]["text"], "Привет команде!")

        del_resp = self.client.post(delete_url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(del_resp.status_code, 200)
        del_json = del_resp.json()
        self.assertEqual(del_json["deleted_id"], msg_id)
        self.assertEqual(del_json["pinned"], [])

        poll_deleted = self.client.get(poll_url, {"after": msg_id}).json()
        self.assertIn(msg_id, poll_deleted["deleted_ids"])
        self.assertNotIn(msg_id, poll_deleted["pinned_ids"])
        self.assertEqual(poll_deleted["pinned"], [])


class ProjectDevlogTests(TestCase):
    def setUp(self):
        from .models import ProjectMember

        self.author = make_user("devlog_author")
        self.member = make_user("devlog_member")
        self.outsider = make_user("devlog_outsider")
        self.moderator = make_user("devlog_mod", role="moderator")
        self.project = make_project(self.author, title="Умный датчик")
        ProjectMember.objects.create(
            project=self.project,
            user=self.member,
            status=ProjectMember.Status.ACCEPTED,
        )

    def test_author_and_member_can_add_and_delete_devlog_but_outsider_cannot(self):
        from .models import ProjectUpdate

        create_url = reverse("portfolio:devlog_create", args=[self.project.pk])

        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.post(create_url, {"title": "Взлом", "body": "Текст"}).status_code,
            403,
        )

        self.client.force_login(self.member)
        resp = self.client.post(
            create_url,
            {
                "title": "Подключили датчик",
                "body": "**Готово**:\n- Сняли показания\n```python\nread_sensor()\n```",
                "link": "https://github.com/example/sensor/releases/tag/v0.1",
            },
        )
        self.assertRedirects(resp, self.project.get_absolute_url() + "#devlog")
        update = ProjectUpdate.objects.get(project=self.project)

        detail = self.client.get(self.project.get_absolute_url())
        self.assertContains(detail, "Подключили датчик")
        self.assertContains(detail, "<strong>Готово</strong>")
        self.assertContains(detail, 'data-lang="python"')

        del_url = reverse("portfolio:devlog_delete", args=[update.pk])
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(del_url).status_code, 403)

        self.client.force_login(self.author)
        self.assertRedirects(
            self.client.post(del_url),
            self.project.get_absolute_url() + "#devlog",
        )
        self.assertFalse(ProjectUpdate.objects.exists())

    def test_moderator_can_delete_devlog_entry(self):
        from .models import ProjectUpdate

        update = ProjectUpdate.objects.create(
            project=self.project,
            author=self.author,
            title="Спорная запись",
            body="Текст",
        )
        self.client.force_login(self.moderator)
        self.client.post(reverse("portfolio:devlog_delete", args=[update.pk]))
        self.assertFalse(ProjectUpdate.objects.exists())


class MentorIntegrationTests(TestCase):
    def setUp(self):
        from core.roles import MENTOR_GROUP

        self.author = make_user("mentor_proj_author")
        self.regular = make_user("mentor_regular")
        self.mentor = make_user("mentor_user")
        self.mentor.groups.add(Group.objects.get(name=MENTOR_GROUP))
        self.project = make_project(self.author, title="Проект с наставником")

    def test_author_attaches_only_mentor_who_gets_chat_access_and_cannot_vote(self):
        set_url = reverse("portfolio:team_set_mentor", args=[self.project.pk])

        self.client.force_login(self.author)
        self.client.post(set_url, {"username": self.regular.username})
        self.project.refresh_from_db()
        self.assertIsNone(self.project.mentor)

        self.client.post(set_url, {"username": self.mentor.username})
        self.project.refresh_from_db()
        self.assertEqual(self.project.mentor, self.mentor)

        # Наставник может зайти в чат и писать туда, но не голосовать за свой проект
        self.client.force_login(self.mentor)
        self.assertEqual(
            self.client.get(reverse("portfolio:chat", args=[self.project.pk])).status_code,
            200,
        )
        self.client.post(reverse("portfolio:vote", args=[self.project.pk]))
        self.assertFalse(Vote.objects.filter(project=self.project, user=self.mentor).exists())

        # Профиль наставника показывает бейдж и проект под наставничеством
        prof = self.client.get(reverse("accounts:profile", args=[self.mentor.pk]))
        self.assertContains(prof, "Наставник")
        self.assertContains(prof, self.project.title)

        # Автор может открепить наставника
        self.client.force_login(self.author)
        self.client.post(set_url, {"action": "remove"})
        self.project.refresh_from_db()
        self.assertIsNone(self.project.mentor)

    def test_mentor_review_lifecycle_and_permissions(self):
        from .models import MentorReview

        review_url = reverse("portfolio:mentor_review_save", args=[self.project.pk])

        self.client.force_login(self.regular)
        self.assertEqual(
            self.client.post(
                review_url,
                {"summary": "Тест", "strengths": "Ок", "recommendations": "Ок"},
            ).status_code,
            403,
        )

        self.client.force_login(self.mentor)
        resp = self.client.post(
            review_url,
            {
                "summary": "Сильная идея",
                "strengths": "Чистый код",
                "recommendations": "Добавить графики",
            },
        )
        self.assertRedirects(resp, self.project.get_absolute_url() + "#mentor-reviews")
        review = MentorReview.objects.get(project=self.project, author=self.mentor)

        detail = self.client.get(self.project.get_absolute_url())
        self.assertContains(detail, "Сильная идея")
        self.assertContains(detail, "Добавить графики")

        # Обычный пользователь не может удалить рецензию
        del_url = reverse("portfolio:mentor_review_delete", args=[review.pk])
        self.client.force_login(self.regular)
        self.assertEqual(self.client.post(del_url).status_code, 403)

        self.client.force_login(self.mentor)
        self.client.post(del_url)
        self.assertFalse(MentorReview.objects.exists())


class RecommendedCandidatesStageAndMediaCleanupTests(TestCase):
    @staticmethod
    def _make_png(name="cover.png"):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (64, 64), (20, 180, 120)).save(buf, format="PNG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")

    def test_recommended_candidates_shown_on_team_manage(self):
        from accounts.models import Skill, UserSkill

        author = make_user("rec_author")
        match_user = make_user("rec_match")
        other_user = make_user("rec_other")
        py_skill, _ = Skill.objects.get_or_create(name="Python", defaults={"category": "language"})
        unity_skill, _ = Skill.objects.get_or_create(name="Unity", defaults={"category": "tech"})
        UserSkill.objects.create(user=match_user, skill=py_skill, level=UserSkill.Level.ADVANCED)
        UserSkill.objects.create(user=other_user, skill=unity_skill)

        py_tag = Tag.objects.create(name="Python")
        project = make_project(author, title="Умный бот")
        project.tags.add(py_tag)

        self.client.force_login(author)
        resp = self.client.get(reverse("portfolio:team", args=[project.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Рекомендованные участники по стеку")
        self.assertContains(resp, match_user.username)
        self.assertNotContains(resp, other_user.username)

    def test_fast_stage_change_keeps_approved_status_and_blocks_non_author(self):
        author = make_user("stage_author")
        stranger = make_user("stage_stranger")
        project = make_project(author, stage=Project.Stage.IDEA)
        stage_url = reverse("portfolio:change_stage", args=[project.pk])

        self.client.force_login(stranger)
        self.assertEqual(self.client.post(stage_url, {"stage": Project.Stage.DONE}).status_code, 403)

        self.client.force_login(author)
        self.assertEqual(self.client.post(stage_url, {"stage": "invalid"}).status_code, 400)

        resp = self.client.post(
            stage_url,
            {"stage": Project.Stage.DONE, "next": reverse("portfolio:my")},
        )
        self.assertRedirects(resp, reverse("portfolio:my"))
        project.refresh_from_db()
        self.assertEqual(project.stage, Project.Stage.DONE)
        self.assertEqual(project.status, Project.Status.APPROVED)

    def test_replaced_and_deleted_media_files_are_removed(self):
        import os
        import tempfile
        from django.test import override_settings
        from accounts.models import Profile
        from .models import ProjectUpdate

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                user = make_user("media_user")
                self.client.force_login(user)

                # Замена и удаление аватара
                self.client.post(
                    reverse("accounts:profile_edit"),
                    {"bio": "v1", "avatar": self._make_png("ava1.png")},
                )
                profile = Profile.objects.get(user=user)
                ava1_path = os.path.join(media_dir, profile.avatar.name)
                self.assertTrue(os.path.exists(ava1_path))

                self.client.post(
                    reverse("accounts:profile_edit"),
                    {"bio": "v2", "avatar": self._make_png("ava2.png")},
                )
                profile.refresh_from_db()
                ava2_path = os.path.join(media_dir, profile.avatar.name)
                self.assertFalse(os.path.exists(ava1_path))
                self.assertTrue(os.path.exists(ava2_path))

                # Замена и удаление обложки проекта + фото девлога
                project = Project.objects.create(
                    author=user,
                    title="Проект с файлами",
                    description="Тест файлов",
                    status=Project.Status.APPROVED,
                    image=self._make_png("proj1.png"),
                )
                proj1_path = os.path.join(media_dir, project.image.name)
                self.assertTrue(os.path.exists(proj1_path))

                self.client.post(
                    reverse("portfolio:edit", args=[project.pk]),
                    {
                        "title": "Проект с файлами",
                        "description": "Тест файлов",
                        "stage": Project.Stage.IDEA,
                        "image": self._make_png("proj2.png"),
                    },
                )
                project.refresh_from_db()
                proj2_path = os.path.join(media_dir, project.image.name)
                self.assertFalse(os.path.exists(proj1_path))
                self.assertTrue(os.path.exists(proj2_path))

                upd = ProjectUpdate.objects.create(
                    project=project,
                    author=user,
                    title="Чекпоинт",
                    body="Скрин",
                    image=self._make_png("devlog.png"),
                )
                upd_path = os.path.join(media_dir, upd.image.name)
                self.assertTrue(os.path.exists(upd_path))

                project.delete()
                self.assertFalse(os.path.exists(proj2_path))
                self.assertFalse(os.path.exists(upd_path))

                user.delete()
                self.assertFalse(os.path.exists(ava2_path))

    def test_project_list_renders_star_system_payload(self):
        author = make_user("star_author")
        mentor = make_user("star_mentor")
        mentor.groups.add(Group.objects.get(name="Наставники"))
        tag = Tag.objects.create(name="AI")
        p1 = make_project(
            author,
            title="Космический трекер",
            stage=Project.Stage.DONE,
            mentor=mentor,
        )
        p1.tags.add(tag)
        pending = make_project(author, approved=False, title="Скрытая звезда")

        resp = self.client.get(reverse("portfolio:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="project-star-canvas"')
        self.assertContains(resp, 'data-psys-expand')
        self.assertContains(resp, 'data-psys-labels')
        self.assertContains(resp, "Звёздная система проектов")
        payload = resp.context["star_system_data"]
        titles = [s["title"] for s in payload["stars"]]
        self.assertIn("Космический трекер", titles)
        self.assertNotIn(pending.title, titles)
        star = next(s for s in payload["stars"] if s["id"] == p1.pk)
        self.assertEqual(star["mentor"], mentor.username)
        self.assertEqual(star["tags"][0]["name"], "AI")


class OrbitalKanbanBoardTests(TestCase):
    def setUp(self):
        self.author = make_user("board_author")
        self.member = make_user("board_member")
        self.mentor = make_user("board_mentor")
        self.mentor.groups.add(Group.objects.get(name="Наставники"))
        self.outsider = make_user("board_outsider")
        self.project = make_project(
            self.author,
            title="Орбитальный проект",
            mentor=self.mentor,
        )
        ProjectMember.objects.create(
            project=self.project,
            user=self.member,
            status=ProjectMember.Status.ACCEPTED,
        )

    def test_board_access_control(self):
        url = reverse("portfolio:board", args=[self.project.pk])
        anon = self.client.get(url)
        self.assertEqual(anon.status_code, 302)

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(url).status_code, 403)

        for user in (self.author, self.member, self.mentor):
            self.client.force_login(user)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "ORBITAL BOARD // ЗАДАЧИ КОМАНДЫ")

    def test_create_move_ajax_devlog_and_delete(self):
        board_url = reverse("portfolio:board", args=[self.project.pk])
        self.client.force_login(self.author)

        create_resp = self.client.post(
            board_url,
            {
                "title": "Собрать телеметрию",
                "details": "Настроить датчики и логи",
                "priority": BoardTask.Priority.HIGH,
                "assignee": str(self.member.pk),
            },
        )
        self.assertEqual(create_resp.status_code, 302)
        task = BoardTask.objects.get(project=self.project, title="Собрать телеметрию")
        self.assertEqual(task.column, BoardTask.Column.TODO)
        self.assertEqual(task.assignee, self.member)
        self.assertTrue(
            self.member.notifications.filter(text__icontains="Собрать телеметрию").exists()
        )

        move_url = reverse("portfolio:board_move", args=[self.project.pk, task.pk])
        self.client.force_login(self.member)
        html_move = self.client.post(move_url, {"column": BoardTask.Column.DOING})
        self.assertEqual(html_move.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.column, BoardTask.Column.DOING)

        bad_move = self.client.post(move_url, {"column": "invalid"})
        self.assertEqual(bad_move.status_code, 400)

        ajax_move = self.client.post(
            move_url,
            {"column": BoardTask.Column.DONE},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_move.status_code, 200)
        payload = ajax_move.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["percent"], 100)

        # Обычный участник не может удалить чужую задачу
        del_url = reverse("portfolio:board_delete", args=[self.project.pk, task.pk])
        self.assertEqual(self.client.post(del_url).status_code, 403)

        # Публикация в девлог переводит задачу в done и идемпотентна при повторе
        task.column = BoardTask.Column.TODO
        task.save(update_fields=["column"])
        devlog_url = reverse("portfolio:board_to_devlog", args=[self.project.pk, task.pk])
        self.assertEqual(self.client.post(devlog_url).status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.column, BoardTask.Column.DONE)
        self.assertIsNotNone(task.devlog_entry)
        self.assertEqual(ProjectUpdate.objects.filter(project=self.project).count(), 1)

        self.client.post(devlog_url)
        self.assertEqual(ProjectUpdate.objects.filter(project=self.project).count(), 1)

        self.client.force_login(self.author)
        self.assertEqual(self.client.post(del_url).status_code, 302)
        self.assertFalse(BoardTask.objects.filter(pk=task.pk).exists())


class RemoderationTeamChatRolesTests(TestCase):
    def setUp(self):
        self.author = make_user("remod_author")
        self.member = make_user("remod_member")
        self.applicant = make_user("remod_applicant")
        self.mentor = make_user("remod_mentor")
        self.mentor.groups.add(Group.objects.get(name="Наставники"))
        self.project = make_project(
            self.author,
            title="Командный проект до правки",
            mentor=self.mentor,
        )
        ProjectMember.objects.create(
            project=self.project,
            user=self.member,
            status=ProjectMember.Status.ACCEPTED,
        )
        ProjectMember.objects.create(
            project=self.project,
            user=self.applicant,
            status=ProjectMember.Status.APPLIED,
            message="Хочу в команду",
        )

    def test_remoderation_hides_chat_roles_accept_links_and_blocks_404_routes(self):
        # Редактирование переводит проект в pending
        self.client.force_login(self.author)
        edit_resp = self.client.post(
            reverse("portfolio:edit", args=[self.project.pk]),
            {
                "title": "Командный проект после правки",
                "description": "Новое описание без контактов",
                "stage": Project.Stage.IN_PROGRESS,
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.PENDING)

        chat_url = reverse("portfolio:chat", args=[self.project.pk])
        roles_url = reverse("portfolio:roles", args=[self.project.pk])
        app_url = reverse("portfolio:team_application", args=[self.project.pk, self.applicant.pk])
        set_role_url = reverse("portfolio:team_set_role", args=[self.project.pk, self.member.pk])

        # На странице команды скрыты чат, роли и кнопки принятия/отклонения заявок
        team_page = self.client.get(reverse("portfolio:team", args=[self.project.pk]))
        self.assertEqual(team_page.status_code, 200)
        self.assertNotContains(team_page, chat_url)
        self.assertNotContains(team_page, roles_url)
        self.assertNotContains(team_page, app_url)

        # На странице проекта нет нижней (или верхней) ссылки на чат команды
        detail_page = self.client.get(reverse("portfolio:detail", args=[self.project.pk]))
        self.assertEqual(detail_page.status_code, 200)
        self.assertNotContains(detail_page, chat_url)

        # Чат, роли и обработка заявок возвращают 404 при pending
        self.assertEqual(self.client.get(roles_url).status_code, 404)
        self.assertEqual(self.client.post(set_role_url, {"role": "1"}).status_code, 404)
        self.assertEqual(self.client.post(app_url, {"action": "accept"}).status_code, 404)

        for user in (self.author, self.member, self.mentor):
            self.client.force_login(user)
            self.assertEqual(self.client.get(chat_url).status_code, 404)

    def test_project_and_comment_forms_reject_personal_contacts(self):
        self.client.force_login(self.author)
        proj_resp = self.client.post(
            reverse("portfolio:create"),
            {"title": "Мой проект", "description": "Пишите мне на student@example.com"},
        )
        self.assertEqual(proj_resp.status_code, 200)
        self.assertContains(proj_resp, "личные контакты запрещены")

        comment_resp = self.client.post(
            reverse("portfolio:comment_create", args=[self.project.pk]),
            {"text": "Звоните +7 (999) 123-45-67"},
        )
        self.assertEqual(comment_resp.status_code, 302)
        self.assertFalse(Comment.objects.filter(project=self.project).exists())


class P2ModerationPaginationChatLinksTests(TestCase):
    def test_moderation_prevents_self_moderation_validates_length_and_logs_audit(self):
        from core.models import AuditLog

        mod = make_user("proj_mod")
        mod.groups.add(Group.objects.get(name="Модераторы"))
        own_pending = make_project(mod, approved=False, title="Свой проект модератора")
        other_author = make_user("proj_other_author")
        other_pending = make_project(other_author, approved=False, title="Чужой проект")

        self.client.force_login(mod)
        # Запрет самомодерации
        self.assertEqual(
            self.client.post(reverse("portfolio:moderate", args=[own_pending.pk]), {"action": "approve"}).status_code,
            403,
        )
        own_pending.refresh_from_db()
        self.assertEqual(own_pending.status, Project.Status.PENDING)

        # Проверка max_length=1000 в ModerationForm
        too_long = self.client.post(
            reverse("portfolio:moderate", args=[other_pending.pk]),
            {"action": "approve", "comment": "а" * 1001},
        )
        self.assertEqual(too_long.status_code, 200)
        other_pending.refresh_from_db()
        self.assertEqual(other_pending.status, Project.Status.PENDING)

        # Нормальное одобрение записывает AuditLog
        ok = self.client.post(
            reverse("portfolio:moderate", args=[other_pending.pk]),
            {"action": "approve", "comment": "Отлично"},
        )
        self.assertEqual(ok.status_code, 302)
        other_pending.refresh_from_db()
        self.assertEqual(other_pending.status, Project.Status.APPROVED)
        self.assertTrue(
            AuditLog.objects.filter(actor=mod, action="project_approved", target="Чужой проект").exists()
        )

    def test_chat_links_hidden_when_chat_disabled_and_sort_url_not_duplicated(self):
        author = make_user("p2_author")
        p = make_project(author, title="Тестовый проект P2")
        self.client.force_login(author)

        with override_settings(CHAT_ENABLED=False):
            chat_url = reverse("portfolio:chat", args=[p.pk])
            for url in (
                reverse("portfolio:detail", args=[p.pk]),
                reverse("portfolio:team", args=[p.pk]),
                reverse("portfolio:roles", args=[p.pk]),
                reverse("portfolio:board", args=[p.pk]),
                reverse("portfolio:my"),
            ):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertNotContains(resp, chat_url)

        list_resp = self.client.get(reverse("portfolio:list"), {"sort": "new", "q": "Тестовый"})
        self.assertNotContains(list_resp, "sort=new&amp;sort=popular")
        self.assertContains(list_resp, "q=%D0%A2%D0%B5%D1%81%D1%82%D0%BE%D0%B2%D1%8B%D0%B9&amp;sort=popular")

    def test_project_description_max_length_and_list_paginators(self):
        author = make_user("p2_pager")
        self.client.force_login(author)
        too_long = self.client.post(
            reverse("portfolio:create"),
            {"title": "Слишком длинный", "description": "x" * 5001},
        )
        self.assertEqual(too_long.status_code, 200)

        p = make_project(author, title="Большой проект")
        for i in range(23):
            Comment.objects.create(project=p, author=author, text=f"Комментарий #{i}")
        for i in range(13):
            make_project(author, title=f"Проект #{i}")

        det = self.client.get(reverse("portfolio:detail", args=[p.pk]), {"cpage": 2})
        self.assertEqual(det.status_code, 200)
        self.assertEqual(det.context["comments_page"].paginator.count, 23)
        self.assertEqual(len(det.context["comments"]), 3)

        my_p2 = self.client.get(reverse("portfolio:my"), {"page": 2})
        self.assertEqual(my_p2.status_code, 200)
        self.assertEqual(my_p2.context["page_obj"].paginator.count, 14)
        self.assertEqual(len(my_p2.context["projects"]), 2)
