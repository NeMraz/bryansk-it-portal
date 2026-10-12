import secrets

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.crypto import get_random_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from core.decorators import perm_required
from core.models import AuditLog
from portfolio.models import Project, Vote
from core.roles import MANAGE_EVENTS, MODERATE, RESET_PASSWORDS

from .forms import ProfileForm, RegisterForm, SkillForm
from .models import Profile, UserSkill
from .stats import profile_stats


def register(request):
    """Зарегистрировать пользователя и сразу создать его профиль."""
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            Profile.objects.create(user=user)
            login(request, user)
            return redirect("accounts:profile", user_id=user.id)
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


def profile_detail(request, user_id):
    """Публичный профиль: данные, статистика, достижения, навыки и проекты."""
    owner = get_object_or_404(User, id=user_id)
    profile, _ = Profile.objects.get_or_create(user=owner)

    projects = (
        Project.objects
        .filter(author=owner, status=Project.Status.APPROVED)
        .annotate(votes_count=Count('votes'))
        .order_by('-created_at')
    )
    stats, badges = profile_stats(owner)
    stat_items = [
        ('Проектов', stats['projects']),
        ('Голосов получено', stats['votes_received']),
        ('Комментариев к проектам', stats['comments_received']),
        ('Комментариев написано', stats['comments_written']),
        ('Поддержал проектов', stats['votes_given']),
        ('Навыков', stats['skills']),
    ]
    return render(request, 'accounts/profile.html', {
        'owner': owner,
        'profile': profile,
        'projects': projects,
        'stats': stats,
        'stat_items': stat_items,
        'badges': badges,
        'skills': owner.skills.select_related('skill'),
    })

@login_required
def profile_edit(request):
    """Позволить вошедшему пользователю редактировать собственный профиль."""
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            return redirect("accounts:profile", user_id=request.user.id)
    else:
        form = ProfileForm(instance=profile)
    return render(request, "accounts/profile_edit.html", {"form": form})


class PasswordChangeView(auth_views.PasswordChangeView):
    """Смена пароля с сохранением сессии и снятием ограничения."""

    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("home")

    def form_valid(self, form):
        response = super().form_valid(form)
        Profile.objects.filter(user=self.request.user).update(
            must_change_password=False
        )
        messages.success(self.request, "Пароль изменён.")
        return response


def can_reset(actor, target):
    """Поддержка сбрасывает только пароли обычных учеников."""
    if target == actor or target.is_superuser:
        return False
    if actor.is_superuser:
        return True
    return not (
        target.is_staff
        or target.has_perm(MODERATE)
        or target.has_perm(MANAGE_EVENTS)
        or target.has_perm(RESET_PASSWORDS)
    )


@perm_required(RESET_PASSWORDS)
def password_reset_tool(request):
    """Ищет аккаунт для административного сброса пароля."""
    query = request.GET.get("q", "").strip()[:50]
    rows = []
    if query:
        found = User.objects.filter(username__icontains=query).order_by(
            "username"
        )[:20]
        rows = [(user, can_reset(request.user, user)) for user in found]
    return render(
        request,
        "accounts/password_reset_tool.html",
        {"query": query, "rows": rows},
    )


@perm_required(RESET_PASSWORDS)
@require_POST
@never_cache
def password_reset_do(request, user_id):
    """Выдаёт одноразовый временный пароль и требует его заменить."""
    target = get_object_or_404(User, pk=user_id)
    if not can_reset(request.user, target):
        raise PermissionDenied

    for _ in range(10):
        password = get_random_string(16)
        try:
            validate_password(password, user=target)
        except ValidationError:
            continue
        break
    else:
        raise RuntimeError("Не удалось сгенерировать пароль, прошедший проверки Django.")

    with transaction.atomic():
        profile, _ = Profile.objects.get_or_create(user=target)
        profile.must_change_password = True
        profile.save(update_fields=["must_change_password"])
        target.set_password(password)
        target.save(update_fields=["password"])
        AuditLog.objects.create(
            actor=request.user,
            action="password_reset",
            target=target.username,
        )

    token = secrets.token_urlsafe(24)
    reveals = request.session.get("_password_reset_reveals", {})
    reveals[token] = {"username": target.username, "password": password}
    request.session["_password_reset_reveals"] = dict(list(reveals.items())[-10:])
    return redirect(
        "accounts:password_reset_done",
        token=token,
    )


@perm_required(RESET_PASSWORDS)
@never_cache
def password_reset_done(request, token):
    """Показывает временный пароль один раз в сессии администратора."""
    reveals = request.session.get("_password_reset_reveals", {})
    reveal = reveals.pop(token, None)
    if reveal is None:
        raise Http404
    request.session["_password_reset_reveals"] = reveals
    return render(
        request,
        "accounts/password_reset_done.html",
        {
            "target_username": reveal["username"],
            "password": reveal["password"],
        },
    )


MAX_SKILLS = 50   # сколько навыков можно указать


@login_required
def skills_manage(request):
    """Мои навыки: список и форма добавления навыка или смены уровня."""
    if request.method == 'POST':
        form = SkillForm(request.POST)
        if form.is_valid():
            skill = form.cleaned_data['skill']
            level = form.cleaned_data['level']
            existing = UserSkill.objects.filter(user=request.user, skill=skill).first()
            if existing:
                existing.level = level
                existing.save(update_fields=['level'])
                messages.success(request, f'Уровень навыка «{skill.name}» обновлён.')
            elif request.user.skills.count() >= MAX_SKILLS:
                messages.error(request, f'Можно указать не больше {MAX_SKILLS} навыков.')
            else:
                UserSkill.objects.create(user=request.user, skill=skill, level=level)
                messages.success(request, f'Навык «{skill.name}» добавлен.')
            return redirect('accounts:skills')
    else:
        form = SkillForm()
    return render(request, 'accounts/skills.html', {
        'form': form,
        'user_skills': request.user.skills.select_related('skill'),
        'max_skills': MAX_SKILLS,
    })


@login_required
@require_POST
def skill_delete(request, pk):
    """Убирает навык из своего списка."""
    item = get_object_or_404(UserSkill, pk=pk, user=request.user)  # чужой навык: 404
    item.delete()
    messages.info(request, 'Навык убран.')
    return redirect('accounts:skills')