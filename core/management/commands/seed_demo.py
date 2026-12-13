"""Создаёт и удаляет демонстрационные данные для показа платформы."""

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

from accounts.models import PortfolioItem, Profile, ProfileComment, Skill, UserSkill
from core.models import Report
from core.roles import MENTOR_GROUP, ROLE_GROUPS
from events.models import Event, EventAttendance
from portfolio.models import (
    BoardTask,
    ChatMessage,
    Comment,
    Favorite,
    MentorReview,
    Project,
    ProjectMember,
    ProjectUpdate,
    Tag,
    Vote,
)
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
    "ИИ и ML",
    "Дизайн",
    "Мобильные",
    "Образование",
)

# Логин, школа/площадка, город, интересы, о себе, роль ('student' | 'mentor' | 'moderator'), палитра аватара.
USERS = (
    (
        "demo_alisa",
        "МБОУ СОШ №5 г. Брянска",
        "Брянск",
        "Python, Telegram-боты, алгоритмы",
        "Делаю ботов для школы и веб-сервисы на Python. Люблю придумывать удобные сценарии и выступать на защитах.",
        "student",
        ((15, 23, 42), (52, 211, 153)),
    ),
    (
        "demo_dima",
        "Брянский городской лицей №1",
        "Брянск",
        "Arduino, ESP32, умный дом, электроника",
        "Собираю устройства на микроконтроллерах: датчики, телеметрия, солнечное питание и веб-дашборды.",
        "student",
        ((6, 78, 59), (167, 243, 208)),
    ),
    (
        "demo_katya",
        "Лицей №2 г. Клинцы",
        "Клинцы",
        "Дизайн интерфейсов, вёрстка, Django",
        "Проектирую макеты в Figma, верстаю адаптивные сайты и редактирую школьную медиаплощадку.",
        "student",
        ((120, 53, 15), (253, 224, 71)),
    ),
    (
        "demo_misha",
        "Кванториум «Брянск»",
        "Брянск",
        "Робототехника, CAD, 3D-печать",
        "Проектирую механику и печатаю детали на 3D-принтере, программирую сервоприводы на C++.",
        "student",
        ((76, 29, 149), (196, 181, 253)),
    ),
    (
        "demo_arseniy",
        "IT-Куб «Брянск»",
        "Брянск",
        "Машинное обучение, компьютерное зрение, Python",
        "Разбираюсь в нейросетях и OpenCV, делаю учебные сервисы для подготовки к олимпиадам.",
        "student",
        ((12, 74, 110), (56, 189, 248)),
    ),
    (
        "demo_sofia",
        "МБОУ СОШ №5 г. Брянска",
        "Брянск",
        "Графика, видеомонтаж, медиапроекты",
        "Отвечаю за визуал, иллюстрации и презентации команд. Верю, что хороший питч — половина успеха.",
        "student",
        ((131, 24, 67), (249, 168, 212)),
    ),
    (
        "demo_ivan",
        "СОШ №6 г. Новозыбков",
        "Новозыбков",
        "Unity, C#, 3D-графика, геймдев",
        "Делаю образовательные игры и 3D-сцены, сейчас собираю интерактивную карту достопримечательностей Брянщины.",
        "student",
        ((30, 58, 138), (147, 197, 253)),
    ),
    (
        "demo_lera",
        "Лицей №2 г. Клинцы",
        "Клинцы",
        "JavaScript, Kotlin, продуктовая аналитика",
        "Пишу фронтенд и Android-утилиты, веду трекеры задач для команд из Клинцов.",
        "student",
        ((17, 94, 89), (94, 234, 212)),
    ),
    (
        "demo_nikita",
        "Брянский городской лицей №1",
        "Брянск",
        "Raspberry Pi, Linux, сети, IoT",
        "Автоматизирую школьные процессы на одноплатных компьютерах и настраиваю серверы под Linux.",
        "student",
        ((63, 63, 70), (250, 204, 21)),
    ),
    (
        "demo_polina",
        "СОШ №6 г. Новозыбков",
        "Новозыбков",
        "Pygame, Scratch, образовательные тренажёры",
        "Создаю понятные интерактивные тренажёры для младших классов и помогаю с презентациями.",
        "student",
        ((127, 29, 29), (252, 165, 165)),
    ),
    (
        "demo_mentor_sergey",
        "IT-Куб «Брянск»",
        "Брянск",
        "Архитектура ПО, Python, Django, ревью кода",
        "Наставник IT-Куба. Помогаю командам выстроить архитектуру, настроить Git и подготовиться к защите проектов.",
        "mentor",
        ((2, 6, 23), (52, 211, 153)),
    ),
    (
        "demo_mentor_elena",
        "Кванториум «Брянск»",
        "Брянск",
        "Робототехника, IoT, прототипирование",
        "Преподаватель промдизайна и робототехники. Курирую инженерные проекты школьников региона.",
        "mentor",
        ((15, 23, 42), (245, 158, 11)),
    ),
    (
        "demo_mod",
        "Центр цифрового образования Брянска",
        "Брянск",
        "Модерация и афиша",
        "Модератор платформы IT-Брянск: проверяю карточки проектов и объявления команд.",
        "moderator",
        ((30, 41, 59), (148, 163, 184)),
    ),
)

DEMO_SKILLS = {
    "demo_alisa": [
        ("Python", "advanced"),
        ("Telegram-боты", "intermediate"),
        ("Pygame", "intermediate"),
        ("HTML и CSS", "beginner"),
        ("Git и GitHub", "intermediate"),
        ("Публичные выступления", "intermediate"),
    ],
    "demo_dima": [
        ("Arduino", "advanced"),
        ("ESP32", "advanced"),
        ("Электроника и пайка", "intermediate"),
        ("C++", "intermediate"),
        ("Python", "beginner"),
        ("3D-моделирование", "beginner"),
    ],
    "demo_katya": [
        ("Дизайн интерфейсов", "advanced"),
        ("HTML и CSS", "advanced"),
        ("Графика и иллюстрация", "intermediate"),
        ("JavaScript", "intermediate"),
        ("Django", "beginner"),
        ("Тексты и документация", "intermediate"),
    ],
    "demo_misha": [
        ("Робототехника", "advanced"),
        ("3D-печать", "advanced"),
        ("3D-моделирование", "intermediate"),
        ("Arduino", "intermediate"),
        ("C++", "intermediate"),
        ("Управление проектом", "beginner"),
    ],
    "demo_arseniy": [
        ("Python", "advanced"),
        ("Нейросети и ИИ", "intermediate"),
        ("Алгоритмы и структуры данных", "advanced"),
        ("Django", "intermediate"),
        ("Linux", "intermediate"),
        ("SQL", "beginner"),
    ],
    "demo_sofia": [
        ("Графика и иллюстрация", "advanced"),
        ("Видеомонтаж", "advanced"),
        ("Дизайн интерфейсов", "intermediate"),
        ("Тексты и документация", "intermediate"),
        ("Публичные выступления", "advanced"),
    ],
    "demo_ivan": [
        ("Unity", "advanced"),
        ("C#", "advanced"),
        ("3D-моделирование", "intermediate"),
        ("Алгоритмы и структуры данных", "intermediate"),
        ("Дизайн интерфейсов", "beginner"),
        ("Git и GitHub", "intermediate"),
    ],
    "demo_lera": [
        ("JavaScript", "advanced"),
        ("HTML и CSS", "advanced"),
        ("Kotlin", "intermediate"),
        ("SQL", "intermediate"),
        ("Дизайн интерфейсов", "intermediate"),
        ("Управление проектом", "intermediate"),
    ],
    "demo_nikita": [
        ("Raspberry Pi", "advanced"),
        ("Linux", "advanced"),
        ("Python", "intermediate"),
        ("Электроника и пайка", "intermediate"),
        ("ESP32", "beginner"),
        ("Git и GitHub", "beginner"),
    ],
    "demo_polina": [
        ("Scratch", "advanced"),
        ("Python", "intermediate"),
        ("Pygame", "intermediate"),
        ("Графика и иллюстрация", "intermediate"),
        ("Публичные выступления", "intermediate"),
    ],
    "demo_mentor_sergey": [
        ("Python", "advanced"),
        ("Django", "advanced"),
        ("Linux", "advanced"),
        ("Алгоритмы и структуры данных", "advanced"),
        ("Управление проектом", "advanced"),
        ("Тексты и документация", "intermediate"),
    ],
    "demo_mentor_elena": [
        ("Робототехника", "advanced"),
        ("Arduino", "advanced"),
        ("3D-печать", "advanced"),
        ("Дизайн интерфейсов", "intermediate"),
        ("Управление проектом", "advanced"),
        ("Публичные выступления", "advanced"),
    ],
}

