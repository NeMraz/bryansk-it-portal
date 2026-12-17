from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify-email/resend/", views.resend_verification, name="resend_verification"),
    path("verify-email/<str:token>/", views.verify_email, name="verify_email"),
    path("login/", views.ThrottledLoginView.as_view(), name="login"),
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
    path("data/export/", views.data_export, name="data_export"),
    path("delete/", views.delete_account, name="delete_account"),
    path("profile/<int:user_id>/", views.profile_detail, name="profile"),
    path('portfolio/', views.portfolio_manage, name='portfolio'),
    path('portfolio/<int:pk>/edit/', views.portfolio_edit, name='portfolio_edit'),
    path('portfolio/<int:pk>/delete/', views.portfolio_delete, name='portfolio_delete'),
    path('profile/<int:user_id>/wall/', views.wall_comment_create, name='wall_create'),
    path('wall/<int:pk>/edit/', views.wall_comment_edit, name='wall_edit'),
    path('wall/<int:pk>/delete/', views.wall_comment_delete, name='wall_delete'),
]
