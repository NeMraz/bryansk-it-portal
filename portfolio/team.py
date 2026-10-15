from django.urls import reverse

from core.notifications import notify

from .models import ProjectMember

Status = ProjectMember.Status
MAX_TEAM_SIZE = 5   # участников команды, не считая автора


def manage_url(project):
    """Адрес страницы управления командой (для уведомлений автору)."""
    return reverse('portfolio:team', args=[project.pk])


def team_is_full(project):
    return project.members.filter(status=Status.ACCEPTED).count() >= MAX_TEAM_SIZE


def is_team_member(project, user):
    """Принятый участник команды (сам автор сюда не входит)."""
    if not user.is_authenticated:
        return False
    return project.members.filter(user=user, status=Status.ACCEPTED).exists()


def accept_member(member, actor):
    """Принимает участника. Приглашение принимает сам пользователь, заявку принимает автор."""
    project = member.project
    if team_is_full(project):
        return False, f'В команде уже {MAX_TEAM_SIZE} участников, свободных мест нет.'
    member.status = Status.ACCEPTED
    member.save(update_fields=['status'])

    if actor == member.user:
        notify(project.author,
               f'{member.user.username} принял(а) приглашение в команду проекта «{project.title}».',
               manage_url(project))
        return True, 'Вы в команде проекта.'
    notify(member.user, f'Вас приняли в команду проекта «{project.title}».',
           project.get_absolute_url())
    return True, f'{member.user.username} принят(а) в команду.'


def send_invitation(project, invitee):
    """Автор приглашает пользователя в команду."""
    if invitee == project.author:
        return False, 'Вы уже автор проекта.'
    member = project.members.filter(user=invitee).first()

    if member is not None:
        if member.status == Status.ACCEPTED:
            return False, 'Этот пользователь уже в команде.'
        if member.status == Status.INVITED:
            return False, 'Приглашение уже отправлено.'
        if member.status == Status.DECLINED:
            return False, 'Пользователь отказался от приглашения.'
        if member.status == Status.APPLIED:
            return accept_member(member, project.author)   # заявка уже есть: принимаем

    if team_is_full(project):
        return False, 'В команде нет свободных мест.'
    if member is None:
        ProjectMember.objects.create(project=project, user=invitee, status=Status.INVITED)
    else:   # REJECTED: автор передумал
        member.status = Status.INVITED
        member.save(update_fields=['status'])
    notify(invitee,
           f'{project.author.username} приглашает вас в команду проекта «{project.title}».',
           project.get_absolute_url())
    return True, f'Приглашение отправлено: {invitee.username}.'


def apply_to_team(project, user, message=''):
    """Пользователь подаёт заявку на вступление в команду."""
    if user == project.author:
        return False, 'Вы автор проекта.'
    member = project.members.filter(user=user).first()

    if member is not None:
        if member.status == Status.ACCEPTED:
            return False, 'Вы уже в команде.'
        if member.status == Status.APPLIED:
            return False, 'Вы уже подали заявку.'
        if member.status == Status.REJECTED:
            return False, 'Автор проекта отклонил вашу заявку.'
        if member.status == Status.INVITED:
            return accept_member(member, user)   # автор уже звал: принимаем приглашение

    if team_is_full(project):
        return False, 'В команде нет свободных мест.'
    if member is None:
        ProjectMember.objects.create(
            project=project, user=user, status=Status.APPLIED, message=message
        )
    else:   # DECLINED: человек раньше отказался, теперь сам подаёт заявку
        member.status = Status.APPLIED
        member.message = message
        member.save(update_fields=['status', 'message'])
    notify(project.author,
           f'{user.username} подал(а) заявку в команду проекта «{project.title}».',
           manage_url(project))
    return True, 'Заявка отправлена. Автор проекта увидит её вместе с вашими навыками.'


def reject_application(member):
    """Автор отклоняет заявку."""
    member.status = Status.REJECTED
    member.save(update_fields=['status'])
    notify(member.user,
           f'Заявка в команду проекта «{member.project.title}» отклонена.',
           member.project.get_absolute_url())
    return True, 'Заявка отклонена.'


def decline_invitation(member):
    """Пользователь отказывается от приглашения."""
    member.status = Status.DECLINED
    member.save(update_fields=['status'])
    project = member.project
    notify(project.author,
           f'{member.user.username} отказался(ась) от приглашения в проект «{project.title}».',
           manage_url(project))
    return True, 'Вы отказались от приглашения.'


def remove_member(member, actor):
    """Удаляет запись об участии: автор убирает участника, пользователь выходит сам."""
    project = member.project
    if member.status == Status.ACCEPTED:
        if actor == member.user:
            notify(project.author,
                   f'{member.user.username} вышел(ла) из команды проекта «{project.title}».',
                   manage_url(project))
        else:
            notify(member.user, f'Вас убрали из команды проекта «{project.title}».',
                   project.get_absolute_url())
    member.delete()


def team_context(request, project):
    """Данные для блока «Команда» на странице проекта."""
    from team_board.models import TeamPost

    members = list(project.members.filter(status=Status.ACCEPTED).select_related('user'))
    my_membership = None
    pending_count = 0
    if request.user.is_authenticated:
        my_membership = project.members.filter(user=request.user).first()
        if request.user == project.author:
            pending_count = project.members.filter(status=Status.APPLIED).count()
    return {
        'members': members,
        'free_slots': max(MAX_TEAM_SIZE - len(members), 0),
        'my_membership': my_membership,
        'is_member': my_membership is not None and my_membership.status == Status.ACCEPTED,
        'pending_count': pending_count,
        'open_posts': project.team_posts.filter(
            status=TeamPost.Status.APPROVED, is_open=True
        ),
    }