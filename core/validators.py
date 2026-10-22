from django.core.exceptions import ValidationError


MAX_IMAGE_SIZE = 5 * 1024 * 1024


def validate_image_size(file):
    """Ограничивает размер загружаемого изображения пятью мегабайтами.

    Само по себе поле ImageField уже проверяет, что файл — настоящая
    картинка (через Pillow), поэтому здесь остаётся только лимит размера.
    """
    if file.size > MAX_IMAGE_SIZE:
<<<<<<< HEAD
        raise ValidationError("Файл слишком большой. Максимум: 5 МБ.")

def validate_http_url(value):
    """Разрешаем только ссылки, начинающиеся с http:// или https://."""
    if not value.lower().startswith(('http://', 'https://')):
        raise ValidationError('Ссылка должна начинаться с http:// или https://')
=======
        raise ValidationError("Файл слишком большой. Максимум: 5 МБ.")
>>>>>>> 79ff2e0eed52855cdf703703aa8dfc29af14c81e
