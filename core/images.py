from io import BytesIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile, UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError, features


def optimize_uploaded_image(uploaded, max_size=(1280, 1280), quality=84):
    """Уменьшает загруженное изображение, переводит в WebP/JPEG и удаляет EXIF-метаданные."""
    if not uploaded or not isinstance(uploaded, UploadedFile):
        return uploaded

    try:
        uploaded.seek(0)
        with Image.open(uploaded) as raw_img:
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
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError("Загрузите корректное изображение (PNG, JPEG, WebP или GIF).")

    return SimpleUploadedFile(filename, buf.getvalue(), content_type=content_type)


def delete_stored_file(storage, name):
    """Безопасно удаляет файл из storage по имени, не падая при ошибках ФС."""
    if not storage or not name:
        return
    try:
        storage.delete(name)
    except OSError:
        pass
