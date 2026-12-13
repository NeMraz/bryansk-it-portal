import re

from django.core.exceptions import ValidationError

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

# Телефон: 10+ цифр (с разделителями). Почта: name@domain.tld
PHONE_RE = re.compile(r'(?:\+?\d[\s\-()]*){10,}')
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def validate_image_size(file):
    """Не даём загружать слишком большие картинки."""
    if file.size > MAX_IMAGE_SIZE:
        raise ValidationError('Файл слишком большой. Максимум: 5 МБ.')


def validate_http_url(value):
    """Разрешаем только ссылки, начинающиеся с http:// или https://."""
    if not value.lower().startswith(('http://', 'https://')):
        raise ValidationError('Ссылка должна начинаться с http:// или https://')


def has_personal_contacts(text):
    """True, если в тексте похоже на номер телефона или адрес почты."""
    return bool(text and (PHONE_RE.search(text) or EMAIL_RE.search(text)))


def validate_no_personal_contacts(value):
    """Отклоняет публичный текст с номером телефона или адресом почты."""
    if has_personal_contacts(value):
        raise ValidationError(
            'Не указывайте номер телефона или адрес почты — личные контакты запрещены в публичных полях.'
        )


class NoContactsFormMixin:
    """Блокирует номера телефонов и email в перечисленных публичных текстовых полях формы."""

    no_contact_fields = ()

    def clean(self):
        cleaned = super().clean()
        for field_name in self.no_contact_fields:
            val = cleaned.get(field_name)
            if isinstance(val, str) and has_personal_contacts(val):
                self.add_error(
                    field_name,
                    'Не указывайте номер телефона или адрес почты — личные контакты запрещены в публичных полях.',
                )
        return cleaned