from django.conf import settings


def notifications(request):
    """Добавляет в шаблоны число непрочитанных уведомлений и флаг чата."""
    unread = 0
    if request.user.is_authenticated:
        unread = request.user.notifications.filter(is_read=False).count()
    return {
        "unread_count": unread,
        "chat_enabled": settings.CHAT_ENABLED,
    }
