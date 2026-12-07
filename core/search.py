import re

from django.contrib.auth import get_user_model
from django.db import OperationalError, connection
from django.db.models import Q
from django.urls import reverse

TOKEN_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё]+")

KIND_LABELS = {
    "project": "Проект",
    "team_post": "Команда",
    "event": "Событие",
    "user": "Участник",
    "skill": "Навык",
}


def build_fts_query(raw_query):
    """Преобразует пользовательский запрос в безопасный префиксный запрос FTS5."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())
    if not tokens:
        return ""
    return " ".join(f"{tok}*" for tok in tokens[:8])


def _is_sqlite():
    return connection.vendor == "sqlite"


def upsert_document(kind, object_id, title, body):
    """Обновляет или добавляет запись в индекс SQLite FTS5."""
    if not _is_sqlite():
        return
    try:
        with connection.cursor() as cur:
            cur.execute(
                "DELETE FROM core_search_fts WHERE kind = %s AND object_id = %s",
                [kind, str(object_id)],
            )
            cur.execute(
                "INSERT INTO core_search_fts (kind, object_id, title, body) VALUES (%s, %s, %s, %s)",
                [kind, str(object_id), title or "", body or ""],
            )
    except OperationalError:
        # Таблица может быть ещё не создана при ранних миграциях.
        pass


def delete_document(kind, object_id):
    """Удаляет запись из индекса SQLite FTS5."""
    if not _is_sqlite():
        return
    try:
        with connection.cursor() as cur:
            cur.execute(
                "DELETE FROM core_search_fts WHERE kind = %s AND object_id = %s",
                [kind, str(object_id)],
            )
    except OperationalError:
        pass


def sync_project(project):
    from portfolio.models import Project

    if project.status == Project.Status.APPROVED:
        tags_text = " ".join(project.tags.values_list("name", flat=True))
        body = f"{project.description}\n{tags_text}\n{project.author.username}"
        upsert_document("project", project.pk, project.title, body)
    else:
        delete_document("project", project.pk)


def sync_team_post(post):
    from team_board.models import TeamPost

    if post.status == TeamPost.Status.APPROVED:
        body = f"{post.looking_for}\n{post.description}\n{post.author.username}"
        upsert_document("team_post", post.pk, post.title, body)
    else:
        delete_document("team_post", post.pk)


def sync_event(event):
    if event.is_published:
        body = f"{event.get_event_type_display()}\n{event.place}\n{event.description}"
        upsert_document("event", event.pk, event.title, body)
    else:
        delete_document("event", event.pk)


def sync_user(user):
    if not user.is_active:
        delete_document("user", user.pk)
        return
    from accounts.models import Profile

    profile = Profile.objects.filter(user_id=user.pk).first()
    extra = ""
    if profile is not None:
        extra = f"{profile.school} {profile.city} {profile.interests} {profile.about}"
    upsert_document("user", user.pk, user.username, extra)


def sync_skill(skill):
    upsert_document("skill", skill.pk, skill.name, skill.get_category_display())


def rebuild_search_index():
    """Полностью пересобирает поисковый индекс из актуальных записей БД."""
    if not _is_sqlite():
        return
    from accounts.models import Skill
    from events.models import Event
    from portfolio.models import Project
    from team_board.models import TeamPost

    User = get_user_model()
    with connection.cursor() as cur:
        cur.execute("DELETE FROM core_search_fts")

    for project in Project.objects.filter(status=Project.Status.APPROVED).select_related("author").prefetch_related("tags"):
        sync_project(project)
    for post in TeamPost.objects.filter(status=TeamPost.Status.APPROVED).select_related("author"):
        sync_team_post(post)
    for event in Event.objects.filter(is_published=True):
        sync_event(event)
    for user in User.objects.filter(is_active=True).select_related("profile"):
        sync_user(user)
    for skill in Skill.objects.all():
        sync_skill(skill)


def _fallback_query(kind, tokens, limit):
    """Универсальный ORM-поиск для PostgreSQL и других СУБД без SQLite FTS5."""
    if not tokens:
        return []

    if kind == "project":
        from portfolio.models import Project

        qs = Project.objects.filter(status=Project.Status.APPROVED).select_related("author")
        for tok in tokens:
            qs = qs.filter(
                Q(title__icontains=tok)
                | Q(description__icontains=tok)
                | Q(tags__name__icontains=tok)
                | Q(author__username__icontains=tok)
            )
        rows = qs.distinct()[:limit]
        return [
            (
                "project",
                p.pk,
                p.title,
                p.description,
                reverse("portfolio:detail", args=[p.pk]),
            )
            for p in rows
        ]

    if kind == "team_post":
        from team_board.models import TeamPost

        qs = TeamPost.objects.filter(status=TeamPost.Status.APPROVED).select_related("author")
        for tok in tokens:
            qs = qs.filter(
                Q(title__icontains=tok)
                | Q(looking_for__icontains=tok)
                | Q(description__icontains=tok)
                | Q(author__username__icontains=tok)
            )
        rows = qs.distinct()[:limit]
        return [
            (
                "team_post",
                p.pk,
                p.title,
                f"{p.looking_for} {p.description}",
                reverse("team_board:detail", args=[p.pk]),
            )
            for p in rows
        ]

    if kind == "event":
        from events.models import Event

        qs = Event.objects.filter(is_published=True)
        for tok in tokens:
            qs = qs.filter(
                Q(title__icontains=tok)
                | Q(place__icontains=tok)
                | Q(description__icontains=tok)
            )
        rows = qs.distinct()[:limit]
        return [
            (
                "event",
                e.pk,
                e.title,
                f"{e.place} {e.description}",
                reverse("events:detail", args=[e.pk]),
            )
            for e in rows
        ]

    if kind == "user":
        User = get_user_model()
        qs = User.objects.filter(is_active=True).select_related("profile")
        for tok in tokens:
            qs = qs.filter(
                Q(username__icontains=tok)
                | Q(profile__school__icontains=tok)
                | Q(profile__city__icontains=tok)
                | Q(profile__interests__icontains=tok)
                | Q(profile__about__icontains=tok)
            )
        rows = qs.distinct()[:limit]
        return [
            (
                "user",
                u.pk,
                u.username,
                getattr(getattr(u, "profile", None), "interests", "") or "",
                reverse("accounts:profile", args=[u.pk]),
            )
            for u in rows
        ]

    if kind == "skill":
        from accounts.models import Skill

        qs = Skill.objects.all()
        for tok in tokens:
            qs = qs.filter(Q(name__icontains=tok))
        rows = qs.distinct()[:limit]
        return [
            (
                "skill",
                s.pk,
                s.name,
                s.get_category_display(),
                reverse("home") + "#skill-tree-demo",
            )
            for s in rows
        ]

    return []


def search_ids(kind, raw_query, limit=200):
    """Возвращает ID объектов заданного типа (через FTS5 в SQLite или ORM в прочих СУБД)."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())[:8]
    if not tokens:
        return []
    if not _is_sqlite():
        return [row[1] for row in _fallback_query(kind, tokens, limit)]

    fts_q = " ".join(f"{tok}*" for tok in tokens)
    try:
        with connection.cursor() as cur:
            cur.execute(
                "SELECT CAST(object_id AS INTEGER) FROM core_search_fts "
                "WHERE core_search_fts MATCH %s AND kind = %s "
                "ORDER BY bm25(core_search_fts) LIMIT %s",
                [fts_q, kind, limit],
            )
            return [row[0] for row in cur.fetchall()]
    except OperationalError:
        return [row[1] for row in _fallback_query(kind, tokens, limit)]


