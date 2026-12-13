from django import forms

from core.images import optimize_uploaded_image
from core.validators import NoContactsFormMixin

from .models import Comment, MentorReview, Project, ProjectUpdate


class ProjectForm(NoContactsFormMixin, forms.ModelForm):
    """Форма создания и редактирования проекта."""

    no_contact_fields = ("title", "description")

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

    def clean_image(self):
        return optimize_uploaded_image(self.cleaned_data.get("image"), max_size=(1280, 1280))


class MentorReviewForm(NoContactsFormMixin, forms.ModelForm):
    """Форма экспертной рецензии наставника на проект."""

    no_contact_fields = ("summary", "strengths", "recommendations")

    class Meta:
        model = MentorReview
        fields = ("summary", "strengths", "recommendations")
        widgets = {
            "summary": forms.TextInput(attrs={"placeholder": "Например: Отличный прототип, усилить тесты"}),
            "strengths": forms.Textarea(attrs={"rows": 3}),
            "recommendations": forms.Textarea(attrs={"rows": 3}),
        }


class CommentForm(NoContactsFormMixin, forms.ModelForm):
    """Форма добавления комментария."""

    no_contact_fields = ("text",)

    class Meta:
        model = Comment
        fields = ("text",)
        labels = {"text": "Ваш комментарий"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}


class ModerationForm(forms.Form):
    """Форма модератора: комментарий для автора."""

    comment = forms.CharField(
        label="Комментарий для автора",
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 4, "maxlength": "1000"}),
        required=False,
    )


class ProjectUpdateForm(NoContactsFormMixin, forms.ModelForm):
    """Форма добавления чекпоинта в дневник разработки проекта."""

    no_contact_fields = ("title", "body")

    class Meta:
        model = ProjectUpdate
        fields = ("title", "body", "link", "image")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Например: Собрали первый прототип"}),
            "body": forms.Textarea(attrs={"rows": 3, "placeholder": "Что изменилось? Поддерживается Markdown."}),
            "link": forms.URLInput(attrs={"placeholder": "https://github.com/... (необязательно)"}),
        }

    def clean_image(self):
        return optimize_uploaded_image(self.cleaned_data.get("image"), max_size=(1280, 1280))


class MentorReviewForm(NoContactsFormMixin, forms.ModelForm):
    """Форма экспертной рецензии наставника на проект."""

    no_contact_fields = ("summary", "strengths", "recommendations")

    class Meta:
        model = MentorReview
        fields = ("summary", "strengths", "recommendations")
        widgets = {
            "summary": forms.TextInput(attrs={"placeholder": "Например: Отличный прототип, усилить тесты"}),
            "strengths": forms.Textarea(attrs={"rows": 3}),
            "recommendations": forms.Textarea(attrs={"rows": 3}),
        }
