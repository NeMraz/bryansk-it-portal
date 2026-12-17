from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import Truncator
from django.views.decorators.http import require_POST

from accounts.models import Skill, UserSkill
from accounts.skills_catalog import TAG_SKILL_ALIASES
from core.decorators import moderator_required
from core.editing import EDIT_WINDOW_MINUTES, can_edit, mark_editable
from core.images import delete_stored_file
from core.models import AuditLog
from core.notifications import notify
from core.roles import MENTOR_GROUP, MODERATE, is_mentor
from core.search import search_ids
from core.throttle import too_many
from core.validators import has_personal_contacts

from .forms import CommentForm, MentorReviewForm, ModerationForm, ProjectForm, ProjectUpdateForm
from .models import (
    Comment,
    Favorite,
    MentorReview,
    Project,
    ProjectMember,
    ProjectUpdate,
    Tag,
    Vote,
)
from .team import (
    MAX_TEAM_SIZE,
    accept_member,
    apply_to_team,
    decline_invitation,
    is_team_member,
    reject_application,
    remove_member,
    send_invitation,
    team_context,
)

User = get_user_model()




def _build_star_system(project_rows):
    """Формирует данные для интерактивной звёздной системы проектов."""
    tag_counts = {}
    stars = []
    for proj in project_rows:
        proj_tags = [{"id": t.pk, "name": t.name} for t in proj.tags.all()]
        for t in proj_tags:
            entry = tag_counts.setdefault(
                t["id"], {"id": t["id"], "name": t["name"], "count": 0}
            )
            entry["count"] += 1
        author_url = reverse("accounts:profile", args=[proj.author_id])
        mentor_name = proj.mentor.username if proj.mentor_id else ""
        meta_rows = [
            {"label": "Автор:", "value": proj.author.username, "url": author_url, "suffix": f"· {proj.created_at:%d.%m.%Y}"},
        ]
        if mentor_name:
            meta_rows.append({
                "label": "Наставник:",
                "value": mentor_name,
                "url": reverse("accounts:profile", args=[proj.mentor_id]),
            })
        stars.append({
            "id": proj.pk,
            "title": proj.title,
            "url": proj.get_absolute_url(),
            "orbit": proj.stage,
            "orbit_label": proj.get_stage_display(),
            "badge_class": f"stage-{proj.stage}",
            "highlight_pill": "С наставником" if mentor_name else "",
            "mentor": mentor_name,
            "ring": bool(mentor_name),
            "moons": proj.team_size,
            "weight": proj.votes_count + proj.team_size,
            "tooltip": f"{proj.title} · {proj.get_stage_display()} (★ {proj.votes_count})",
            "tags": proj_tags,
            "description": Truncator(proj.description).chars(160),
            "image_url": proj.image.url if proj.image else "",
            "stats": [
                {"label": "Голосов", "value": proj.votes_count},
                {"label": "Комментов", "value": proj.comments_count},
                {"label": "Команда", "value": proj.team_size + 1},
            ],
            "meta_rows": meta_rows,
            "cta_label": "Открыть проект →",
        })
    constellations = sorted(
        tag_counts.values(),
        key=lambda item: (-item["count"], item["name"].lower()),
    )[:12]
    return {
        "mode": "planetary",
        "core_label": "IT-БРЯНСК",
        "ring_label": "Ореол · с наставником",
        "moon_label": "Спутники · команда",
        "orbits": [
            {
                "id": Project.Stage.IDEA,
                "label": "Идея",
                "roman": "I",
                "tone": "violet",
                "color": "#a78bfa",
                "glow": "rgba(167, 139, 250, 0.45)",
                "factor": 0.29,
                "speed": 0.065,
            },
            {
                "id": Project.Stage.IN_PROGRESS,
                "label": "В разработке",
                "roman": "II",
                "tone": "mint",
                "color": "#2ee6a6",
                "glow": "rgba(46, 230, 166, 0.48)",
                "factor": 0.56,
                "speed": 0.042,
            },
            {
                "id": Project.Stage.DONE,
                "label": "Готов",
                "roman": "III",
                "tone": "gold",
                "color": "#ffd858",
                "glow": "rgba(255, 216, 88, 0.50)",
                "factor": 0.84,
                "speed": 0.025,
            },
        ],
        "stars": stars,
        "constellations": constellations,
    }


