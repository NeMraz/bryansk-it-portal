from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from core.factories import make_post, make_user

from .models import Response, TeamPost


class TeamBoardFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username="owner",
            password="Valid-test-pass-123",
        )
        self.member = user_model.objects.create_user(
            username="member",
            password="Valid-test-pass-123",
        )
        self.moderator = user_model.objects.create_user(
            username="moderator",
            password="Valid-test-pass-123",
            is_staff=True,
        )
        self.moderator.groups.add(Group.objects.get(name="Модераторы"))
        self.post = TeamPost.objects.create(
            title="Команда для игры",
            looking_for="Python-разработчик",
            description="Делаем игру для школьного конкурса.",
            author=self.owner,
            status=TeamPost.Status.APPROVED,
        )

    def test_new_announcement_is_private_until_moderated(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("team_board:create"),
            {
                "title": "Ищу дизайнера",
                "looking_for": "Дизайнер",
                "description": "Помоги сделать макеты.",
                "status": TeamPost.Status.APPROVED,
                "author": self.moderator.pk,
            },
        )

        post = TeamPost.objects.get(title="Ищу дизайнера")
        self.assertRedirects(response, reverse("team_board:my"))
        self.assertEqual(post.author, self.owner)
        self.assertEqual(post.status, TeamPost.Status.PENDING)
        self.assertTrue(post.is_open)

        public_response = self.client.get(post.get_absolute_url())
        self.assertEqual(public_response.status_code, 200)
        self.client.force_login(self.member)
        self.assertEqual(
            self.client.get(post.get_absolute_url()).status_code,
            404,
        )
        self.assertNotContains(
            self.client.get(reverse("team_board:list")),
            "Ищу дизайнера",
        )

    def test_moderator_must_provide_rejection_reason_and_can_approve(self):
        pending = TeamPost.objects.create(
            title="Объявление на проверке",
            looking_for="Тестировщик",
            description="Нужно тестировать игру.",
            author=self.owner,
        )
        moderation_url = reverse("team_board:moderate", args=[pending.pk])
        self.client.force_login(self.moderator)

        response = self.client.post(
            moderation_url,
            {"action": "reject", "comment": "  "},
        )
        pending.refresh_from_db()
        self.assertEqual(pending.status, TeamPost.Status.PENDING)
        self.assertContains(response, "причину")

        response = self.client.post(
            moderation_url,
            {"action": "approve", "comment": ""},
        )
        pending.refresh_from_db()
        self.assertRedirects(response, reverse("team_board:moderation"))
        self.assertEqual(pending.status, TeamPost.Status.APPROVED)
        self.assertIsNotNone(pending.moderated_at)

    def test_only_owner_and_moderator_can_see_responses(self):
        response = Response.objects.create(
            post=self.post,
            author=self.member,
            message="Могу помочь с Python.",
        )
        detail_url = self.post.get_absolute_url()

        self.client.force_login(self.member)
        public_response = self.client.get(detail_url)
        self.assertNotContains(public_response, response.message)
        self.assertNotContains(public_response, "Отклики (1)")

        self.client.force_login(self.owner)
        owner_response = self.client.get(detail_url)
        self.assertContains(owner_response, response.message)

        self.client.force_login(self.moderator)
        moderator_response = self.client.get(detail_url)
        self.assertContains(moderator_response, response.message)

    def test_member_can_respond_only_once_and_cannot_respond_to_own_post(self):
        self.client.force_login(self.member)
        response_url = reverse("team_board:respond", args=[self.post.pk])

        first_response = self.client.post(
            response_url,
            {"message": "Могу помочь."},
        )
        self.assertRedirects(first_response, self.post.get_absolute_url())
        self.assertEqual(Response.objects.filter(post=self.post, author=self.member).count(), 1)

        duplicate_response = self.client.post(
            response_url,
            {"message": "Второе сообщение."},
        )
        self.assertRedirects(duplicate_response, self.post.get_absolute_url())
        self.assertEqual(Response.objects.filter(post=self.post, author=self.member).count(), 1)
        self.assertContains(self.client.get(self.post.get_absolute_url()), "Вы уже откликнулись")

        self.client.force_login(self.owner)
        self.client.post(response_url, {"message": "Сам себе."})
        self.assertFalse(Response.objects.filter(post=self.post, author=self.owner).exists())

    def test_closed_post_is_hidden_by_default_and_rejects_responses(self):
        self.post.is_open = False
        self.post.save()

        self.assertNotContains(self.client.get(reverse("team_board:list")), self.post.title)
        self.assertContains(
            self.client.get(reverse("team_board:list"), {"closed": "1"}),
            self.post.title,
        )

        self.client.force_login(self.member)
        self.client.post(
            reverse("team_board:respond", args=[self.post.pk]),
            {"message": "Хочу в команду."},
        )
        self.assertFalse(Response.objects.filter(post=self.post).exists())
        self.assertContains(self.client.get(self.post.get_absolute_url()), "Набор в команду закрыт")

    def test_edit_returns_post_to_moderation_and_keeps_open_state(self):
        self.post.is_open = False
        self.post.save()
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("team_board:edit", args=[self.post.pk]),
            {
                "title": "Обновлённая команда",
                "looking_for": "Дизайнер",
                "description": "Обновлённое описание.",
            },
        )

        self.post.refresh_from_db()
        self.assertRedirects(response, reverse("team_board:my"))
        self.assertEqual(self.post.status, TeamPost.Status.PENDING)
        self.assertFalse(self.post.is_open)
        self.assertIsNone(self.post.moderated_at)

    def test_non_owner_cannot_edit_and_toggle_requires_post(self):
        self.client.force_login(self.member)
        self.assertEqual(
            self.client.get(reverse("team_board:edit", args=[self.post.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("team_board:toggle", args=[self.post.pk])).status_code,
            405,
        )


class TeamBoardRegressionTests(TestCase):
    def test_pending_announcement_is_visible_only_to_owner_and_staff(self):
        owner = make_user("pending_post_owner")
        visitor = make_user("pending_post_visitor")
        moderator = make_user("pending_post_moderator", is_staff=True)
        post = make_post(owner, approved=False, title="Объявление на проверке")

        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)
        self.client.force_login(visitor)
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)

        for privileged_user in (owner, moderator):
            with self.subTest(username=privileged_user.username):
                self.client.force_login(privileged_user)
                self.assertEqual(
                    self.client.get(post.get_absolute_url()).status_code,
                    200,
                )

    def test_anonymous_user_cannot_create_or_respond(self):
        owner = make_user("anonymous_post_owner")
        post = make_post(owner)

        create_response = self.client.get(reverse("team_board:create"))
        self.assertEqual(create_response.status_code, 302)
        self.assertTrue(create_response.url.startswith(reverse("accounts:login")))

        response = self.client.post(
            reverse("team_board:respond", args=[post.pk]),
            {"message": "Хочу помочь"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Response.objects.filter(post=post).exists())


class TeamPostSkillMatchingTests(TestCase):
    def test_skill_filter_and_match_mine(self):
        from accounts.models import Skill, UserSkill

        py_skill, _ = Skill.objects.get_or_create(name="Python", defaults={"category": "language"})
        unity_skill, _ = Skill.objects.get_or_create(name="Unity", defaults={"category": "tech"})

        owner = make_user("skill_post_owner")
        candidate = make_user("skill_post_candidate")
        UserSkill.objects.create(user=candidate, skill=py_skill)

        self.client.force_login(owner)
        create_resp = self.client.post(
            reverse("team_board:create"),
            {
                "title": "Ищем Python-разработчика",
                "looking_for": "Бэкенд на Django",
                "description": "Помочь с API",
                "skills": [py_skill.pk],
            },
        )
        self.assertEqual(create_resp.status_code, 302)
        py_post = TeamPost.objects.get(title="Ищем Python-разработчика")
        py_post.status = TeamPost.Status.APPROVED
        py_post.save()

        unity_post = make_post(owner, title="Нужен Unity-геймдизайнер")
        unity_post.skills.add(unity_skill)

        # Фильтр ?skill=
        by_skill = self.client.get(reverse("team_board:list"), {"skill": py_skill.pk})
        self.assertContains(by_skill, py_post.title)
        self.assertNotContains(by_skill, unity_post.title)

        # Фильтр ?match=1 по навыкам текущего пользователя
        self.client.force_login(candidate)
        matched = self.client.get(reverse("team_board:list"), {"match": "1"})
        self.assertContains(matched, py_post.title)
        self.assertNotContains(matched, unity_post.title)

    def test_team_list_renders_star_system_payload(self):
        from accounts.models import Skill

        owner = make_user("team_star_owner")
        sk, _ = Skill.objects.get_or_create(name="Django", defaults={"category": "tech"})
        post = make_post(owner, title="Космическая команда")
        post.skills.add(sk)
        pending = make_post(owner, approved=False, title="Скрытый набор")

        resp = self.client.get(reverse("team_board:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="team-star-canvas"')
        self.assertContains(resp, "Звёздная система команд")
        payload = resp.context["star_system_data"]
        titles = [s["title"] for s in payload["stars"]]
        self.assertIn("Космическая команда", titles)
        self.assertNotIn(pending.title, titles)


class TeamPostEditAndContactsTests(TestCase):
    def test_editing_post_preserves_pending_project_and_unpublished_event(self):
        from core.factories import make_event, make_project
        from portfolio.models import Project

        author = make_user("post_keep_owner")
        project = make_project(author, title="Проект перед правкой")
        event = make_event(days=5, title="Событие перед снятием")
        post = make_post(author, title="Ищем разработчика", project=project)
        post.event = event
        post.save(update_fields=["event"])

        # Проект ушёл на повторную модерацию, событие сняли с публикации
        project.status = Project.Status.PENDING
        project.save(update_fields=["status"])
        event.is_published = False
        event.save(update_fields=["is_published"])

        self.client.force_login(author)
        edit_url = reverse("team_board:edit", args=[post.pk])
        form_page = self.client.get(edit_url)
        self.assertEqual(form_page.status_code, 200)
        self.assertContains(form_page, project.title)
        self.assertContains(form_page, event.title)

        save_resp = self.client.post(
            edit_url,
            {
                "title": "Ищем разработчика в проект",
                "project": str(project.pk),
                "event": str(event.pk),
                "looking_for": "Python-разработчик",
                "description": "Обновлённое описание без контактов",
            },
        )
        self.assertEqual(save_resp.status_code, 302)
        post.refresh_from_db()
        self.assertEqual(post.project_id, project.pk)
        self.assertEqual(post.event_id, event.pk)

    def test_team_post_and_response_forms_reject_personal_contacts(self):
        author = make_user("tb_contact_author")
        responder = make_user("tb_contact_responder")
        post = make_post(author, title="Открытый набор")

        self.client.force_login(author)
        post_resp = self.client.post(
            reverse("team_board:create"),
            {
                "title": "Ищем участника",
                "looking_for": "Дизайнер",
                "description": "Пишите на kid@example.com",
            },
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, "личные контакты запрещены")

        self.client.force_login(responder)
        resp_reply = self.client.post(
            reverse("team_board:respond", args=[post.pk]),
            {"message": "Мой номер +7 910 123 45 67"},
            follow=True,
        )
        self.assertEqual(resp_reply.status_code, 200)
        self.assertContains(resp_reply, "личные контакты запрещены")
        self.assertFalse(Response.objects.filter(post=post, author=responder).exists())

    def test_moderate_post_forbids_self_moderation_and_logs_audit(self):
        from core.models import AuditLog

        mod = make_user("tb_mod_user")
        mod.groups.add(Group.objects.get(name="Модераторы"))
        own_post = make_post(mod, approved=False, title="Своё объявление")
        other = make_user("tb_other_user")
        other_post = make_post(other, approved=False, title="Чужое объявление")

        self.client.force_login(mod)
        self.assertEqual(
            self.client.post(reverse("team_board:moderate", args=[own_post.pk]), {"action": "approve"}).status_code,
            403,
        )
        own_post.refresh_from_db()
        self.assertEqual(own_post.status, TeamPost.Status.PENDING)

        ok = self.client.post(
            reverse("team_board:moderate", args=[other_post.pk]),
            {"action": "approve", "comment": "Ок"},
        )
        self.assertEqual(ok.status_code, 302)
        self.assertTrue(
            AuditLog.objects.filter(actor=mod, action="team_post_approved", target="Чужое объявление").exists()
        )

    def test_moderation_prefills_previous_comment_and_blocks_post_while_project_pending(self):
        from core.factories import make_project
        from portfolio.models import Project

        author = make_user("tb_proj_author")
        stranger = make_user("tb_stranger")
        mod = make_user("tb_prefill_mod")
        mod.groups.add(Group.objects.get(name="Модераторы"))

        project = make_project(author, title="Проект для команды")
        post = make_post(
            author,
            title="Набор в Проект для команды",
            project=project,
        )
        post.moderator_comment = "Предыдущее замечание"
        post.save(update_fields=["moderator_comment"])

        # Модерация предзаполняет прошлый комментарий
        self.client.force_login(mod)
        mod_page = self.client.get(reverse("team_board:moderate", args=[post.pk]))
        self.assertEqual(mod_page.status_code, 200)
        self.assertContains(mod_page, "Предыдущее замечание")

        # После ухода проекта в pending объявление скрывается и отклики блокируются
        project.status = Project.Status.PENDING
        project.save()

        self.client.force_login(stranger)
        self.assertNotContains(self.client.get(reverse("team_board:list")), post.title)
        self.assertEqual(self.client.get(reverse("team_board:detail", args=[post.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("team_board:respond", args=[post.pk]), {"message": "Возьмите меня"}).status_code,
            404,
        )
        self.assertFalse(Response.objects.filter(post=post, author=stranger).exists())
        self.assertNotContains(self.client.get(reverse("search"), {"q": "Набор"}), post.title)

        # Владелец видит баннер о модерации проекта
        self.client.force_login(author)
        owner_view = self.client.get(reverse("team_board:detail", args=[post.pk]))
        self.assertEqual(owner_view.status_code, 200)
        self.assertContains(owner_view, "Связанный проект")
        self.assertContains(owner_view, "приём откликов приостановлен")

        # После возвращения проекта в approved всё снова открыто
        project.status = Project.Status.APPROVED
        project.save()
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(reverse("team_board:detail", args=[post.pk])).status_code, 200)
        ok_resp = self.client.post(
            reverse("team_board:respond", args=[post.pk]),
            {"message": "Теперь готов помочь"},
        )
        self.assertRedirects(ok_resp, post.get_absolute_url())
        self.assertTrue(Response.objects.filter(post=post, author=stranger).exists())
