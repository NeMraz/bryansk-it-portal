"""Production-настройки для публичного запуска (DJANGO_SETTINGS_MODULE=config.settings_prod)."""

import os
import sys

# В production принудительно выключаем DEBUG и включаем HTTPS до импорта base settings,
# чтобы случайный DJANGO_DEBUG=1 в окружении не обошёл проверку SECRET_KEY.
os.environ["DJANGO_DEBUG"] = "0"
os.environ["DJANGO_HTTPS"] = "1"

from .settings import *  # noqa: E402, F403

DEBUG = False

if "test" not in sys.argv:
    validate_secret_key(os.environ.get("DJANGO_SECRET_KEY", "").strip())  # noqa: F405

if not ALLOWED_HOSTS:  # noqa: F405
    raise RuntimeError("Для production задайте DJANGO_ALLOWED_HOSTS (через запятую).")

if os.environ.get("DJANGO_ADMIN_URL", "admin/").strip("/") == "admin":
    raise RuntimeError(
        "Для production задайте нестандартный DJANGO_ADMIN_URL (не 'admin/')."
    )

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_HSTS_PRELOAD", "0") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
