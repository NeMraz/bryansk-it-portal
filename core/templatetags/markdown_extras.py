from django import template

from core.markdown_safe import render_safe_markdown

register = template.Library()


@register.filter(name="markdown_safe")
def markdown_safe(value):
    """Рендерит безопасный Markdown в HTML."""
    return render_safe_markdown(value or "")
