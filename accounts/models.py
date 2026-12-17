from urllib.parse import urlparse

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.validators import validate_http_url, validate_image_size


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
    about = models.TextField("О себе", max_length=2000, blank=True)
    must_change_password = models.BooleanField(
        "Нужно сменить пароль",
        default=False,
    )
    allow_comments = models.BooleanField('Разрешить комментарии в моём профиле', default=True)
    show_school_city = models.BooleanField('Показывать школу и город участникам', default=False)
    show_bio = models.BooleanField('Показывать интересы и «о себе»', default=False)
    show_portfolio = models.BooleanField('Показывать мини-портфолио', default=False)
    show_wall = models.BooleanField('Показывать стену комментариев', default=False)
    show_event_attendance = models.BooleanField(
        'Показывать меня в списках участников событий',
        default=False,
    )
    email_verified = models.BooleanField('Email подтверждён', default=False)
    birth_year = models.PositiveSmallIntegerField(
        'Год рождения',
        null=True,
        blank=True,
        validators=[MinValueValidator(1920), MaxValueValidator(2100)],
    )
    guardian_consent = models.BooleanField(
        'Согласие родителя / законного представителя',
        default=False,
    )
    consent_given_at = models.DateTimeField(
        'Дата согласия на обработку ПДн',
        null=True,
        blank=True,
    )
    guardian_consent_at = models.DateTimeField(
        'Дата согласия законного представителя',
        null=True,
        blank=True,
    )
    distribution_consent_at = models.DateTimeField(
        'Дата согласия на распространение ПДн (ст. 10.1)',
        null=True,
        blank=True,
    )
    policy_version = models.CharField(
        'Редакция политики ПДн',
        max_length=20,
        blank=True,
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


class PortfolioItem(models.Model):
    """Запись мини-портфолио: достижение или работа вне платформы."""

    class Kind(models.TextChoices):
        CONTEST = 'contest', 'Конкурс или олимпиада'
        COURSE = 'course', 'Курс или обучение'
        AWARD = 'award', 'Сертификат или награда'
        WORK = 'work', 'Работа вне платформы'
        OTHER = 'other', 'Другое'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='portfolio_items', verbose_name='Пользователь',
    )
    kind = models.CharField('Тип', max_length=20, choices=Kind.choices, default=Kind.WORK)
    title = models.CharField('Название', max_length=120)
    year = models.PositiveSmallIntegerField(
        'Год', validators=[MinValueValidator(2000), MaxValueValidator(2100)],
    )
    description = models.TextField('Описание', max_length=500, blank=True)
    url = models.URLField('Ссылка', blank=True, validators=[validate_http_url])
    created_at = models.DateTimeField('Дата добавления', auto_now_add=True)

    class Meta:
        verbose_name = 'Запись портфолио'
        verbose_name_plural = 'Записи портфолио'
        ordering = ['-year', '-created_at']

    def __str__(self):
        return f'{self.user.username}: {self.title}'

    @property
    def url_domain(self):
        """Сайт, на который ведёт ссылка (показываем рядом со ссылкой)."""
        return urlparse(self.url).netloc


class ProfileComment(models.Model):
    """Комментарий на «стене» публичного профиля."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='wall_comments', verbose_name='Чей профиль',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='written_wall_comments', verbose_name='Автор',
    )
    text = models.TextField('Текст', max_length=500)
    created_at = models.DateTimeField('Дата', auto_now_add=True)
    edited_at = models.DateTimeField('Изменён', null=True, blank=True)

    class Meta:
        verbose_name = 'Комментарий в профиле'
        verbose_name_plural = 'Комментарии в профилях'
        ordering = ['-created_at']   # сверху выносит

    def __str__(self):
        return f'{self.author.username} -> {self.owner.username}: {self.text[:30]}'


class EmailVerificationToken(models.Model):
    """Одноразовый хешированный токен подтверждения email."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_verification_tokens",
        verbose_name="Пользователь",
    )
    token_hash = models.CharField("Хеш токена (SHA-256)", max_length=64, unique=True)
    email = models.EmailField("Подтверждаемый email")
    expires_at = models.DateTimeField("Истекает")
    used_at = models.DateTimeField("Использован", null=True, blank=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Токен подтверждения email"
        verbose_name_plural = "Токены подтверждения email"

    def __str__(self):
        return f"{self.user.username} ({self.expires_at:%Y-%m-%d %H:%M})"