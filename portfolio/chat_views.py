from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Max, Q
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.notifications import notify
from core.roles import MENTOR_GROUP
from core.throttle import too_many

from .chat import default_role, ensure_default_roles, get_access, has_personal_contacts
from .chat_forms import ChatMessageForm, TeamRoleForm
from .models import ChatMessage, Project, ProjectMember, TeamRole

User = get_user_model()

PAGE_SIZE = 50    # сколько сообщений показываем за раз
MAX_PINNED = 3    # сколько сообщений можно закрепить
MAX_ROLES = 8     # сколько ролей можно создать в проекте


def chat_project(request, pk):
    """Проект и права пользователя. Чат открыт только участникам опубликованного проекта."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    access = get_access(project, request.user)
    if not access.is_member:
        raise PermissionDenied
    return project, access


# ---------------------------------------------------------------- чат

def user_chat_projects(user):
    """Опубликованные проекты, к чатам которых у пользователя есть доступ."""
    projects = list(
        Project.objects.filter(status=Project.Status.APPROVED)
        .filter(
            Q(author=user)
            | Q(mentor=user)
            | Q(members__user=user, members__status=ProjectMember.Status.ACCEPTED)
        )
        .select_related('author', 'mentor')
        .annotate(last_msg_at=Max('chat_messages__created_at'))
        .distinct()
        .order_by('-last_msg_at', '-created_at')
    )
    if not projects:
        return projects

    project_ids = [p.pk for p in projects]
    last_messages = {}
    for msg in (
        ChatMessage.objects.filter(project_id__in=project_ids, deleted_at__isnull=True)
        .select_related('author')
        .order_by('project_id', '-pk')
    ):
        if msg.project_id not in last_messages:
            last_messages[msg.project_id] = msg

    for p in projects:
        p.last_message = last_messages.get(p.pk)
    return projects


def _serialize_pinned(project):
    """Сериализует закреплённые сообщения для обновления шапки чата без перезагрузки."""
    pinned = (
        project.chat_messages.filter(is_pinned=True, deleted_at__isnull=True)
        .select_related('author')
        .order_by('created_at', 'id')
    )
    return [
        {
            'id': msg.pk,
            'author': msg.author.username,
            'time': timezone.localtime(msg.created_at).strftime('%d.%m %H:%M'),
            'text': msg.text,
        }
        for msg in pinned
    ]


def serialize_message(message, project, access, user, mentor_ids):
    """Безопасная сериализация сообщения для live-обновления чата."""
    local_dt = timezone.localtime(message.created_at)
    can_delete = message.deleted_at is None and (
        message.author_id == user.id
        or (
            access.can_delete
            and (message.author_id != project.author_id or access.is_owner)
        )
    )
    return {
        'id': message.pk,
        'author': message.author.username,
        'author_id': message.author_id,
        'author_initial': message.author.username[:1].upper(),
        'author_url': reverse('accounts:profile', args=[message.author_id]),
        'is_own': message.author_id == user.id,
        'is_author': message.author_id == project.author_id,
        'is_mentor': message.author_id in mentor_ids,
        'is_pinned': message.is_pinned,
        'deleted': message.deleted_at is not None,
        'text': '' if message.deleted_at else message.text,
        'time': local_dt.strftime('%H:%M'),
        'date_label': local_dt.strftime('%d.%m.%Y'),
        'can_delete': can_delete,
        'can_pin': access.can_pin and message.deleted_at is None,
        'delete_url': reverse('portfolio:chat_delete', args=[project.pk, message.pk]),
        'pin_url': reverse('portfolio:chat_pin', args=[project.pk, message.pk]),
        'report_url': reverse('core:report', args=['chat_message', message.pk]),
    }


@login_required
def chat_list(request):
    """Список всех командных чатов, доступных текущему пользователю."""
    if not settings.CHAT_ENABLED:
        messages.info(request, 'Чат команд сейчас выключен администратором сайта.')
        return redirect('portfolio:my')
    rooms = user_chat_projects(request.user)
    return render(request, 'portfolio/chat_list.html', {'rooms': rooms})


@login_required
def chat(request, pk):
    """Чат команды проекта."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        messages.info(request, 'Чат команд сейчас выключен администратором сайта.')
        return redirect(project.get_absolute_url() + '#team')
    if access.is_owner:
        ensure_default_roles(project)

    queryset = project.chat_messages.select_related('author')
    before = request.GET.get('before', '')
    if before.isdecimal() and len(before) < 10:
        queryset = queryset.filter(pk__lt=int(before))
    page = list(queryset.order_by('-pk')[:PAGE_SIZE + 1])
    has_older = len(page) > PAGE_SIZE
    page = page[:PAGE_SIZE]
    page.reverse()

    team_members = list(
        project.members.filter(status=ProjectMember.Status.ACCEPTED)
        .select_related('user', 'role')
    )
    all_member_ids = {m.author_id for m in page} | {project.author_id} | {m.user_id for m in team_members}
    if project.mentor_id:
        all_member_ids.add(project.mentor_id)
    mentor_ids = set(
        User.objects
        .filter(groups__name=MENTOR_GROUP, pk__in=all_member_ids)
        .values_list('pk', flat=True)
    )
    default = default_role(project)
    for member in team_members:
        member.effective_role = member.role or default
        member.is_mentor = member.user_id in mentor_ids

    for message in page:
        message.is_mentor = message.author_id in mentor_ids
        message.is_own = message.author_id == request.user.id
        message.can_delete_it = message.deleted_at is None and (
            message.author_id == request.user.id
            or (access.can_delete
                and (message.author_id != project.author_id or access.is_owner))
        )

    rooms = user_chat_projects(request.user)

    return render(request, 'portfolio/chat.html', {
        'project': project,
        'access': access,
        'chat_messages': page,
        'pinned': project.chat_messages.filter(
            is_pinned=True, deleted_at__isnull=True
        ).select_related('author'),
        'has_older': has_older,
        'oldest_id': page[0].pk if page else None,
        'latest_id': page[-1].pk if page else 0,
        'rooms': rooms,
        'team_members': team_members,
        'author_is_mentor': project.author_id in mentor_ids,
        'form': ChatMessageForm(),
    })


