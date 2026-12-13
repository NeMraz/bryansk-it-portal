from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("about/", views.about, name="about"),
    path("schools/", views.schools_atlas, name="schools"),
    path("search/", views.search, name="search"),
    path("notifications/", views.notification_list, name="notifications"),
    path(
        "notifications/read-all/",
        views.notification_mark_all_read,
        name="notifications_read_all",
    ),
    path(
        "notifications/clear/",
        views.notification_clear,
        name="notifications_clear",
    ),
]