def project_list(request):
    """Список опубликованных проектов с поиском, тегами, этапом и сортировкой."""
    q = request.GET.get("q", "").strip()[:100]
    tag_param = request.GET.get("tag", "")
    selected_tag = (
        int(tag_param)
        if tag_param.isdecimal() and len(tag_param) < 10
        else None
    )

    stage = request.GET.get("stage", "")
    if stage not in Project.Stage.values:
        stage = ""

    sort = request.GET.get("sort", "new")
    if sort != "popular":
        sort = "new"

    projects = Project.objects.filter(status=Project.Status.APPROVED)
    if selected_tag:
        projects = projects.filter(tags__id=selected_tag)
    if stage:
        projects = projects.filter(stage=stage)

    if q:
        matched_ids = search_ids("project", q)
        projects = projects.filter(pk__in=matched_ids)

    projects = (
        projects.select_related("author", "mentor")
        .prefetch_related("tags")
        .annotate(
            comments_count=Count("comments", distinct=True),
            votes_count=Count("votes", distinct=True),
            team_size=Count(
                "members",
                filter=Q(members__status=ProjectMember.Status.ACCEPTED),
                distinct=True,
            ),
        )
    )

    if sort == "popular":
        projects = projects.order_by("-votes_count", "-created_at")
    else:
        projects = projects.order_by("-created_at")

    star_system_data = _build_star_system(list(projects[:48]))

    paginator = Paginator(projects, 9)
    page_obj = paginator.get_page(request.GET.get("page"))
    tags = Tag.objects.filter(projects__status=Project.Status.APPROVED).distinct()
    base_params = {}
    if q:
        base_params["q"] = q
    if selected_tag:
        base_params["tag"] = selected_tag
    if stage:
        base_params["stage"] = stage
    return render(
        request,
        "portfolio/project_list.html",
        {
            "page_obj": page_obj,
            "sort": sort,
            "q": q,
            "selected_tag": selected_tag,
            "stage": stage,
            "stages": Project.Stage.choices,
            "tags": tags,
            "filter_no_sort_query": urlencode(base_params),
            "filter_query": urlencode({**base_params, "sort": sort}),
            "star_system_data": star_system_data,
        },
    )


def project_detail(request, pk):
    """Страница проекта. Неопубликованные видят только автор и модераторы."""
    project = get_object_or_404(Project, pk=pk)
    if project.status != Project.Status.APPROVED:
        can_see = request.user == project.author or request.user.has_perm(MODERATE)
        if not can_see:
            raise Http404

    user_voted = (
        request.user.is_authenticated
        and project.votes.filter(user=request.user).exists()
    )
    is_favorite = (
        request.user.is_authenticated
        and project.favorited_by.filter(user=request.user).exists()
    )
    can_post_devlog = (
        project.status == Project.Status.APPROVED
        and request.user.is_authenticated
        and (request.user == project.author or is_team_member(project, request.user))
    )
    mentor_reviews = list(project.mentor_reviews.select_related("author"))
    can_mentor_review = (
        project.status == Project.Status.APPROVED
        and is_mentor(request.user)
        and request.user != project.author
    )
    my_mentor_review = (
        next((r for r in mentor_reviews if r.author_id == request.user.id), None)
        if can_mentor_review
        else None
    )
    comments_page = Paginator(project.comments.select_related("author"), 20).get_page(
        request.GET.get("cpage")
    )
    updates_page = Paginator(project.updates.select_related("author"), 10).get_page(
        request.GET.get("dpage")
    )
    return render(
        request,
        "portfolio/project_detail.html",
        {
            "project": project,
            **team_context(request, project),
            "comments": mark_editable(list(comments_page.object_list), request.user),
            "comments_page": comments_page,
            "comment_form": CommentForm(),
            "updates": updates_page.object_list,
            "updates_page": updates_page,
            "devlog_form": ProjectUpdateForm(),
            "can_post_devlog": can_post_devlog,
            "mentor_reviews": mentor_reviews,
            "can_mentor_review": can_mentor_review,
            "my_mentor_review": my_mentor_review,
            "mentor_review_form": MentorReviewForm(instance=my_mentor_review),
            "votes_count": project.votes.count(),
            "user_voted": user_voted,
            "is_favorite": is_favorite,
            "stage_choices": Project.Stage.choices,
        },
    )