PROJECTS = (
    {
        "author": "demo_dima",
        "title": "Умная теплица на Arduino",
        "stage": Project.Stage.DONE,
        "mentor": "demo_mentor_elena",
        "github_url": "https://github.com/it-bryansk/smart-greenhouse",
        "demo_url": "https://it-bryansk.demo/greenhouse",
        "description": (
            "Автоматизированная теплица измеряет температуру воздуха, освещённость и "
            "влажность почвы, самостоятельно включает капельный полив и проветривание. "
            "Данные отправляются на веб-дашборд, а график за неделю сохраняется в журнале."
        ),
        "tags": ("Arduino", "IoT", "Робототехника"),
        "color": (16, 120, 72),
        "accent": (110, 231, 183),
        "voters": (
            "demo_alisa",
            "demo_katya",
            "demo_misha",
            "demo_arseniy",
            "demo_nikita",
            "demo_mentor_elena",
            "demo_mod",
        ),
        "favorites": ("demo_alisa", "demo_nikita"),
        "comments": (
            (
                "demo_alisa",
                "Классная идея! А как вы защитили датчики влажности от коррозии?",
            ),
            (
                "demo_misha",
                "Корпус контроллера отлично встал, 3D-крышка держится плотно.",
            ),
            (
                "demo_nikita",
                "Можно подключить оповещения в Telegram через ESP32-шлюз!",
            ),
        ),
        "members": (
            ("demo_misha", ProjectMember.Status.ACCEPTED, "Отвечаю за корпус и крепления датчиков."),
            ("demo_katya", ProjectMember.Status.ACCEPTED, "Делаю графики и интерфейс дашборда."),
        ),
        "updates": (
            (
                "demo_dima",
                "Собрали стенд с тремя датчиками почвы",
                "Откалибровали пороги влажности для томатов и вывели телеметрию на OLED-дисплей.",
            ),
            (
                "demo_katya",
                "Добавлен недельный график полива",
                "Сверстали веб-панель с отображением температуры, влажности и лога включений насоса.",
            ),
            (
                "demo_misha",
                "Финальная сборка влагозащитного корпуса",
                "Напечатали крепление из PETG и протестировали работу в школьном кабинете биологии.",
            ),
        ),
        "tasks": (
            ("Откалибровать датчик влажности", "Снять 10 замеров в сухой и политой почве.", BoardTask.Column.DONE, BoardTask.Priority.HIGH, "demo_dima", 0),
            ("Напечатать защитный короб на 3D-принтере", "Предусмотреть вентиляцию и кабельный ввод.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_misha", 2),
            ("Сверстать экран графиков", "Показать кривую температуры и кнопки ручного полива.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_katya", 1),
            ("Настроить резервное питание от аккумулятора", "Добавить модуль зарядки от солнечной панели.", BoardTask.Column.DOING, BoardTask.Priority.HIGH, "demo_dima", None),
            ("Подготовить стенд к фестивалю в Брянске", "Проверить шланги и напечатать схему сборки.", BoardTask.Column.TODO, BoardTask.Priority.NORMAL, "demo_misha", None),
        ),
        "chats": (
            ("demo_dima", "Закрепляем план: к пятнице нужно проверить дашборд и герметичность бака.", True),
            ("demo_misha", "Крышка напечаталась без перекосов, завтра принесу в лицей.", False),
            ("demo_katya", "Графики уже обновляются с тестового JSON, готова подключать реальный поток.", False),
        ),
        "review": (
            "Отличная законченная инженерная работа",
            "Продуманная калибровка датчиков, аккуратный корпус и понятная визуализация телеметрии.",
            "Добавьте расчёт расхода воды за месяц и сравнение энергопотребления в пасмурные дни.",
        ),
    },
    {
        "author": "demo_alisa",
        "title": "Telegram-бот школьного расписания",
        "stage": Project.Stage.DONE,
        "mentor": "demo_mentor_sergey",
        "github_url": "https://github.com/it-bryansk/school-schedule-bot",
        "description": (
            "Бот мгновенно отвечает на вопрос «что завтра по расписанию?» и присылает "
            "уведомления о заменах кабинетов. Написан на Python, а расписание хранится "
            "в таблице, которую завуч редактирует без программирования."
        ),
        "tags": ("Python", "Боты", "Образование"),
        "color": (29, 78, 216),
        "accent": (147, 197, 253),
        "voters": (
            "demo_dima",
            "demo_katya",
            "demo_misha",
            "demo_arseniy",
            "demo_sofia",
            "demo_lera",
            "demo_polina",
            "demo_mentor_sergey",
        ),
        "favorites": ("demo_katya", "demo_lera", "demo_polina"),
        "comments": (
            (
                "demo_katya",
                "Очень выручает всю нашу параллель! Понравилась кнопка «Звонки».",
            ),
            (
                "demo_arseniy",
                "Чистый код парсера таблиц, легко адаптировать под другую школу.",
            ),
        ),
        "members": (
            ("demo_katya", ProjectMember.Status.ACCEPTED, "Помогаю с иконками меню и онбордингом."),
            ("demo_arseniy", ProjectMember.Status.ACCEPTED, "Добавил кэширование расписания и тесты."),
        ),
        "updates": (
            (
                "demo_alisa",
                "Запуск бота для 8–11 классов",
                "Подключили выбор класса, кэш расписания и утренние напоминания о первом уроке.",
            ),
            (
                "demo_arseniy",
                "Оптимизировали ответ до 120 мс",
                "Перенесли кэш в память и добавили автоматическую проверку формата таблицы замен.",
            ),
        ),
        "tasks": (
            ("Реализовать команду /today и /tomorrow", "С кнопками быстрого выбора класса.", BoardTask.Column.DONE, BoardTask.Priority.HIGH, "demo_alisa", 0),
            ("Добавить кэширование таблицы", "Чтобы бот не падал при пике запросов утром.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_arseniy", 1),
            ("Нарисовать стикерпак-подсказку", "Карточка быстрого старта для пятиклассников.", BoardTask.Column.DOING, BoardTask.Priority.NORMAL, "demo_katya", None),
            ("Добавить рассылку об олимпиадах", "Опциональная подписка в настройках бота.", BoardTask.Column.TODO, BoardTask.Priority.NORMAL, "demo_alisa", None),
        ),
        "chats": (
            ("demo_alisa", "Сегодня уже 94 активных ученика пользуются ботом каждое утро!", True),
            ("demo_arseniy", "Подкрутил тайм-ауты и добавил автотест для замен.", False),
        ),
        "review": (
            "Практичный сервис с реальными пользователями",
            "Чистое разделение загрузки данных и обработчиков команд, хороший UX в кнопках.",
            "Добавьте ролевое ограничение на публикацию экстренных объявлений и бэкап расписания.",
        ),
    },
    {
        "author": "demo_katya",
        "title": "Сайт школьной газеты",
        "stage": Project.Stage.IN_PROGRESS,
        "github_url": "https://github.com/it-bryansk/school-media",
        "description": (
            "Редакция публикует репортажи с олимпиад, фотогалереи и афишу кружков. "
            "Сайт сделан на Django с удобной панелью редактора, тегами рубрик и поиском."
        ),
        "tags": ("Web", "Python", "Дизайн"),
        "color": (180, 83, 9),
        "accent": (253, 224, 71),
        "voters": ("demo_alisa", "demo_dima", "demo_sofia", "demo_lera", "demo_polina"),
        "favorites": ("demo_sofia",),
        "comments": (
            ("demo_dima", "Читается легко и с телефона, и с компьютера!"),
            ("demo_misha", "Сайт так себе, делали бы лучше."),
        ),
        "members": (
            ("demo_sofia", ProjectMember.Status.ACCEPTED, "Готовлю обложки выпусков и фотоотчёты."),
            ("demo_lera", ProjectMember.Status.APPLIED, "Могу помочь с фильтрами рубрик на JS."),
        ),
        "updates": (
            (
                "demo_katya",
                "Обновили вёрстку главной полосы",
                "Добавили карточки спецпроектов, тёмную тему для чтения и ленту свежих заметок.",
            ),
        ),
        "tasks": (
            ("Сверстать сетку рубрик", "Адаптивные карточки для главной страницы.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_katya", 0),
            ("Подготовить иллюстрации к осеннему выпуску", "Серия обложек под формат 16:9.", BoardTask.Column.DOING, BoardTask.Priority.NORMAL, "demo_sofia", None),
            ("Настроить RSS-экспорт заметок", "Чтобы материалы автоматически попадали в канал школы.", BoardTask.Column.TODO, BoardTask.Priority.NORMAL, "demo_katya", None),
        ),
    },
    {
        "author": "demo_misha",
        "title": "Робот-манипулятор",
        "stage": Project.Stage.DONE,
        "mentor": "demo_mentor_elena",
        "github_url": "https://github.com/it-bryansk/robo-arm-4dof",
        "description": (
            "Четырёхосевая механическая рука напечатана на 3D-принтере из PLA и PETG. "
            "Управляется с джойстика, умеет запоминать до 20 точек траектории и "
            "сортировать кубики по цвету."
        ),
        "tags": ("Робототехника", "3D-печать", "Arduino"),
        "color": (91, 33, 182),
        "accent": (196, 181, 253),
        "voters": (
            "demo_alisa",
            "demo_dima",
            "demo_katya",
            "demo_arseniy",
            "demo_ivan",
            "demo_mentor_elena",
        ),
        "favorites": ("demo_dima", "demo_ivan"),
        "comments": (
            ("demo_dima", "Захват получился очень плавным, редуктор не люфтит!"),
            ("demo_mentor_elena", "Отличная проработка кинематики захвата."),
        ),
        "members": (
            ("demo_dima", ProjectMember.Status.ACCEPTED, "Настраиваю питание сервоприводов."),
        ),
        "updates": (
            (
                "demo_misha",
                "Добавили запись траекторий в EEPROM",
                "Теперь манипулятор повторяет последовательность из 15 шагов по нажатию одной кнопки.",
            ),
            (
                "demo_dima",
                "Разделили силовое питание и логику",
                "Убрали просадки напряжения при одновременном движении трёх сервоприводов.",
            ),
        ),
        "tasks": (
            ("Спроектировать шестерни основания", "Усиленный профиль зуба под нагрузку.", BoardTask.Column.DONE, BoardTask.Priority.HIGH, "demo_misha", 0),
            ("Стабилизировать питание 5V/6A", "Установить отдельный DC-DC преобразователь.", BoardTask.Column.DONE, BoardTask.Priority.HIGH, "demo_dima", 1),
            ("Добавить датчик цвета TCS34725", "Автосортировка зелёных и жёлтых деталей.", BoardTask.Column.DOING, BoardTask.Priority.NORMAL, "demo_misha", None),
        ),
        "chats": (
            ("demo_misha", "Перед защитой проверим калибровку углов на всех четырёх осях.", True),
            ("demo_dima", "Понижающий преобразователь припаян, просадок больше нет.", False),
        ),
        "review": (
            "Надёжная механика и чистая электроника",
            "Грамотное разделение силового питания и отличная воспроизводимость печати.",
            "Сделайте плавное ускорение при старте сервоприводов для бережного захвата.",
        ),
    },
    {
        "author": "demo_alisa",
        "title": "Игра «Лабиринт» на Python",
        "stage": Project.Stage.IN_PROGRESS,
        "github_url": "https://github.com/it-bryansk/maze-pygame",
        "description": (
            "Аркада на pygame: генерация нового лабиринта при каждом запуске, три "
            "уровня сложности, режим «фонарик» в темноте и локальная таблица рекордов."
        ),
        "tags": ("Python", "Игры"),
        "color": (190, 18, 60),
        "accent": (253, 164, 175),
        "voters": ("demo_misha", "demo_ivan", "demo_polina", "demo_arseniy"),
        "comments": (
            ("demo_ivan", "Алгоритм генерации через DFS выглядит очень бодро!"),
        ),
        "updates": (
            (
                "demo_alisa",
                "Добавили динамический свет фонарика",
                "Теперь на сложном уровне видна только область вокруг игрока и редкие маячки.",
            ),
        ),
    },
    {
        "author": "demo_dima",
        "title": "Метеостанция на ESP32",
        "stage": Project.Stage.IN_PROGRESS,
        "mentor": "demo_mentor_elena",
        "github_url": "https://github.com/it-bryansk/esp32-weather",
        "description": (
            "Автономная станция измеряет температуру, давление и влажность, отправляет "
            "показания по Wi-Fi раз в 10 минут и питается от солнечной панели."
        ),
        "tags": ("IoT", "Arduino"),
        "color": (14, 116, 144),
        "accent": (165, 243, 252),
        "voters": ("demo_alisa", "demo_misha", "demo_nikita", "demo_mentor_elena"),
        "comments": (
            ("demo_katya", "Интересно, на сколько дней хватает аккумулятора в пасмурную погоду?"),
            ("demo_nikita", "Если перевести ESP32 в deep-sleep, продержится больше двух недель."),
        ),
        "members": (
            ("demo_nikita", ProjectMember.Status.ACCEPTED, "Настраиваю сервер приёма телеметрии."),
        ),
        "updates": (
            (
                "demo_dima",
                "Настроили deep-sleep режим",
                "Потребление в режиме сна снизилось до 45 мкА — батареи хватает на две недели.",
            ),
        ),
    },
    {
        "author": "demo_arseniy",
        "title": "Распознавание дорожных знаков для школьного курса ПДД",
        "stage": Project.Stage.IN_PROGRESS,
        "mentor": "demo_mentor_sergey",
        "github_url": "https://github.com/it-bryansk/pdd-vision-assistant",
        "demo_url": "https://it-bryansk.demo/pdd-vision",
        "description": (
            "Веб-тренажёр и нейросетевой классификатор на Python помогают школьникам "
            "распознавать дорожные знаки с фотографий и разбирать типовые ситуации на перекрёстках."
        ),
        "tags": ("ИИ и ML", "Python", "Образование"),
        "color": (3, 105, 161),
        "accent": (125, 211, 252),
        "voters": (
            "demo_alisa",
            "demo_dima",
            "demo_katya",
            "demo_lera",
            "demo_nikita",
            "demo_mentor_sergey",
        ),
        "favorites": ("demo_alisa", "demo_mentor_sergey"),
        "comments": (
            ("demo_polina", "У нас на классном часе по ПДД точно бы пригодилось!"),
            ("demo_mentor_sergey", "Хорошая точность классификации на редких знаках."),
        ),
        "members": (
            ("demo_lera", ProjectMember.Status.ACCEPTED, "Делаю интерфейс викторины на JavaScript."),
            ("demo_sofia", ProjectMember.Status.INVITED, "Приглашена оформить обучающие карточки."),
        ),
        "updates": (
            (
                "demo_arseniy",
                "Обучили модель на 42 классах знаков",
                "Точность на валидационной выборке достигла 93.4% за счёт аугментаций с размытием.",
            ),
            (
                "demo_lera",
                "Готов режим мини-теста из 10 карточек",
                "Добавили мгновенный разбор ошибок и сохранение лучшего счёта в браузере.",
            ),
        ),
        "tasks": (
            ("Собрать датасет редких предупреждающих знаков", "Минимум 60 фото на класс.", BoardTask.Column.DONE, BoardTask.Priority.HIGH, "demo_arseniy", 0),
            ("Сверстать экран викторины ПДД", "Карточки с таймером и подсказкой.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_lera", 1),
            ("Добавить режим загрузки фото с камеры", "Сжатие изображения перед отправкой на сервер.", BoardTask.Column.DOING, BoardTask.Priority.HIGH, "demo_arseniy", None),
            ("Провести тестирование в 6-м классе", "Собрать обратную связь по сложным вопросам.", BoardTask.Column.TODO, BoardTask.Priority.NORMAL, "demo_lera", None),
        ),
        "chats": (
            ("demo_arseniy", "Собрали новую модель на ONNX — отвечает быстрее в 3 раза.", True),
            ("demo_lera", "Обновила кнопки на мобильной версии викторины, ничего не съезжает.", False),
        ),
        "review": (
            "Актуальный образовательный ML-проект",
            "Чёткая метрика на валидации и удачная подача через интерактивный квиз.",
            "Добавьте отображение уверенности модели и примеры граничных случаев, когда знак частично перекрыт.",
        ),
    },
    {
        "author": "demo_ivan",
        "title": "3D-путеводитель по историческим местам Брянска",
        "stage": Project.Stage.DONE,
        "mentor": "demo_mentor_elena",
        "github_url": "https://github.com/it-bryansk/bryansk-3d-guide",
        "demo_url": "https://it-bryansk.demo/bryansk3d",
        "description": (
            "Интерактивная прогулка на Unity с 3D-моделями знаковых мест Брянской области: "
            "Курган Бессмертия, Свенский монастырь, Партизанская поляна и исторические факты."
        ),
        "tags": ("Игры", "3D-печать", "Дизайн", "Образование"),
        "color": (67, 56, 202),
        "accent": (165, 180, 252),
        "voters": (
            "demo_alisa",
            "demo_katya",
            "demo_misha",
            "demo_sofia",
            "demo_polina",
            "demo_lera",
            "demo_mentor_elena",
        ),
        "favorites": ("demo_katya", "demo_sofia", "demo_polina"),
        "comments": (
            ("demo_sofia", "Модель Свенского монастыря смотрится потрясающе!"),
            ("demo_misha", "Круто было бы распечатать эти объекты в виде настольных макетов."),
        ),
        "members": (
            ("demo_sofia", ProjectMember.Status.ACCEPTED, "Тексты экскурсий и аудиогид."),
            ("demo_misha", ProjectMember.Status.ACCEPTED, "Оптимизация 3D-сеток для печати."),
        ),
        "updates": (
            (
                "demo_ivan",
                "Добавлена локация Партизанской поляны",
                "Смоделировали мемориальный комплекс и подключили интерактивные точки осмотра.",
            ),
            (
                "demo_sofia",
                "Записали 6 коротких аудиосправок",
                "Озвучили исторические карточки для школьных уроков краеведения.",
            ),
        ),
        "review": (
            "Сильное сочетание краеведения и 3D-технологий",
            "Продуманная навигация по сценам и бережное отношение к историческим деталям.",
            "Соберите WebGL-сборку, чтобы путеводитель открывался прямо из школьного браузера.",
        ),
    },
    {
        "author": "demo_sofia",
        "title": "Школьный видеоподкаст и медиатека «Кадр 32»",
        "stage": Project.Stage.IN_PROGRESS,
        "description": (
            "Площадка для школьных видеоинтервью с айтишниками и учителями Брянской "
            "области: таймкоды выпусков, конспекты советов и подборка полезных ресурсов."
        ),
        "tags": ("Web", "Дизайн", "Образование"),
        "color": (157, 23, 77),
        "accent": (249, 168, 212),
        "voters": ("demo_alisa", "demo_katya", "demo_ivan", "demo_polina"),
        "comments": (
            ("demo_alisa", "Таймкоды к выпускам очень удобные — сразу находишь нужный вопрос."),
        ),
        "members": (
            ("demo_katya", ProjectMember.Status.ACCEPTED, "Оформление карточек и сетки плеера."),
        ),
        "updates": (
            (
                "demo_sofia",
                "Вышел первый выпуск о подготовке к IT-олимпиадам",
                "Смонтировали 18-минутное интервью с призером регионального этапа и добавили конспект.",
            ),
        ),
    },
    {
        "author": "demo_lera",
        "title": "Трекер подготовки к ОГЭ и олимпиадам",
        "stage": Project.Stage.IN_PROGRESS,
        "mentor": "demo_mentor_sergey",
        "github_url": "https://github.com/it-bryansk/exam-tracker-app",
        "description": (
            "Кроссплатформенный трекер тем по информатике и математике: показывает "
            "прогресс по разделам, строит план повторения перед пробниками и работает офлайн."
        ),
        "tags": ("Web", "Мобильные", "Образование"),
        "color": (15, 118, 110),
        "accent": (94, 234, 212),
        "voters": ("demo_alisa", "demo_arseniy", "demo_katya", "demo_polina", "demo_mentor_sergey"),
        "favorites": ("demo_arseniy",),
        "comments": (
            ("demo_arseniy", "Алгоритм интервального повторения для формул — то, что нужно!"),
        ),
        "tasks": (
            ("Составить чек-лист тем ОГЭ по информатике", "25 блоков от систем счисления до Python.", BoardTask.Column.DONE, BoardTask.Priority.NORMAL, "demo_lera", None),
            ("Сделать офлайн-сохранение в IndexedDB", "Чтобы прогресс не терялся без интернета.", BoardTask.Column.DOING, BoardTask.Priority.HIGH, "demo_lera", None),
            ("Добавить режим недельных целей", "Кольцо прогресса в личном кабинете.", BoardTask.Column.TODO, BoardTask.Priority.NORMAL, "demo_lera", None),
        ),
    },
    {
        "author": "demo_nikita",
        "title": "Умный школьный звонок и расписание на Raspberry Pi",
        "stage": Project.Stage.IDEA,
        "description": (
            "Концепция замены старого механического звонка на Raspberry Pi с веб-профилями "
            "«Обычный день», «Сокращённые уроки» и «Экзамен», чтобы не сбивать тишину в соседних классах."
        ),
        "tags": ("IoT", "Образование", "Arduino"),
        "color": (71, 85, 105),
        "accent": (250, 204, 21),
        "voters": ("demo_dima", "demo_misha", "demo_mentor_elena"),
        "comments": (
            ("demo_dima", "Обязательно заложите аппаратное реле с ручным выключателем на случай сбоя."),
        ),
    },
    {
        "author": "demo_polina",
        "title": "Тренажёр таблицы умножения в Scratch и Pygame",
        "stage": Project.Stage.DONE,
        "description": (
            "Яркий игровой тренажёр для учеников 2–4 классов: космолёт ускоряется за "
            "правильные ответы, а учитель видит темы, где класс чаще ошибается."
        ),
        "tags": ("Игры", "Python", "Образование"),
        "color": (185, 28, 28),
        "accent": (254, 202, 202),
        "voters": ("demo_alisa", "demo_katya", "demo_ivan", "demo_sofia"),
        "comments": (
            ("demo_katya", "Понравились космические спрайты и понятная озвучка!"),
        ),
    },
    {
        "author": "demo_katya",
        "title": "Приложение для учёта оценок",
        "stage": Project.Stage.IN_PROGRESS,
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
        "stage": Project.Stage.IDEA,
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
        "project_title": "Telegram-бот школьного расписания",
        "event_title": "Хакатон школьных проектов «Код Брянщины»",
        "skills": ("Дизайн интерфейсов", "Графика и иллюстрация"),
        "description": (
            "Развиваем бота с расписанием для школ области. Нужен человек, который "
            "оформит карточки подсказок, иконки и мини-баннер к весеннему запуску."
        ),
        "responses": (
            (
                "demo_katya",
                "Я рисую интерфейсы и могу сделать макеты. Готова показать свои работы!",
            ),
            (
                "demo_sofia",
                "Могу подключиться к иллюстрациям и карточкам для младших классов.",
            ),
        ),
    },
    {
        "author": "demo_dima",
        "title": "Нужен программист для метеостанции на ESP32",
        "looking_for": "Программист (Python или C++)",
        "project_title": "Метеостанция на ESP32",
        "skills": ("ESP32", "Python", "Linux"),
        "description": (
            "Железо собрано, нужно дописать надёжную отправку телеметрии на сервер и "
            "график прогноза давления за последние 24 часа."
        ),
        "responses": (
            (
                "demo_alisa",
                "Пишу на Python, с ESP32 пока не работала, но хочу разобраться.",
            ),
            (
                "demo_nikita",
                "Могу поднять лёгкий приёмник на Raspberry Pi и сохранять графики в SQLite.",
            ),
        ),
    },
    {
        "author": "demo_arseniy",
        "title": "В команду тренажёра ПДД нужен специалист по 3D или иллюстрациям",
        "looking_for": "Иллюстратор / Дизайнер",
        "project_title": "Распознавание дорожных знаков для школьного курса ПДД",
        "event_title": "Фестиваль IT-проектов Брянской области",
        "skills": ("Дизайн интерфейсов", "Графика и иллюстрация", "Python"),
        "description": (
            "Модель классификации уже работает, но хочется сделать 15 сцен сложных "
            "перекрёстков для режима викторины."
        ),
        "responses": (
            (
                "demo_sofia",
                "Очень интересная тема! Давайте набросаем первые 3 перекрёстка на этой неделе.",
            ),
        ),
    },
    {
        "author": "demo_ivan",
        "title": "Ищем историка-редактора для 3D-путеводителя по Брянску",
        "looking_for": "Редактор текстов и фактчекер",
        "project_title": "3D-путеводитель по историческим местам Брянска",
        "skills": ("Тексты и документация", "Unity"),
        "description": (
            "Хотим добавить 5 новых объектов из уездов и городов области: Севск, "
            "Трубчевск, Овстуг. Нужна помощь с короткими описаниями и озвучкой."
        ),
        "responses": (
            (
                "demo_polina",
                "Могу помочь с текстами и проверкой исторических дат для Овстуга.",
            ),
        ),
    },
    {
        "author": "demo_misha",
        "title": "Собираем команду на региональный турнир по робототехнике",
        "looking_for": "Конструктор и программист",
        "event_title": "Региональный турнир по робототехнике",
        "skills": ("Робототехника", "Arduino", "C++"),
        "description": (
            "Готовимся к соревнованиям в Кванториуме. Собираем шасси на датчиках "
            "линии и отрабатываем прохождение трассы по выходным."
        ),
        "responses": (
            (
                "demo_dima",
                "Готов отвечать за калибровку оптических датчиков и плату разводки.",
            ),
        ),
    },
    {
        "author": "demo_nikita",
        "title": "Ищем Python-разработчика для проекта «Умный школьный звонок»",
        "looking_for": "Backend-разработчик на Python",
        "project_title": "Умный школьный звонок и расписание на Raspberry Pi",
        "skills": ("Python", "Linux", "Raspberry Pi"),
        "description": (
            "Нужна простая веб-панель на Raspberry Pi для переключения расписания "
            "звонков по дням недели и праздникам."
        ),
        "responses": (),
    },
    {
        "author": "demo_lera",
        "title": "Команда из Клинцов ищет тестировщика трекера ОГЭ",
        "looking_for": "Тестировщик и методист",
        "project_title": "Трекер подготовки к ОГЭ и олимпиадам",
        "skills": ("JavaScript", "Тексты и документация"),
        "description": (
            "Перед публикацией в школах проверяем чек-листы заданий по информатике "
            "и работу офлайн-режима на разных смартфонах."
        ),
        "responses": (
            (
                "demo_arseniy",
                "Проверю формулы и задачи второй части ОГЭ, напишу баг-репорт.",
            ),
        ),
    },
    {
        "author": "demo_sofia",
        "title": "Ищем оператора и моушн-дизайнера в медиакоманду «Кадр 32»",
        "looking_for": "Видеомонтажёр",
        "project_title": "Школьный видеоподкаст и медиатека «Кадр 32»",
        "skills": ("Видеомонтаж", "Публичные выступления"),
        "description": (
            "Снимаем короткие истории про школьные IT-команды Брянска. Нужна помощь с "
            "заставками, титрами и выравниванием звука."
        ),
        "responses": (),
    },
    {
        "author": "demo_katya",
        "title": "Проект «Умный класс»: набор завершён",
        "looking_for": "Программист",
        "skills": ("Python", "Django"),
        "description": "Команда уже собрана, спасибо всем, кто откликнулся!",
        "is_open": False,
        "responses": (),
    },
    {
        "author": "demo_dima",
        "title": "Ищу напарника для хакатона",
        "looking_for": "Любой участник",
        "skills": ("Python",),
        "description": "Хочу участвовать в хакатоне школьных проектов и ищу напарника.",
        "status": TeamPost.Status.PENDING,
        "responses": (),
    },
)

