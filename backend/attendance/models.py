import secrets

from django.conf import settings
from django.db import models


def _new_secret():
    return secrets.token_hex(32)


class AttendanceSession(models.Model):
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="attendance_sessions")
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attendance_sessions")
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    radius = models.PositiveIntegerField(default=50, help_text="Geofence radius in metres")
    active = models.BooleanField(default=True)
    secret = models.CharField(max_length=64, default=_new_secret, editable=False)

    class Meta:
        ordering = ["-start_time"]

    def __str__(self):
        return f"{self.subject.code} @ {self.start_time:%Y-%m-%d %H:%M}"


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"

    class Method(models.TextChoices):
        QR = "QR", "QR"
        MANUAL = "MANUAL", "Manual"

    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name="records")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attendance_records")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PRESENT)
    timestamp = models.DateTimeField(auto_now=True)
    # Location is stored only for QR check-ins, to validate the geofence.
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.QR)

    class Meta:
        ordering = ["student__student_profile__roll_number"]
        constraints = [models.UniqueConstraint(fields=["session", "student"], name="unique_attendance_record")]
