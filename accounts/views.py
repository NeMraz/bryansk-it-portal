import secrets

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from core.decorators import perm_required
from core.editing import EDIT_WINDOW_MINUTES, can_edit, mark_editable
from core.images import delete_stored_file
from core.models import AuditLog
from core.notifications import notify
from core.roles import MANAGE_EVENTS, MODERATE, RESET_PASSWORDS, is_mentor
from core.throttle import too_many
from portfolio.models import Project, ProjectMember, Vote

from .forms import (PortfolioItemForm, ProfileForm, RegisterForm, SkillForm,
                    WallCommentForm)
from .models import PortfolioItem, Profile, ProfileComment, Skill, UserSkill
from .stats import profile_stats


RADAR_AXIS_LABELS = {
    Skill.Category.LANGUAGE: "Языки",
    Skill.Category.TECH: "Технологии",
    Skill.Category.HARDWARE: "Железо / IoT",
    Skill.Category.DESIGN: "Дизайн",
    Skill.Category.OTHER: "Управление",
}

LEVEL_WEIGHTS = {
    UserSkill.Level.BEGINNER: 1,
    UserSkill.Level.INTERMEDIATE: 2,
    UserSkill.Level.ADVANCED: 3,
}


def _build_skill_radar(user):
    """Формирует данные для 5-осевого радара компетенций участника."""
    by_cat = {cat: [] for cat, _ in Skill.Category.choices}
    for us in user.skills.select_related("skill"):
        by_cat.setdefault(us.skill.category, []).append(us)

    axes = []
    for cat, _ in Skill.Category.choices:
        items = by_cat.get(cat, [])
        raw = sum(LEVEL_WEIGHTS.get(us.level, 1) for us in items)
        score = min(100, round(raw / 9 * 100)) if raw else 0
        axes.append({
            "id": cat,
            "label": RADAR_AXIS_LABELS.get(cat, cat),
            "score": score,
            "count": len(items),
            "skills": [
                {"name": us.skill.name, "level": us.get_level_display()}
                for us in items
            ],
        })
    return axes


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
    """Публичный профиль: данные, статистика, навыки, портфолио, проекты и стена."""
    owner = get_object_or_404(User, id=user_id)
    profile, _ = Profile.objects.get_or_create(user=owner)

    projects = (
        Project.objects
        .filter(
            Q(author=owner)
            | Q(members__user=owner, members__status=ProjectMember.Status.ACCEPTED),
            status=Project.Status.APPROVED,
        )
        .annotate(votes_count=Count('votes', distinct=True))
        .distinct()
        .order_by('-created_at')
    )
    stats, badges = profile_stats(owner)
    stat_items = [
        ('В командах проектов', stats['teams']),
        ('Проектов', stats['projects']),
        ('Голосов получено', stats['votes_received']),
        ('Комментариев к проектам', stats['comments_received']),
        ('Комментариев написано', stats['comments_written']),
        ('Поддержал проектов', stats['votes_given']),
        ('Навыков', stats['skills']),
    ]
    wall_comments = mark_editable(
        list(owner.wall_comments.select_related('author')[:30]), request.user
    )
    owner_is_mentor = is_mentor(owner)
    mentored_projects = (
        owner.mentored_projects.filter(status=Project.Status.APPROVED)
        .annotate(votes_count=Count('votes', distinct=True))
        .order_by('-created_at')
        if owner_is_mentor
        else Project.objects.none()
    )
    user_skills = list(owner.skills.select_related('skill'))
    owner_radar = _build_skill_radar(owner)
    viewer_radar = (
        _build_skill_radar(request.user)
        if request.user.is_authenticated and request.user != owner
        else None
    )
    radar_payload = {
        "axes": owner_radar,
        "viewer": viewer_radar,
        "viewer_name": request.user.username if viewer_radar else "",
    }
    passport_data = {
        "username": owner.username,
        "initial": owner.username[:1].upper(),
        "avatar_url": profile.avatar.url if profile.avatar else "",
        "role": "Наставник" if owner_is_mentor else "Участник",
        "city": profile.city or "Брянск",
        "school": profile.school or "IT-Брянск",
        "joined": owner.date_joined.strftime("%m.%Y"),
        "profile_url": request.build_absolute_uri(
            reverse("accounts:profile", args=[owner.pk])
        ),
        "badges": [f"{emoji} {name}" for emoji, name in badges[:3]],
        "skills": [us.skill.name for us in user_skills[:6]],
        "stats": [
            {"label": "Проекты", "value": stats["projects"]},
            {"label": "В командах", "value": stats["teams"]},
            {"label": "Голоса", "value": stats["votes_received"]},
            {"label": "Навыки", "value": stats["skills"]},
        ],
    }
    return render(request, 'accounts/profile.html', {
        'owner': owner,
        'profile': profile,
        'projects': projects,
        'mentored_projects': mentored_projects,
        'owner_is_mentor': owner_is_mentor,
        'stats': stats,
        'stat_items': stat_items,
        'badges': badges,
        'skills': user_skills,
        'portfolio_items': owner.portfolio_items.all(),
        'wall_comments': wall_comments,
        'wall_form': WallCommentForm(),
        'radar_payload': radar_payload,
        'passport_data': passport_data,
    })

