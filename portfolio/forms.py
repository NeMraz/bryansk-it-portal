from django import forms

from .models import Comment, Project


class ProjectForm(forms.ModelForm):
    """Форма создания и редактирования проекта."""

    class Meta:
        model = Project
        fields = (
            "title",
            "description",
            "stage",
            "github_url",
            "demo_url",
            "image",
            "tags",
        )
        widgets = {
            "tags": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["stage"].required = False
        if not self.is_bound and self.instance._state.adding:
            self.initial.setdefault("stage", Project.Stage.IN_PROGRESS)

    def clean_stage(self):
        return self.cleaned_data.get("stage") or Project.Stage.IN_PROGRESS


class CommentForm(forms.ModelForm):
    """Форма добавления комментария."""

    class Meta:
        model = Comment
        fields = ("text",)
        labels = {"text": "Ваш комментарий"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}


class ModerationForm(forms.Form):
    """Форма модератора: комментарий для автора."""

    comment = forms.CharField(
        label="Комментарий для автора",
        widget=forms.Textarea(attrs={"rows": 4}),
        required=False,
    )
