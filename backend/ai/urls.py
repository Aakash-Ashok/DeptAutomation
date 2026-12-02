from django.urls import path

from . import views

urlpatterns = [
    path("status/", views.StatusView.as_view(), name="ai_status"),
    path("risk/", views.RiskListView.as_view(), name="risk_list"),
    path("risk/refresh/", views.RiskRefreshView.as_view(), name="risk_refresh"),
    path("notes/<int:pk>/summarise/", views.SummariseNoteView.as_view(), name="note_summarise"),
    path("notes/<int:pk>/quiz/", views.GenerateQuizView.as_view(), name="note_quiz"),
    path("chat/", views.ChatView.as_view(), name="chat"),
    path("submissions/<int:pk>/suggest-grade/", views.SuggestGradeView.as_view(), name="suggest_grade"),
    path("question-papers/generate/", views.GenerateQuestionPaperView.as_view(), name="generate_paper"),
    path("timetable/generate/", views.GenerateTimetableView.as_view(), name="generate_timetable"),
]
