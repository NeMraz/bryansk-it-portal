from datetime import timedelta
from datetime import timezone as dt_timezone
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.text import Truncator
from django.views.decorators.http import require_POST

from core.roles import MANAGE_EVENTS
from team_board.models import TeamPost

from .models import Event, EventAttendance


def _build_event_star_system(event_rows):
    """Формирует данные для интерактивной звёздной системы афиши событий."""
    constellation_counts = {}
    stars = []
    for ev in event_rows:
        local_dt = timezone.localtime(ev.starts_at)
        month_id = local_dt.strftime("%Y-%m")
        month_name = date_format(local_dt, "F Y")
        ev_tags = [{"id": month_id, "name": month_name, "prefix": ""}]
        c_entry = constellation_counts.setdefault(
            month_id, {"id": month_id, "name": month_name, "prefix": "", "count": 0}
        )
        c_entry["count"] += 1

        has_teams = ev.team_posts_count > 0
        if has_teams:
            ev_tags.append({"id": "teams", "name": "Ищут команду", "prefix": "★ "})
            t_entry = constellation_counts.setdefault(
                "teams", {"id": "teams", "name": "Ищут команду", "prefix": "★ ", "count": 0}
            )
            t_entry["count"] += 1

        meta_rows = [
            {"label": "Когда:", "value": date_format(local_dt, "j E Y, H:i")},
            {"label": "Где:", "value": ev.place},
        ]
        if ev.registration_url:
            meta_rows.append({
                "label": "Регистрация:",
                "value": "Внешняя форма",
                "url": ev.registration_url,
            })

        stars.append({
            "id": ev.pk,
            "title": ev.title,
            "url": ev.get_absolute_url(),
            "orbit": ev.event_type,
            "orbit_label": ev.get_event_type_display(),
            "badge_class": "badge-approved" if ev.event_type == Event.Type.COMPETITION else "badge-pending",
            "highlight_pill": f"Ищут команду ({ev.team_posts_count})" if has_teams else "",
            "date_short": date_format(local_dt, "d M"),
            "ring": has_teams,
            "moons": ev.attendees_count,
            "weight": ev.attendees_count + ev.team_posts_count * 2,
            "tooltip": f"{ev.title} · {date_format(local_dt, 'd.m H:i')} (пойдут: {ev.attendees_count})",
            "subtitle": f"{date_format(local_dt, 'j E Y, H:i')} · {ev.place}",
            "description": Truncator(ev.description).chars(160),
            "tags": ev_tags,
            "stats": [
                {"label": "Пойдут", "value": ev.attendees_count},
                {"label": "Команд", "value": ev.team_posts_count},
                {"label": "Формат", "value": "Онлайн" if "онлайн" in ev.place.lower() else "Очно"},
            ],
            "meta_rows": meta_rows,
            "cta_label": "Открыть событие →",
        })

    constellations = sorted(
        constellation_counts.values(),
        key=lambda item: (0 if item["id"] == "teams" else 1, -item["count"], item["id"]),
    )[:12]
    return {
        "mode": "timeline_spiral",
        "core_label": "АФИША",
        "ring_label": "Ореол · сбор команд",
        "moon_label": "Спутники · идут участники",
        "orbits": [
            {
                "id": Event.Type.WORKSHOP,
                "label": "Мастер-класс",
                "roman": "I",
                "tone": "mint",
                "color": "#2ee6a6",
                "glow": "rgba(46, 230, 166, 0.48)",
                "factor": 0.42,
                "speed": 0.052,
            },
            {
                "id": Event.Type.COMPETITION,
                "label": "Соревнование",
                "roman": "II",
                "tone": "gold",
                "color": "#ffd858",
                "glow": "rgba(255, 216, 88, 0.50)",
                "factor": 0.78,
                "speed": 0.030,
            },
        ],
        "stars": stars,
        "constellations": constellations,
    }


