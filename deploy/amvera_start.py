"""Точка входа для деплоя IT-Брянск в облако Amvera (/data persistence + Gunicorn)."""

import os
import secrets
import subprocess
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


def ensure_amvera_env():
    """Настраивает переменные окружения и постоянное хранилище /data."""
    data_dir = Path(os.environ.get("DJANGO_DATA_DIR") or "/data")
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "media").mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("DJANGO_AMVERA", "1")
    os.environ.setdefault("DJANGO_DATA_DIR", str(data_dir))
    os.environ.setdefault("DJANGO_SERVE_MEDIA", "1")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_prod")
    os.environ.setdefault("DJANGO_CHAT_ENABLED", "1")

    if not os.environ.get("DJANGO_SECRET_KEY"):
        secret_file = data_dir / ".secret_key"
        if secret_file.exists():
            secret = secret_file.read_text(encoding="utf-8").strip()
        else:
            secret = secrets.token_urlsafe(50)
            secret_file.write_text(secret, encoding="utf-8")
            try:
                os.chmod(secret_file, 0o600)
            except OSError:
                pass
        os.environ["DJANGO_SECRET_KEY"] = secret


def run_manage(*args):
    """Запускает команду manage.py и завершается при ошибке."""
    subprocess.run([sys.executable, str(BASE_DIR / "manage.py"), *args], check=True)


def seed_initial_demo_if_empty():
    """Заполняет БД демо-данными только при первом запуске (когда пользователей ещё нет)."""
    if os.environ.get("DJANGO_SEED_DEMO", "1") != "1":
        return
    check_code = (
        "from django.contrib.auth import get_user_model; "
        "import sys; "
        "sys.exit(0 if get_user_model().objects.exists() else 1)"
    )
    res = subprocess.run([sys.executable, str(BASE_DIR / "manage.py"), "shell", "-c", check_code])
    if res.returncode != 0:
        print("База данных пуста — загружаем демо-данные (seed_demo)...", flush=True)
        run_manage("seed_demo", "--yes")


def main():
    ensure_amvera_env()
    os.chdir(BASE_DIR)

    run_manage("migrate", "--noinput")
    run_manage("collectstatic", "--noinput")
    seed_initial_demo_if_empty()

    port = os.environ.get("PORT", "8000")
    workers = os.environ.get("GUNICORN_WORKERS", "2")
    os.execvp(
        "gunicorn",
        [
            "gunicorn",
            "config.wsgi:application",
            "--bind",
            f"0.0.0.0:{port}",
            "--workers",
            workers,
            "--timeout",
            "60",
            "--access-logfile",
            "-",
            "--error-logfile",
            "-",
        ],
    )


if __name__ == "__main__":
    main()