@login_required
@require_POST
def comment_create(request, pk):
    """Добавление комментария к опубликованному проекту."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    url = project.get_absolute_url() + "#comments"
    if too_many(
        Comment.objects.filter(author=request.user),
        limit=5,
        minutes=1,
    ):
        messages.error(request, "Вы пишете слишком часто. Подождите минуту.")
        return redirect(url)

    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.project = project
        comment.author = request.user
        comment.save()
        notify(
            project.author,
            f"Новый комментарий к проекту «{project.title}»",
            url,
            actor=request.user,
        )
    else:
        messages.error(request, "Комментарий пустой или длиннее 1000 символов.")
    return redirect(url)


@login_required
@require_POST
def comment_delete(request, pk):
    """Удаление комментария: автор комментария или модератор."""
    comment = get_object_or_404(Comment, pk=pk)
    if comment.author != request.user and not request.user.has_perm(MODERATE):
        raise PermissionDenied
    project = comment.project
    comment.delete()
    return redirect(project.get_absolute_url() + "#comments")


@login_required
@require_POST
def vote_toggle(request, pk):
    """Поставить или снять голос за проект."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if (
        project.author == request.user
        or project.mentor_id == request.user.id
        or is_team_member(project, request.user)
    ):
        messages.error(request, 'Нельзя голосовать за проект своей команды.')
        return redirect(project)

    vote, created = Vote.objects.get_or_create(project=project, user=request.user)
    if not created:
        vote.delete()
    return redirect(project)


@login_required
def my_projects(request):
    """Мои проекты со статусами модерации."""
    qs = Project.objects.filter(author=request.user).order_by("-created_at")
    page_obj = Paginator(qs, 12).get_page(request.GET.get("page"))
    return render(
        request,
        "portfolio/my_projects.html",
        {
            "projects": page_obj.object_list,
            "page_obj": page_obj,
            "stage_choices": Project.Stage.choices,
        },
    )


@login_required
def project_create(request):
    """Добавление проекта. Сразу уходит на модерацию."""
    if request.method == "POST":
        if too_many(
            Project.objects.filter(author=request.user),
            limit=5,
            minutes=60,
        ):
            messages.error(
                request,
                "Вы добавили слишком много проектов за последний час. Попробуйте позже.",
            )
            return redirect("portfolio:my")

        form = ProjectForm(request.POST, request.FILES)
        if form.is_valid():
            project = form.save(commit=False)
            project.author = request.user
            project.save()
            form.save_m2m()
            messages.success(
                request,
                "Проект отправлен на модерацию. После проверки он появится на сайте.",
            )
            return redirect("portfolio:my")
    else:
        form = ProjectForm()
    return render(request, "portfolio/project_form.html", {"form": form, "title": "Новый проект"})


