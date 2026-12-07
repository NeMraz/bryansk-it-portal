import html
import re
from urllib.parse import urlparse

from django.utils.safestring import mark_safe


FENCE_RE = re.compile(r"^```([a-zA-Z0-9_+-]{0,24})\s*$")
HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$")
UL_RE = re.compile(r"^[-*]\s+(.+)$")
OL_RE = re.compile(r"^\d+\.\s+(.+)$")
QUOTE_RE = re.compile(r"^>\s?(.*)$")

INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")


def _safe_http_url(raw_url):
    """Разрешает только http:// и https:// ссылки."""
    cleaned = raw_url.strip()
    if not cleaned or any(ord(ch) < 32 for ch in cleaned):
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return html.escape(cleaned, quote=True)
    return None


def _render_inline(raw_text):
    """Экранирует HTML и преобразует inline-разметку: код, ссылки, жирный, курсив."""
    tokens = []

    def stash(html_fragment):
        key = f"\x00MD{len(tokens)}\x00"
        tokens.append(html_fragment)
        return key

    def replace_code(match):
        return stash(f"<code>{match.group(1)}</code>")

    # Сначала прячем inline-код, чтобы * и [] внутри него не разбирались как разметка.
    escaped = html.escape(raw_text, quote=True)
    # Восстанавливаем обратные кавычки не нужно — html.escape не трогает `.
    masked = INLINE_CODE_RE.sub(replace_code, escaped)

    def replace_link(match):
        label = match.group(1)
        raw_href = html.unescape(match.group(2))
        safe_href = _safe_http_url(raw_href)
        if not safe_href:
            return f"{label} ({match.group(2)})"
        return stash(
            f'<a href="{safe_href}" target="_blank" rel="nofollow noopener noreferrer">{label}</a>'
        )

    masked = LINK_RE.sub(replace_link, masked)
    masked = BOLD_RE.sub(r"<strong>\1</strong>", masked)
    masked = ITALIC_RE.sub(r"<em>\1</em>", masked)

    for idx, fragment in enumerate(tokens):
        masked = masked.replace(f"\x00MD{idx}\x00", fragment)
    return masked


def render_safe_markdown(text):
    """Преобразует ограниченный Markdown в безопасный HTML без сырого HTML."""
    if not text:
        return ""

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    i = 0
    total = len(lines)

    while i < total:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Блок кода ```lang
        fence_match = FENCE_RE.match(stripped)
        if fence_match:
            lang = html.escape(fence_match.group(1).lower(), quote=True)
            code_lines = []
            i += 1
            while i < total and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < total:
                i += 1
            code_html = html.escape("\n".join(code_lines), quote=True)
            lang_attr = f' data-lang="{lang}"' if lang else ""
            out.append(f'<pre class="md-code"{lang_attr}><code>{code_html}</code></pre>')
            continue

        # Заголовок #..#### -> <h3> / <h4>
        heading_match = HEADING_RE.match(stripped)
        if heading_match:
            level = len(heading_match.group(1))
            tag = "h3" if level <= 2 else "h4"
            out.append(f"<{tag}>{_render_inline(heading_match.group(2).strip())}</{tag}>")
            i += 1
            continue

        # Цитата >
        if QUOTE_RE.match(stripped):
            quote_lines = []
            while i < total:
                qm = QUOTE_RE.match(lines[i].strip())
                if not qm:
                    break
                quote_lines.append(_render_inline(qm.group(1)))
                i += 1
            out.append(f"<blockquote>{'<br>'.join(quote_lines)}</blockquote>")
            continue

        # Маркированный список
        if UL_RE.match(stripped):
            items = []
            while i < total:
                um = UL_RE.match(lines[i].strip())
                if not um:
                    break
                items.append(f"<li>{_render_inline(um.group(1))}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Нумерованный список
        if OL_RE.match(stripped):
            items = []
            while i < total:
                om = OL_RE.match(lines[i].strip())
                if not om:
                    break
                items.append(f"<li>{_render_inline(om.group(1))}</li>")
                i += 1
            out.append(f"<ol>{''.join(items)}</ol>")
            continue

        # Обычный абзац до пустой строки или нового блока
        para_lines = []
        while i < total:
            cur = lines[i]
            cur_s = cur.strip()
            if (
                not cur_s
                or FENCE_RE.match(cur_s)
                or HEADING_RE.match(cur_s)
                or UL_RE.match(cur_s)
                or OL_RE.match(cur_s)
                or QUOTE_RE.match(cur_s)
            ):
                break
            para_lines.append(_render_inline(cur))
            i += 1
        out.append(f"<p>{'<br>'.join(para_lines)}</p>")

    return mark_safe(f'<div class="md-body">{"".join(out)}</div>')
