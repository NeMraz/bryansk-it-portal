import os
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Profile, Skill, UserSkill
from accounts.skills_catalog import TAG_SKILL_ALIASES
from core.decorators import moderator_required
from core.images import delete_stored_file
from core.roles import MENTOR_GROUP
from events.models import Event
from portfolio.models import Project, ProjectMember, ProjectUpdate, Tag
from team_board.models import TeamPost

from .forms import ReportForm
from .models import Report
from .models import AuditLog
from .reports import chat_context, describe, find_reportable, get_target
from .search import KIND_LABELS, search_page
from .throttle import too_many


def build_skill_graph():
    """Собирает граф связей: категория -> навык -> одобренные проекты -> участники/наставники."""
    skills = list(Skill.objects.all())
    user_skills = list(
        UserSkill.objects.filter(user__is_active=True)
        .select_related("user", "skill")
        .order_by("user__username")
    )
    mentor_ids = set(
        get_user_model()
        .objects.filter(groups__name=MENTOR_GROUP)
        .values_list("id", flat=True)
    )

    approved_projects = list(
        Project.objects.filter(status=Project.Status.APPROVED)
        .select_related("author")
        .prefetch_related("tags")
        .order_by("-created_at")
    )
    accepted_members = list(
        ProjectMember.objects.filter(
            status=ProjectMember.Status.ACCEPTED,
            project__status=Project.Status.APPROVED,
        ).values_list("project_id", "user_id")
    )
    project_user_ids = {p.pk: {p.author_id} for p in approved_projects}
    for proj_id, uid in accepted_members:
        project_user_ids.setdefault(proj_id, set()).add(uid)

    users_by_skill = {}
    skills_by_user = {}
    for us in user_skills:
        users_by_skill.setdefault(us.skill_id, []).append({
            "id": us.user_id,
            "username": us.user.username,
            "url": reverse("accounts:profile", args=[us.user_id]),
            "level": us.level,
            "level_label": us.get_level_display(),
            "is_mentor": us.user_id in mentor_ids,
        })
        skills_by_user.setdefault(us.user_id, set()).add(us.skill_id)

    categories = [
        {"id": code, "label": label} for code, label in Skill.Category.choices
    ]
    skill_nodes = []
    for skill in skills:
        skill_lower = skill.name.lower()
        matched_projects = []
        for proj in approved_projects:
            tag_names = {t.name.lower() for t in proj.tags.all()}
            tag_match = skill_lower in tag_names or any(
                skill_lower in TAG_SKILL_ALIASES.get(tn, set()) for tn in tag_names
            )
            member_match = any(
                skill.pk in skills_by_user.get(uid, set())
                for uid in project_user_ids.get(proj.pk, set())
            )
            if tag_match or member_match:
                matched_projects.append({
                    "id": proj.pk,
                    "title": proj.title,
                    "url": proj.get_absolute_url(),
                    "stage": proj.stage,
                    "stage_label": proj.get_stage_display(),
                })

        skill_nodes.append({
            "id": skill.pk,
            "name": skill.name,
            "category": skill.category,
            "category_label": skill.get_category_display(),
            "projects": matched_projects[:6],
            "users": users_by_skill.get(skill.pk, [])[:8],
        })

    return {"categories": categories, "skills": skill_nodes}


def home(request):
    """Главная страница: свежее из всех разделов сайта, теги и граф навыков."""
    User = get_user_model()

    projects = (
        Project.objects.filter(status=Project.Status.APPROVED)
        .select_related("author")
        .prefetch_related("tags")
        .annotate(votes_count=Count("votes", distinct=True))
        .order_by("-created_at")[:6]
    )

    events = (
        Event.objects.filter(is_published=True, starts_at__gte=timezone.now())
        .order_by("starts_at")[:4]
    )

    open_posts = TeamPost.objects.filter(
        status=TeamPost.Status.APPROVED,
        is_open=True,
    )
    posts = open_posts.select_related("author")[:4]

    tags = (
        Tag.objects.annotate(
            projects_count=Count(
                "projects",
                filter=Q(projects__status=Project.Status.APPROVED),
                distinct=True,
            )
        )
        .filter(projects_count__gt=0)
        .order_by("-projects_count", "name")[:8]
    )

    skills_by_cat = {}
    for skill in Skill.objects.all():
        skills_by_cat.setdefault(skill.get_category_display(), []).append(skill.name)
    skill_groups = [
        {"category": category, "items": names, "total": len(names)}
        for category, names in skills_by_cat.items()
    ]

    stats = {
        "projects": Project.objects.filter(status=Project.Status.APPROVED).count(),
        "users": User.objects.count(),
        "open_posts": open_posts.count(),
        "skills": Skill.objects.count(),
    }

    return render(
        request,
        "core/home.html",
        {
            "projects": projects,
            "events": events,
            "posts": posts,
            "tags": tags,
            "skill_groups": skill_groups,
            "skill_graph": build_skill_graph(),
            "stats": stats,
        },
    )