@login_required
def project_edit(request, pk):
    """Редактирование проекта (только автор). После правки — снова на модерацию."""
    project = get_object_or_404(Project, pk=pk)
    if project.author != request.user:
        raise PermissionDenied

    if request.method == "POST":
        old_image_name = project.image.name if project.image else ""
        old_storage = project.image.storage if project.image else None
        form = ProjectForm(request.POST, request.FILES, instance=project)
        if form.is_valid():
            updated_project = form.save(commit=False)
            updated_project.status = Project.Status.PENDING
            updated_project.moderator_comment = ""
            updated_project.moderated_at = None
            updated_project.save()
            form.save_m2m()
            new_image_name = updated_project.image.name if updated_project.image else ""
            if old_image_name and old_image_name != new_image_name:
                delete_stored_file(old_storage, old_image_name)
            messages.success(
                request,
                "Изменения сохранены. Проект отправлен на повторную модерацию.",
            )
            return redirect("portfolio:my")
    else:
        form = ProjectForm(instance=project)
    return render(request, "portfolio/project_form.html", {"form": form, "title": "Редактирование проекта"})


@login_required
def project_delete(request, pk):
    """Удаление проекта. Только автор, с подтверждением."""
    project = get_object_or_404(Project, pk=pk)
    if project.author != request.user:
        raise PermissionDenied

    if request.method == "POST":
        project.delete()
        return redirect("portfolio:my")
    return render(request, "portfolio/project_confirm_delete.html", {"project": project})


@login_required
@require_POST
def project_change_stage(request, pk):
    """Быстрая смена этапа проекта без повторной отправки на модерацию."""
    project = get_object_or_404(Project, pk=pk)
    if project.author != request.user:
        raise PermissionDenied

    stage = request.POST.get("stage", "")
    if stage not in Project.Stage.values:
        return HttpResponseBadRequest("Неизвестный этап")

    if project.stage != stage:
        project.stage = stage
        project.save(update_fields=["stage", "updated_at"])
        messages.success(request, f"Этап проекта изменён на «{project.get_stage_display()}».")

    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect(project)


