from django.conf import settings
from django.db import models


class Report(models.Model):
    """Жалоба на проект, комментарий, объявление или отклик."""

    class Kind(models.TextChoices):
        PROJECT = "project", "Проект"
        COMMENT = "comment", "Комментарий"
        TEAM_POST = "team_post", "Объявление"
        RESPONSE = "response", "Отклик"
        PORTFOLIO_ITEM = 'portfolio_item', 'Запись портфолио'
        PROFILE_COMMENT = 'profile_comment', 'Комментарий в профиле'
        CHAT_MESSAGE = 'chat_message', 'Сообщение в чате'
        TEAM_APPLICATION = 'team_application', 'Заявка в команду'
        PROFILE = 'profile', 'Профиль / аватар'

    class Reason(models.TextChoices):
        SPAM = "spam", "Спам или реклама"
        ABUSE = "abuse", "Оскорбления"
        PERSONAL = "personal", "Личные данные"
        INAPPROPRIATE = "inappropriate", "Неподходящее содержание"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        NEW = "new", "Новая"
        RESOLVED = "resolved", "Рассмотрена"
        DISMISSED = "dismissed", "Нарушений нет"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports",
        verbose_name="Кто пожаловался",
    )
    kind = models.CharField("Тип материала", max_length=20, choices=Kind.choices)
    object_id = models.PositiveIntegerField("ID материала")
    reason = models.CharField("Причина", max_length=20, choices=Reason.choices)
    details = models.TextField("Пояснение", max_length=500, blank=True)
    status = models.CharField(
        "Статус",
        max_length=10,
        choices=Status.choices,
        default=Status.NEW,
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="handled_reports",
        verbose_name="Кто рассмотрел",
    )
    handled_at = models.DateTimeField("Дата решения", null=True, blank=True)

    class Meta:
        verbose_name = "Жалоба"
        verbose_name_plural = "Жалобы"
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "kind", "object_id"],
                condition=models.Q(status="new"),
                name="unique_open_report",
            ),
        ]
        permissions = [
            (
                "moderate_content",
                "Может модерировать проекты, объявления, комментарии и жалобы",
            ),
            ("reset_passwords", "Может сбрасывать пароли школьникам"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} #{self.object_id}: {self.get_reason_display()}"


class Notification(models.Model):
    """Уведомление пользователя о событиях на платформе."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Кому",
    )
    text = models.CharField("Текст", max_length=255)
    url = models.CharField("Адрес", max_length=300)
    is_read = models.BooleanField("Прочитано", default=False)
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient.username}: {self.text[:40]}"


class AuditLog(models.Model):
    """Журнал важных административных действий."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="audit_actions",
        verbose_name="Кто сделал",
    )
    action = models.CharField("Действие", max_length=50)
    target = models.CharField("Логин, к которому относится действие", max_length=150)
    created_at = models.DateTimeField("Время", auto_now_add=True)

    class Meta:
        verbose_name = "Запись журнала"
        verbose_name_plural = "Журнал действий"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} {self.action}: {self.target}"
