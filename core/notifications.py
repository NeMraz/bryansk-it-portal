from .models import Notification


def notify(recipient, text, url, actor=None):
    """Создаёт уведомление, не уведомляя пользователя о собственном действии."""
    if actor is not None and actor == recipient:
        return
    Notification.objects.create(recipient=recipient, text=text[:255], url=url)
