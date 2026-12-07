from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("", views.event_list, name="list"),
    path("<int:pk>/", views.event_detail, name="detail"),
    path("<int:pk>/attend/", views.event_attend_toggle, name="attend"),
    path("<int:pk>/calendar.ics", views.event_ics, name="ics"),
]
