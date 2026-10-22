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
from django.views.decorators.http import require_POST

from core.notifications import notify
from core.decorators import perm_required
from core.roles import MODERATE
from core.throttle import too_many
from core.editing import EDIT_WINDOW_MINUTES, can_edit, mark_editable

from .forms import CommentForm, ModerationForm, ProjectForm
from .models import Comment, Favorite, Project, Tag, Vote

from django.contrib.auth import get_user_model
from django.http import HttpResponseBadRequest

from core.throttle import too_many

from .models import ProjectMember
from .team import (MAX_TEAM_SIZE, accept_member, apply_to_team, decline_invitation,
                   is_team_member, reject_application, remove_member,
                   send_invitation, team_context)

User = get_user_model()

moderator_required = perm_required(MODERATE)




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
        q_lower = q.lower()
        matched_ids = [
            project.pk
            for project in projects.only("id", "title", "description")
            if q_lower in project.title.lower() or q_lower in project.description.lower()
        ]
        projects = projects.filter(pk__in=matched_ids)

    projects = (
        projects.select_related("author")
        .prefetch_related("tags")
        .annotate(
            comments_count=Count("comments", distinct=True),
            votes_count=Count("votes", distinct=True),
        )
    )

    if sort == "popular":
        projects = projects.order_by("-votes_count", "-created_at")
    else:
        projects = projects.order_by("-created_at")

    paginator = Paginator(projects, 9)
    page_obj = paginator.get_page(request.GET.get("page"))
    tags = Tag.objects.filter(projects__status=Project.Status.APPROVED).distinct()
    filter_params = {"q": q, "tag": selected_tag or ""}
    if stage:
        filter_params["stage"] = stage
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
<<<<<<< HEAD
            "filter_query": urlencode(filter_params),
=======
            "filter_query": urlencode(
                {"q": q, "tag": selected_tag or "", "sort": sort}
            ),
>>>>>>> 79ff2e0eed52855cdf703703aa8dfc29af14c81e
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
    return render(
        request,
        "portfolio/project_detail.html",
        {
            "project": project,
                    **team_context(request, project),
                    'comments': mark_editable(
            list(project.comments.select_related('author')), request.user
        ),
            "comment_form": CommentForm(),
            "votes_count": project.votes.count(),
            "user_voted": user_voted,
            "is_favorite": is_favorite,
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
    if project.author == request.user or is_team_member(project, request.user):
        messages.error(request, 'Нельзя голосовать за проект своей команды.')
        return redirect(project)

    vote, created = Vote.objects.get_or_create(project=project, user=request.user)
    if not created:
        vote.delete()
    return redirect(project)


@login_required
def my_projects(request):
    """Мои проекты со статусами модерации."""
    projects = Project.objects.filter(author=request.user).order_by("-created_at")
    return render(request, "portfolio/my_projects.html", {"projects": projects})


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
        form = ProjectForm(request.POST, request.FILES, instance=project)
        if form.is_valid():
            updated_project = form.save(commit=False)
            updated_project.status = Project.Status.PENDING
            updated_project.moderator_comment = ""
            updated_project.moderated_at = None
            updated_project.save()
            form.save_m2m()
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
    projects = (
        Project.objects.filter(
            favorited_by__user=request.user,
            status=Project.Status.APPROVED,
        )
        .select_related("author")
        .prefetch_related("tags")
        .annotate(votes_count=Count("votes", distinct=True))
        .order_by("-created_at")
    )
    return render(request, "portfolio/favorites.html", {"projects": projects})


@moderator_required
def moderation_queue(request):
    """Очередь проектов на проверку. Самые старые — первыми."""
    projects = (
        Project.objects.filter(status=Project.Status.PENDING)
        .select_related("author")
        .order_by("created_at")
    )
    return render(request, "portfolio/moderation_queue.html", {"projects": projects})


@moderator_required
def moderate_project(request, pk):
    """Проверка проекта модератором."""
    project = get_object_or_404(Project, pk=pk)

    if request.method == "POST":
        form = ModerationForm(request.POST)
        action = request.POST.get("action")
        if action == "approve":
            project.status = Project.Status.APPROVED
            project.moderator_comment = form.data.get("comment", "")
            project.moderated_at = timezone.now()
            project.save()
            notify(
                project.author,
                f"Ваш проект «{project.title}» опубликован.",
                project.get_absolute_url(),
            )
            messages.success(request, "Проект опубликован.")
            return redirect("portfolio:moderation")

        if action == "reject":
            comment = form.data.get("comment", "").strip()
            if not comment:
                form.add_error("comment", "Комментарий обязателен для отклонения проекта.")
            else:
                project.status = Project.Status.REJECTED
                project.moderator_comment = comment
                project.moderated_at = timezone.now()
                project.save()
                notify(
                    project.author,
                    f"Проект «{project.title}» отклонён: {comment}",
                    reverse("portfolio:my"),
                )
                messages.success(request, "Проект отклонён и отправлен автору.")
                return redirect("portfolio:moderation")
    else:
        form = ModerationForm(initial={"comment": project.moderator_comment})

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
    return render(request, 'portfolio/team.html', {
        'project': project,
        'applications': [m for m in members if m.status == ProjectMember.Status.APPLIED],
        'invited': [m for m in members if m.status == ProjectMember.Status.INVITED],
        'accepted': accepted,
        'free_slots': max(MAX_TEAM_SIZE - len(accepted), 0),
        'max_team': MAX_TEAM_SIZE,
        'posts': project.team_posts.all(),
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
    elif invitee is None:
        messages.error(request, 'Пользователь с таким логином не найден.')
    else:
        ok, text = send_invitation(project, invitee)
        (messages.success if ok else messages.error)(request, text)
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