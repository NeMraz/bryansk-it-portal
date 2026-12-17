"""Создаёт архивную копию SQLite-базы и загруженных файлов."""

import sqlite3
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


def make_backup(db_path, media_root, output_dir):
    """Создаёт zip с базой и media; возвращает путь к готовому архиву."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = timezone.localtime().strftime("%Y-%m-%d_%H-%M-%S_%f")
    archive_path = output_dir / f"backup-{stamp}.zip"

    temporary_archive = None
    try:
        with tempfile.TemporaryDirectory() as temporary_dir:
            db_copy = Path(temporary_dir) / "db.sqlite3"
            source = sqlite3.connect(str(db_path))
            target = sqlite3.connect(str(db_copy))
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()

            with tempfile.NamedTemporaryFile(
                prefix=".backup-",
                suffix=".tmp",
                dir=output_dir,
                delete=False,
            ) as temporary_file:
                temporary_archive = Path(temporary_file.name)

            with zipfile.ZipFile(
                temporary_archive,
                "w",
                compression=zipfile.ZIP_DEFLATED,
            ) as archive:
                archive.write(db_copy, "db.sqlite3")
                media = Path(media_root)
                if media.is_dir():
                    for file_path in media.rglob("*"):
                        if file_path.is_file():
                            archive.write(
                                file_path,
                                Path("media") / file_path.relative_to(media),
                            )

        temporary_archive.replace(archive_path)
    except (OSError, sqlite3.Error, zipfile.BadZipFile):
        if temporary_archive is not None:
            temporary_archive.unlink(missing_ok=True)
        raise

    return archive_path


def prune_old_backups(folder, keep):
    """Оставляет `keep` новых архивов и удаляет более старые."""
    if keep < 1:
        raise ValueError("Для сохранения последней копии --keep должен быть не меньше 1.")

    archives = sorted(Path(folder).glob("backup-*.zip"))
    old_archives = archives[:-keep]
    for archive_path in old_archives:
        archive_path.unlink()
    return len(old_archives)


def _ensure_safe_output_dir(output_dir):
    resolved = Path(output_dir).resolve()
    for forbidden_root in (settings.MEDIA_ROOT, settings.STATIC_ROOT):
        if not forbidden_root:
            continue
        forbidden = Path(forbidden_root).resolve()
        if resolved == forbidden or resolved.is_relative_to(forbidden):
            raise CommandError(
                "Нельзя сохранять резервные копии внутри MEDIA_ROOT или STATIC_ROOT."
            )


class Command(BaseCommand):
    help = "Создаёт резервную копию SQLite и папки media в zip-архиве."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default=str(settings.BASE_DIR / "backups"),
            help="Папка для архивов (вне media/ и static/).",
        )
        parser.add_argument(
            "--keep",
            type=int,
            default=8,
            help="Сколько последних архивов хранить (не меньше 1).",
        )

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if "sqlite3" not in database["ENGINE"]:
            raise CommandError(
                "Команда работает с SQLite. Для PostgreSQL используйте pg_dump."
            )
        if options["keep"] < 1:
            raise CommandError("--keep должен быть не меньше 1.")

        _ensure_safe_output_dir(options["output"])

        db_path = Path(database["NAME"])
        if not db_path.is_file():
            raise CommandError(f"Файл базы данных не найден: {db_path}")

        try:
            archive_path = make_backup(
                db_path,
                settings.MEDIA_ROOT,
                options["output"],
            )
            removed = prune_old_backups(options["output"], options["keep"])
        except (OSError, sqlite3.Error, zipfile.BadZipFile, ValueError) as error:
            raise CommandError(f"Не удалось создать резервную копию: {error}") from error

        size_mb = archive_path.stat().st_size / (1024 * 1024)
        self.stdout.write(
            self.style.SUCCESS(f"Готово: {archive_path} ({size_mb:.1f} МБ)")
        )
        if removed:
            self.stdout.write(f"Удалено старых архивов: {removed}")
        self.stdout.write("Архив содержит пользовательские данные. Храните его безопасно.")
