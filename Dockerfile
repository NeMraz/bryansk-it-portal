FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt "gunicorn>=22.0.0" "whitenoise>=6.6.0"

COPY . .

RUN mkdir -p /app/data /app/media /app/staticfiles \
    && sed -i 's/\r$//' /app/deploy/entrypoint.sh \
    && chmod +x /app/deploy/entrypoint.sh \
    && DJANGO_DEBUG=0 \
       DJANGO_ALLOWED_HOSTS=localhost \
       DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
       python manage.py collectstatic --noinput --verbosity 0 \
    && chown -R app:app /app

USER app

EXPOSE 8000

ENTRYPOINT ["/app/deploy/entrypoint.sh"]
