from django.urls import path

from . import views
from . import board_views
from . import chat_views


app_name = "portfolio"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("my/", views.my_projects, name="my"),
    path("favorites/", views.favorites_list, name="favorites"),
    path("moderation/", views.moderation_queue, name="moderation"),
    path("chats/", chat_views.chat_list, name="chats"),
    path("create/", views.project_create, name="create"),
    path("<int:pk>/comment/", views.comment_create, name="comment_create"),
    path("comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    path('comments/<int:pk>/edit/', views.comment_edit, name='comment_edit'),
    path("<int:pk>/devlog/add/", views.devlog_create, name="devlog_create"),
    path("devlog/<int:pk>/delete/", views.devlog_delete, name="devlog_delete"),
    path("<int:pk>/mentor-review/", views.mentor_review_save, name="mentor_review_save"),
    path("mentor-review/<int:pk>/delete/", views.mentor_review_delete, name="mentor_review_delete"),
    path("<int:pk>/team/mentor/", views.team_set_mentor, name="team_set_mentor"),
    path("<int:pk>/vote/", views.vote_toggle, name="vote"),
    path("<int:pk>/favorite/", views.favorite_toggle, name="favorite"),
    path("<int:pk>/", views.project_detail, name="detail"),
    path("<int:pk>/edit/", views.project_edit, name="edit"),
    path("<int:pk>/stage/", views.project_change_stage, name="change_stage"),
    path("<int:pk>/delete/", views.project_delete, name="delete"),
    path("<int:pk>/moderate/", views.moderate_project, name="moderate"),
    path('<int:pk>/team/', views.team_manage, name='team'),
    path('<int:pk>/team/invite/', views.team_invite, name='team_invite'),
    path('<int:pk>/team/apply/', views.team_apply, name='team_apply'),
    path('<int:pk>/team/invitation/', views.team_invitation_respond, name='team_invitation'),
    path('<int:pk>/team/<int:user_id>/application/', views.team_application_respond, name='team_application'),
    path('<int:pk>/team/<int:user_id>/remove/', views.team_remove, name='team_remove'),
    path('<int:pk>/chat/', chat_views.chat, name='chat'),
    path('<int:pk>/board/', board_views.project_board, name='board'),
    path('<int:pk>/board/<int:task_id>/move/', board_views.board_task_move, name='board_move'),
    path('<int:pk>/board/<int:task_id>/to-devlog/', board_views.board_task_to_devlog, name='board_to_devlog'),
    path('<int:pk>/board/<int:task_id>/delete/', board_views.board_task_delete, name='board_delete'),
    path('<int:pk>/chat/poll/', chat_views.chat_poll, name='chat_poll'),
    path('<int:pk>/chat/post/', chat_views.chat_post, name='chat_post'),
    path('<int:pk>/chat/<int:message_id>/delete/', chat_views.chat_delete, name='chat_delete'),
    path('<int:pk>/chat/<int:message_id>/pin/', chat_views.chat_pin, name='chat_pin'),
    path('<int:pk>/team/roles/', chat_views.roles_manage, name='roles'),
    path('<int:pk>/team/roles/<int:role_id>/edit/', chat_views.role_edit, name='role_edit'),
    path('<int:pk>/team/roles/<int:role_id>/delete/', chat_views.role_delete, name='role_delete'),
    path('<int:pk>/team/<int:user_id>/role/', chat_views.team_set_role, name='team_set_role'),
]
