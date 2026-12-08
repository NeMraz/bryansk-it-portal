"""Production-настройки для публичного запуска (DJANGO_SETTINGS_MODULE=config.settings_prod)."""

import os
from importlib.util import find_spec

os.environ.setdefault("DJANGO_DEBUG", "0")
os.environ.setdefault("DJANGO_HTTPS", "1")

from .settings import *  # noqa: E402, F403

DEBUG = False

if os.environ.get("DJANGO_AMVERA") == "1":
    if not ALLOWED_HOSTS:  # noqa: F405
        ALLOWED_HOSTS = [".amvera.io", "localhost", "127.0.0.1"]  # noqa: F405
    if not CSRF_TRUSTED_ORIGINS:  # noqa: F405
        CSRF_TRUSTED_ORIGINS = ["https://*.amvera.io"]  # noqa: F405
elif not ALLOWED_HOSTS:  # noqa: F405
    raise RuntimeError("Для production задайте DJANGO_ALLOWED_HOSTS (через запятую).")

SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "1") == "1"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_HSTS_PRELOAD", "0") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if find_spec("whitenoise") is not None:
    MIDDLEWARE = [
        MIDDLEWARE[0],  # noqa: F405
        "whitenoise.middleware.WhiteNoiseMiddleware",
        *MIDDLEWARE[1:],  # noqa: F405
    ]
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }
