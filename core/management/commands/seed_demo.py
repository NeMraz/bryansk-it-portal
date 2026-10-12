"""Создаёт и удаляет демонстрационные данные для показа проекта."""

from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import get_random_string
from PIL import Image, ImageDraw

from accounts.models import Profile, Skill, UserSkill
from core.models import Report
from core.roles import ROLE_GROUPS
from events.models import Event
from portfolio.models import Comment, Project, Tag, Vote
from team_board.models import Response, TeamPost


DEMO_PREFIX = "demo_"
DEMO_EVENT_MARK = "Демонстрационное событие."

TAG_NAMES = (
    "Python",
    "Arduino",
    "Робототехника",
    "Web",
    "Боты",
    "Игры",
    "3D-печать",
    "IoT",
)

# Логин, школа, город, интересы, информация о себе, роль модератора.
USERS = (
    (
        "demo_alisa",
        "Школа №5 (демо)",
        "Брянск",
        "Python, боты",
        "Пишу ботов и учусь делать сайты.",
        False,
    ),
    (
        "demo_dima",
        "Лицей №2 (демо)",
        "Клинцы",
        "Arduino, электроника",
        "Собираю умные устройства из датчиков.",
        False,
    ),
    (
        "demo_katya",
        "Школа №12 (демо)",
        "Новозыбков",
        "Дизайн, Web",
        "Рисую интерфейсы и верстаю сайты.",
        False,
    ),
    (
        "demo_misha",
        "Гимназия (демо)",
        "Брянск",
        "Робототехника, 3D-печать",
        "Увлекаюсь робототехникой и 3D-печатью.",
        False,
    ),
    (
        "demo_mod",
        "Центр цифрового образования (демо)",
        "Брянск",
        "",
        "Модератор демонстрационного сайта.",
        True,
    ),
)

PROJECTS = (
    {
        "author": "demo_dima",
        "title": "Умная теплица на Arduino",
        "description": (
            "Теплица измеряет температуру и влажность почвы и включает полив, "
            "когда растениям не хватает воды. Данные выводятся на экран, а график "
            "за неделю можно посмотреть на компьютере."
        ),
        "tags": ("Arduino", "IoT", "Робототехника"),
        "color": (22, 163, 74),
        "accent": (134, 239, 172),
        "voters": ("demo_alisa", "demo_katya", "demo_misha", "demo_mod"),
        "comments": (
            (
                "demo_alisa",
                "Классная идея! А как вы решили вопрос с питанием датчиков?",
            ),
            (
                "demo_misha",
                "Было бы здорово добавить уведомления в мессенджер.",
            ),
        ),
    },
    {
        "author": "demo_alisa",
        "title": "Telegram-бот школьного расписания",
        "description": (
            "Бот отвечает на вопрос «что завтра по расписанию?» и напоминает о "
            "смене кабинетов. Он написан на Python, расписание хранится в таблице, "
            "которую можно менять без программирования."
        ),
        "tags": ("Python", "Боты"),
        "color": (37, 99, 235),
        "accent": (147, 197, 253),
        "voters": ("demo_dima", "demo_katya", "demo_misha"),
        "comments": (
            (
                "demo_katya",
                "Отличная идея для всей параллели! Можно добавить расписание звонков.",
            ),
        ),
    },
    {
        "author": "demo_katya",
        "title": "Сайт школьной газеты",
        "description": (
            "Редакция публикует заметки, фотографии и афишу школьных событий. "
            "Сайт сделан на Django, у редакторов есть удобная панель управления."
        ),
        "tags": ("Web", "Python"),
        "color": (217, 119, 6),
        "accent": (252, 211, 77),
        "voters": ("demo_alisa", "demo_dima"),
        "comments": (
            ("demo_dima", "Читается удобно, особенно понравилась афиша."),
            ("demo_misha", "Сайт так себе, делали бы лучше."),
        ),
    },
    {
        "author": "demo_misha",
        "title": "Робот-манипулятор",
        "description": (
            "Механическая рука с четырьмя сервоприводами, корпус напечатан на "
            "3D-принтере. Управляется с джойстика и повторяет записанные движения."
        ),
        "tags": ("Робототехника", "3D-печать", "Arduino"),
        "color": (124, 58, 237),
        "accent": (196, 181, 253),
        "voters": ("demo_alisa", "demo_dima", "demo_katya"),
        "comments": (("demo_dima", "Захват получился очень аккуратным!"),),
    },
    {
        "author": "demo_alisa",
        "title": "Игра «Лабиринт» на Python",
        "description": (
            "Игра на pygame: нужно найти выход из лабиринта, который каждый раз "
            "строится случайно. Есть три уровня сложности и таблица рекордов."
        ),
        "tags": ("Python", "Игры"),
        "color": (225, 29, 72),
        "accent": (253, 164, 175),
        "voters": ("demo_misha",),
        "comments": (),
    },
    {
        "author": "demo_dima",
        "title": "Метеостанция на ESP32",
        "description": (
            "Станция измеряет температуру, давление и влажность и отправляет "
            "данные на страницу в интернете. Питается от солнечной панели."
        ),
        "tags": ("IoT", "Arduino"),
        "color": (8, 145, 178),
        "accent": (165, 243, 252),
        "voters": ("demo_alisa", "demo_misha"),
        "comments": (("demo_katya", "Интересно, как долго держит заряд зимой?"),),
    },
    {
        "author": "demo_katya",
        "title": "Приложение для учёта оценок",
        "description": (
            "Школьник записывает свои оценки и видит средний балл по каждому предмету."
        ),
        "tags": ("Web",),
        "status": Project.Status.PENDING,
        "color": (100, 116, 139),
        "accent": (203, 213, 225),
        "voters": (),
        "comments": (),
    },
    {
        "author": "demo_misha",
        "title": "Мой первый проект",
        "description": "Проект про робота.",
        "tags": ("Робототехника",),
        "status": Project.Status.REJECTED,
        "moderator_comment": (
            "Опишите, что делает проект и какие технологии вы использовали, "
            "и отправьте его на проверку снова."
        ),
        "color": (100, 116, 139),
        "accent": (203, 213, 225),
        "voters": (),
        "comments": (),
    },
)

TEAM_POSTS = (
    {
        "author": "demo_alisa",
        "title": "Ищем дизайнера интерфейса для школьного бота",
        "looking_for": "Дизайнер интерфейсов",
        "description": (
            "Делаем бота с расписанием для всей школы. Нужен человек, который "
            "нарисует кнопки, иконки и приветственную картинку. Опыт не обязателен."
        ),
        "responses": (
            (
                "demo_katya",
                "Я рисую интерфейсы и могу сделать макеты. Готова показать свои работы.",
            ),
        ),
    },
    {
        "author": "demo_dima",
        "title": "Нужен программист для метеостанции на ESP32",
        "looking_for": "Программист (Python или C++)",
        "description": (
            "Железо собрано, нужно помочь с программой, которая отправляет данные "
            "датчиков на сайт. Будем работать вместе после уроков."
        ),
        "responses": (
            (
                "demo_alisa",
                "Пишу на Python, с ESP32 пока не работала, но хочу разобраться.",
            ),
        ),
    },
    {
        "author": "demo_misha",
        "title": "Собираем команду на турнир по робототехнике",
        "looking_for": "Конструктор и программист",
        "description": (
            "Готовимся к региональным соревнованиям. Роботов собираем и "
            "программируем вместе, тренировки по выходным."
        ),
        "responses": (),
    },
    {
        "author": "demo_katya",
        "title": "Проект «Умный класс»: набор завершён",
        "looking_for": "Программист",
        "description": "Команда уже собрана, спасибо всем, кто откликнулся!",
        "is_open": False,
        "responses": (),
    },
    {
        "author": "demo_dima",
        "title": "Ищу напарника для хакатона",
        "looking_for": "Любой участник",
        "description": "Хочу участвовать в хакатоне школьных проектов и ищу напарника.",
        "status": TeamPost.Status.PENDING,
        "responses": (),
    },
)

DEMO_SKILLS = {
    'demo_alisa': [('Python', 'intermediate'), ('Telegram-боты', 'intermediate'),
                   ('Pygame', 'beginner'), ('Git и GitHub', 'beginner')],
    'demo_dima': [('Arduino', 'advanced'), ('ESP32', 'intermediate'),
                  ('Электроника и пайка', 'intermediate'), ('Python', 'beginner')],
    'demo_katya': [('HTML и CSS', 'advanced'), ('Дизайн интерфейсов', 'intermediate'),
                   ('JavaScript', 'beginner'), ('Django', 'beginner')],
    'demo_misha': [('Робототехника', 'advanced'), ('3D-печать', 'intermediate'),
                   ('3D-моделирование', 'intermediate'), ('Arduino', 'intermediate'),
                   ('C++', 'beginner')],
}

# Дней от сегодня, название, тип, место и описание.
EVENTS = (
    (
        5,
        "Мастер-класс: первый сайт на Django",
        Event.Type.WORKSHOP,
        "Брянск, центр цифрового образования",
        "Разберём, как устроен сайт, и сделаем простую страницу с нуля.",
    ),
    (
        12,
        "Региональный турнир по робототехнике",
        Event.Type.COMPETITION,
        "Брянск, центр цифрового образования",
        "Командное соревнование: роботы проходят трассу на скорость и точность.",
    ),
    (
        25,
        "Хакатон школьных проектов",
        Event.Type.COMPETITION,
        "Онлайн",
        "Двое суток на создание прототипа. Команды по 2–4 человека.",
    ),
    (
        45,
        "Мастер-класс: основы Arduino",
        Event.Type.WORKSHOP,
        "Клинцы, дом творчества",
        "Подключим датчики и заставим светодиоды мигать в ритме музыки.",
    ),
    (
        80,
        "Фестиваль IT-проектов Брянской области",
        Event.Type.COMPETITION,
        "Брянск, центр цифрового образования",
        "Защита проектов школьников перед жюри и выставка работ.",
    ),
    (
        -20,
        "Мастер-класс: Python для начинающих",
        Event.Type.WORKSHOP,
        "Онлайн",
        "Первое знакомство с программированием на Python.",
    ),
)


def make_cover(color, accent):
    """Рисует простую обложку без внешних изображений и системных шрифтов."""
    image = Image.new("RGB", (640, 360), color)
    draw = ImageDraw.Draw(image)
    draw.ellipse((380, -60, 700, 260), fill=accent)
    draw.rectangle((40, 220, 300, 320), fill=accent)
    draw.ellipse((90, 60, 190, 160), outline="white", width=6)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return ContentFile(buffer.getvalue())


