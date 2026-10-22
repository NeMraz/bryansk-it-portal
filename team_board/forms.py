from django import forms

from portfolio.models import Project

from .models import Response, TeamPost


class TeamPostForm(forms.ModelForm):
    """Форма объявления. Статус и автора форма не принимает."""

    class Meta:
        model = TeamPost
        fields = ('title', 'project', 'looking_for', 'description')
        labels = {'project': 'Для какого проекта ищем (по желанию)'}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Выбрать можно только свои опубликованные проекты
        queryset = Project.objects.none()
        if user is not None:
            queryset = Project.objects.filter(author=user, status=Project.Status.APPROVED)
        self.fields['project'].queryset = queryset
        self.fields['project'].required = False


class ResponseForm(forms.ModelForm):
    """Форма отклика на объявление."""

    class Meta:
        model = Response
        fields = ("message",)
        labels = {"message": "Сообщение автору"}
        widgets = {"message": forms.Textarea(attrs={"rows": 3})}