# Дней от сегодня, название, тип, место, описание, участники «Пойду».
EVENTS = (
    (
        3,
        "Мастер-класс: первый сайт на Django",
        Event.Type.WORKSHOP,
        "Брянск, IT-Куб на ул. Дуки",
        "Разберём архитектуру веб-приложения, шаблоны и опубликуем первую страницу.",
        ("demo_alisa", "demo_katya", "demo_lera", "demo_mentor_sergey"),
    ),
    (
        7,
        "День открытых лабораторий Кванториума",
        Event.Type.WORKSHOP,
        "Брянск, Кванториум",
        "Экскурсия по мастерским 3D-печати, робототехники и беспилотных систем для новых команд.",
        ("demo_misha", "demo_dima", "demo_polina", "demo_mentor_elena", "demo_nikita"),
    ),
    (
        12,
        "Региональный турнир по робототехнике",
        Event.Type.COMPETITION,
        "Брянск, Центр цифрового образования",
        "Командное соревнование: автономные роботы проходят трассу с препятствиями на время.",
        ("demo_misha", "demo_dima", "demo_nikita", "demo_ivan", "demo_mentor_elena"),
    ),
    (
        18,
        "Разбор олимпиадных задач на Python и C++",
        Event.Type.WORKSHOP,
        "Онлайн",
        "Практикум от наставников IT-Куба: графы, динамическое программирование и быстрый ввод.",
        ("demo_arseniy", "demo_alisa", "demo_ivan", "demo_lera", "demo_mentor_sergey"),
    ),
    (
        25,
        "Хакатон школьных проектов «Код Брянщины»",
        Event.Type.COMPETITION,
        "Онлайн",
        "48 часов на создание прототипа полезного сервиса для своего города или школы.",
        (
            "demo_alisa",
            "demo_dima",
            "demo_katya",
            "demo_arseniy",
            "demo_sofia",
            "demo_lera",
            "demo_ivan",
        ),
    ),
    (
        38,
        "Мастер-класс: основы Arduino и телеметрии",
        Event.Type.WORKSHOP,
        "Клинцы, Центр творчества и лицей №2",
        "Соберём схему с датчиком температуры и научимся строить графики показаний.",
        ("demo_katya", "demo_lera", "demo_dima", "demo_nikita"),
    ),
    (
        60,
        "Фестиваль IT-проектов Брянской области",
        Event.Type.COMPETITION,
        "Брянск, Центр «ОГМА»",
        "Большая выставка школьных разработок, стенды команд и питч перед жюри наставников.",
        (
            "demo_alisa",
            "demo_dima",
            "demo_katya",
            "demo_misha",
            "demo_arseniy",
            "demo_sofia",
            "demo_ivan",
            "demo_mentor_sergey",
            "demo_mentor_elena",
        ),
    ),
    (
        -12,
        "Питч-сессия осенних идей команд",
        Event.Type.WORKSHOP,
        "Брянск, IT-Куб",
        "Разбирали первые прототипы школьников и искали недостающих участников в команды.",
        ("demo_alisa", "demo_sofia", "demo_arseniy"),
    ),
    (
        -24,
        "Мастер-класс: Python для начинающих",
        Event.Type.WORKSHOP,
        "Онлайн",
        "Первое знакомство с переменными, циклами и созданием простых игр на Python.",
        ("demo_polina", "demo_alisa"),
    ),
    (
        -42,
        "Школьный геймджем «32 бит»",
        Event.Type.COMPETITION,
        "Новозыбков / Онлайн",
        "Уик-энд по созданию мини-игр про историю и природу Брянского края.",
        ("demo_ivan", "demo_alisa", "demo_polina"),
    ),
)

