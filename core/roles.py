"""Названия прикладных прав и роли пользователей сайта."""

MODERATE = "core.moderate_content"
RESET_PASSWORDS = "core.reset_passwords"
MANAGE_EVENTS = "events.change_event"

ROLES = {
    "Модераторы": [MODERATE],
    "Организаторы событий": [
        "events.view_event",
        "events.add_event",
        "events.change_event",
        "events.delete_event",
    ],
    "Поддержка": [RESET_PASSWORDS],
    'Наставники': [],   # без особых прав: у человека в чате появляется пометка «Наставник»
}

ROLE_GROUPS = {
    "moderator": "Модераторы",
    "organizer": "Организаторы событий",
    "support": "Поддержка",
}

MENTOR_GROUP = 'Наставники'