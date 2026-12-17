from io import BytesIO
from pathlib import Path
import warnings

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile, UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError, features

ALLOWED_IMAGE_FORMATS = frozenset({"PNG", "JPEG", "WEBP", "GIF"})
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 10_000
_IMAGE_ERR = "Загрузите корректное изображение (PNG, JPEG, WebP или GIF)."


def optimize_uploaded_image(uploaded, max_size=(1280, 1280), quality=84):
    """Проверяет формат и размеры до декодирования, уменьшает, переводит в WebP/JPEG и удаляет EXIF."""
    if not uploaded or not isinstance(uploaded, UploadedFile):
        return uploaded

    previous_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            uploaded.seek(0)
            with Image.open(uploaded) as raw_img:
                fmt = (raw_img.format or "").upper()
                if fmt not in ALLOWED_IMAGE_FORMATS:
                    raise ValidationError(_IMAGE_ERR)

                width, height = raw_img.size
                if (
                    width <= 0
                    or height <= 0
                    or width > MAX_IMAGE_DIMENSION
                    or height > MAX_IMAGE_DIMENSION
                    or (width * height) > MAX_IMAGE_PIXELS
                ):
                    raise ValidationError(
                        "Изображение слишком большого разрешения (максимум 25 Мп и 10000 px по стороне)."
                    )

                img = ImageOps.exif_transpose(raw_img)
                has_alpha = img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info
                )
                target_mode = "RGBA" if has_alpha else "RGB"
                if img.mode != target_mode:
                    img = img.convert(target_mode)
                else:
                    # Копируем пиксели без словаря info/EXIF.
                    img = img.copy()
                img.info = {}
                img.thumbnail(max_size, Image.Resampling.LANCZOS)

                buf = BytesIO()
                stem = Path(uploaded.name or "image").stem or "image"
                if features.check("webp"):
                    img.save(buf, format="WEBP", quality=quality, method=4)
                    filename = f"{stem}.webp"
                    content_type = "image/webp"
                else:
                    if img.mode == "RGBA":
                        img = img.convert("RGB")
                    img.save(buf, format="JPEG", quality=quality, optimize=True)
                    filename = f"{stem}.jpg"
                    content_type = "image/jpeg"
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise ValidationError(_IMAGE_ERR)
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit

    return SimpleUploadedFile(filename, buf.getvalue(), content_type=content_type)


def delete_stored_file(storage, name):
    """Безопасно удаляет файл из storage по имени, не падая при ошибках ФС."""
    if not storage or not name:
        return
    try:
        storage.delete(name)
    except OSError:
        pass
