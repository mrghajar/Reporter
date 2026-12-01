from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.home, name="home"),
    path("reports/", views.consumer_home, name="consumer_home"),
    path("reports/<int:report_id>/", views.run_report, name="run_report"),
    path("manage/", views.admin_home, name="admin_home"),
]
