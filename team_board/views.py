from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator
from django.views.decorators.http import require_POST

from accounts.models import Skill
from core.decorators import moderator_required
from core.models import AuditLog
from core.notifications import notify
from core.roles import MODERATE
from core.throttle import too_many

from events.models import Event
from portfolio.forms import ModerationForm

from .forms import ResponseForm, TeamPostForm
from .models import Response, TeamPost


def _build_team_star_system(post_rows):
    """Формирует данные для интерактивной звёздной системы доски команд."""
    skill_counts = {}
    stars = []
    has_closed = False
    for post in post_rows:
        post_skills = [{"id": s.pk, "name": s.name} for s in post.skills.all()]
        for sk in post_skills:
            entry = skill_counts.setdefault(
                sk["id"], {"id": sk["id"], "name": sk["name"], "count": 0}
            )
            entry["count"] += 1

        if not post.is_open:
            orbit = "closed"
            orbit_label = "Набор закрыт"
            badge_class = "badge-rejected"
            has_closed = True
        elif post.project_id:
            orbit = "project"
            orbit_label = "В проект"
            badge_class = "badge-approved"
        elif post.event_id:
            orbit = "event"
            orbit_label = "На событие"
            badge_class = "badge-approved"
        else:
            orbit = "free"
            orbit_label = "Свободный старт"
            badge_class = "badge-pending"

        has_event = bool(post.event_id and post.event.is_published)
        meta_rows = [
            {
                "label": "Автор:",
                "value": post.author.username,
                "url": reverse("accounts:profile", args=[post.author_id]),
                "suffix": f"· {post.created_at:%d.%m.%Y}",
            }
        ]
        if post.project_id and post.project.status == "approved":
            meta_rows.append({
                "label": "Проект:",
                "value": post.project.title,
                "url": post.project.get_absolute_url(),
            })
        if has_event:
            meta_rows.append({
                "label": "Событие:",
                "value": post.event.title,
                "url": post.event.get_absolute_url(),
            })

        stars.append({
            "id": post.pk,
            "title": post.title,
            "url": post.get_absolute_url(),
            "orbit": orbit,
            "orbit_label": orbit_label,
            "badge_class": badge_class,
            "highlight_pill": "Под событие" if has_event else "",
            "is_open": post.is_open,
            "ring": has_event,
            "moons": post.responses_count,
            "weight": post.responses_count + len(post_skills),
            "tooltip": f"{post.title} · Ищем: {Truncator(post.looking_for).chars(40)}",
            "subtitle": f"Ищем: {post.looking_for}",
            "description": Truncator(post.description).chars(160),
            "tags": post_skills,
            "stats": [
                {"label": "Откликов", "value": post.responses_count},
                {"label": "Навыков", "value": len(post_skills)},
                {"label": "Набор", "value": "Открыт" if post.is_open else "Закрыт"},
            ],
            "meta_rows": meta_rows,
            "cta_label": "Перейти к объявлению →",
        })

    orbits = [
        {
            "id": "project",
            "label": "В проект",
            "roman": "I",
            "tone": "mint",
            "color": "#2ee6a6",
            "glow": "rgba(46, 230, 166, 0.48)",
            "factor": 0.30,
            "speed": 0.062,
        },
        {
            "id": "event",
            "label": "На событие",
            "roman": "II",
            "tone": "cyan",
            "color": "#38bdf8",
            "glow": "rgba(56, 189, 248, 0.46)",
            "factor": 0.56,
            "speed": 0.044,
        },
        {
            "id": "free",
            "label": "Новый старт",
            "roman": "III",
            "tone": "gold",
            "color": "#ffd858",
            "glow": "rgba(255, 216, 88, 0.48)",
            "factor": 0.82,
            "speed": 0.028,
        },
    ]
    if has_closed:
        orbits.append({
            "id": "closed",
            "label": "Набор закрыт",
            "roman": "IV",
            "tone": "violet",
            "color": "#a78bfa",
            "glow": "rgba(167, 139, 250, 0.40)",
            "factor": 0.94,
            "speed": 0.014,
        })

    constellations = sorted(
        skill_counts.values(),
        key=lambda item: (-item["count"], item["name"].lower()),
    )[:12]
    return {
        "mode": "constellations",
        "core_label": "КОМАНДЫ",
        "ring_label": "Ореол · под событие",
        "moon_label": "Спутники · отклики",
        "orbits": orbits,
        "stars": stars,
        "constellations": constellations,
    }


