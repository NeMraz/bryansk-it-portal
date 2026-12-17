import re

from django.core.exceptions import ValidationError

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

# Телефон: 10+ цифр (с разделителями). Почта: name@domain.tld. Прямые ссылки на мессенджеры.
PHONE_RE = re.compile(r'(?:\+?\d[\s\-()]*){10,}')
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
MESSENGER_LINK_RE = re.compile(
    r'(?:https?://)?(?:t\.me|telegram\.me|wa\.me|api\.whatsapp\.com|vk\.me|discord\.gg|discord\.com/invite)/\S+',
    re.IGNORECASE,
)


def validate_image_size(file):
    """Не даём загружать слишком большие картинки."""
    if file.size > MAX_IMAGE_SIZE:
        raise ValidationError('Файл слишком большой. Максимум: 5 МБ.')


def validate_http_url(value):
    """Разрешаем только ссылки, начинающиеся с http:// или https://."""
    if not value.lower().startswith(('http://', 'https://')):
        raise ValidationError('Ссылка должна начинаться с http:// или https://')


def has_personal_contacts(text):
    """True, если в тексте есть номер телефона, email или ссылка на личный мессенджер."""
    return bool(
        text
        and (
            PHONE_RE.search(text)
            or EMAIL_RE.search(text)
            or MESSENGER_LINK_RE.search(text)
        )
    )


def validate_no_personal_contacts(value):
    """Отклоняет публичный текст с номером телефона, email или ссылкой на мессенджер."""
    if has_personal_contacts(value):
        raise ValidationError(
            'Не указывайте номер телефона, email или ссылку на мессенджер — личные контакты запрещены в публичных полях.'
        )


class NoContactsFormMixin:
    """Блокирует телефоны, email и ссылки на мессенджеры в публичных текстовых полях формы."""

    no_contact_fields = ()

    def clean(self):
        cleaned = super().clean()
        for field_name in self.no_contact_fields:
            val = cleaned.get(field_name)
            if isinstance(val, str) and has_personal_contacts(val):
                self.add_error(
                    field_name,
                    'Не указывайте номер телефона, email или ссылку на мессенджер — личные контакты запрещены в публичных полях.',
                )
        return cleaned