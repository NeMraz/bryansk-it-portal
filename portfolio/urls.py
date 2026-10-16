from django.urls import path

from . import views
from . import chat_views


app_name = "portfolio"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("my/", views.my_projects, name="my"),
    path("favorites/", views.favorites_list, name="favorites"),
    path("moderation/", views.moderation_queue, name="moderation"),
    path("create/", views.project_create, name="create"),
    path("<int:pk>/comment/", views.comment_create, name="comment_create"),
    path("comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    path('comments/<int:pk>/edit/', views.comment_edit, name='comment_edit'),
    path("<int:pk>/vote/", views.vote_toggle, name="vote"),
    path("<int:pk>/favorite/", views.favorite_toggle, name="favorite"),
    path("<int:pk>/", views.project_detail, name="detail"),
    path("<int:pk>/edit/", views.project_edit, name="edit"),
    path("<int:pk>/delete/", views.project_delete, name="delete"),
    path("<int:pk>/moderate/", views.moderate_project, name="moderate"),
    path('<int:pk>/team/', views.team_manage, name='team'),
    path('<int:pk>/team/invite/', views.team_invite, name='team_invite'),
    path('<int:pk>/team/apply/', views.team_apply, name='team_apply'),
    path('<int:pk>/team/invitation/', views.team_invitation_respond, name='team_invitation'),
    path('<int:pk>/team/<int:user_id>/application/', views.team_application_respond, name='team_application'),
    path('<int:pk>/team/<int:user_id>/remove/', views.team_remove, name='team_remove'),
    path('<int:pk>/chat/', chat_views.chat, name='chat'),
    path('<int:pk>/chat/post/', chat_views.chat_post, name='chat_post'),
    path('<int:pk>/chat/<int:message_id>/delete/', chat_views.chat_delete, name='chat_delete'),
    path('<int:pk>/chat/<int:message_id>/pin/', chat_views.chat_pin, name='chat_pin'),
    path('<int:pk>/team/roles/', chat_views.roles_manage, name='roles'),
    path('<int:pk>/team/roles/<int:role_id>/edit/', chat_views.role_edit, name='role_edit'),
    path('<int:pk>/team/roles/<int:role_id>/delete/', chat_views.role_delete, name='role_delete'),
    path('<int:pk>/team/<int:user_id>/role/', chat_views.team_set_role, name='team_set_role'),
]
