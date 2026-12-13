from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from accounts.models import PortfolioItem, Profile, ProfileComment
from portfolio.chat import get_access
from portfolio.models import ChatMessage, Comment, Project, ProjectMember
from team_board.models import Response, TeamPost


MODELS = {
    'chat_message': ChatMessage,
    'team_application': ProjectMember,
    'portfolio_item': PortfolioItem,
    'profile_comment': ProfileComment,
    "project": Project,
    "comment": Comment,
    "team_post": TeamPost,
    "response": Response,
    "profile": Profile,
}


def get_target(report):
    """Материал жалобы или None, если он уже удалён."""
    model = MODELS.get(report.kind)
    if model is None:
        return None
    return model.objects.filter(pk=report.object_id).first()


def describe(kind, obj):
    """Возвращает автора, краткий текст и ссылку на материал."""
    if kind == 'team_application':
        return (obj.user, obj.message[:200] or 'Заявка без сообщения',
                reverse('portfolio:team', args=[obj.project_id]))
    if kind == 'chat_message':
        return (obj.author, obj.text[:200],
                reverse('portfolio:chat', args=[obj.project_id]) + f'#m{obj.pk}')
    if kind == "project":
        return obj.author, obj.title, obj.get_absolute_url()
    if kind == "comment":
        return obj.author, obj.text[:200], obj.project.get_absolute_url() + "#comments"
    if kind == "team_post":
        return obj.author, obj.title, obj.get_absolute_url()
    if kind == 'response':
        return obj.author, obj.message[:200], obj.post.get_absolute_url() + '#responses'
    if kind == 'portfolio_item':
        return obj.user, obj.title, reverse('accounts:profile', args=[obj.user_id]) + '#portfolio'
    if kind == 'profile_comment':
        return obj.author, obj.text[:200], reverse('accounts:profile', args=[obj.owner_id]) + '#wall'
    if kind == 'profile':
        preview = " ".join(
            part for part in (obj.school, obj.city, obj.interests, obj.about) if part
        )
        return obj.user, preview[:200] or f"Профиль {obj.user.username}", reverse('accounts:profile', args=[obj.user_id])
    raise Http404

def find_reportable(kind, pk, user):
    """Находит опубликованный материал, на который пользователь вправе пожаловаться."""
    if kind == "project":
        return get_object_or_404(Project, pk=pk, status=Project.Status.APPROVED)
    if kind == "comment":
        return get_object_or_404(
            Comment.objects.select_related("project"),
            pk=pk,
            project__status=Project.Status.APPROVED,
        )
    if kind == "team_post":
        return get_object_or_404(TeamPost.objects.filter(TeamPost.visible_q()), pk=pk)
    if kind == "response":
        obj = get_object_or_404(
            Response.objects.select_related("post").filter(TeamPost.visible_q("post__")),
            pk=pk,
        )
        if obj.post.author != user:
            raise Http404
        return obj
    if kind == 'team_application':
        obj = get_object_or_404(
            ProjectMember.objects.select_related('project'),
            pk=pk,
            status__in=[ProjectMember.Status.APPLIED, ProjectMember.Status.REJECTED],
        )
        if obj.project.author != user:   # заявку видит только автор проекта
            raise Http404
        return obj
    if kind == 'portfolio_item':
        return get_object_or_404(PortfolioItem, pk=pk)
    if kind == 'profile_comment':
        return get_object_or_404(ProfileComment, pk=pk)
    if kind == 'profile':
        return get_object_or_404(Profile.objects.select_related('user'), pk=pk, user__is_active=True)
    if kind == 'chat_message':
        obj = get_object_or_404(
            ChatMessage.objects.select_related('project'),
            pk=pk, deleted_at__isnull=True, project__status=Project.Status.APPROVED,
        )
        if not get_access(obj.project, user).is_member:
            raise Http404
        return obj
    raise Http404


def chat_context(message, size=5):
    """Сообщения вокруг того, на которое пожаловались (для модератора)."""
    siblings = ChatMessage.objects.filter(project_id=message.project_id).select_related('author')
    before = list(siblings.filter(pk__lt=message.pk).order_by('-pk')[:size])
    after = list(siblings.filter(pk__gt=message.pk).order_by('pk')[:size])
    return before[::-1] + [message] + after