@login_required
@require_POST
def favorite_toggle(request, pk):
    """Добавляет опубликованный проект в избранное или убирает его."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        project=project,
    )
    if not created:
        favorite.delete()
    return redirect(project)


@login_required
def favorites_list(request):
    """Показывает избранные опубликованные проекты текущего пользователя."""
    qs = (
        Project.objects.filter(
            favorited_by__user=request.user,
            status=Project.Status.APPROVED,
        )
        .select_related("author")
        .prefetch_related("tags")
        .annotate(votes_count=Count("votes", distinct=True))
        .order_by("-created_at")
    )
    page_obj = Paginator(qs, 12).get_page(request.GET.get("page"))
    return render(
        request,
        "portfolio/favorites.html",
        {"projects": page_obj.object_list, "page_obj": page_obj},
    )


@moderator_required
def moderation_queue(request):
    """Очередь проектов на проверку. Самые старые — первыми."""
    qs = (
        Project.objects.filter(status=Project.Status.PENDING)
        .select_related("author")
        .order_by("created_at")
    )
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "portfolio/moderation_queue.html",
        {"projects": page_obj.object_list, "page_obj": page_obj},
    )


@moderator_required
def moderate_project(request, pk):
    """Проверка проекта модератором с единой валидацией и журналом аудита."""
    project = get_object_or_404(Project, pk=pk)
    if project.author == request.user:
        raise PermissionDenied

    form = ModerationForm(request.POST or None, initial={"comment": project.moderator_comment})
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action")
        comment = form.cleaned_data["comment"].strip()
        if action == "approve":
            project.status = Project.Status.APPROVED
        elif action == "reject" and comment:
            project.status = Project.Status.REJECTED
        else:
            form.add_error("comment", "Комментарий обязателен для отклонения проекта.")
            return render(request, "portfolio/moderate.html", {"project": project, "form": form})

        project.moderator_comment = comment
        project.moderated_at = timezone.now()
        project.save()
        AuditLog.objects.create(
            actor=request.user,
            action=f"project_{project.status}",
            target=project.title[:100],
        )
        if project.status == Project.Status.APPROVED:
            notify(
                project.author,
                f"Ваш проект «{project.title}» опубликован.",
                project.get_absolute_url(),
            )
            messages.success(request, "Проект опубликован.")
        else:
            notify(
                project.author,
                f"Проект «{project.title}» отклонён: {comment}",
                reverse("portfolio:my"),
            )
            messages.success(request, "Проект отклонён и отправлен автору.")
        return redirect("portfolio:moderation")

    return render(request, "portfolio/moderate.html", {"project": project, "form": form})


@login_required
def comment_edit(request, pk):
    """Автор исправляет свой комментарий к проекту в течение 15 минут."""
    comment = get_object_or_404(
        Comment.objects.select_related('project'),
        pk=pk, project__status=Project.Status.APPROVED,
    )
    url = comment.project.get_absolute_url() + '#comments'
    if comment.author != request.user:
        raise PermissionDenied
    if not can_edit(comment, request.user):
        messages.error(
            request,
            f'Комментарий можно изменить в течение {EDIT_WINDOW_MINUTES} минут после публикации.'
        )
        return redirect(url)

    form = CommentForm(request.POST or None, instance=comment)
    if request.method == 'POST' and form.is_valid():
        comment = form.save(commit=False)
        comment.edited_at = timezone.now()
        comment.save()
        return redirect(url)
    return render(request, 'core/edit_text.html', {
        'title': 'Изменить комментарий',
        'form': form,
        'cancel_url': url,
    })

def _recommended_candidates(project, excluded_ids, limit=8):
    """Подбирает участников со стеком, совпадающим с тегами проекта или навыками объявлений."""
    target_skill_ids = set(
        Skill.objects.filter(team_posts__project=project).values_list("id", flat=True)
    )
    tag_names = {t.name.lower() for t in project.tags.all()}
    if tag_names:
        alias_names = set(tag_names)
        for tn in tag_names:
            alias_names.update(TAG_SKILL_ALIASES.get(tn, set()))
        for skill in Skill.objects.all():
            if skill.name.lower() in alias_names:
                target_skill_ids.add(skill.id)

    if not target_skill_ids:
        return []

    matches = {}
    user_skills = (
        UserSkill.objects.filter(skill_id__in=target_skill_ids, user__is_active=True)
        .exclude(user_id__in=excluded_ids)
        .select_related("user", "skill")
        .order_by("user__username", "skill__name")
    )
    for us in user_skills:
        entry = matches.setdefault(
            us.user_id, {"user": us.user, "skills": [], "advanced": 0}
        )
        entry["skills"].append(us)
        if us.level == UserSkill.Level.ADVANCED:
            entry["advanced"] += 1

    ranked = sorted(
        matches.values(),
        key=lambda item: (-len(item["skills"]), -item["advanced"], item["user"].username.lower()),
    )
    return ranked[:limit]


@login_required
def team_manage(request, pk):
    """Управление командой (только автор): заявки, приглашения, участники."""
    project = get_object_or_404(Project, pk=pk)
    if project.author != request.user:
        raise PermissionDenied

    members = list(
        project.members.select_related('user').prefetch_related('user__skills__skill')
    )
    accepted = [m for m in members if m.status == ProjectMember.Status.ACCEPTED]
    excluded_ids = {project.author_id} | {m.user_id for m in members}
    if project.mentor_id:
        excluded_ids.add(project.mentor_id)
    recommended_users = (
        _recommended_candidates(project, excluded_ids)
        if project.status == Project.Status.APPROVED
        else []
    )
    return render(request, 'portfolio/team.html', {
        'project': project,
        'applications': [m for m in members if m.status == ProjectMember.Status.APPLIED],
        'invited': [m for m in members if m.status == ProjectMember.Status.INVITED],
        'accepted': accepted,
        'free_slots': max(MAX_TEAM_SIZE - len(accepted), 0),
        'max_team': MAX_TEAM_SIZE,
        'posts': project.team_posts.all(),
        'recommended_users': recommended_users,
        'available_mentors': User.objects.filter(groups__name=MENTOR_GROUP).exclude(pk=project.author_id).order_by('username')[:30],
    })


@login_required
@require_POST
def team_invite(request, pk):
    """Автор приглашает пользователя по логину."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if project.author != request.user:
        raise PermissionDenied

    username = request.POST.get('username', '').strip()
    invitee = User.objects.filter(username__iexact=username).first()
    pending = ProjectMember.objects.filter(
        project__author=request.user, status=ProjectMember.Status.INVITED
    )
    if too_many(pending, limit=10, minutes=60):
        messages.error(request, 'Вы отправили слишком много приглашений. Попробуйте позже.')
    elif project.members.filter(status=ProjectMember.Status.ACCEPTED).count() >= MAX_TEAM_SIZE:
        messages.error(request, f'В команде уже максимум участников ({MAX_TEAM_SIZE}).')
    else:
        if invitee is not None:
            send_invitation(project, invitee)
        messages.success(
            request,
            'Если пользователь с таким логином существует и может вступить в команду, приглашение отправлено.',
        )
    return redirect('portfolio:team', pk=project.pk)