class Command(BaseCommand):
    help = "Создаёт демо-данные; --reset удаляет их вместе с файлами обложек."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Удалить данные пользователей demo_* и демонстрационные события.",
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Подтвердить создание или удаление без интерактивного вопроса.",
        )

    def handle(self, *args, **options):
        operation = "удалит демо-данные" if options["reset"] else "создаст демо-аккаунты"
        if not options["yes"]:
            answer = input(
                f"Команда {operation}. Используйте только на демо-сайте. "
                "Продолжить? (yes/no): "
            )
            if answer.strip().lower() != "yes":
                self.stdout.write("Отменено.")
                return

        if options["reset"]:
            self.reset_demo_data()
            return

        password = get_random_string(12, "abcdefghjkmnpqrstuvwxyz23456789")
        with transaction.atomic():
            users = self.create_users(password)
            tags = {
                name: Tag.objects.get_or_create(name=name)[0]
                for name in TAG_NAMES
            }
            self.create_projects(users, tags)
            self.create_team_posts(users)
            self.create_events()

        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
        self.stdout.write("Логины: " + ", ".join(user[0] for user in USERS))
        self.stdout.write(f"Общий пароль демо-пользователей: {password}")
        self.stdout.write("Модератор: demo_mod. Сохраните пароль в надёжном месте.")

    def reset_demo_data(self):
        """Удаляет только записи, принадлежащие демо-аккаунтам/событиям."""
        User = get_user_model()
        demo_users = User.objects.filter(username__startswith=DEMO_PREFIX)
        demo_user_ids = list(demo_users.values_list("id", flat=True))
        project_ids = list(
            Project.objects.filter(author_id__in=demo_user_ids).values_list(
                "id", flat=True
            )
        )
        post_ids = list(
            TeamPost.objects.filter(author_id__in=demo_user_ids).values_list(
                "id", flat=True
            )
        )
        comment_ids = list(
            Comment.objects.filter(
                Q(author_id__in=demo_user_ids) | Q(project_id__in=project_ids)
            ).values_list("id", flat=True)
        )
        response_ids = list(
            Response.objects.filter(
                Q(author_id__in=demo_user_ids) | Q(post_id__in=post_ids)
            ).values_list("id", flat=True)
        )

        with transaction.atomic():
            report_filters = (
                (Report.Kind.PROJECT, project_ids),
                (Report.Kind.COMMENT, comment_ids),
                (Report.Kind.TEAM_POST, post_ids),
                (Report.Kind.RESPONSE, response_ids),
            )
            for kind, object_ids in report_filters:
                if object_ids:
                    Report.objects.filter(kind=kind, object_id__in=object_ids).delete()

            for project in Project.objects.filter(id__in=project_ids):
                if project.image:
                    project.image.delete(save=False)

            for profile in Profile.objects.filter(user_id__in=demo_user_ids):
                if profile.avatar:
                    profile.avatar.delete(save=False)

            demo_users.delete()
            Event.objects.filter(description__contains=DEMO_EVENT_MARK).delete()

            for tag in Tag.objects.filter(name__in=TAG_NAMES):
                if not tag.projects.exists():
                    tag.delete()

        self.stdout.write(self.style.SUCCESS("Демо-данные и обложки удалены."))

    def create_users(self, password):
        User = get_user_model()
        users = {}
        for username, school, city, interests, about, is_moderator in USERS:
            user, _ = User.objects.get_or_create(username=username)
            user.set_password(password)   # при каждом запуске пароль обновляется
            user.save()
            if is_moderator:
                user.groups.add(Group.objects.get(name=ROLE_GROUPS['moderator']))
            Profile.objects.update_or_create(user=user, defaults={
                'school': school, 'city': city,
                'interests': interests, 'about': about,
            })
            for skill_name, level in DEMO_SKILLS.get(username, []):
                UserSkill.objects.get_or_create(
                    user=user, skill=Skill.objects.get(name=skill_name),
                    defaults={'level': level},
                )
            users[username] = user
        return users

    def create_projects(self, users, tags):
        for number, item in enumerate(PROJECTS, start=1):
            status = item.get("status", Project.Status.APPROVED)
            project, _ = Project.objects.update_or_create(
                author=users[item["author"]],
                title=item["title"],
                defaults={
                    "description": item["description"],
                    "status": status,
                    "moderator_comment": item.get("moderator_comment", ""),
                    "moderated_at": (
                        None
                        if status == Project.Status.PENDING
                        else timezone.now()
                    ),
                },
            )
            project.tags.set([tags[name] for name in item["tags"]])
            if not project.image:
                project.image.save(
                    f"demo_{number}.png",
                    make_cover(item["color"], item["accent"]),
                    save=True,
                )

            for username in item.get("voters", ()):
                Vote.objects.get_or_create(
                    project=project,
                    user=users[username],
                )
            for username, text in item.get("comments", ()):
                Comment.objects.get_or_create(
                    project=project,
                    author=users[username],
                    text=text,
                )

        project = Project.objects.get(
            author=users["demo_katya"],
            title="Сайт школьной газеты",
        )
        comment = Comment.objects.get(
            project=project,
            author=users["demo_misha"],
        )
        Report.objects.get_or_create(
            reporter=users["demo_katya"],
            kind=Report.Kind.COMMENT,
            object_id=comment.pk,
            defaults={
                "reason": Report.Reason.INAPPROPRIATE,
                "details": "Комментарий звучит неуважительно.",
            },
        )

    def create_team_posts(self, users):
        for item in TEAM_POSTS:
            status = item.get("status", TeamPost.Status.APPROVED)
            post, _ = TeamPost.objects.update_or_create(
                author=users[item["author"]],
                title=item["title"],
                defaults={
                    "looking_for": item["looking_for"],
                    "description": item["description"],
                    "is_open": item.get("is_open", True),
                    "status": status,
                    "moderator_comment": "",
                    "moderated_at": (
                        None
                        if status == TeamPost.Status.PENDING
                        else timezone.now()
                    ),
                },
            )
            for username, message in item.get("responses", ()):
                Response.objects.get_or_create(
                    post=post,
                    author=users[username],
                    defaults={"message": message},
                )

    def create_events(self):
        base = timezone.localtime().replace(
            hour=15,
            minute=0,
            second=0,
            microsecond=0,
        )
        for days, title, event_type, place, description in EVENTS:
            event = Event.objects.filter(
                title=title,
                description__endswith=DEMO_EVENT_MARK,
            ).first()
            if event is None:
                event = Event.objects.create(
                    title=title,
                    event_type=event_type,
                    starts_at=base + timedelta(days=days),
                    place=place,
                    description=f"{description} {DEMO_EVENT_MARK}",
                    is_published=True,
                )
            event.event_type = event_type
            event.starts_at = base + timedelta(days=days)
            event.place = place
            event.description = f"{description} {DEMO_EVENT_MARK}"
            event.is_published = True
            event.save(
                update_fields=[
                    "event_type",
                    "starts_at",
                    "place",
                    "description",
                    "is_published",
                ]
            )
