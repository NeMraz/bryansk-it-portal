from django import forms
from django.db.models import Q
from django.utils import timezone

from core.validators import NoContactsFormMixin
from accounts.models import Skill
from events.models import Event
from portfolio.models import Project

from .models import Response, TeamPost


class TeamPostForm(NoContactsFormMixin, forms.ModelForm):
    """Форма объявления. Статус и автора форма не принимает."""

    no_contact_fields = ("title", "looking_for", "description")

    class Meta:
        model = TeamPost
        fields = ('title', 'project', 'event', 'looking_for', 'skills', 'description')
        labels = {
            'project': 'Для какого проекта ищем (по желанию)',
            'event': 'На какое мероприятие собираете команду (по желанию)',
        }
        widgets = {
            'skills': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Выбрать можно только свои опубликованные проекты, но сохраняем уже привязанный проект
        queryset = Project.objects.none()
        if user is not None:
            proj_filter = Q(author=user, status=Project.Status.APPROVED)
            if self.instance and self.instance.pk and self.instance.project_id:
                proj_filter |= Q(pk=self.instance.project_id)
            queryset = Project.objects.filter(proj_filter)
        self.fields['project'].queryset = queryset
        self.fields['project'].required = False
        self.fields['skills'].queryset = Skill.objects.all()
        self.fields['skills'].required = False

        event_filter = Q(is_published=True, starts_at__gte=timezone.now())
        if self.instance and self.instance.pk and self.instance.event_id:
            event_filter |= Q(pk=self.instance.event_id)
        self.fields['event'].queryset = Event.objects.filter(event_filter).order_by('starts_at')
        self.fields['event'].required = False


class ResponseForm(NoContactsFormMixin, forms.ModelForm):
    """Форма отклика на объявление."""

    no_contact_fields = ("message",)

    class Meta:
        model = Response
        fields = ("message",)
        labels = {"message": "Сообщение автору"}
        widgets = {"message": forms.Textarea(attrs={"rows": 3})}