@login_required
@require_POST
def team_apply(request, pk):
    """Заявка на вступление в команду проекта."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    message = request.POST.get('message', '').strip()[:500]
    applied = ProjectMember.objects.filter(
        user=request.user, status=ProjectMember.Status.APPLIED
    )
    if too_many(applied, limit=5, minutes=60):
        messages.error(request, 'Вы подали слишком много заявок за час. Попробуйте позже.')
    elif has_personal_contacts(message):
        messages.error(request, 'Не указывайте в заявке номер телефона или адрес почты.')
    else:
        ok, text = apply_to_team(project, request.user, message)
        (messages.success if ok else messages.error)(request, text)
    return redirect(project.get_absolute_url() + '#team')


@login_required
@require_POST
def team_invitation_respond(request, pk):
    """Приглашённый пользователь принимает приглашение или отказывается."""
    member = get_object_or_404(
        ProjectMember.objects.select_related('project'),
        project_id=pk, user=request.user,
        status=ProjectMember.Status.INVITED, project__status=Project.Status.APPROVED,
    )
    action = request.POST.get('action')
    if action == 'accept':
        ok, text = accept_member(member, request.user)
    elif action == 'decline':
        ok, text = decline_invitation(member)
    else:
        return HttpResponseBadRequest('Неизвестное действие')
    (messages.success if ok else messages.error)(request, text)
    return redirect(member.project.get_absolute_url() + '#team')


@login_required
@require_POST
def team_application_respond(request, pk, user_id):
    """Автор принимает заявку или отклоняет её."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if project.author != request.user:
        raise PermissionDenied
    member = get_object_or_404(
        ProjectMember.objects.select_related('user'),
        project=project, user_id=user_id, status=ProjectMember.Status.APPLIED,
    )
    action = request.POST.get('action')
    if action == 'accept':
        ok, text = accept_member(member, request.user)
    elif action == 'reject':
        ok, text = reject_application(member)
    else:
        return HttpResponseBadRequest('Неизвестное действие')
    (messages.success if ok else messages.error)(request, text)
    return redirect('portfolio:team', pk=project.pk)


@login_required
@require_POST
def team_remove(request, pk, user_id):
    """Автор убирает участника или отзывает приглашение, пользователь выходит или отзывает заявку."""
    project = get_object_or_404(Project, pk=pk)
    member = get_object_or_404(ProjectMember, project=project, user_id=user_id)
    if request.user != project.author and request.user.id != member.user_id:
        raise PermissionDenied
    remove_member(member, request.user)
    messages.info(request, 'Готово.')
    if request.user == project.author:
        return redirect('portfolio:team', pk=project.pk)
    return redirect(project.get_absolute_url() + '#team')


