from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import AttendanceSessionViewSet, CheckInView, MyAttendanceView

router = DefaultRouter()
router.register("sessions", AttendanceSessionViewSet, basename="attendance-session")

urlpatterns = [
    path("check-in/", CheckInView.as_view(), name="check_in"),
    path("my/", MyAttendanceView.as_view(), name="my_attendance"),
] + router.urls
