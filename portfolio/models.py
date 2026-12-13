from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core.validators import validate_http_url, validate_image_size


class Tag(models.Model):
    """Тег проекта: Python, Arduino, робототехника и т.д."""

    name = models.CharField("Название", max_length=50, unique=True)

    class Meta:
        verbose_name = "Тег"
        verbose_name_plural = "Теги"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Project(models.Model):
    """Проект школьника в портфолио."""

    class Stage(models.TextChoices):
        IDEA = "idea", "Идея"
        IN_PROGRESS = "in_progress", "В разработке"
        DONE = "done", "Готов"

    class Status(models.TextChoices):
        PENDING = "pending", "На модерации"
        APPROVED = "approved", "Опубликован"
        REJECTED = "rejected", "Отклонён"

    title = models.CharField("Название", max_length=200)
    description = models.TextField("Описание", max_length=5000)
    github_url = models.URLField("Ссылка на GitHub", blank=True)
    demo_url = models.URLField("Ссылка на демо или видео", blank=True)
    image = models.ImageField(
        "Картинка",
        upload_to="projects/",
        blank=True,
        validators=[validate_image_size],
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
        verbose_name="Автор",
    )
    tags = models.ManyToManyField(
        Tag,
        blank=True,
        related_name="projects",
        verbose_name="Теги",
    )
    status = models.CharField(
        "Статус",
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    stage = models.CharField(
        "Этап",
        max_length=20,
        choices=Stage.choices,
        default=Stage.IN_PROGRESS,
    )
    mentor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="mentored_projects",
        verbose_name="Наставник",
    )
    moderator_comment = models.TextField("Комментарий модератора", blank=True)
    moderated_at = models.DateTimeField("Дата проверки", null=True, blank=True)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Дата изменения", auto_now=True)

    class Meta:
        verbose_name = "Проект"
        verbose_name_plural = "Проекты"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("portfolio:detail", args=[self.pk])


class Comment(models.Model):
    """Комментарий к проекту."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="Проект",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="Автор",
    )
    text = models.TextField("Текст", max_length=1000)
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    edited_at = models.DateTimeField("Дата правки", blank=True, null=True)

    class Meta:
        verbose_name = "Комментарий"
        verbose_name_plural = "Комментарии"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author.username}: {self.text[:30]}"


class Vote(models.Model):
    """Голос пользователя за проект."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="votes",
        verbose_name="Проект",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="votes",
        verbose_name="Пользователь",
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Голос"
        verbose_name_plural = "Голоса"
        constraints = [
            models.UniqueConstraint(fields=["project", "user"], name="unique_vote"),
        ]

    def __str__(self):
        return f"{self.user.username} -> {self.project.title}"


class Favorite(models.Model):
    """Проект, сохранённый пользователем в избранное."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorites",
        verbose_name="Пользователь",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="favorited_by",
        verbose_name="Проект",
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Избранное"
        verbose_name_plural = "Избранное"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "project"],
                name="unique_favorite",
            ),
        ]

    def __str__(self):
        return f"{self.user.username}: {self.project.title}"


class ProjectMember(models.Model):
    """Участие пользователя в команде проекта: приглашение, заявка или членство."""

    class Status(models.TextChoices):
        INVITED = 'invited', 'Приглашён автором'
        APPLIED = 'applied', 'Подал заявку'
        ACCEPTED = 'accepted', 'В команде'
        REJECTED = 'rejected', 'Заявка отклонена'
        DECLINED = 'declined', 'Отказался от приглашения'

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,
        related_name='members', verbose_name='Проект',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='project_memberships', verbose_name='Пользователь',
    )
    status = models.CharField(
        'Статус', max_length=10,
        choices=Status.choices, default=Status.INVITED,
    )
    message = models.TextField('Сообщение в заявке', max_length=500, blank=True)
    role = models.ForeignKey(
        'TeamRole', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='members', verbose_name='Роль в чате',
    )
    created_at = models.DateTimeField('Дата', auto_now_add=True)

    class Meta:
        verbose_name = 'Участник проекта'
        verbose_name_plural = 'Участники проектов'
        ordering = ['created_at']
        constraints = [
            models.UniqueConstraint(fields=['project', 'user'], name='unique_project_member'),
        ]

    def __str__(self):
        return f'{self.user.username} -> {self.project.title} ({self.get_status_display()})'

class TeamRole(models.Model):
    """Роль в команде проекта. Создатель сам задаёт роли и их разрешения."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,
        related_name='roles', verbose_name='Проект',
    )
    name = models.CharField('Название', max_length=40)
    can_write = models.BooleanField('Писать в чат', default=True)
    can_delete_messages = models.BooleanField('Удалять чужие сообщения', default=False)
    can_pin = models.BooleanField('Закреплять сообщения', default=False)
    is_default = models.BooleanField('Выдаётся новым участникам', default=False)

    class Meta:
        verbose_name = 'Роль в команде'
        verbose_name_plural = 'Роли в командах'
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['project', 'name'], name='unique_team_role_name'),
        ]

    def __str__(self):
        return f'{self.project.title}: {self.name}'


