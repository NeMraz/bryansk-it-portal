from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Profile, Skill, UserSkill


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
        fields = ("school", "city", "interests", "about", "avatar")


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
        # В списке показываем «Категория: название»
        self.fields['skill'].label_from_instance = (
            lambda obj: f'{obj.get_category_display()}: {obj.name}'
        )