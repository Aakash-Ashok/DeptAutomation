from django.conf import settings
from django.db import models


class RiskPrediction(models.Model):
    class Level(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="risk_predictions")
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, null=True, blank=True, related_name="risk_predictions")
    risk_level = models.CharField(max_length=10, choices=Level.choices)
    score = models.FloatField(help_text="Predicted probability of failing (0-1)")
    attendance_pct = models.FloatField(default=0)
    marks_pct = models.FloatField(default=0)
    submission_rate = models.FloatField(default=0)
    generated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score"]
        constraints = [models.UniqueConstraint(fields=["student", "subject"], name="unique_risk_per_student_subject")]


class ChatMessage(models.Model):
    """History of the study assistant chat, per student."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_messages")
    subject = models.ForeignKey("academics.Subject", on_delete=models.SET_NULL, null=True, blank=True)
    role = models.CharField(max_length=10, choices=[("user", "user"), ("assistant", "assistant")])
    content = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
