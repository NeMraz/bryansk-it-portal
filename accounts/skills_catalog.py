"""Каталог навыков, которые можно выбрать в профиле."""

SKILLS = [
    # категория, название + мб добавить уровень незабыть
    ('language', 'Python'), ('language', 'JavaScript'), ('language', 'HTML и CSS'),
    ('language', 'Java'), ('language', 'C++'), ('language', 'C#'),
    ('language', 'Scratch'), ('language', 'Kotlin'), ('language', 'Pascal'),
    ('language', 'PHP'), ('language', 'SQL'),
    ('tech', 'Django'), ('tech', 'Git и GitHub'), ('tech', 'Telegram-боты'),
    ('tech', 'Pygame'), ('tech', 'Unity'), ('tech', 'Нейросети и ИИ'),
    ('tech', 'Алгоритмы и структуры данных'), ('tech', 'Linux'),
    ('hardware', 'Arduino'), ('hardware', 'ESP32'), ('hardware', 'Raspberry Pi'),
    ('hardware', 'Робототехника'), ('hardware', 'Электроника и пайка'),
    ('hardware', '3D-печать'), ('hardware', '3D-моделирование'),
    ('design', 'Дизайн интерфейсов'), ('design', 'Графика и иллюстрация'),
    ('design', 'Видеомонтаж'),
    ('other', 'Управление проектом'), ('other', 'Публичные выступления'),
    ('other', 'Тексты и документация'),
]

TAG_SKILL_ALIASES = {
    'web': {'html и css', 'javascript', 'django', 'php', 'дизайн интерфейсов'},
    'боты': {'telegram-боты', 'python'},
    'игры': {'pygame', 'unity', 'c#'},
    'iot': {'arduino', 'esp32', 'raspberry pi', 'электроника и пайка'},
    'робототехника': {'робототехника', 'arduino', '3d-печать', '3d-моделирование'},
}


def load_skills(sender, **kwargs):
    """Добавляет в базу навыки из списка, если их там ещё нет."""
    from .models import Skill

    for category, name in SKILLS:
        Skill.objects.get_or_create(name=name, defaults={'category': category})