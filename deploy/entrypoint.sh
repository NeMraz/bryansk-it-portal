#!/bin/sh
set -e

python manage.py migrate --noinput

if [ "${DJANGO_DB_CACHE:-0}" = "1" ]; then
    python manage.py createcachetable >/dev/null 2>&1 || true
fi

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout "${GUNICORN_TIMEOUT:-60}"
