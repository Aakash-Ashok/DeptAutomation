from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("batches", views.BatchViewSet, basename="batch")
router.register("subjects", views.SubjectViewSet, basename="subject")
router.register("rooms", views.RoomViewSet, basename="room")
router.register("assessments", views.AssessmentViewSet, basename="assessment")
router.register("marks", views.MarkViewSet, basename="mark")
router.register("notes", views.NoteViewSet, basename="note")
router.register("quizzes", views.QuizViewSet, basename="quiz")
router.register("assignments", views.AssignmentViewSet, basename="assignment")
router.register("submissions", views.SubmissionViewSet, basename="submission")
router.register("announcements", views.AnnouncementViewSet, basename="announcement")
router.register("question-papers", views.QuestionPaperViewSet, basename="question-paper")
router.register("timetables", views.TimetableViewSet, basename="timetable")
router.register("timetable-entries", views.TimetableEntryViewSet, basename="timetable-entry")
router.register("teacher-unavailability", views.TeacherUnavailabilityViewSet, basename="teacher-unavailability")

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("analytics/", views.DepartmentAnalyticsView.as_view(), name="analytics"),
    path("my-timetable/", views.MyTimetableView.as_view(), name="my_timetable"),
] + router.urls