def about(request):
    User = get_user_model()
    stats = {
        "projects": Project.objects.filter(status=Project.Status.APPROVED).count(),
        "users": User.objects.filter(is_active=True).count(),
        "teams": TeamPost.objects.filter(
            status=TeamPost.Status.APPROVED, is_open=True
        ).count(),
        "skills": Skill.objects.count(),
        "events": Event.objects.filter(is_published=True).count(),
    }
    return render(
        request,
        "core/about.html",
        {"title": "О проекте", "stats": stats},
    )


def privacy(request):
    return render(
        request,
        "core/privacy.html",
        {
            "title": "Политика обработки персональных данных",
            "operator_name": settings.OPERATOR_NAME,
            "operator_address": settings.OPERATOR_ADDRESS,
            "operator_email": settings.OPERATOR_EMAIL or settings.DEFAULT_FROM_EMAIL,
            "policy_version": settings.PRIVACY_POLICY_VERSION,
        },
    )


def schools_atlas(request):
    """Атлас школ и образовательных площадок Брянской области с рейтингом активности."""
    city_filter = request.GET.get("city", "").strip()[:80]
    q = request.GET.get("q", "").strip()[:80]

    profiles = (
        Profile.objects.select_related("user")
        .filter(user__is_active=True, show_school_city=True)
        .exclude(school="")
    )

    User = get_user_model()
    mentor_ids = set(
        User.objects.filter(groups__name=MENTOR_GROUP).values_list("id", flat=True)
    )

    schools_map = {}
    user_to_school = {}
    all_cities = set()

    for prof in profiles:
        display_name = " ".join(prof.school.split())
        if not display_name:
            continue
        key = display_name.lower()
        city_name = " ".join(prof.city.split())
        if city_name:
            all_cities.add(city_name)

        bucket = schools_map.get(key)
        if bucket is None:
            bucket = {
                "name": display_name,
                "user_ids": [],
                "cities": set(),
                "mentors": 0,
                "skill_counts": {},
                "projects": [],
                "votes": 0,
                "devlogs": 0,
            }
            schools_map[key] = bucket

        bucket["user_ids"].append(prof.user_id)
        if city_name:
            bucket["cities"].add(city_name)
        if prof.user_id in mentor_ids:
            bucket["mentors"] += 1
        user_to_school[prof.user_id] = bucket

    all_user_ids = list(user_to_school.keys())
    if all_user_ids:
        for us in UserSkill.objects.filter(user_id__in=all_user_ids).select_related("skill"):
            bucket = user_to_school.get(us.user_id)
            if bucket is not None:
                sc = bucket["skill_counts"]
                sc[us.skill.name] = sc.get(us.skill.name, 0) + 1

        approved_projects = (
            Project.objects.filter(
                status=Project.Status.APPROVED,
                author_id__in=all_user_ids,
            )
            .annotate(
                votes_count=Count("votes", distinct=True),
                updates_count=Count("updates", distinct=True),
            )
            .order_by("-votes_count", "-created_at")
        )
        for proj in approved_projects:
            bucket = user_to_school.get(proj.author_id)
            if bucket is not None:
                bucket["projects"].append(proj)
                bucket["votes"] += proj.votes_count
                bucket["devlogs"] += proj.updates_count

    centers = []
    visible_cities = set()
    q_low = q.lower()
    city_low = city_filter.lower()
    for bucket in schools_map.values():
        participants = len(bucket["user_ids"])
        # Защита от косвенной идентификации ребёнка в малочисленных школах (k-анонимность)
        if participants < 2:
            continue
        cities_sorted = sorted(bucket["cities"])
        visible_cities.update(cities_sorted)
        if city_low and all(c.lower() != city_low for c in cities_sorted):
            continue
        top_skills = [
            name
            for name, _ in sorted(
                bucket["skill_counts"].items(),
                key=lambda item: (-item[1], item[0].lower()),
            )[:5]
        ]
        if q_low:
            haystack = " ".join(
                [bucket["name"], *cities_sorted, *top_skills]
            ).lower()
            if q_low not in haystack:
                continue

        projects_count = len(bucket["projects"])
        score = (
            projects_count * 10
            + participants * 4
            + bucket["votes"] * 2
            + bucket["devlogs"] * 3
            + bucket["mentors"] * 5
        )
        centers.append({
            "name": bucket["name"],
            "cities": cities_sorted,
            "city_label": ", ".join(cities_sorted) if cities_sorted else "Брянская обл.",
            "participants": participants,
            "mentors": bucket["mentors"],
            "projects_count": projects_count,
            "top_projects": bucket["projects"][:3],
            "votes": bucket["votes"],
            "devlogs": bucket["devlogs"],
            "top_skills": top_skills,
            "score": score,
        })

    centers.sort(
        key=lambda item: (-item["score"], -item["projects_count"], -item["participants"], item["name"].lower())
    )
    for idx, center in enumerate(centers, start=1):
        center["rank"] = idx

    max_score = max((c["score"] for c in centers), default=1) or 1
    top_chart = [
        {
            "rank": c["rank"],
            "name": c["name"],
            "city_label": c["city_label"],
            "score": c["score"],
            "percent": max(8, round(c["score"] / max_score * 100)),
            "projects_count": c["projects_count"],
            "participants": c["participants"],
        }
        for c in centers[:8]
    ]

    summary = {
        "centers": len(centers),
        "participants": sum(c["participants"] for c in centers),
        "projects": sum(c["projects_count"] for c in centers),
        "cities": len(visible_cities),
    }

    return render(
        request,
        "core/schools.html",
        {
            "centers": centers,
            "top_chart": top_chart,
            "cities": sorted(visible_cities),
            "city_filter": city_filter,
            "q": q,
            "summary": summary,
        },
    )


