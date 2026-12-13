import re

from django.contrib.auth import get_user_model
from django.core.paginator import Page, Paginator
from django.db import OperationalError, connection
from django.db.models import Q
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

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
    for post in project.team_posts.select_related("author", "project"):
        sync_team_post(post)


def sync_team_post(post):
    from portfolio.models import Project
    from team_board.models import TeamPost

    project_ok = post.project_id is None or post.project.status == Project.Status.APPROVED
    if post.status == TeamPost.Status.APPROVED and project_ok:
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
    """Индексирует только логин (и открытые интересы), без школы, города и «о себе»."""
    if not user.is_active:
        delete_document("user", user.pk)
        return
    from accounts.models import Profile

    profile = Profile.objects.filter(user_id=user.pk).first()
    extra = ""
    if profile is not None and profile.show_bio:
        extra = profile.interests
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
    for post in TeamPost.objects.filter(TeamPost.visible_q()).select_related("author", "project"):
        sync_team_post(post)
    for event in Event.objects.filter(is_published=True):
        sync_event(event)
    for user in User.objects.filter(is_active=True).select_related("profile"):
        sync_user(user)
    for skill in Skill.objects.all():
        sync_skill(skill)


def _url_for(row_kind, obj_id):
    if row_kind == "project":
        return reverse("portfolio:detail", args=[obj_id])
    if row_kind == "team_post":
        return reverse("team_board:detail", args=[obj_id])
    if row_kind == "event":
        return reverse("events:detail", args=[obj_id])
    if row_kind == "user":
        return reverse("accounts:profile", args=[obj_id])
    if row_kind == "skill":
        return reverse("home") + "#skill-tree-demo"
    return None


def _extract_snippet(body, tokens, max_len=160):
    clean = " ".join((body or "").split())
    if len(clean) <= max_len:
        return clean
    if tokens:
        pattern = re.compile(
            "|".join(re.escape(t) for t in sorted(set(tokens), key=len, reverse=True)),
            re.IGNORECASE,
        )
        m = pattern.search(clean)
        if m and m.start() > 40:
            start = max(0, m.start() - 50)
            end = min(len(clean), start + max_len)
            excerpt = clean[start:end].strip()
            if start > 0:
                excerpt = "…" + excerpt
            if end < len(clean):
                excerpt = excerpt + "…"
            return excerpt
    return clean[:max_len].rstrip() + "…"


def highlight_matches(text, tokens):
    """Безопасно подсвечивает совпадения поисковых токенов через <mark>."""
    if not text:
        return ""
    unique = sorted(set(tokens or ()), key=len, reverse=True)
    if not unique:
        return escape(text)
    pattern = re.compile("|".join(re.escape(t) for t in unique), re.IGNORECASE)
    parts = []
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos:
            parts.append(escape(text[pos : m.start()]))
        parts.append(f'<mark class="search-hl">{escape(m.group(0))}</mark>')
        pos = m.end()
    if pos < len(text):
        parts.append(escape(text[pos:]))
    return mark_safe("".join(parts))


def _format_item(row_kind, obj_id, title, body, tokens):
    url = _url_for(row_kind, obj_id)
    if url is None:
        return None
    snippet = _extract_snippet(body, tokens)
    return {
        "kind": row_kind,
        "kind_label": KIND_LABELS.get(row_kind, row_kind),
        "id": obj_id,
        "title": title,
        "snippet": snippet,
        "snippet_html": highlight_matches(snippet, tokens) if snippet else "",
        "url": url,
    }


def _fallback_queryset(kind, tokens):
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
        return qs.order_by("-pk").distinct()

    if kind == "team_post":
        from team_board.models import TeamPost

        qs = TeamPost.objects.filter(TeamPost.visible_q()).select_related("author", "project")
        for tok in tokens:
            qs = qs.filter(
                Q(title__icontains=tok)
                | Q(looking_for__icontains=tok)
                | Q(description__icontains=tok)
                | Q(author__username__icontains=tok)
            )
        return qs.order_by("-pk").distinct()

    if kind == "event":
        from events.models import Event

        qs = Event.objects.filter(is_published=True)
        for tok in tokens:
            qs = qs.filter(
                Q(title__icontains=tok)
                | Q(place__icontains=tok)
                | Q(description__icontains=tok)
            )
        return qs.order_by("-pk").distinct()

    if kind == "user":
        User = get_user_model()
        qs = User.objects.filter(is_active=True).select_related("profile")
        for tok in tokens:
            qs = qs.filter(
                Q(username__icontains=tok)
                | Q(profile__show_bio=True, profile__interests__icontains=tok)
            )
        return qs.order_by("pk").distinct()

    if kind == "skill":
        from accounts.models import Skill

        qs = Skill.objects.all()
        for tok in tokens:
            qs = qs.filter(Q(name__icontains=tok))
        return qs.order_by("name").distinct()

    return None


def _row_tuple_from_obj(kind, obj):
    if kind == "project":
        return ("project", obj.pk, obj.title, obj.description, _url_for("project", obj.pk))
    if kind == "team_post":
        return ("team_post", obj.pk, obj.title, f"{obj.looking_for} {obj.description}", _url_for("team_post", obj.pk))
    if kind == "event":
        return ("event", obj.pk, obj.title, f"{obj.place} {obj.description}", _url_for("event", obj.pk))
    if kind == "user":
        prof = getattr(obj, "profile", None)
        snippet = prof.interests if (prof and prof.show_bio) else ""
        return ("user", obj.pk, obj.username, snippet, _url_for("user", obj.pk))
    if kind == "skill":
        return ("skill", obj.pk, obj.name, obj.get_category_display(), _url_for("skill", obj.pk))
    return None