def post_list(request):
    """Опубликованные объявления с фильтрами по набору, мероприятию и навыкам."""
    show_closed = request.GET.get("closed") == "1"
    match_mine = request.GET.get("match") == "1" and request.user.is_authenticated
    event_param = request.GET.get("event", "")
    selected_event = (
        int(event_param)
        if event_param.isdecimal() and len(event_param) < 10
        else None
    )
    skill_param = request.GET.get("skill", "")
    selected_skill = (
        int(skill_param)
        if skill_param.isdecimal() and len(skill_param) < 10
        else None
    )

    posts = (
        TeamPost.objects.filter(TeamPost.visible_q())
        .select_related("author", "event", "project")
        .prefetch_related("skills")
        .annotate(responses_count=Count("responses", distinct=True))
        .order_by("-created_at")
    )
    if not show_closed:
        posts = posts.filter(is_open=True)
    if selected_event:
        posts = posts.filter(event_id=selected_event)
    if selected_skill:
        posts = posts.filter(skills__id=selected_skill)
    if match_mine:
        my_skill_ids = list(request.user.skills.values_list("skill_id", flat=True))
        posts = posts.filter(skills__id__in=my_skill_ids).distinct()

    star_system_data = _build_team_star_system(list(posts[:48]))

    paginator = Paginator(posts, 10)
    page_obj = paginator.get_page(request.GET.get("page"))
    events = (
        Event.objects.filter(
            TeamPost.visible_q("team_posts__"),
            is_published=True,
        )
        .distinct()
        .order_by("starts_at")
    )
    skills = Skill.objects.filter(TeamPost.visible_q("team_posts__")).distinct()
    params = {}
    if show_closed:
        params["closed"] = "1"
    if selected_event:
        params["event"] = selected_event
    if selected_skill:
        params["skill"] = selected_skill
    if match_mine:
        params["match"] = "1"

    return render(
        request,
        "team_board/post_list.html",
        {
            "page_obj": page_obj,
            "show_closed": show_closed,
            "selected_event": selected_event,
            "selected_skill": selected_skill,
            "match_mine": match_mine,
            "events": events,
            "skills": skills,
            "filter_query": urlencode(params),
            "star_system_data": star_system_data,
        },
    )


def post_detail(request, pk):
    """Неопубликованное или привязанное к скрытому проекту объявление видно автору и модераторам."""
    post = get_object_or_404(TeamPost.objects.select_related("author", "project", "event"), pk=pk)
    is_owner = request.user == post.author
    is_moderator = request.user.has_perm(MODERATE)
    project_blocked = post.is_project_blocked
    if (post.status != TeamPost.Status.APPROVED or project_blocked) and not (is_owner or is_moderator):
        raise Http404

    can_see_responses = is_owner or is_moderator
    already_responded = (
        request.user.is_authenticated
        and post.responses.filter(author=request.user).exists()
    )
    return render(
        request,
        "team_board/post_detail.html",
        {
            "post": post,
            "is_owner": is_owner,
            "project_blocked": project_blocked,
            "can_see_responses": can_see_responses,
            "responses": (
                post.responses.select_related("author") if can_see_responses else None
            ),
            "already_responded": already_responded,
            "response_form": ResponseForm(),
        },
    )


@login_required
def my_posts(request):
    """Список объявлений пользователя со статусами и числом откликов."""
    posts = (
        TeamPost.objects.filter(author=request.user)
        .annotate(responses_count=Count("responses"))
    )
    return render(request, "team_board/my_posts.html", {"posts": posts})


@login_required
def post_create(request):
    """Новое объявление сразу отправляется на модерацию."""
    if request.method == "POST":
        if too_many(
            TeamPost.objects.filter(author=request.user),
            limit=5,
            minutes=60,
        ):
            messages.error(
                request,
                "Вы разместили слишком много объявлений за последний час. Попробуйте позже.",
            )
            return redirect("team_board:my")

        form = TeamPostForm(request.POST, user=request.user)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            form.save_m2m()
            messages.success(
                request,
                "Объявление отправлено на модерацию. После проверки оно появится на доске.",
            )
            return redirect("team_board:my")
    else:
        form = TeamPostForm(
            user=request.user,
            initial={
                'project': request.GET.get('project'),
                'event': request.GET.get('event'),
            },
        )
    return render(
        request,
        "team_board/post_form.html",
        {"form": form, "title": "Новое объявление"},
    )


