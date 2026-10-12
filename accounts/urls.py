from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="accounts/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password/change/",
        views.PasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "manage/passwords/",
        views.password_reset_tool,
        name="password_reset_tool",
    ),
    path(
        "manage/passwords/<int:user_id>/reset/",
        views.password_reset_do,
        name="password_reset_do",
    ),
    path(
        "manage/passwords/done/<str:token>/",
        views.password_reset_done,
        name="password_reset_done",
    ),
    path('skills/', views.skills_manage, name='skills'),
    path('skills/<int:pk>/delete/', views.skill_delete, name='skill_delete'),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("profile/<int:user_id>/", views.profile_detail, name="profile"),
]
