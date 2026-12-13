from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.notifications import notify
from core.roles import MODERATE
from core.validators import has_personal_contacts

from .models import BoardTask, Project, ProjectMember, ProjectUpdate
from .team import is_team_member


def _team_participants(project):
    """Возвращает список участников команды проекта (автор, принятые, наставник)."""
    users = [project.author]
    seen = {project.author_id}
    accepted = (
        project.members.filter(status=ProjectMember.Status.ACCEPTED)
        .select_related("user")
    )
    for member in accepted:
        if member.user_id not in seen:
            users.append(member.user)
            seen.add(member.user_id)
    if project.mentor_id and project.mentor_id not in seen:
        users.append(project.mentor)
    return users


def _require_board_access(request, pk):
    """Проверяет доступ к канбан-доске: одобренный проект и членство в команде."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    allowed = (
        request.user == project.author
        or request.user == project.mentor
        or is_team_member(project, request.user)
    )
    if not allowed:
        raise PermissionDenied
    return project


def _board_stats(tasks):
    counts = {
        BoardTask.Column.TODO: 0,
        BoardTask.Column.DOING: 0,
        BoardTask.Column.DONE: 0,
    }
    for task in tasks:
        if task.column in counts:
            counts[task.column] += 1
    total = sum(counts.values())
    percent = round(counts[BoardTask.Column.DONE] / total * 100) if total else 0
    return counts, total, percent


@login_required
def project_board(request, pk):
    """Орбитальная канбан-доска задач команды с экспортом выполненных задач в девлог."""
    project = _require_board_access(request, pk)
    participants = _team_participants(project)
    participant_ids = {u.pk for u in participants}

    if request.method == "POST":
        title = request.POST.get("title", "").strip()[:120]
        details = request.POST.get("details", "").strip()[:600]
        priority = request.POST.get("priority", BoardTask.Priority.NORMAL)
        if priority not in BoardTask.Priority.values:
            priority = BoardTask.Priority.NORMAL
        column = request.POST.get("column", BoardTask.Column.TODO)
        if column not in BoardTask.Column.values:
            column = BoardTask.Column.TODO
        assignee_raw = request.POST.get("assignee", "")
        assignee_id = (
            int(assignee_raw)
            if assignee_raw.isdecimal() and int(assignee_raw) in participant_ids
            else None
        )

        if not title:
            messages.error(request, "Укажите название задачи.")
        elif has_personal_contacts(title) or has_personal_contacts(details):
            messages.error(request, "Не указывайте в задаче номер телефона или адрес почты.")
        else:
            task = BoardTask.objects.create(
                project=project,
                author=request.user,
                assignee_id=assignee_id,
                title=title,
                details=details,
                priority=priority,
                column=column,
            )
            if assignee_id and assignee_id != request.user.id:
                notify(
                    task.assignee,
                    f"Вам назначена задача «{task.title}» в проекте «{project.title}».",
                    request.path,
                    actor=request.user,
                )
            messages.success(request, "Задача добавлена на доску.")
            return redirect("portfolio:board", pk=project.pk)

    tasks = list(
        project.board_tasks.select_related("author", "assignee", "devlog_entry")
    )
    counts, total, percent = _board_stats(tasks)
    columns = [
        {
            "id": BoardTask.Column.TODO,
            "label": "Очередь",
            "roman": "I",
            "tone": "violet",
            "tasks": [t for t in tasks if t.column == BoardTask.Column.TODO],
        },
        {
            "id": BoardTask.Column.DOING,
            "label": "В работе",
            "roman": "II",
            "tone": "mint",
            "tasks": [t for t in tasks if t.column == BoardTask.Column.DOING],
        },
        {
            "id": BoardTask.Column.DONE,
            "label": "Готово",
            "roman": "III",
            "tone": "gold",
            "tasks": [t for t in tasks if t.column == BoardTask.Column.DONE],
        },
    ]

    return render(
        request,
        "portfolio/board.html",
        {
            "project": project,
            "columns": columns,
            "participants": participants,
            "counts": counts,
            "total_tasks": total,
            "done_percent": percent,
            "can_moderate": request.user.has_perm(MODERATE),
        },
    )


@login_required
@require_POST
def board_task_move(request, pk, task_id):
    """Перемещает задачу между колонками канбана."""
    project = _require_board_access(request, pk)
    task = get_object_or_404(BoardTask, pk=task_id, project=project)
    column = request.POST.get("column", "")
    if column not in BoardTask.Column.values:
        return HttpResponseBadRequest("Неизвестная колонка")

    if task.column != column:
        task.column = column
        task.save(update_fields=["column", "updated_at"])

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        counts, total, percent = _board_stats(list(project.board_tasks.all()))
        return JsonResponse({
            "ok": True,
            "task_id": task.pk,
            "column": task.column,
            "counts": counts,
            "total": total,
            "percent": percent,
        })

    return redirect("portfolio:board", pk=project.pk)


@login_required
@require_POST
def board_task_to_devlog(request, pk, task_id):
    """Публикует выполненную задачу в дневник разработки проекта."""
    project = _require_board_access(request, pk)
    task = get_object_or_404(BoardTask, pk=task_id, project=project)

    if task.devlog_entry_id is not None:
        messages.info(request, "Эта задача уже опубликована в дневнике разработки.")
        return redirect("portfolio:board", pk=project.pk)

    if task.column != BoardTask.Column.DONE:
        task.column = BoardTask.Column.DONE

    body = task.details or f"Выполнена командная задача «{task.title}»."
    update = ProjectUpdate.objects.create(
        project=project,
        author=request.user,
        title=task.title,
        body=body,
    )
    task.devlog_entry = update
    task.save(update_fields=["column", "devlog_entry", "updated_at"])

    if request.user != project.author:
        notify(
            project.author,
            f"{request.user.username} перенёс(ла) задачу «{task.title}» в дневник проекта «{project.title}».",
            project.get_absolute_url() + "#devlog",
            actor=request.user,
        )

    messages.success(request, f"Чекпоинт «{task.title}» опубликован в дневник разработки.")
    return redirect("portfolio:board", pk=project.pk)


@login_required
@require_POST
def board_task_delete(request, pk, task_id):
    """Удаляет задачу (автор задачи, автор проекта или модератор)."""
    project = _require_board_access(request, pk)
    task = get_object_or_404(BoardTask, pk=task_id, project=project)
    if (
        request.user != project.author
        and request.user != task.author
        and not request.user.has_perm(MODERATE)
    ):
        raise PermissionDenied
    task.delete()
    messages.info(request, "Задача удалена.")
    return redirect("portfolio:board", pk=project.pk)
