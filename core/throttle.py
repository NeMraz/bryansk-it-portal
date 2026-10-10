from datetime import timedelta

from django.utils import timezone


def too_many(queryset, limit, minutes):
    """Проверяет, достигнут ли лимит записей за последние `minutes` минут."""
    since = timezone.now() - timedelta(minutes=minutes)
    return queryset.filter(created_at__gte=since).count() >= limit
