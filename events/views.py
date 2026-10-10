from datetime import timedelta
from datetime import timezone as dt_timezone
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from core.roles import MANAGE_EVENTS

from .models import Event


def event_list(request):
    """Афиша предстоящих или прошедших событий с фильтрами."""
    show_past = request.GET.get("past") == "1"
    now = timezone.now()

    events = Event.objects.filter(is_published=True)
    if show_past:
        events = events.filter(starts_at__lt=now)
    else:
        events = events.filter(starts_at__gte=now)

    months = events.datetimes(
        "starts_at",
        "month",
        order="DESC" if show_past else "ASC",
    )

    event_type = request.GET.get("type", "")
    if event_type in Event.Type.values:
        events = events.filter(event_type=event_type)
    else:
        event_type = ""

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

    events = events.order_by("-starts_at" if show_past else "starts_at")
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
        },
    )


def event_detail(request, pk):
    """Скрытое событие доступно организаторам афиши и администраторам."""
    event = get_object_or_404(Event, pk=pk)
    if not event.is_published and not request.user.has_perm(MANAGE_EVENTS):
        raise Http404
    return render(request, "events/event_detail.html", {"event": event})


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