@login_required
def post_edit(request, pk):
    """Автор может отредактировать объявление; изменения требуют новой модерации."""
    post = get_object_or_404(TeamPost, pk=pk)
    if post.author != request.user:
        raise PermissionDenied

    if request.method == "POST":
        form = TeamPostForm(request.POST, instance=post, user=request.user)
        if form.is_valid():
            post = form.save(commit=False)
            post.status = TeamPost.Status.PENDING
            post.moderator_comment = ""
            post.moderated_at = None
            post.save()
            form.save_m2m()
            messages.success(
                request,
                "Изменения сохранены. Объявление отправлено на повторную модерацию.",
            )
            return redirect("team_board:my")
    else:
        form = TeamPostForm(instance=post, user=request.user)
    return render(
        request,
        "team_board/post_form.html",
        {"form": form, "title": "Редактирование объявления"},
    )


@login_required
@require_POST
def post_toggle_open(request, pk):
    """Автор закрывает или снова открывает набор без повторной модерации."""
    post = get_object_or_404(TeamPost, pk=pk)
    if post.author != request.user:
        raise PermissionDenied
    post.is_open = not post.is_open
    post.save(update_fields=["is_open", "updated_at"])
    return redirect(post)


@login_required
def post_delete(request, pk):
    """Удаление объявления доступно автору после подтверждения."""
    post = get_object_or_404(TeamPost, pk=pk)
    if post.author != request.user:
        raise PermissionDenied

    if request.method == "POST":
        post.delete()
        return redirect("team_board:my")
    return render(request, "team_board/post_confirm_delete.html", {"post": post})


@login_required
@require_POST
def response_create(request, pk):
    """Создать один отклик на открытое опубликованное объявление без скрытого проекта."""
    post = get_object_or_404(
        TeamPost.objects.filter(TeamPost.visible_q()),
        pk=pk,
    )
    if post.author == request.user:
        messages.error(request, "Нельзя откликнуться на своё объявление.")
    elif not post.is_open:
        messages.error(request, "Набор в команду уже закрыт.")
    elif post.responses.filter(author=request.user).exists():
        messages.error(request, "Вы уже откликались на это объявление.")
    elif too_many(
        Response.objects.filter(author=request.user),
        limit=5,
        minutes=10,
    ):
        messages.error(
            request,
            "Вы отправляете отклики слишком часто. Подождите немного.",
        )
    else:
        form = ResponseForm(request.POST)
        if form.is_valid():
            response, created = Response.objects.get_or_create(
                post=post,
                author=request.user,
                defaults={"message": form.cleaned_data["message"]},
            )
            if created:
                notify(
                    post.author,
                    f"Новый отклик на объявление «{post.title}»",
                    post.get_absolute_url() + "#responses",
                    actor=request.user,
                )
                messages.success(
                    request,
                    "Отклик отправлен. Автор увидит его в своём объявлении.",
                )
            else:
                messages.error(request, "Вы уже откликались на это объявление.")
        else:
            first_err = next(
                iter(form.errors.get("message", [])),
                "Напишите сообщение (не длиннее 500 символов).",
            )
            messages.error(request, first_err)
    return redirect(post)


@moderator_required
def moderation_queue(request):
    """Очередь объявлений на модерацию, старые объявления первыми."""
    qs = (
        TeamPost.objects.filter(status=TeamPost.Status.PENDING)
        .select_related("author")
        .order_by("created_at")
    )
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "team_board/moderation_queue.html",
        {"posts": page_obj.object_list, "page_obj": page_obj},
    )


@moderator_required
def moderate_post(request, pk):
    """Опубликовать объявление или отклонить с причиной."""
    post = get_object_or_404(TeamPost, pk=pk)
    if post.author == request.user:
        raise PermissionDenied
    form = ModerationForm(request.POST or None, initial={"comment": post.moderator_comment})

    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action")
        comment = form.cleaned_data["comment"].strip()

        if action == "approve":
            post.status = TeamPost.Status.APPROVED
        elif action == "reject" and comment:
            post.status = TeamPost.Status.REJECTED
        else:
            form.add_error(
                "comment",
                "Чтобы отклонить объявление, напишите причину.",
            )
            return render(
                request,
                "team_board/moderate.html",
                {"form": form, "post": post},
            )

        post.moderator_comment = comment
        post.moderated_at = timezone.now()
        post.save()
        AuditLog.objects.create(
            actor=request.user,
            action=f"team_post_{post.status}",
            target=post.title[:100],
        )
        if post.status == TeamPost.Status.APPROVED:
            notify(
                post.author,
                f"Ваше объявление «{post.title}» опубликовано.",
                post.get_absolute_url(),
            )
        else:
            notify(
                post.author,
                f"Объявление «{post.title}» отклонено: {comment}",
                reverse("team_board:my"),
            )
        messages.success(
            request,
            f"Объявление «{post.title}»: {post.get_status_display()}.",
        )
        return redirect("team_board:moderation")

    return render(
        request,
        "team_board/moderate.html",
        {"form": form, "post": post},
    )
