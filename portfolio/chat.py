import re
from dataclasses import dataclass

from .models import ProjectMember, TeamRole


@dataclass(frozen=True)
class Access:
    """Что пользователь может делать в чате проекта."""

    is_owner: bool = False
    is_member: bool = False
    can_write: bool = False
    can_delete: bool = False
    can_pin: bool = False


NO_ACCESS = Access()
OWNER_ACCESS = Access(True, True, True, True, True)

# Роли, которые создаются в каждом проекте сами
DEFAULT_ROLES = [
    ('Участник', True, False, False, True),
    ('Помощник', True, True, True, False),
    ('Наблюдатель', False, False, False, False),
]


def ensure_default_roles(project):
    """Создаёт стандартные роли, если у проекта их ещё нет."""
    if project.roles.exists():
        return
    for name, write, delete, pin, is_default in DEFAULT_ROLES:
        TeamRole.objects.create(
            project=project, name=name, can_write=write,
            can_delete_messages=delete, can_pin=pin, is_default=is_default,
        )


def default_role(project):
    """Роль, которая выдаётся новым участникам."""
    return project.roles.filter(is_default=True).first()


def role_access(role):
    """Права по роли. Если ролей ещё нет, участник может только писать."""
    if role is None:
        return Access(is_member=True, can_write=True)
    return Access(
        is_member=True,
        can_write=role.can_write,
        can_delete=role.can_delete_messages,
        can_pin=role.can_pin,
    )


def get_access(project, user):
    """Права пользователя в чате проекта."""
    if not user.is_authenticated:
        return NO_ACCESS
    if user == project.author:
        return OWNER_ACCESS
    if user == project.mentor:
        return Access(is_member=True, can_write=True, can_pin=True)
    member = (
        ProjectMember.objects
        .filter(project=project, user=user, status=ProjectMember.Status.ACCEPTED)
        .select_related('role')
        .first()
    )
    if member is None:
        return NO_ACCESS
    return role_access(member.role or default_role(project))


# Телефон: 10+ цифр подряд. Почта: что-то@что-то.что-то
PHONE_RE = re.compile(r'(?:\+?\d[\s\-()]*){10,}')
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def has_personal_contacts(text):
    """True, если в тексте похоже на номер телефона или адрес почты."""
    return bool(PHONE_RE.search(text) or EMAIL_RE.search(text))