PORTFOLIO_ITEMS = (
    ("demo_alisa", PortfolioItem.Kind.CONTEST, "Призёр регионального этапа ВсОШ по информатике", 2026, "Вышла в финал среди 9–11 классов на Python.", "https://github.com/it-bryansk"),
    ("demo_alisa", PortfolioItem.Kind.COURSE, "Код будущего: разработка ботов", 2025, "Защитила выпускной проект школьного чат-помощника.", ""),
    ("demo_dima", PortfolioItem.Kind.AWARD, "Диплом «Инженерный старт Брянщины»", 2026, "1 место в номинации «Умная автоматика и IoT».", ""),
    ("demo_dima", PortfolioItem.Kind.WORK, "Система контроля полива для школьного кабинета биологии", 2025, "Работает в кабинете биологии без перебоев с весны.", ""),
    ("demo_katya", PortfolioItem.Kind.CONTEST, "Лучший UI-прототип школьного хакатона", 2026, "Спецприз жюри за доступность и типографику.", ""),
    ("demo_misha", PortfolioItem.Kind.AWARD, "Победитель кубка Кванториума по робототехнике", 2025, "Сборка автономного захвата на 4 сервоприводах.", ""),
    ("demo_arseniy", PortfolioItem.Kind.CONTEST, "Финалист хакатона по компьютерному зрению", 2026, "Классификатор дорожных знаков на лёгких нейросетях.", ""),
    ("demo_sofia", PortfolioItem.Kind.COURSE, "Школа научного видео и сторителлинга «ОГМА»", 2025, "Подготовила 4 видеорепортажа о проектах школьников.", ""),
    ("demo_ivan", PortfolioItem.Kind.CONTEST, "Победитель геймджема «32 бит»", 2026, "Интерактивная 3D-экскурсия на Unity за 48 часов.", ""),
    ("demo_lera", PortfolioItem.Kind.COURSE, "Практикум по мобильной разработке на Kotlin", 2025, "Прототип оффлайн-трекера для подготовки к экзаменам.", ""),
    ("demo_nikita", PortfolioItem.Kind.WORK, "Локальный файловый и Git-сервер для кружка информатики", 2026, "Настроен на Raspberry Pi 4 под Debian Linux.", ""),
    ("demo_polina", PortfolioItem.Kind.AWARD, "Грамота за лучший образовательный проект для начальной школы", 2026, "Внедрено на уроках математики в 3 классе.", ""),
)

