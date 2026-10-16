from django import forms

from .models import ChatMessage, TeamRole


class ChatMessageForm(forms.ModelForm):
    """Форма сообщения в чате."""

    class Meta:
        model = ChatMessage
        fields = ('text',)
        labels = {'text': 'Ваше сообщение'}
        widgets = {
            'text': forms.Textarea(attrs={'rows': 3, 'id': 'chat-text', 'maxlength': 1000}),
        }


class TeamRoleForm(forms.ModelForm):
    """Форма роли: название и разрешения."""

    class Meta:
        model = TeamRole
        fields = ('name', 'can_write', 'can_delete_messages', 'can_pin', 'is_default')

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        taken = TeamRole.objects.filter(project=self.project, name__iexact=name)
        taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError('Роль с таким названием уже есть.')
        return name