def search_all(raw_query, kind="", limit=40):
    """Единый быстрый поиск (FTS5 в SQLite, ORM fallback в прочих СУБД)."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())[:8]
    if not tokens:
        return []

    if not _is_sqlite():
        kinds = [kind] if kind in KIND_LABELS else list(KIND_LABELS.keys())
        results = []
        for k in kinds:
            for row_kind, obj_id, title, body, url in _fallback_query(k, tokens, limit):
                results.append({
                    "kind": row_kind,
                    "kind_label": KIND_LABELS.get(row_kind, row_kind),
                    "id": obj_id,
                    "title": title,
                    "snippet": " ".join((body or "").split())[:140],
                    "url": url,
                })
                if len(results) >= limit:
                    return results
        return results

    fts_q = " ".join(f"{tok}*" for tok in tokens)

    sql = (
        "SELECT kind, CAST(object_id AS INTEGER), title, body "
        "FROM core_search_fts WHERE core_search_fts MATCH %s"
    )
    params = [fts_q]
    if kind in KIND_LABELS:
        sql += " AND kind = %s"
        params.append(kind)
    sql += " ORDER BY bm25(core_search_fts) LIMIT %s"
    params.append(limit)

    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except OperationalError:
        return []

    results = []
    for row_kind, obj_id, title, body in rows:
        if row_kind == "project":
            url = reverse("portfolio:detail", args=[obj_id])
        elif row_kind == "team_post":
            url = reverse("team_board:detail", args=[obj_id])
        elif row_kind == "event":
            url = reverse("events:detail", args=[obj_id])
        elif row_kind == "user":
            url = reverse("accounts:profile", args=[obj_id])
        elif row_kind == "skill":
            url = reverse("home") + "#skill-tree-demo"
        else:
            continue

        snippet = " ".join((body or "").split())[:140]
        results.append({
            "kind": row_kind,
            "kind_label": KIND_LABELS.get(row_kind, row_kind),
            "id": obj_id,
            "title": title,
            "snippet": snippet,
            "url": url,
        })
    return results