def _fallback_query(kind, tokens, limit):
    """Универсальный ORM-поиск для PostgreSQL и других СУБД без SQLite FTS5."""
    if not tokens:
        return []
    qs = _fallback_queryset(kind, tokens)
    if qs is None:
        return []
    rows = qs[:limit] if limit else qs
    return [_row_tuple_from_obj(kind, obj) for obj in rows]


def _clamp_page(page_number, total_count, per_page):
    num_pages = max(1, (total_count + per_page - 1) // per_page)
    try:
        page_num = int(page_number)
    except (TypeError, ValueError):
        page_num = 1
    if page_num < 1:
        page_num = 1
    elif page_num > num_pages:
        page_num = num_pages
    return page_num, num_pages


def _fallback_page(kinds, tokens, page_number, per_page):
    kind_counts = []
    for k in kinds:
        qs = _fallback_queryset(k, tokens)
        kind_counts.append((k, qs, qs.count() if qs is not None else 0))
    total_count = sum(c for _, _, c in kind_counts)
    page_num, _ = _clamp_page(page_number, total_count, per_page)
    offset = (page_num - 1) * per_page
    need = per_page
    items = []
    for k, qs, count in kind_counts:
        if count <= 0:
            continue
        if offset >= count:
            offset -= count
            continue
        chunk = list(qs[offset : offset + need])
        for obj in chunk:
            row_kind, obj_id, title, body, _url = _row_tuple_from_obj(k, obj)
            item = _format_item(row_kind, obj_id, title, body, tokens)
            if item is not None:
                items.append(item)
        need -= len(chunk)
        offset = 0
        if need <= 0:
            break
    return Page(items, page_num, Paginator(range(total_count), per_page))


def search_ids(kind, raw_query, limit=None):
    """Возвращает ID объектов заданного типа (через FTS5 в SQLite или ORM в прочих СУБД)."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())[:8]
    if not tokens:
        return []
    if not _is_sqlite():
        return [row[1] for row in _fallback_query(kind, tokens, limit)]

    fts_q = " ".join(f"{tok}*" for tok in tokens)
    sql = (
        "SELECT CAST(object_id AS INTEGER) FROM core_search_fts "
        "WHERE core_search_fts MATCH %s AND kind = %s "
        "ORDER BY bm25(core_search_fts)"
    )
    params = [fts_q, kind]
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            return [row[0] for row in cur.fetchall()]
    except OperationalError:
        return [row[1] for row in _fallback_query(kind, tokens, limit)]


def search_page(raw_query, kind="", page_number=1, per_page=20, allow_users=True):
    """Пагинированный поиск на уровне БД с точным COUNT(*) и подсветкой совпадений."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())[:8]
    if not tokens or (kind == "user" and not allow_users):
        return Page([], 1, Paginator([], per_page))

    if kind in KIND_LABELS:
        kinds = [kind]
    else:
        kinds = [k for k in KIND_LABELS.keys() if allow_users or k != "user"]

    if not _is_sqlite():
        return _fallback_page(kinds, tokens, page_number, per_page)

    fts_q = " ".join(f"{tok}*" for tok in tokens)
    where_clauses = ["core_search_fts MATCH %s"]
    where_params = [fts_q]
    if kind in KIND_LABELS:
        where_clauses.append("kind = %s")
        where_params.append(kind)
    elif not allow_users:
        where_clauses.append("kind != 'user'")
    where_sql = " AND ".join(where_clauses)

    try:
        with connection.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM core_search_fts WHERE {where_sql}", where_params)
            total_count = int(cur.fetchone()[0])
            page_num, _ = _clamp_page(page_number, total_count, per_page)
            offset = (page_num - 1) * per_page
            cur.execute(
                f"SELECT kind, CAST(object_id AS INTEGER), title, body "
                f"FROM core_search_fts WHERE {where_sql} "
                f"ORDER BY bm25(core_search_fts) LIMIT %s OFFSET %s",
                where_params + [per_page, offset],
            )
            rows = cur.fetchall()
    except OperationalError:
        return _fallback_page(kinds, tokens, page_number, per_page)

    items = []
    for row_kind, obj_id, title, body in rows:
        item = _format_item(row_kind, obj_id, title, body, tokens)
        if item is not None:
            items.append(item)
    return Page(items, page_num, Paginator(range(total_count), per_page))


def search_all(raw_query, kind="", limit=None, allow_users=True):
    """Единый быстрый поиск (без скрытого обрезания при limit=None)."""
    tokens = TOKEN_RE.findall((raw_query or "").strip())[:8]
    if not tokens:
        return []
    if kind == "user" and not allow_users:
        return []

    if not _is_sqlite():
        if kind in KIND_LABELS:
            kinds = [kind]
        else:
            kinds = [k for k in KIND_LABELS.keys() if allow_users or k != "user"]
        results = []
        for k in kinds:
            remaining = (limit - len(results)) if limit is not None else None
            for row_kind, obj_id, title, body, _url in _fallback_query(k, tokens, remaining):
                item = _format_item(row_kind, obj_id, title, body, tokens)
                if item is not None:
                    results.append(item)
                if limit is not None and len(results) >= limit:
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
    elif not allow_users:
        sql += " AND kind != 'user'"
    sql += " ORDER BY bm25(core_search_fts)"
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)

    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except OperationalError:
        return []

    results = []
    for row_kind, obj_id, title, body in rows:
        item = _format_item(row_kind, obj_id, title, body, tokens)
        if item is not None:
            results.append(item)
    return results
