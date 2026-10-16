from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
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

    mentor_ids = set(
        User.objects
        .filter(groups__name=MENTOR_GROUP, pk__in={m.author_id for m in page})
        .values_list('pk', flat=True)
    )
    for message in page:
        message.is_mentor = message.author_id in mentor_ids
        message.can_delete_it = message.deleted_at is None and (
            message.author_id == request.user.id
            or (access.can_delete
                and (message.author_id != project.author_id or access.is_owner))
        )

    return render(request, 'portfolio/chat.html', {
        'project': project,
        'access': access,
        'chat_messages': page,
        'pinned': project.chat_messages.filter(
            is_pinned=True, deleted_at__isnull=True
        ).select_related('author'),
        'has_older': has_older,
        'oldest_id': page[0].pk if page else None,
        'form': ChatMessageForm(),
    })


@login_required
@require_POST
def chat_post(request, pk):
    """Отправка сообщения."""
    project, access = chat_project(request, pk)
    if not settings.CHAT_ENABLED:
        raise Http404
    url = reverse('portfolio:chat', args=[project.pk]) + '#bottom'

    if not access.can_write:
        messages.error(request, 'С вашей ролью в этом чате можно только читать.')
    elif too_many(ChatMessage.objects.filter(author=request.user), limit=10, minutes=1):
        messages.error(request, 'Вы пишете слишком часто. Подождите минуту.')
    else:
        form = ChatMessageForm(request.POST)
        if not form.is_valid():
            messages.error(request, 'Сообщение пустое или длиннее 1000 символов.')
        elif has_personal_contacts(form.cleaned_data['text']):
            messages.error(
                request,
                'Не отправляйте в чате телефон и почту: личные контакты лучше не публиковать.'
            )
        else:
            message = form.save(commit=False)
            message.project = project
            message.author = request.user
            message.save()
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
    if not message.is_pinned and pinned_now >= MAX_PINNED:
        messages.error(request, f'Можно закрепить не больше {MAX_PINNED} сообщений.')
    else:
        message.is_pinned = not message.is_pinned
        message.save(update_fields=['is_pinned'])
    return redirect('portfolio:chat', pk=project.pk)


# ---------------------------------------------------------------- роли

def owner_project(request, pk):
    """Проект, у которого текущий пользователь создатель. Иначе 403."""
    project = get_object_or_404(Project, pk=pk)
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