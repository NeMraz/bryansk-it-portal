from django.urls import path

from . import views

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
]