class ChatMessage(models.Model):
    """Сообщение в чате команды проекта."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,
        related_name='chat_messages', verbose_name='Проект',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='chat_messages', verbose_name='Автор',
    )
    text = models.TextField('Текст', max_length=1000)
    created_at = models.DateTimeField('Дата', auto_now_add=True)
    is_pinned = models.BooleanField('Закреплено', default=False)
    deleted_at = models.DateTimeField('Удалено', null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='deleted_chat_messages', verbose_name='Кто удалил',
    )

    class Meta:
        verbose_name = 'Сообщение чата'
        verbose_name_plural = 'Сообщения чата'
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.author.username}: {self.text[:30]}'

    def soft_delete(self, user):
        """«Мягкое» удаление: сообщение скрыто, но хранится как доказательство."""
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.is_pinned = False
        self.save(update_fields=['deleted_at', 'deleted_by', 'is_pinned'])


class ProjectUpdate(models.Model):
    """Запись в дневнике разработки (чекпоинт прогресса по проекту)."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="updates",
        verbose_name="Проект",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_updates",
        verbose_name="Автор записи",
    )
    title = models.CharField("Заголовок чекпоинта", max_length=120)
    body = models.TextField("Что сделали", max_length=1000)
    link = models.URLField(
        "Ссылка на релиз или коммит",
        blank=True,
        validators=[validate_http_url],
    )
    image = models.ImageField(
        "Скриншот",
        upload_to="project_updates/",
        blank=True,
        validators=[validate_image_size],
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Запись дневника разработки"
        verbose_name_plural = "Дневники разработки"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.project.title}: {self.title}"


class MentorReview(models.Model):
    """Экспертная рецензия наставника на опубликованный проект."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="mentor_reviews",
        verbose_name="Проект",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mentor_reviews",
        verbose_name="Наставник",
    )
    summary = models.CharField("Краткий вердикт", max_length=140)
    strengths = models.TextField("Что получилось хорошо", max_length=800)
    recommendations = models.TextField("Рекомендации к развитию", max_length=800)
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name = "Рецензия наставника"
        verbose_name_plural = "Рецензии наставников"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "author"],
                name="unique_mentor_review",
            ),
        ]

    def __str__(self):
        return f"{self.author.username} -> {self.project.title}"


class BoardTask(models.Model):
    """Задача команды проекта на орбитальной канбан-доске."""

    class Column(models.TextChoices):
        TODO = "todo", "Очередь"
        DOING = "doing", "В работе"
        DONE = "done", "Готово"

    class Priority(models.TextChoices):
        NORMAL = "normal", "Обычный"
        HIGH = "high", "Срочно"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="board_tasks",
        verbose_name="Проект",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_board_tasks",
        verbose_name="Постановщик",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_board_tasks",
        verbose_name="Исполнитель",
    )
    title = models.CharField("Задача", max_length=120)
    details = models.TextField("Подробности", max_length=600, blank=True)
    column = models.CharField(
        "Колонка",
        max_length=16,
        choices=Column.choices,
        default=Column.TODO,
    )
    priority = models.CharField(
        "Приоритет",
        max_length=16,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )
    devlog_entry = models.ForeignKey(
        ProjectUpdate,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="source_tasks",
        verbose_name="Запись в девлоге",
    )
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлена", auto_now=True)

    class Meta:
        verbose_name = "Задача команды"
        verbose_name_plural = "Задачи команд"
        ordering = ["priority", "-updated_at", "-id"]

    def __str__(self):
        return f"{self.project.title}: {self.title}"