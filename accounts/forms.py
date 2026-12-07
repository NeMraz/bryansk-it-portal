from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from core.images import optimize_uploaded_image

from .models import PortfolioItem, Profile, ProfileComment, Skill, UserSkill


User = get_user_model()


class RegisterForm(UserCreationForm):
    """Форма регистрации с явным согласием на обработку данных."""

    agree = forms.BooleanField(
        label="Я согласен(на) на обработку моих персональных данных",
        error_messages={
            "required": "Без согласия регистрация невозможна.",
        },
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)


class ProfileForm(forms.ModelForm):
    """Форма редактирования профиля школьника."""

    class Meta:
        model = Profile
        fields = ("school", "city", "interests", "about", "avatar", 'allow_comments')

    def clean_avatar(self):
        return optimize_uploaded_image(self.cleaned_data.get("avatar"), max_size=(512, 512))


class SkillForm(forms.Form):
    """Добавление навыка или смена уровня уже указанного."""

    skill = forms.ModelChoiceField(
        queryset=Skill.objects.all(),
        label='Навык',
        empty_label='Выберите навык',
    )
    level = forms.ChoiceField(label='Уровень', choices=UserSkill.Level.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Должно показывать типо категория и название
        self.fields['skill'].label_from_instance = (
            lambda obj: f'{obj.get_category_display()}: {obj.name}'
        )


class PortfolioItemForm(forms.ModelForm):
    """Форма записи мини-портфолио."""

    class Meta:
        model = PortfolioItem
        fields = ('kind', 'title', 'year', 'description', 'url')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}
        help_texts = {
            'url': 'Необязательно. Ссылка на работу, сертификат или страницу конкурса (http:// или https://).',
        }


class WallCommentForm(forms.ModelForm):
    """Форма комментария на стене профиля."""

    class Meta:
        model = ProfileComment
        fields = ('text',)
        labels = {'text': 'Ваш комментарий'}
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}