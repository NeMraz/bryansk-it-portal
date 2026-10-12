from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        from .skills_catalog import load_skills
        # После каждой команды migrate проверяем, что каталог навыков заполнен
        post_migrate.connect(load_skills, sender=self)