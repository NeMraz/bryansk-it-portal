from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

from .models import Profile


class ForcePasswordChangeMiddleware:
    """Не пускает дальше, пока временный пароль не будет заменён."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (
            user.is_authenticated
            and not self.is_allowed(request.path_info)
            and Profile.objects.filter(
                user=user,
                must_change_password=True,
            ).exists()
        ):
            messages.warning(
                request,
                "Ваш пароль сбросил администратор. "
                "Придумайте новый пароль, чтобы продолжить.",
            )
            return redirect("accounts:password_change")
        return self.get_response(request)

    @staticmethod
    def is_allowed(path):
        allowed_paths = (
            reverse("accounts:password_change"),
            reverse("accounts:logout"),
        )
        return path in allowed_paths or path.startswith(("/static/", "/media/"))
