"""Окончательно удаляет сообщения чата, которые были удалены давно.

Запуск:  python manage.py purge_chat            (старше 30 дней)
         python manage.py purge_chat --days 7   (старше 7 дней)
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from portfolio.models import ChatMessage


class Command(BaseCommand):
    help = 'Окончательно удаляет сообщения чата, удалённые более N дней назад'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=30, help='Срок хранения в днях')

    def handle(self, *args, **options):
        border = timezone.now() - timedelta(days=options['days'])
        deleted, _ = ChatMessage.objects.filter(deleted_at__lt=border).delete()
        self.stdout.write(self.style.SUCCESS(f'Окончательно удалено сообщений: {deleted}'))