from django.conf import settings
from django.db import models

from core.validators import validate_image_size


class Profile(models.Model):
    """Профиль школьника. Расширяет встроенного пользователя Django."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Пользователь",
    )
    school = models.CharField("Школа или центр", max_length=200, blank=True)
    city = models.CharField("Город", max_length=100, blank=True)
    interests = models.CharField("Интересы", max_length=200, blank=True)
    about = models.TextField("О себе", blank=True)
    must_change_password = models.BooleanField(
        "Нужно сменить пароль",
        default=False,
    )
    avatar = models.ImageField(
        "Аватар",
        upload_to="avatars/",
        blank=True,
        validators=[validate_image_size],
    )

    class Meta:
        verbose_name = "Профиль"
        verbose_name_plural = "Профили"

    def __str__(self):
        return f"Профиль {self.user.username}"

class Skill(models.Model):
    """Навык из каталога: язык программирования, технология, инструмент."""

    class Category(models.TextChoices):
        LANGUAGE = 'language', 'Языки программирования'
        TECH = 'tech', 'Технологии и инструменты'
        HARDWARE = 'hardware', 'Электроника и робототехника'
        DESIGN = 'design', 'Дизайн и графика'
        OTHER = 'other', 'Другое'

    name = models.CharField('Название', max_length=60, unique=True)
    category = models.CharField(
        'Категория', max_length=20,
        choices=Category.choices, default=Category.OTHER,
    )

    class Meta:
        verbose_name = 'Навык'
        verbose_name_plural = 'Каталог навыков'
        ordering = ['category', 'name']

    def __str__(self):
        return self.name


class UserSkill(models.Model):
    """Навык пользователя с уровнем владения."""

    class Level(models.TextChoices):
        BEGINNER = 'beginner', 'Начальный'
        INTERMEDIATE = 'intermediate', 'Средний'
        ADVANCED = 'advanced', 'Продвинутый'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='skills', verbose_name='Пользователь',
    )
    skill = models.ForeignKey(
        Skill, on_delete=models.CASCADE,
        related_name='user_skills', verbose_name='Навык',
    )
    level = models.CharField(
        'Уровень', max_length=20,
        choices=Level.choices, default=Level.BEGINNER,
    )

    class Meta:
        verbose_name = 'Навык пользователя'
        verbose_name_plural = 'Навыки пользователей'
        ordering = ['skill__category', 'skill__name']
        constraints = [
            models.UniqueConstraint(fields=['user', 'skill'], name='unique_user_skill'),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.skill.name} ({self.get_level_display()})'