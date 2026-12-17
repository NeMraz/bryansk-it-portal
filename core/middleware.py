import os
import secrets

from django.core.cache import cache
from django.http import HttpResponse

from core.throttle import cache_count, client_ip, hit_rate_limit


def _admin_prefix():
    admin_url = os.environ.get("DJANGO_ADMIN_URL", "admin/").strip("/")
    return f"/{admin_url}/"


class AdminRateLimitMiddleware:
    """Ограничивает частоту попыток входа в Django Admin (защита от перебора паролей)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        login_path = f"{_admin_prefix()}login/"
        if request.method == "POST" and request.path == login_path:
            ip = client_ip(request)
            uname = (request.POST.get("username") or "").strip().lower()[:150]
            ip_key = f"admin-ip:{ip}"
            user_key = f"admin-user:{ip}:{uname}" if uname else ""
            if cache_count(ip_key) >= 10 or (user_key and cache_count(user_key) >= 5):
                return HttpResponse(
                    "Слишком много попыток входа. Подождите 15 минут.",
                    status=429,
                    content_type="text/plain; charset=utf-8",
                )

            response = self.get_response(request)
            if response.status_code == 200:
                hit_rate_limit(ip_key, limit=10, window_seconds=900)
                if user_key:
                    hit_rate_limit(user_key, limit=5, window_seconds=900)
            elif response.status_code in (302, 303) and user_key:
                cache.delete(f"rl:{user_key}")
            return response

        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Добавляет nonce-based Content-Security-Policy, Permissions-Policy и COOP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        nonce = secrets.token_urlsafe(16)
        request.csp_nonce = nonce
        response = self.get_response(request)

        if "Permissions-Policy" not in response:
            response["Permissions-Policy"] = (
                "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
            )
        if "Cross-Origin-Opener-Policy" not in response:
            response["Cross-Origin-Opener-Policy"] = "same-origin"
        if "Content-Security-Policy" not in response:
            if request.path.startswith(_admin_prefix()):
                script_src = "'self' 'unsafe-inline'"
            else:
                script_src = f"'self' 'nonce-{nonce}'"
            response["Content-Security-Policy"] = (
                "default-src 'self'; "
                f"script-src {script_src}; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; "
                "font-src 'self'; "
                "connect-src 'self'; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'"
            )
        return response
