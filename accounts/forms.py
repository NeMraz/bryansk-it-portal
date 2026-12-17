from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from core.images import optimize_uploaded_image
from core.validators import NoContactsFormMixin

from .models import PortfolioItem, Profile, ProfileComment, Skill, UserSkill


User = get_user_model()


class RegisterForm(NoContactsFormMixin, UserCreationForm):
    """Форма регистрации с проверкой возраста, контактов в логине и согласия."""

    no_contact_fields = ("username",)

    email = forms.EmailField(
        required=False,
        label="Email участника или родителя (не публикуется)",
        help_text="Используется только для связи по аккаунту и не отображается другим пользователям.",
    )
    birth_year = forms.IntegerField(
        label="Год рождения",
        min_value=1920,
        max_value=2100,
        help_text="Нужен для проверки минимального возраста и согласия законных представителей.",
    )
    agree = forms.BooleanField(
        label="Согласие на обработку персональных данных согласно Политике 152-ФЗ (до 14 лет даётся законным представителем)",
        error_messages={
            "required": "Без согласия регистрация невозможна.",
        },
    )
    guardian_consent = forms.BooleanField(
        required=False,
        label="Подтверждаю согласие родителя / законного представителя (обязательно до 18 лет по ст. 26 и 28 ГК РФ)",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if getattr(settings, "EMAIL_VERIFICATION_REQUIRED", False):
            self.fields["email"].required = True
            self.fields["email"].label = "Email участника или родителя (потребуется подтверждение)"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        return email

    def _post_clean(self):
        super()._post_clean()
        if "username" in self.errors:
            # Скрываем сообщение об уже занятом логине, чтобы не допускать перебора пользователей
            username_errs = self.errors.as_data().get("username", [])
            if any(getattr(e, "code", None) == "unique" for e in username_errs):
                del self.errors["username"]
                self.add_error(
                    None,
                    "Не удалось завершить регистрацию с указанными данными. Попробуйте другой логин или адрес почты.",
                )

    def clean(self):
        cleaned = super().clean()
        email = (cleaned.get("email") or "").strip().lower()
        if email and User.objects.filter(email__iexact=email).exists():
            # Не раскрываем отдельно, занят ли именно email или username
            self.add_error(
                None,
                "Не удалось завершить регистрацию с указанными данными. Попробуйте другой логин или адрес почты.",
            )
        birth_year = cleaned.get("birth_year")
        current_year = timezone.now().year
        if birth_year is not None:
            if birth_year > current_year:
                self.add_error("birth_year", "Укажите корректный год рождения.")
            else:
                age = current_year - birth_year
                if age < 7:
                    self.add_error("birth_year", "Регистрация на платформе доступна с 7 лет.")
                elif age < 14 and not cleaned.get("guardian_consent"):
                    self.add_error(
                        "guardian_consent",
                        "До 14 лет (ст. 28 ГК РФ) регистрацию и согласие родителя / законного представителя подтверждает взрослый.",
                    )
                elif age < 18 and not cleaned.get("guardian_consent"):
                    self.add_error(
                        "guardian_consent",
                        "Для пользователей от 14 до 18 лет (ст. 26 ГК РФ) требуется подтверждение согласия родителя или законного представителя.",
                    )
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data.get("email", "")
        if commit:
            user.save()
        return user


class ProfileForm(NoContactsFormMixin, forms.ModelForm):
    """Форма редактирования профиля школьника с настройками видимости."""

    no_contact_fields = ("school", "city", "interests", "about")

    class Meta:
        model = Profile
        fields = (
            "school",
            "city",
            "interests",
            "about",
            "avatar",
            "allow_comments",
            "show_school_city",
            "show_bio",
            "show_portfolio",
            "show_wall",
            "show_event_attendance",
        )

    def clean_avatar(self):
        return optimize_uploaded_image(self.cleaned_data.get("avatar"), max_size=(512, 512))


class DeleteAccountForm(forms.Form):
    """Подтверждение безвозвратного удаления аккаунта и личных данных."""

    password = forms.CharField(
        label="Текущий пароль для подтверждения",
        widget=forms.PasswordInput,
    )
    confirm = forms.BooleanField(
        label="Подтверждаю безвозвратное удаление аккаунта, профиля, проектов и сообщений",
        error_messages={"required": "Подтвердите удаление аккаунта."},
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        pw = self.cleaned_data.get("password", "")
        if self.user is not None and not self.user.check_password(pw):
            raise forms.ValidationError("Неверный пароль.")
        return pw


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


class PortfolioItemForm(NoContactsFormMixin, forms.ModelForm):
    """Форма записи мини-портфолио."""

    no_contact_fields = ('title', 'description')

    class Meta:
        model = PortfolioItem
        fields = ('kind', 'title', 'year', 'description', 'url')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}
        help_texts = {
            'url': 'Необязательно. Ссылка на работу, сертификат или страницу конкурса (http:// или https://).',
        }


class WallCommentForm(NoContactsFormMixin, forms.ModelForm):
    """Форма комментария на стене профиля."""

    no_contact_fields = ('text',)

    class Meta:
        model = ProfileComment
        fields = ('text',)
        labels = {'text': 'Ваш комментарий'}
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}


class ResendVerificationForm(forms.Form):
    """Запрос повторной отправки письма подтверждения email."""

    email = forms.EmailField(label="Email, указанный при регистрации")

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()