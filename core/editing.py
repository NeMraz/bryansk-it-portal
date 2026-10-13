from datetime import timedelta

from django.utils import timezone

EDIT_WINDOW_MINUTES = 15


def can_edit(item, user):
    """Автор может исправить свой текст в течение 15 минут после публикации."""
    if not user.is_authenticated or item.author_id != user.id:
        return False
    return timezone.now() - item.created_at <= timedelta(minutes=EDIT_WINDOW_MINUTES)


def mark_editable(items, user):
    """Помечает каждый элемент списка атрибутом editable (для шаблонов)."""
    for item in items:
        item.editable = can_edit(item, user)
    return items