def search(request):
    """Единый быстрый поиск (FTS5) по всему порталу с пагинацией."""
    q = request.GET.get("q", "").strip()[:100]
    kind = request.GET.get("kind", "")
    allow_users = request.user.is_authenticated
    if kind not in KIND_LABELS or (kind == "user" and not allow_users):
        kind = ""

    page_obj = (
        search_page(q, kind=kind, page_number=request.GET.get("page"), per_page=20, allow_users=allow_users)
        if q
        else None
    )
    results = list(page_obj.object_list) if page_obj is not None else []
    search_params = {}
    if q:
        search_params["q"] = q
    if kind:
        search_params["kind"] = kind

    kind_choices = [
        ("", "Всё"),
        ("project", "Проекты"),
        ("team_post", "Команды"),
        ("event", "События"),
    ]
    if allow_users:
        kind_choices.append(("user", "Участники"))
    kind_choices.append(("skill", "Навыки"))
    return render(
        request,
        "core/search.html",
        {
            "q": q,
            "kind": kind,
            "kind_choices": kind_choices,
            "results": results,
            "page_obj": page_obj,
            "filter_query": urlencode(search_params),
        },
    )


@login_required
def notification_list(request):
    """Показывает уведомления с пагинацией и отмечает прочитанными только текущую страницу."""
    qs = request.user.notifications.all()
    total_unread = qs.filter(is_read=False).count()
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))
    items = list(page_obj.object_list)
    page_unread_ids = [item.pk for item in items if not item.is_read]
    for item in items:
        item.just_read = not item.is_read
    if page_unread_ids:
        request.user.notifications.filter(pk__in=page_unread_ids).update(is_read=True)
    remaining_unread = max(0, total_unread - len(page_unread_ids))
    return render(
        request,
        "core/notifications.html",
        {
            "items": items,
            "page_obj": page_obj,
            "unread_on_visit": len(page_unread_ids),
            "remaining_unread": remaining_unread,
        },
    )


@login_required
@require_POST
def notification_mark_all_read(request):
    """Отмечает прочитанными все уведомления текущего пользователя."""
    updated = request.user.notifications.filter(is_read=False).update(is_read=True)
    if updated:
        messages.success(request, "Все уведомления отмечены прочитанными.")
    return redirect("notifications")


@login_required
@require_POST
def notification_clear(request):
    """Удаляет только уведомления текущего пользователя."""
    request.user.notifications.all().delete()
    return redirect("notifications")


@login_required
def report_create(request, kind, pk):
    """Создаёт жалобу на опубликованный материал."""
    target = find_reportable(kind, pk, request.user)
    author, preview, url = describe(kind, target)

    if author == request.user:
        messages.error(request, "Нельзя пожаловаться на свой материал.")
        return redirect(url)

    if Report.objects.filter(
        reporter=request.user, kind=kind, object_id=pk, status=Report.Status.NEW
    ).exists():
        messages.info(
            request,
            "Вы уже отправляли жалобу на этот материал. Модераторы её рассмотрят.",
        )
        return redirect(url)

    if request.method == "POST":
        if too_many(
            Report.objects.filter(reporter=request.user),
            limit=5,
            minutes=10,
        ):
            messages.error(
                request,
                "Вы отправили слишком много жалоб подряд. Подождите немного.",
            )
            return redirect(url)

        form = ReportForm(request.POST)
        if form.is_valid():
            report, created = Report.objects.get_or_create(
                reporter=request.user,
                kind=kind,
                object_id=pk,
                status=Report.Status.NEW,
                defaults={
                    "reason": form.cleaned_data["reason"],
                    "details": form.cleaned_data["details"],
                },
            )
            if created:
                messages.success(request, "Спасибо! Жалоба отправлена модераторам.")
            else:
                messages.info(
                    request,
                    "Вы уже отправляли жалобу на этот материал. Модераторы её рассмотрят.",
                )
            return redirect(url)
    else:
        form = ReportForm()

    return render(
        request,
        "core/report_form.html",
        {"form": form, "preview": preview, "url": url},
    )


