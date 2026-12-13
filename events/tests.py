from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.factories import make_event, make_user

from .models import Event


class EventPagesTests(TestCase):
    def setUp(self):
        self.staff_user = get_user_model().objects.create_user(
            username="event_moderator",
            password="Valid-test-pass-123",
            is_staff=True,
        )
        self.staff_user.groups.add(Group.objects.get(name="Организаторы событий"))

    def create_event(self, title, starts_at, **kwargs):
        return Event.objects.create(
            title=title,
            event_type=kwargs.pop("event_type", Event.Type.WORKSHOP),
            starts_at=starts_at,
            place="Брянск",
            description="Описание события",
            **kwargs,
        )

    def test_empty_list_and_future_events_are_public(self):
        response = self.client.get(reverse("events:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ближайших событий пока нет")

        event = self.create_event(
            "Будущий мастер-класс",
            timezone.now() + timedelta(days=10),
            registration_url="https://example.com/register",
        )
        response = self.client.get(reverse("events:list"))
        self.assertContains(response, event.title)
        self.assertContains(response, event.get_absolute_url())

    def test_list_filters_by_type_and_month_and_ignores_invalid_values(self):
        now = timezone.now()
        competition = self.create_event(
            "Будущее соревнование",
            now + timedelta(days=10),
            event_type=Event.Type.COMPETITION,
        )
        self.create_event(
            "Будущий мастер-класс",
            now + timedelta(days=12),
        )
        matching_month = competition.starts_at.strftime("%Y-%m")

        response = self.client.get(
            reverse("events:list"),
            {"type": Event.Type.COMPETITION, "month": matching_month},
        )
        self.assertEqual(response.context["page_obj"].paginator.count, 1)
        self.assertContains(response, competition.title)
        self.assertNotContains(response, "Будущий мастер-класс")

        response = self.client.get(
            reverse("events:list"),
            {"type": "invalid", "month": "not-a-month"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["event_type"], "")
        self.assertEqual(response.context["month"], "")
        self.assertEqual(response.context["page_obj"].paginator.count, 2)

    def test_past_events_are_newest_first_and_show_past_message(self):
        now = timezone.now()
        older = self.create_event("Старое событие", now - timedelta(days=10))
        newer = self.create_event("Недавнее событие", now - timedelta(days=2))

        response = self.client.get(reverse("events:list"), {"past": "1"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["page_obj"]), [newer, older])
        self.assertContains(response, "Прошедшие")
        self.assertContains(
            self.client.get(newer.get_absolute_url()),
            "Это событие уже прошло",
        )

    def test_unpublished_event_is_hidden_from_public_but_visible_to_staff(self):
        hidden_event = self.create_event(
            "Скрытое событие",
            timezone.now() + timedelta(days=5),
            is_published=False,
        )

        self.assertNotContains(self.client.get(reverse("events:list")), hidden_event.title)
        self.assertEqual(
            self.client.get(hidden_event.get_absolute_url()).status_code,
            404,
        )

        self.client.force_login(self.staff_user)
        response = self.client.get(hidden_event.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Событие скрыто с сайта")
        self.assertContains(response, "Изменить в админке")


class EventRegressionTests(TestCase):
    def test_event_list_and_detail_are_public_and_unpublished_events_are_hidden(self):
        future_event = make_event(title="Открытое событие")
        hidden_event = make_event(
            days=2,
            title="Скрытое событие",
            is_published=False,
        )

        self.assertContains(self.client.get(reverse("events:list")), future_event.title)
        self.assertNotContains(
            self.client.get(reverse("events:list")),
            hidden_event.title,
        )
        self.assertEqual(
            self.client.get(hidden_event.get_absolute_url()).status_code,
            404,
        )

    def test_unpublished_event_is_available_to_staff(self):
        moderator = make_user("event_staff", role="organizer", is_staff=True)
        event = make_event(
            title="Только для сотрудников",
            is_published=False,
        )
        self.client.force_login(moderator)

        response = self.client.get(event.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, event.title)


class CalendarFileTests(TestCase):
    def test_calendar_file_escapes_text_and_folds_utf8_lines(self):
        event = make_event(
            title="Мастер-класс по Python",
            place="Брянск, центр",
            description="Описание; " + ("длинный текст " * 20),
        )

        response = self.client.get(reverse("events:ics", args=[event.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "text/calendar; charset=utf-8",
        )
        self.assertIn(".ics", response["Content-Disposition"])
        text = response.content.decode("utf-8")
        self.assertIn("BEGIN:VEVENT", text)
        self.assertIn("SUMMARY:Мастер-класс по Python", text)
        self.assertIn("LOCATION:Брянск\\, центр", text)
        self.assertIn("DESCRIPTION:Описание\\;", text)
        self.assertIn("\r\n", text)
        self.assertTrue(
            all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))
        )
        self.assertContains(
            self.client.get(event.get_absolute_url()),
            reverse("events:ics", args=[event.pk]),
        )

    def test_hidden_event_calendar_is_not_public(self):
        event = make_event(is_published=False)

        response = self.client.get(reverse("events:ics", args=[event.pk]))

        self.assertEqual(response.status_code, 404)

    def test_staff_can_download_hidden_event_calendar(self):
        moderator = make_user(
            "calendar_event_staff",
            role="organizer",
            is_staff=True,
        )
        event = make_event(is_published=False)
        self.client.force_login(moderator)

        response = self.client.get(reverse("events:ics", args=[event.pk]))

        self.assertEqual(response.status_code, 200)


class EventAttendanceAndTeamsTests(TestCase):
    def test_attendance_toggle_and_event_team_filter(self):
        from team_board.models import TeamPost

        user = make_user("attendee")
        other = make_user("team_leader")
        event = make_event(days=7, title="Брянский хакатон")
        other_event = make_event(days=14, title="Другой хакатон")
        past_event = make_event(days=-3, title="Прошедший хакатон")

        TeamPost.objects.create(
            title="Ищем фронтендера на хакатон",
            looking_for="JS/CSS",
            description="Собираем команду.",
            author=other,
            event=event,
            status=TeamPost.Status.APPROVED,
        )
        TeamPost.objects.create(
            title="Ищем бэкендера на другой",
            looking_for="Python",
            description="На другой хакатон.",
            author=other,
            event=other_event,
            status=TeamPost.Status.APPROVED,
        )

        attend_url = reverse("events:attend", args=[event.pk])
        self.assertEqual(self.client.post(attend_url).status_code, 302)
        self.assertEqual(event.attendances.count(), 0)

        self.client.force_login(user)
        self.client.post(attend_url)
        self.assertEqual(event.attendances.count(), 1)

        detail = self.client.get(event.get_absolute_url())
        self.assertContains(detail, user.username)
        self.assertContains(detail, "Ищем фронтендера на хакатон")
        self.assertNotContains(detail, "Ищем бэкендера на другой")

        # Повторное нажатие снимает отметку
        self.client.post(attend_url)
        self.assertEqual(event.attendances.count(), 0)

        # Прошедшее событие не принимает отметки
        self.client.post(reverse("events:attend", args=[past_event.pk]))
        self.assertEqual(past_event.attendances.count(), 0)

        # Фильтр в разделе Команды по мероприятию
        filtered = self.client.get(reverse("team_board:list"), {"event": event.pk})
        self.assertContains(filtered, "Ищем фронтендера на хакатон")
        self.assertNotContains(filtered, "Ищем бэкендера на другой")

    def test_event_list_renders_star_system_payload(self):
        from team_board.models import TeamPost

        author = make_user("event_star_author")
        ev = make_event(
            days=6,
            title="Брянский хакатон",
            event_type=Event.Type.COMPETITION,
        )
        TeamPost.objects.create(
            title="Нужен дизайн на хакатон",
            looking_for="UI/UX",
            description="Ищем дизайнера.",
            author=author,
            event=ev,
            status=TeamPost.Status.APPROVED,
        )
        hidden = make_event(days=7, title="Черновик события", is_published=False)

        resp = self.client.get(reverse("events:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="event-star-canvas"')
        self.assertContains(resp, "Звёздная система афиши")
        payload = resp.context["star_system_data"]
        titles = [s["title"] for s in payload["stars"]]
        self.assertIn("Брянский хакатон", titles)
        self.assertNotIn(hidden.title, titles)
        star = next(s for s in payload["stars"] if s["id"] == ev.pk)
        self.assertTrue(star["ring"])
        self.assertEqual(star["orbit"], Event.Type.COMPETITION)

    def test_months_dropdown_respects_selected_event_type(self):
        now = timezone.localtime()
        workshop_dt = (now + timedelta(days=5)).replace(hour=15, minute=0, second=0, microsecond=0)
        comp_dt = (now + timedelta(days=65)).replace(hour=15, minute=0, second=0, microsecond=0)
        Event.objects.create(
            title="Воркшоп ближайший",
            event_type=Event.Type.WORKSHOP,
            starts_at=workshop_dt,
            place="Брянск",
            description="Воркшоп",
            is_published=True,
        )
        Event.objects.create(
            title="Соревнование позже",
            event_type=Event.Type.COMPETITION,
            starts_at=comp_dt,
            place="Брянск",
            description="Турнир",
            is_published=True,
        )

        resp = self.client.get(reverse("events:list"), {"type": Event.Type.COMPETITION})
        self.assertEqual(resp.status_code, 200)
        month_ym = [(m.year, m.month) for m in resp.context["months"]]
        self.assertIn((comp_dt.year, comp_dt.month), month_ym)
        if (workshop_dt.year, workshop_dt.month) != (comp_dt.year, comp_dt.month):
            self.assertNotIn((workshop_dt.year, workshop_dt.month), month_ym)