@login_required
def chat_poll(request, pk):
    """Возвращает новые сообщения после указанного ID для живого обновления чата."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        raise Http404
    after = request.GET.get('after', '0')
    after_id = int(after) if after.isdecimal() and len(after) < 10 else 0
    new_msgs = list(
        project.chat_messages.filter(pk__gt=after_id)
        .select_related('author')
        .order_by('pk')[:50]
    )
    mentor_ids = set(
        User.objects
        .filter(groups__name=MENTOR_GROUP, pk__in={m.author_id for m in new_msgs})
        .values_list('pk', flat=True)
    )
    serialized = [
        serialize_message(m, project, access, request.user, mentor_ids)
        for m in new_msgs
    ]
    latest_id = new_msgs[-1].pk if new_msgs else after_id
    deleted_ids = list(
        project.chat_messages.filter(deleted_at__isnull=False)
        .order_by('-pk')
        .values_list('pk', flat=True)[:50]
    )
    pinned_items = _serialize_pinned(project)
    return JsonResponse({
        'messages': serialized,
        'latest_id': latest_id,
        'deleted_ids': deleted_ids,
        'pinned_ids': [item['id'] for item in pinned_items],
        'pinned': pinned_items,
    })


@login_required
@require_POST
def chat_post(request, pk):
    """Отправка сообщения."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        raise Http404
    url = reverse('portfolio:chat', args=[project.pk]) + '#bottom'
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    error_text = None
    created_msg = None

    if not access.can_write:
        error_text = 'С вашей ролью в этом чате можно только читать.'
    elif too_many(ChatMessage.objects.filter(author=request.user), limit=10, minutes=1):
        error_text = 'Вы пишете слишком часто. Подождите минуту.'
    else:
        form = ChatMessageForm(request.POST)
        if not form.is_valid():
            error_text = 'Сообщение пустое или длиннее 1000 символов.'
        elif has_personal_contacts(form.cleaned_data['text']):
            error_text = 'Не отправляйте в чате телефон и почту: личные контакты лучше не публиковать.'
        else:
            message = form.save(commit=False)
            message.project = project
            message.author = request.user
            message.save()
            created_msg = message

    if is_ajax:
        if error_text:
            return JsonResponse({'ok': False, 'error': error_text}, status=400)
        mentor_ids = set(
            User.objects.filter(groups__name=MENTOR_GROUP, pk=request.user.pk)
            .values_list('pk', flat=True)
        )
        return JsonResponse({
            'ok': True,
            'message': serialize_message(created_msg, project, access, request.user, mentor_ids),
        })

    if error_text:
        messages.error(request, error_text)
    return redirect(url)