@login_required
@require_POST
def devlog_create(request, pk):
    """Добавление чекпоинта в дневник разработки (автор или участник команды)."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    url = project.get_absolute_url() + "#devlog"
    if request.user != project.author and not is_team_member(project, request.user):
        raise PermissionDenied

    if too_many(ProjectUpdate.objects.filter(author=request.user), limit=10, minutes=60):
        messages.error(request, "Слишком много записей в дневник за последний час. Подождите немного.")
        return redirect(url)

    form = ProjectUpdateForm(request.POST, request.FILES)
    if form.is_valid():
        update = form.save(commit=False)
        update.project = project
        update.author = request.user
        update.save()
        if request.user != project.author:
            notify(
                project.author,
                f"{request.user.username} добавил(а) чекпоинт «{update.title}» в проект «{project.title}»",
                url,
                actor=request.user,
            )
        messages.success(request, "Чекпоинт добавлен в дневник разработки.")
    else:
        messages.error(request, "Проверьте поля чекпоинта: заголовок и описание обязательны, ссылка должна начинаться с http:// или https://.")
    return redirect(url)


@login_required
@require_POST
def devlog_delete(request, pk):
    """Удаление чекпоинта: автор записи, создатель проекта или модератор."""
    update = get_object_or_404(ProjectUpdate.objects.select_related("project"), pk=pk)
    allowed = (
        request.user in (update.author, update.project.author)
        or request.user.has_perm(MODERATE)
    )
    if not allowed:
        raise PermissionDenied
    url = update.project.get_absolute_url() + "#devlog"
    update.delete()
    messages.info(request, "Запись дневника удалена.")
    return redirect(url)


@login_required
@require_POST
def team_set_mentor(request, pk):
    """Автор прикрепляет к проекту наставника из группы «Наставники» или убирает его."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if project.author != request.user:
        raise PermissionDenied

    if request.POST.get("action") == "remove":
        old_mentor = project.mentor
        project.mentor = None
        project.save(update_fields=["mentor", "updated_at"])
        if old_mentor:
            notify(
                old_mentor,
                f"Вы больше не закреплены как наставник проекта «{project.title}».",
                project.get_absolute_url(),
            )
        messages.info(request, "Наставник откреплён от проекта.")
        return redirect("portfolio:team", pk=project.pk)

    username = request.POST.get("username", "").strip()
    mentor = User.objects.filter(username__iexact=username).first()
    if mentor is None or mentor == project.author or not is_mentor(mentor):
        messages.error(
            request,
            "Не удалось назначить наставника: проверьте логин и наличие статуса наставника у пользователя.",
        )
    else:
        project.mentor = mentor
        project.save(update_fields=["mentor", "updated_at"])
        notify(
            mentor,
            f"{project.author.username} прикрепил(а) вас наставником к проекту «{project.title}».",
            project.get_absolute_url(),
            actor=request.user,
        )
        messages.success(request, "Запрос выполнен: наставник прикреплён к проекту.")
    return redirect("portfolio:team", pk=project.pk)


@login_required
@require_POST
def mentor_review_save(request, pk):
    """Наставник оставляет или обновляет экспертную рецензию на опубликованный проект."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if not is_mentor(request.user) or request.user == project.author:
        raise PermissionDenied

    url = project.get_absolute_url() + "#mentor-reviews"
    existing = MentorReview.objects.filter(project=project, author=request.user).first()
    form = MentorReviewForm(request.POST, instance=existing)
    if form.is_valid():
        review = form.save(commit=False)
        review.project = project
        review.author = request.user
        review.save()
        notify(
            project.author,
            f"Наставник {request.user.username} оставил(а) рецензию на проект «{project.title}».",
            url,
            actor=request.user,
        )
        messages.success(request, "Рецензия наставника сохранена.")
    else:
        messages.error(request, "Заполните вердикт, сильные стороны и рекомендации.")
    return redirect(url)


@login_required
@require_POST
def mentor_review_delete(request, pk):
    """Удаление рецензии: её автор-наставник или модератор."""
    review = get_object_or_404(MentorReview.objects.select_related("project"), pk=pk)
    if request.user != review.author and not request.user.has_perm(MODERATE):
        raise PermissionDenied
    url = review.project.get_absolute_url() + "#mentor-reviews"
    review.delete()
    messages.info(request, "Рецензия удалена.")
    return redirect(url)