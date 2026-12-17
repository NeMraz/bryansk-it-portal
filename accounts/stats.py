from portfolio.models import Comment, Project, ProjectMember, Vote


def profile_stats(owner):
    """Статистика и достижения пользователя. Возвращает (stats, badges)."""
    approved = Project.Status.APPROVED
    published = Project.objects.filter(author=owner, status=approved)

    stats = {
        'projects': published.count(),
        'votes_received': Vote.objects.filter(project__in=published).count(),
        'comments_received': (
            Comment.objects.filter(project__in=published).exclude(author=owner).count()
        ),
        'comments_written': Comment.objects.filter(
            author=owner, project__status=approved
        ).count(),
        'votes_given': Vote.objects.filter(user=owner, project__status=approved).count(),
        'skills': owner.skills.count(),
        'teams': ProjectMember.objects.filter(
            user=owner, status=ProjectMember.Status.ACCEPTED, project__status=approved
        ).count(),
    }

    # Достижения: (ключ SVG-иконки, название)
    badges = []
    if stats['teams'] >= 1:
        badges.append(('handshake', 'Командный игрок'))
    if stats['projects'] >= 1:
        badges.append(('rocket', 'Первый проект'))
    if stats['projects'] >= 3:
        badges.append(('trophy', 'Автор трёх проектов'))
    if stats['votes_received'] >= 10:
        badges.append(('star', 'Любимец публики: 10 голосов'))
    if stats['comments_written'] >= 10:
        badges.append(('chat', 'Активный комментатор'))
    if stats['skills'] >= 5:
        badges.append(('cpu', 'Разносторонний: 5 навыков'))
    return stats, badges