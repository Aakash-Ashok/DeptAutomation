from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Type(models.TextChoices):
        LOW_ATTENDANCE = "LOW_ATTENDANCE", "Low attendance"
        MISSED_ASSIGNMENT = "MISSED_ASSIGNMENT", "Missed assignment"
        HIGH_RISK = "HIGH_RISK", "High risk"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"
        GRADE = "GRADE", "Grade released"
        ASSIGNMENT = "ASSIGNMENT", "New assignment"
        GENERAL = "GENERAL", "General"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.GENERAL)
    message = models.TextField()
    read = models.BooleanField(default=False)
    # Used to avoid sending the same automatic alert twice.
    dedupe_key = models.CharField(max_length=200, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
