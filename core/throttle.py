from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone


def too_many(queryset, limit, minutes):
    """Проверяет, достигнут ли лимит записей за последние `minutes` минут."""
    since = timezone.now() - timedelta(minutes=minutes)
    return queryset.filter(created_at__gte=since).count() >= limit


def client_ip(request):
    """Возвращает IP клиента, доверяя X-Forwarded-For только от доверенного прокси."""
    remote = (request.META.get("REMOTE_ADDR") or "unknown").strip()
    trusted = set(getattr(settings, "TRUSTED_PROXY_IPS", ()) or ())
    if remote in trusted:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            for candidate in reversed(parts):
                if candidate not in trusted:
                    return candidate
            if parts:
                return parts[0]
    return remote or "unknown"


def cache_count(bucket_key):
    """Возвращает текущее число попыток в окне rate-limit."""
    return cache.get(f"rl:{bucket_key}", 0)


def hit_rate_limit(bucket_key, limit, window_seconds):
    """Увеличивает счётчик запросов в кэше и возвращает True, если лимит превышен."""
    key = f"rl:{bucket_key}"
    cache.add(key, 0, timeout=window_seconds)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        count = 1
    return count > limit
