from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import NotificationViewSet, RunAlertsView

router = DefaultRouter()
router.register("", NotificationViewSet, basename="notification")

urlpatterns = [path("run-alerts/", RunAlertsView.as_view(), name="run_alerts")] + router.urls