@login_required
@require_POST
def chat_delete(request, pk, message_id):
    """Удаление сообщения: своё может каждый, чужое только с правом удалять."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        raise Http404
    message = get_object_or_404(
        ChatMessage, pk=message_id, project=project, deleted_at__isnull=True
    )
    own = message.author_id == request.user.id
    can_moderate = access.can_delete and (
        message.author_id != project.author_id or access.is_owner
    )
    if not (own or can_moderate):
        raise PermissionDenied
    message.soft_delete(request.user)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        pinned_items = _serialize_pinned(project)
        return JsonResponse({
            'ok': True,
            'deleted_id': message.pk,
            'pinned': pinned_items,
            'pinned_ids': [item['id'] for item in pinned_items],
        })
    return redirect('portfolio:chat', pk=project.pk)


@login_required
@require_POST
def chat_pin(request, pk, message_id):
    """Закрепить или открепить сообщение."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        raise Http404
    if not access.can_pin:
        raise PermissionDenied
    message = get_object_or_404(
        ChatMessage, pk=message_id, project=project, deleted_at__isnull=True
    )
    pinned_now = project.chat_messages.filter(is_pinned=True, deleted_at__isnull=True).count()
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    if not message.is_pinned and pinned_now >= MAX_PINNED:
        err = f'Можно закрепить не больше {MAX_PINNED} сообщений.'
        if is_ajax:
            return JsonResponse({'ok': False, 'error': err}, status=400)
        messages.error(request, err)
    else:
        message.is_pinned = not message.is_pinned
        message.save(update_fields=['is_pinned'])
        if is_ajax:
            pinned_items = _serialize_pinned(project)
            return JsonResponse({
                'ok': True,
                'id': message.pk,
                'is_pinned': message.is_pinned,
                'pinned': pinned_items,
                'pinned_ids': [item['id'] for item in pinned_items],
            })
    return redirect('portfolio:chat', pk=project.pk)


# ---------------------------------------------------------------- роли

def owner_project(request, pk):
    """Опубликованный проект, у которого текущий пользователь создатель. Иначе 403/404."""
    project = get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if project.author != request.user:
        raise PermissionDenied
    ensure_default_roles(project)
    return project


def keep_one_default(project, role):
    """Следит, чтобы «роль по умолчанию» была ровно одна."""
    if role.is_default:
        project.roles.exclude(pk=role.pk).update(is_default=False)
    elif not project.roles.filter(is_default=True).exists():
        role.is_default = True
        role.save(update_fields=['is_default'])


@login_required
def roles_manage(request, pk):
    """Роли команды и их разрешения (только создатель проекта)."""
    project = owner_project(request, pk)
    form = TeamRoleForm(request.POST or None, project=project)
    if request.method == 'POST':
        if project.roles.count() >= MAX_ROLES:
            messages.error(request, f'В проекте может быть не больше {MAX_ROLES} ролей.')
            return redirect('portfolio:roles', pk=project.pk)
        if form.is_valid():
            role = form.save(commit=False)
            role.project = project
            role.save()
            keep_one_default(project, role)
            messages.success(request, f'Роль «{role.name}» создана.')
            return redirect('portfolio:roles', pk=project.pk)

    default = default_role(project)
    members = list(
        project.members
        .filter(status=ProjectMember.Status.ACCEPTED)
        .select_related('user', 'role')
    )
    for item in members:
        item.effective_role = item.role or default
    return render(request, 'portfolio/roles.html', {
        'project': project,
        'roles': list(project.roles.all()),
        'members': members,
        'form': form,
        'max_roles': MAX_ROLES,
    })


@login_required
def role_edit(request, pk, role_id):
    """Изменение роли: название и разрешения."""
    project = owner_project(request, pk)
    role = get_object_or_404(TeamRole, pk=role_id, project=project)
    form = TeamRoleForm(request.POST or None, instance=role, project=project)
    if request.method == 'POST' and form.is_valid():
        role = form.save()
        keep_one_default(project, role)
        messages.success(request, 'Роль обновлена.')
        return redirect('portfolio:roles', pk=project.pk)
    return render(request, 'core/edit_text.html', {
        'title': f'Роль «{role.name}»',
        'form': form,
        'cancel_url': reverse('portfolio:roles', args=[project.pk]),
    })


@login_required
@require_POST
def role_delete(request, pk, role_id):
    """Удаление роли (кроме роли по умолчанию)."""
    project = owner_project(request, pk)
    role = get_object_or_404(TeamRole, pk=role_id, project=project)
    if role.is_default:
        messages.error(
            request, 'Роль по умолчанию удалить нельзя: сначала выберите другую роль по умолчанию.'
        )
    else:
        role.delete()
        messages.info(request, 'Роль удалена.')
    return redirect('portfolio:roles', pk=project.pk)


@login_required
@require_POST
def team_set_role(request, pk, user_id):
    """Назначение роли участнику."""
    project = owner_project(request, pk)
    member = get_object_or_404(
        ProjectMember, project=project, user_id=user_id,
        status=ProjectMember.Status.ACCEPTED,
    )
    role_id = request.POST.get('role', '')
    if not role_id.isdecimal():
        return HttpResponseBadRequest('Неверная роль')
    role = get_object_or_404(TeamRole, pk=int(role_id), project=project)
    member.role = role
    member.save(update_fields=['role'])
    notify(member.user,
           f'В команде проекта «{project.title}» вам назначена роль «{role.name}».',
           reverse('portfolio:chat', args=[project.pk]))
    messages.success(request, f'{member.user.username}: роль «{role.name}».')
    return redirect('portfolio:roles', pk=project.pk)