@moderator_required
def report_queue(request):
    """Показывает модераторам очередь новых жалоб с пагинацией."""
    reports_qs = (
        Report.objects.filter(status=Report.Status.NEW)
        .select_related("reporter")
        .order_by("created_at")
    )
    page_obj = Paginator(reports_qs, 20).get_page(request.GET.get("page"))
    items = []
    for report in page_obj.object_list:
        target = get_target(report)
        item = {'report': report, 'target': target, 'deletable': report.kind in DELETABLE_KINDS}
        if target is not None:
            author, preview, url = describe(report.kind, target)
            item.update(author=author, preview=preview, url=url)
            if report.kind == 'chat_message':
                item['context'] = chat_context(target)
        items.append(item)
    return render(
        request,
        "core/report_queue.html",
        {"items": items, "page_obj": page_obj},
    )


@moderator_required
@require_POST
def report_handle(request, pk):
    """Закрывает жалобу или удаляет нарушающий материал (с запретом самомодерации и аудитом)."""
    report = get_object_or_404(Report, pk=pk, status=Report.Status.NEW)
    target = get_target(report)
    if target is not None:
        target_author, _, _ = describe(report.kind, target)
        if target_author == request.user:
            raise PermissionDenied

    action = request.POST.get("action")
    now = timezone.now()

    if action == 'delete' and report.kind in DELETABLE_KINDS:
        if target is not None:
            if report.kind == 'chat_message':
                target.soft_delete(request.user)
                AuditLog.objects.create(
                    actor=request.user, action='chat_message_removed', target=target.author.username
                )
            elif report.kind == 'profile':
                if target.avatar:
                    delete_stored_file(target.avatar.storage, target.avatar.name)
                target.school = ""
                target.city = ""
                target.interests = ""
                target.about = ""
                target.avatar = ""
                target.show_school_city = False
                target.show_bio = False
                target.save()
                AuditLog.objects.create(
                    actor=request.user, action='profile_cleared', target=target.user.username
                )
            else:
                target_author, _, _ = describe(report.kind, target)
                target.delete()
                AuditLog.objects.create(
                    actor=request.user,
                    action=f'report_deleted_{report.kind}',
                    target=target_author.username,
                )
        Report.objects.filter(
            kind=report.kind,
            object_id=report.object_id,
            status=Report.Status.NEW,
        ).update(
            status=Report.Status.RESOLVED,
            handled_by=request.user,
            handled_at=now,
        )
        messages.success(
            request,
            "Материал удалён, жалобы закрыты." if target is not None else "Материал уже был удалён, жалобы закрыты.",
        )
    elif action in ("resolve", "dismiss"):
        report.status = (
            Report.Status.RESOLVED
            if action == "resolve"
            else Report.Status.DISMISSED
        )
        report.handled_by = request.user
        report.handled_at = now
        report.save(update_fields=["status", "handled_by", "handled_at"])
        AuditLog.objects.create(
            actor=request.user,
            action=f"report_{report.status}",
            target=f"{report.kind}:{report.object_id}",
        )
        messages.success(request, "Жалоба закрыта.")
    else:
        return HttpResponseBadRequest("Неизвестное действие")

    return redirect("core:reports")


def robots_txt(request):
    """Запрещает индексацию демо-сайта, пока её явно не включили."""
    if os.environ.get("DJANGO_ALLOW_INDEXING") == "1":
        lines = [
            "User-agent: *",
            "Disallow: /accounts/",
            "Disallow: /complaints/",
            "Disallow: /notifications/",
            "Disallow: /projects/my/",
            "Disallow: /projects/favorites/",
            "Disallow: /projects/moderation/",
            "Disallow: /team/my/",
            "Disallow: /team/moderation/",
        ]
    else:
        lines = ["User-agent: *", "Disallow: /"]
    return HttpResponse(
        "\n".join(lines) + "\n",
        content_type="text/plain; charset=utf-8",
    )


# Материалы, которые модератор может удалить или очистить прямо из очереди жалоб
DELETABLE_KINDS = ('comment', 'response', 'portfolio_item', 'profile_comment', 'team_application', 'chat_message', 'profile')