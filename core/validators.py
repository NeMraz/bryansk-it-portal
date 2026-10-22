from django.core.exceptions import ValidationError

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

def validate_image_size(file):
    """Не даём загружать слишком большие картинки."""
    if file.size > MAX_IMAGE_SIZE:
        raise ValidationError('Файл слишком большой. Максимум: 5 МБ.')

def validate_http_url(value):
    """Разрешаем только ссылки, начинающиеся с http:// или https://."""
    if not value.lower().startswith(('http://', 'https://')):
        raise ValidationError('Ссылка должна начинаться с http:// или https://')