WALL_COMMENTS = (
    ("demo_alisa", "demo_katya", "Спасибо за помощь с кнопками бота, всё работает идеально!"),
    ("demo_alisa", "demo_mentor_sergey", "Уверенная защита проекта, смело подавайтесь на областной фестиваль."),
    ("demo_dima", "demo_misha", "Заходи на следующей неделе в Кванториум — допечатаем держатель для солнечной панели."),
    ("demo_katya", "demo_sofia", "Очень стильная сетка получилась у школьной газеты!"),
    ("demo_misha", "demo_mentor_elena", "Редуктор манипулятора стал настоящим украшением нашей выставки."),
    ("demo_arseniy", "demo_alisa", "Возьмёшь в следующую команду с классификатором картинок?"),
    ("demo_ivan", "demo_polina", "Обязательно покажи 3D-путеводитель ученикам на классном часу!"),
    ("demo_lera", "demo_katya", "Рады видеть команду из Клинцов в топе атласа школ!"),
    ("demo_nikita", "demo_dima", "На выходных допишу скрипт приёма пакетов с твоей метеостанции."),
    ("demo_mentor_sergey", "demo_arseniy", "Пишите в чат доски задач, если понадобится помощь с развёртыванием модели."),
)


def make_cover(index, color, accent):
    """Рисует техно-обложку проекта без внешних шрифтов и ассетов."""
    image = Image.new("RGB", (640, 360), color)
    draw = ImageDraw.Draw(image)
    dark = (max(6, color[0] - 24), max(8, color[1] - 24), max(14, color[2] - 24))
    grid = (
        min(255, color[0] + 22),
        min(255, color[1] + 22),
        min(255, color[2] + 22),
    )
    for x in range(0, 640, 40):
        draw.line((x, 0, x, 360), fill=grid, width=1)
    for y in range(0, 360, 40):
        draw.line((0, y, 640, y), fill=grid, width=1)

    variant = index % 4
    if variant == 0:
        draw.ellipse((350, -70, 710, 290), fill=dark)
        draw.ellipse((380, -40, 680, 260), outline=accent, width=6)
        draw.rectangle((48, 228, 290, 312), fill=accent)
        draw.ellipse((86, 62, 198, 174), outline="white", width=5)
    elif variant == 1:
        draw.polygon([(380, 40), (600, 140), (520, 330), (310, 250)], fill=dark, outline=accent)
        draw.rectangle((56, 64, 240, 112), fill=accent)
        draw.rectangle((56, 134, 190, 160), fill="white")
        draw.ellipse((430, 120, 530, 220), outline="white", width=5)
    elif variant == 2:
        draw.rectangle((0, 240, 640, 360), fill=dark)
        draw.ellipse((420, 45, 585, 210), fill=accent)
        draw.ellipse((70, 50, 230, 210), outline=accent, width=6)
        draw.line((150, 130, 502, 128), fill="white", width=4)
    else:
        draw.ellipse((190, -100, 690, 400), outline=accent, width=4)
        draw.ellipse((260, -30, 620, 330), outline="white", width=2)
        draw.rectangle((64, 210, 340, 300), fill=dark, outline=accent, width=3)
        draw.ellipse((430, 80, 540, 190), fill=accent)

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return ContentFile(buffer.getvalue())


