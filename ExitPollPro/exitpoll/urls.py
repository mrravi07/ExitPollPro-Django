from django.urls import path
from . import views

urlpatterns = [
    # Web Views
    path("", views.ml_dashboard, name="ml_dashboard"),
    path("report/", views.report_page, name="report_page"),
    path("feedback/", views.feedback_page, name="feedback_page"),
    path("datasets/results/2019/raw/", views.raw_data_dashboard, name="raw_data_dashboard"),
    # Health & JSON REST API
    path("health/", views.health_check, name="health_check"),
    path("api/v1/summary/", views.api_summary, name="api_summary"),
    path("api/v1/constituencies/", views.api_constituencies, name="api_constituencies"),
    path("api/v1/ml-metrics/", views.api_ml_metrics, name="api_ml_metrics"),
]
