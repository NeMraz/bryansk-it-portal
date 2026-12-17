import os
import secrets
import sys
from importlib.util import find_spec
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

_IS_TEST = "test" in sys.argv
_SAFE_CLI_CMD = (
    len(sys.argv) >= 2
    and sys.argv[1] in ("check", "makemigrations", "showmigrations", "help")
    and "--deploy" not in sys.argv
)
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

_PLACEHOLDER_SECRET_MARKERS = (
    "dev-only",
    "change-me",
    "placeholder",
    "insecure",
    "django-insecure",
    "your-secret",
    "example",
    "123456",
)


def validate_secret_key(key):
    """Запрещает запуск в production без стойкого уникального SECRET_KEY."""
    low = (key or "").strip().lower()
    if (
        not key
        or len(key) < 50
        or len(set(key)) < 5
        or any(marker in low for marker in _PLACEHOLDER_SECRET_MARKERS)
    ):
        raise RuntimeError(
            "Задайте стойкую переменную окружения DJANGO_SECRET_KEY "
            "(не короче 50 случайных символов и без шаблонных значений)."
        )


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG or _IS_TEST or _SAFE_CLI_CMD:
        SECRET_KEY = secrets.token_urlsafe(50)
    else:
        validate_secret_key(SECRET_KEY)
elif not DEBUG and not _IS_TEST and not _SAFE_CLI_CMD:
    validate_secret_key(SECRET_KEY)

ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core.apps.CoreConfig",
    "accounts",
    "portfolio",
    "team_board",
    "events",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.AdminRateLimitMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ForcePasswordChangeMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(os.environ.get("DJANGO_DB_PATH") or (BASE_DIR / "db.sqlite3")),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Куда отправлять пользователя после входа и выхода.
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

# Домены, с которых разрешены POST-запросы при работе через HTTPS.
CSRF_TRUSTED_ORIGINS = [
    origin
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin
]

# Включайте только после настройки HTTPS на сервере или прокси.
if os.environ.get("DJANGO_HTTPS") == "1":
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_HSTS_PRELOAD", "0") == "1"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "WARNING",
    },
}


# Кэш (для rate-limit в продакшне используйте Redis или DB cache)
_REDIS_URL = os.environ.get("DJANGO_REDIS_URL", "").strip()
if _REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": _REDIS_URL,
        }
    }
elif os.environ.get("DJANGO_DB_CACHE") == "1":
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": os.environ.get("DJANGO_DB_CACHE_TABLE", "core_cache_table"),
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

# IP доверенных обратных прокси (Nginx/Caddy/ingress) для корректного X-Forwarded-For
TRUSTED_PROXY_IPS = [
    ip.strip() for ip in os.environ.get("DJANGO_TRUSTED_PROXY_IPS", "").split(",") if ip.strip()
]

# Настройки SMTP и подтверждения email при регистрации
_EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "").strip()
if _EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = _EMAIL_HOST
    EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = os.environ.get("DJANGO_EMAIL_USE_TLS", "1") == "1"
else:
    EMAIL_BACKEND = os.environ.get(
        "DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
    )
DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_DEFAULT_FROM_EMAIL", "noreply@it-bryansk.local")
EMAIL_VERIFICATION_REQUIRED = (
    os.environ.get("DJANGO_REQUIRE_EMAIL_VERIFICATION", "1" if _EMAIL_HOST else "0") == "1"
)

# Политика 152-ФЗ и реквизиты оператора площадки
PRIVACY_POLICY_VERSION = "2026-12-13"
OPERATOR_NAME = os.environ.get(
    "DJANGO_OPERATOR_NAME",
    "Администрация региональной учебной платформы «IT-Брянск»",
)
OPERATOR_ADDRESS = os.environ.get(
    "DJANGO_OPERATOR_ADDRESS",
    "Российская Федерация, Брянская область",
)
OPERATOR_EMAIL = os.environ.get("DJANGO_OPERATOR_EMAIL", "").strip()

# Чат команд. На сервере по умолчанию выключен: включайте переменной
# окружения DJANGO_CHAT_ENABLED=1, когда организация-владелец это одобрит
CHAT_ENABLED = os.environ.get("DJANGO_CHAT_ENABLED", "1" if (DEBUG or _IS_TEST) else "0") == "1"

if not DEBUG and find_spec("whitenoise") is not None:
    MIDDLEWARE = [
        MIDDLEWARE[0],
        "whitenoise.middleware.WhiteNoiseMiddleware",
        *MIDDLEWARE[1:],
    ]
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }