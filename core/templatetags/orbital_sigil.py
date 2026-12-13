import hashlib
import math

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

STAGE_COLORS = {
    "idea": ("#a78bfa", "#38bdf8", "IDEA"),
    "in_progress": ("#27ea9a", "#38bdf8", "BUILD"),
    "done": ("#fbbf24", "#27ea9a", "RELEASE"),
}


def _digest_bytes(seed_text):
    return hashlib.sha256(seed_text.encode("utf-8")).digest()


@register.simple_tag
def project_sigil(project, variant="cover"):
    """Генерирует уникальный детерминированный космический SVG-герб для проекта."""
    pk = getattr(project, "pk", 0) or 0
    title = getattr(project, "title", "") or "IT-32"
    stage = getattr(project, "stage", "in_progress")
    primary, secondary, stage_code = STAGE_COLORS.get(
        stage, ("#27ea9a", "#38bdf8", "ORBIT")
    )

    raw = _digest_bytes(f"project:{pk}:{title}:{stage}")
    gid = f"sigil-p-{pk}-{variant}"

    stars = []
    for i in range(18):
        b0 = raw[i % len(raw)]
        b1 = raw[(i * 7 + 3) % len(raw)]
        sx = 14 + (b0 / 255.0) * 292
        sy = 12 + (b1 / 255.0) * 151
        sr = 0.7 + ((b0 ^ b1) % 3) * 0.45
        op = 0.25 + ((b0 + b1) % 6) * 0.1
        stars.append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.2f}" '
            f'fill="#e2e8f0" fill-opacity="{op:.2f}"/>'
        )

    cx, cy = 160.0, 88.0
    core_r = 22 + (raw[0] % 8)
    arcs = []
    moons = []
    for idx, radius in enumerate((38 + (raw[1] % 5), 52 + (raw[2] % 6), 67 + (raw[3] % 7))):
        dash1 = 18 + (raw[4 + idx] % 34)
        dash2 = 10 + (raw[7 + idx] % 18)
        rot = int((raw[10 + idx] / 255.0) * 360)
        color = primary if idx != 1 else secondary
        width = "1.8" if idx == 0 else "1.2"
        op = 0.78 - idx * 0.18
        arcs.append(
            f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" '
            f'stroke="{color}" stroke-width="{width}" stroke-opacity="{op:.2f}" '
            f'stroke-dasharray="{dash1} {dash2}" transform="rotate({rot} {cx} {cy})"/>'
        )
        ang = math.radians(rot + 35 + idx * 95)
        mx = cx + math.cos(ang) * radius
        my = cy + math.sin(ang) * radius
        mr = 3.2 - idx * 0.5
        mcol = secondary if idx % 2 else primary
        moons.append(
            f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{mr:.1f}" fill="{mcol}"/>'
        )

    ticks = []
    for step in range(8):
        ang = math.radians(step * 45 + (raw[13] % 45))
        r1 = 76
        r2 = 82 if step % 2 == 0 else 79
        x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
        x2, y2 = cx + math.cos(ang) * r2, cy + math.sin(ang) * r2
        ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{primary}" stroke-opacity="0.45" stroke-width="1.2"/>'
        )

    code_label = escape(f"IT·32 #{pk:03d} // {stage_code}")
    letter = escape((title[:1] or "*").upper())
    is_badge = variant == "badge"

    if is_badge:
        svg = (
            f'<svg class="orbital-sigil orbital-sigil-badge" viewBox="0 0 180 180" '
            f'role="img" aria-label="Герб проекта {escape(title)}">'
            f'<defs><radialGradient id="{gid}" cx="45%" cy="40%" r="65%">'
            f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.32"/>'
            f'<stop offset="100%" stop-color="#050914" stop-opacity="1"/>'
            f'</radialGradient></defs>'
            f'<rect width="180" height="180" rx="14" fill="url(#{gid})"/>'
            f'<g transform="translate(-70 2)">'
            + "".join(arcs)
            + "".join(ticks)
            + "".join(moons)
            + f'<circle cx="{cx}" cy="{cy}" r="{core_r}" fill="#070d1a" stroke="{primary}" stroke-width="2.2"/>'
            + f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" fill="{primary}" '
            + 'font-family="JetBrains Mono, monospace" font-size="22" font-weight="800">'
            + letter
            + "</text></g></svg>"
        )
        return mark_safe(svg)

    svg = (
        f'<svg class="orbital-sigil orbital-sigil-cover" viewBox="0 0 320 175" '
        f'preserveAspectRatio="xMidYMid slice" role="img" aria-label="Космический герб проекта {escape(title)}">'
        f'<defs>'
        f'<radialGradient id="{gid}" cx="50%" cy="48%" r="65%">'
        f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.24"/>'
        f'<stop offset="55%" stop-color="{secondary}" stop-opacity="0.08"/>'
        f'<stop offset="100%" stop-color="#04070f" stop-opacity="1"/>'
        f'</radialGradient>'
        f'</defs>'
        f'<rect width="320" height="175" fill="url(#{gid})"/>'
        f'<path d="M0 44H320M0 132H320M80 0V175M240 0V175" stroke="#94a3b8" stroke-opacity="0.08" stroke-width="1"/>'
        + "".join(stars)
        + "".join(arcs)
        + "".join(ticks)
        + "".join(moons)
        + f'<circle cx="{cx}" cy="{cy}" r="{core_r}" fill="#060a14" stroke="{primary}" stroke-width="2"/>'
        + f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" fill="#f8fafc" '
        + 'font-family="JetBrains Mono, monospace" font-size="20" font-weight="800">'
        + letter
        + "</text>"
        + f'<text x="14" y="161" fill="#94a3b8" font-family="JetBrains Mono, monospace" font-size="10" font-weight="700">{code_label}</text>'
        + "</svg>"
    )
    return mark_safe(svg)