def make_avatar(index, bg, accent):
    """Рисует контрастную геометрическую эмблему-аватар участника."""
    image = Image.new("RGB", (240, 240), bg)
    draw = ImageDraw.Draw(image)
    draw.ellipse((24, 24, 216, 216), outline=accent, width=6)
    shape = index % 3
    if shape == 0:
        draw.polygon([(120, 52), (182, 166), (58, 166)], fill=accent)
        draw.ellipse((100, 108, 140, 148), fill=bg)
    elif shape == 1:
        draw.rectangle((66, 66, 174, 174), fill=accent)
        draw.ellipse((88, 88, 152, 152), fill=bg)
    else:
        draw.ellipse((64, 64, 176, 176), fill=accent)
        draw.polygon([(120, 78), (154, 120), (120, 162), (86, 120)], fill=bg)

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return ContentFile(buffer.getvalue())


class Command(BaseCommand):
    help = "Создаёт насыщенные демо-данные; --reset удаляет их вместе с медиафайлами."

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
            projects = self.create_projects(users, tags)
            events = self.create_events(users)
            self.create_team_posts(users, projects, events)
            self.create_profile_activity(users)

        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
        self.stdout.write("Логины: " + ", ".join(user[0] for user in USERS))
        self.stdout.write(f"Общий пароль демо-пользователей: {password}")
        self.stdout.write("Наставники: demo_mentor_sergey, demo_mentor_elena. Модератор: demo_mod.")

    def reset_demo_data(self):
        """Удаляет только записи, принадлежащие демо-аккаунтам/событиям."""
        User = get_user_model()
        demo_users = User.objects.filter(username__startswith=DEMO_PREFIX)
        demo_user_ids = list(demo_users.values_list("id", flat=True))
        project_ids = list(
            Project.objects.filter(author_id__in=demo_user_ids).values_list("id", flat=True)
        )
        post_ids = list(
            TeamPost.objects.filter(author_id__in=demo_user_ids).values_list("id", flat=True)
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

            for upd in ProjectUpdate.objects.filter(
                Q(author_id__in=demo_user_ids) | Q(project_id__in=project_ids)
            ):
                if upd.image:
                    upd.image.delete(save=False)

            for profile in Profile.objects.filter(user_id__in=demo_user_ids):
                if profile.avatar:
                    profile.avatar.delete(save=False)

            demo_users.delete()
            Event.objects.filter(description__contains=DEMO_EVENT_MARK).delete()

            for tag in Tag.objects.filter(name__in=TAG_NAMES):
                if not tag.projects.exists():
                    tag.delete()

        self.stdout.write(self.style.SUCCESS("Демо-данные и медиафайлы удалены."))

    def create_users(self, password):
        User = get_user_model()
        mentor_group = Group.objects.get(name=MENTOR_GROUP)
        moderator_group = Group.objects.get(name=ROLE_GROUPS["moderator"])
        skills_by_name = {s.name: s for s in Skill.objects.all()}

        users = {}
        for idx, (username, school, city, interests, about, role, ava_palette) in enumerate(USERS, start=1):
            user, _ = User.objects.get_or_create(username=username)
            user.set_password(password)
            user.save()

            if role == "moderator":
                user.groups.add(moderator_group)
            elif role == "mentor":
                user.groups.add(mentor_group)

            profile, _ = Profile.objects.update_or_create(
                user=user,
                defaults={
                    "school": school,
                    "city": city,
                    "interests": interests,
                    "about": about,
                    "show_school_city": True,
                    "show_bio": True,
                    "show_portfolio": True,
                    "show_wall": True,
                    "birth_year": 1990 if role in ("mentor", "moderator") else 2009,
                    "guardian_consent": True,
                },
            )
            if not profile.avatar:
                bg, accent = ava_palette
                profile.avatar.save(
                    f"demo_ava_{idx}.png",
                    make_avatar(idx, bg, accent),
                    save=True,
                )

            for skill_name, level in DEMO_SKILLS.get(username, ()):
                skill = skills_by_name.get(skill_name)
                if skill is not None:
                    UserSkill.objects.update_or_create(
                        user=user,
                        skill=skill,
                        defaults={"level": level},
                    )
            users[username] = user
        return users

    def create_projects(self, users, tags):
        projects_by_title = {}
        for number, item in enumerate(PROJECTS, start=1):
            status = item.get("status", Project.Status.APPROVED)
            mentor_name = item.get("mentor")
            project, _ = Project.objects.update_or_create(
                author=users[item["author"]],
                title=item["title"],
                defaults={
                    "description": item["description"],
                    "stage": item.get("stage", Project.Stage.IN_PROGRESS),
                    "mentor": users[mentor_name] if mentor_name else None,
                    "github_url": item.get("github_url", ""),
                    "demo_url": item.get("demo_url", ""),
                    "status": status,
                    "moderator_comment": item.get("moderator_comment", ""),
                    "moderated_at": (
                        None if status == Project.Status.PENDING else timezone.now()
                    ),
                },
            )
            project.tags.set([tags[name] for name in item["tags"]])
            if not project.image:
                project.image.save(
                    f"demo_{number}.png",
                    make_cover(number, item["color"], item["accent"]),
                    save=True,
                )

            for username in item.get("voters", ()):
                Vote.objects.get_or_create(project=project, user=users[username])

            for username in item.get("favorites", ()):
                Favorite.objects.get_or_create(project=project, user=users[username])

            for username, text in item.get("comments", ()):
                Comment.objects.get_or_create(
                    project=project,
                    author=users[username],
                    text=text,
                )

            for username, m_status, msg in item.get("members", ()):
                ProjectMember.objects.update_or_create(
                    project=project,
                    user=users[username],
                    defaults={"status": m_status, "message": msg},
                )

            created_updates = []
            for author_name, up_title, up_body in item.get("updates", ()):
                upd, _ = ProjectUpdate.objects.get_or_create(
                    project=project,
                    title=up_title,
                    defaults={"author": users[author_name], "body": up_body},
                )
                created_updates.append(upd)

            for t_title, t_details, t_col, t_prio, assignee_name, up_idx in item.get("tasks", ()):
                linked_upd = (
                    created_updates[up_idx]
                    if up_idx is not None and up_idx < len(created_updates)
                    else None
                )
                BoardTask.objects.get_or_create(
                    project=project,
                    title=t_title,
                    defaults={
                        "author": users[item["author"]],
                        "assignee": users[assignee_name] if assignee_name else None,
                        "details": t_details,
                        "column": t_col,
                        "priority": t_prio,
                        "devlog_entry": linked_upd,
                    },
                )

            for c_author, c_text, c_pinned in item.get("chats", ()):
                ChatMessage.objects.get_or_create(
                    project=project,
                    author=users[c_author],
                    text=c_text,
                    defaults={"is_pinned": c_pinned},
                )

            if item.get("review") and mentor_name:
                summary, strengths, recs = item["review"]
                MentorReview.objects.update_or_create(
                    project=project,
                    author=users[mentor_name],
                    defaults={
                        "summary": summary,
                        "strengths": strengths,
                        "recommendations": recs,
                    },
                )

            projects_by_title[project.title] = project

        newspaper = projects_by_title["Сайт школьной газеты"]
        bad_comment = Comment.objects.get(project=newspaper, author=users["demo_misha"])
        Report.objects.get_or_create(
            reporter=users["demo_katya"],
            kind=Report.Kind.COMMENT,
            object_id=bad_comment.pk,
            defaults={
                "reason": Report.Reason.INAPPROPRIATE,
                "details": "Комментарий звучит неуважительно.",
            },
        )
        return projects_by_title

    def create_team_posts(self, users, projects_by_title, events_by_title):
        skills_by_name = {s.name: s for s in Skill.objects.all()}
        for item in TEAM_POSTS:
            status = item.get("status", TeamPost.Status.APPROVED)
            proj = projects_by_title.get(item.get("project_title"))
            ev = events_by_title.get(item.get("event_title"))
            post, _ = TeamPost.objects.update_or_create(
                author=users[item["author"]],
                title=item["title"],
                defaults={
                    "looking_for": item["looking_for"],
                    "description": item["description"],
                    "project": proj,
                    "event": ev,
                    "is_open": item.get("is_open", True),
                    "status": status,
                    "moderator_comment": "",
                    "moderated_at": (
                        None if status == TeamPost.Status.PENDING else timezone.now()
                    ),
                },
            )
            post.skills.set(
                [skills_by_name[name] for name in item.get("skills", ()) if name in skills_by_name]
            )
            for username, message in item.get("responses", ()):
                Response.objects.get_or_create(
                    post=post,
                    author=users[username],
                    defaults={"message": message},
                )

    def create_events(self, users):
        base = timezone.localtime().replace(hour=15, minute=0, second=0, microsecond=0)
        events_by_title = {}
        for days, title, event_type, place, description, attendees in EVENTS:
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
            else:
                event.event_type = event_type
                event.starts_at = base + timedelta(days=days)
                event.place = place
                event.description = f"{description} {DEMO_EVENT_MARK}"
                event.is_published = True
                event.save(
                    update_fields=["event_type", "starts_at", "place", "description", "is_published"]
                )

            for username in attendees:
                EventAttendance.objects.get_or_create(event=event, user=users[username])

            events_by_title[event.title] = event
        return events_by_title

    def create_profile_activity(self, users):
        for username, kind, title, year, desc, url in PORTFOLIO_ITEMS:
            PortfolioItem.objects.get_or_create(
                user=users[username],
                title=title,
                defaults={"kind": kind, "year": year, "description": desc, "url": url},
            )
        for owner_name, author_name, text in WALL_COMMENTS:
            ProfileComment.objects.get_or_create(
                owner=users[owner_name],
                author=users[author_name],
                text=text,
            )