def event_list(request):
    """Афиша предстоящих или прошедших событий с фильтрами."""
    show_past = request.GET.get("past") == "1"
    now = timezone.now()

    events = Event.objects.filter(is_published=True)
    if show_past:
        events = events.filter(starts_at__lt=now)
    else:
        events = events.filter(starts_at__gte=now)

    event_type = request.GET.get("type", "")
    if event_type in Event.Type.values:
        events = events.filter(event_type=event_type)
    else:
        event_type = ""

    months = events.datetimes(
        "starts_at",
        "month",
        order="DESC" if show_past else "ASC",
    )

    month = request.GET.get("month", "")
    if month:
        try:
            year_str, month_str = month.split("-")
            year, month_number = int(year_str), int(month_str)
            if 2000 <= year <= 2100 and 1 <= month_number <= 12:
                events = events.filter(
                    starts_at__year=year,
                    starts_at__month=month_number,
                )
            else:
                month = ""
        except ValueError:
            month = ""

    events = (
        events.annotate(
            attendees_count=Count("attendances", distinct=True),
            team_posts_count=Count(
                "team_posts",
                filter=Q(
                    team_posts__status=TeamPost.Status.APPROVED,
                    team_posts__is_open=True,
                ),
                distinct=True,
            ),
        )
        .order_by("-starts_at" if show_past else "starts_at")
    )
    star_system_data = _build_event_star_system(list(events[:48]))
    paginator = Paginator(events, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "events/event_list.html",
        {
            "page_obj": page_obj,
            "show_past": show_past,
            "event_type": event_type,
            "event_types": Event.Type.choices,
            "month": month,
            "months": months,
            "filter_query": urlencode(
                {
                    "type": event_type,
                    "month": month,
                    "past": "1" if show_past else "",
                }
            ),
            "star_system_data": star_system_data,
        },
    )


def event_detail(request, pk):
    """Скрытое событие доступно организаторам афиши и администраторам."""
    event = get_object_or_404(Event, pk=pk)
    if not event.is_published and not request.user.has_perm(MANAGE_EVENTS):
        raise Http404

    attendees_qs = event.attendances.select_related("user")
    user_attending = (
        request.user.is_authenticated
        and attendees_qs.filter(user=request.user).exists()
    )
    event_posts = (
        event.team_posts.filter(status=TeamPost.Status.APPROVED, is_open=True)
        .select_related("author")
    )
    attendees = []
    if request.user.is_authenticated:
        attendees = list(
            attendees_qs.filter(user__is_active=True)
            .filter(Q(user__profile__show_event_attendance=True) | Q(user=request.user))
            .distinct()[:24]
        )
    return render(
        request,
        "events/event_detail.html",
        {
            "event": event,
            "attendees_count": attendees_qs.count(),
            "attendees": attendees,
            "user_attending": user_attending,
            "event_posts": event_posts,
        },
    )


@login_required
@require_POST
def event_attend_toggle(request, pk):
    """Отметка «Пойду» на опубликованное будущее событие."""
    event = get_object_or_404(Event, pk=pk, is_published=True)
    if event.is_past:
        messages.info(request, "Это событие уже прошло.")
        return redirect(event)

    attendance, created = EventAttendance.objects.get_or_create(
        event=event,
        user=request.user,
    )
    if created:
        messages.success(request, f"Вы отметились: пойдёте на «{event.title}».")
    else:
        attendance.delete()
        messages.info(request, "Отметка участия снята.")
    return redirect(event)


def ics_escape(text):
    """Экранирует текстовые символы и переводы строк для iCalendar."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def ics_fold(line):
    """Переносит строки iCalendar, не превышая 75 байт в UTF-8."""
    parts = []
    current = ""
    limit = 75
    for char in line:
        if len((current + char).encode("utf-8")) > limit:
            parts.append(current)
            current = char
            limit = 74
        else:
            current += char
    parts.append(current)
    return "\r\n ".join(parts)


def event_ics(request, pk):
    """Возвращает календарный файл для опубликованного события."""
    event = get_object_or_404(Event, pk=pk)
    if not event.is_published and not request.user.has_perm(MANAGE_EVENTS):
        raise Http404

    def stamp(moment):
        return moment.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//School IT platform//Events//RU",
        "BEGIN:VEVENT",
        f"UID:event-{event.pk}@{request.get_host()}",
        f"DTSTAMP:{stamp(timezone.now())}",
        f"DTSTART:{stamp(event.starts_at)}",
        f"DTEND:{stamp(event.starts_at + timedelta(hours=2))}",
        f"SUMMARY:{ics_escape(event.title)}",
        f"LOCATION:{ics_escape(event.place)}",
        f"DESCRIPTION:{ics_escape(event.description[:300])}",
        f"URL:{request.build_absolute_uri(event.get_absolute_url())}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    content = "\r\n".join(ics_fold(line) for line in lines) + "\r\n"
    response = HttpResponse(content, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="event-{event.pk}.ics"'
    return response