@register.simple_tag
def user_sigil(user):
    """Генерирует уникальный SVG-герб аватара пользователя без фото."""
    pk = getattr(user, "pk", 0) or 0
    uname = getattr(user, "username", "") or "U"
    raw = _digest_bytes(f"user:{pk}:{uname}")
    palette = ("#27ea9a", "#38bdf8", "#a78bfa", "#fbbf24")
    c1 = palette[raw[0] % len(palette)]
    c2 = palette[(raw[1] + 1) % len(palette)]
    rot1 = int((raw[2] / 255.0) * 360)
    rot2 = int((raw[3] / 255.0) * 360)
    initial = escape(uname[:1].upper())
    gid = f"sigil-u-{pk}"

    svg = (
        f'<svg class="user-sigil-svg" viewBox="0 0 96 96" aria-hidden="true">'
        f'<defs><radialGradient id="{gid}" cx="35%" cy="30%" r="75%">'
        f'<stop offset="0%" stop-color="{c1}" stop-opacity="0.34"/>'
        f'<stop offset="100%" stop-color="#09101f" stop-opacity="1"/>'
        f'</radialGradient></defs>'
        f'<rect width="96" height="96" fill="url(#{gid})"/>'
        f'<circle cx="48" cy="48" r="39" fill="none" stroke="{c1}" stroke-opacity="0.55" '
        f'stroke-width="1.5" stroke-dasharray="18 10" transform="rotate({rot1} 48 48)"/>'
        f'<circle cx="48" cy="48" r="31" fill="none" stroke="{c2}" stroke-opacity="0.45" '
        f'stroke-width="1.2" stroke-dasharray="9 12" transform="rotate({rot2} 48 48)"/>'
        f'<text x="48" y="55" text-anchor="middle" fill="#f8fafc" '
        f'font-family="JetBrains Mono, monospace" font-size="30" font-weight="800">{initial}</text>'
        f'</svg>'
    )
    return mark_safe(svg)