@login_required
def profile_edit(request):
    """Позволить вошедшему пользователю редактировать собственный профиль."""
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        old_avatar_name = profile.avatar.name if profile.avatar else ""
        old_storage = profile.avatar.storage if profile.avatar else None
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            updated = form.save()
            new_avatar_name = updated.avatar.name if updated.avatar else ""
            if old_avatar_name and old_avatar_name != new_avatar_name:
                delete_stored_file(old_storage, old_avatar_name)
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


MAX_PORTFOLIO_ITEMS = 10


@login_required
def portfolio_manage(request):
    """Мини-портфолио: список моих записей и форма добавления."""
    form = PortfolioItemForm(
        request.POST or None, initial={'year': timezone.localdate().year}
    )
    if request.method == 'POST':
        if request.user.portfolio_items.count() >= MAX_PORTFOLIO_ITEMS:
            messages.error(
                request,
                f'В мини-портфолио можно разместить не больше {MAX_PORTFOLIO_ITEMS} записей.'
            )
            return redirect('accounts:portfolio')
        if too_many(PortfolioItem.objects.filter(user=request.user), limit=5, minutes=60):
            messages.error(request, 'Вы добавили слишком много записей за час. Попробуйте позже.')
            return redirect('accounts:portfolio')
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, 'Запись добавлена в мини-портфолио.')
            return redirect('accounts:portfolio')
    return render(request, 'accounts/portfolio.html', {
        'form': form,
        'items': request.user.portfolio_items.all(),
        'max_items': MAX_PORTFOLIO_ITEMS,
    })


@login_required
def portfolio_edit(request, pk):
    """Редактирование своей записи портфолио."""
    item = get_object_or_404(PortfolioItem, pk=pk, user=request.user)  # чужая: 404
    form = PortfolioItemForm(request.POST or None, instance=item)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Запись обновлена.')
        return redirect('accounts:portfolio')
    return render(request, 'core/edit_text.html', {
        'title': 'Изменить запись портфолио',
        'form': form,
        'cancel_url': reverse('accounts:portfolio'),
    })


@login_required
@require_POST
def portfolio_delete(request, pk):
    """Удаление своей записи портфолио."""
    item = get_object_or_404(PortfolioItem, pk=pk, user=request.user)
    item.delete()
    messages.info(request, 'Запись удалена.')
    return redirect('accounts:portfolio')


@login_required
@require_POST
def wall_comment_create(request, user_id):
    """Комментарий на стене профиля."""
    owner = get_object_or_404(User, pk=user_id)
    profile, _ = Profile.objects.get_or_create(user=owner)
    url = reverse('accounts:profile', args=[owner.id]) + '#wall'

    if not profile.allow_comments:
        messages.error(request, 'Владелец профиля отключил комментарии.')
    elif too_many(ProfileComment.objects.filter(author=request.user), limit=5, minutes=1):
        messages.error(request, 'Вы пишете слишком часто. Подождите минуту.')
    else:
        form = WallCommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.owner = owner
            comment.author = request.user
            comment.save()
            notify(owner, f'{request.user.username} оставил(а) комментарий в вашем профиле',
                   url, actor=request.user)
        else:
            messages.error(request, 'Комментарий пустой или длиннее 500 символов.')
    return redirect(url)


@login_required
@require_POST
def wall_comment_delete(request, pk):
    """Удалить комментарий может автор, владелец профиля или модератор."""
    comment = get_object_or_404(ProfileComment, pk=pk)
    allowed = (
        request.user in (comment.author, comment.owner)
        or request.user.has_perm(MODERATE)
    )
    if not allowed:
        raise PermissionDenied
    owner_id = comment.owner_id
    comment.delete()
    return redirect(reverse('accounts:profile', args=[owner_id]) + '#wall')


@login_required
def wall_comment_edit(request, pk):
    """Автор исправляет свой комментарий в течение 15 минут."""
    comment = get_object_or_404(ProfileComment, pk=pk)
    url = reverse('accounts:profile', args=[comment.owner_id]) + '#wall'
    if comment.author != request.user:
        raise PermissionDenied
    if not can_edit(comment, request.user):
        messages.error(
            request,
            f'Комментарий можно изменить в течение {EDIT_WINDOW_MINUTES} минут после публикации.'
        )
        return redirect(url)

    form = WallCommentForm(request.POST or None, instance=comment)
    if request.method == 'POST' and form.is_valid():
        comment = form.save(commit=False)
        comment.edited_at = timezone.now()
        comment.save()
        return redirect(url)
    return render(request, 'core/edit_text.html', {
        'title': 'Изменить комментарий',
        'form': form,
        'cancel_url': url,
    })