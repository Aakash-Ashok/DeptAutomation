"""Creating notifications and running the automatic (smart) alerts."""
from django.conf import settings
from django.utils import timezone

from .models import Notification


def notify(user, type_, message, dedupe_key=""):
    """Create a notification; with a dedupe_key, the same alert is only sent once."""
    if dedupe_key and Notification.objects.filter(user=user, dedupe_key=dedupe_key).exists():
        return None
    return Notification.objects.create(user=user, type=type_, message=message, dedupe_key=dedupe_key)


def notify_many(users, type_, message, dedupe_key=""):
    return [notify(u, type_, message, dedupe_key) for u in users]


def check_low_attendance(subjects=None):
    """Alert students (and their subject teacher) when attendance drops below the threshold.

    One alert per student, subject and calendar week, so students are reminded weekly
    while they stay below the threshold rather than on every session.
    """
    from academics.models import Subject
    from academics.stats import low_attendance_students

    threshold = settings.LOW_ATTENDANCE_THRESHOLD
    subjects = subjects if subjects is not None else Subject.objects.all()
    week = timezone.now().strftime("%G-W%V")
    sent = 0
    for student, subject, pct in low_attendance_students(subjects, threshold):
        n = notify(
            student, Notification.Type.LOW_ATTENDANCE,
            f"Your attendance in {subject.code} {subject.name} is {pct}%, below the required {threshold:.0f}%.",
            dedupe_key=f"lowatt:{subject.id}:{week}",
        )
        if n:
            sent += 1
            if subject.teacher:
                notify(
                    subject.teacher, Notification.Type.LOW_ATTENDANCE,
                    f"{student.name} has {pct}% attendance in {subject.code}.",
                    dedupe_key=f"lowatt:{subject.id}:{student.id}:{week}",
                )
    return sent


def check_missed_assignments():
    """Alert students who missed an assignment deadline (once per assignment)."""
    from academics.models import Assignment, Submission
    from accounts.models import User

    sent = 0
    for a in Assignment.objects.filter(due_date__lt=timezone.now()).select_related("subject__batch"):
        submitted = set(Submission.objects.filter(assignment=a).values_list("student_id", flat=True))
        for st in User.objects.filter(student_profile__batch=a.subject.batch, is_active=True).exclude(id__in=submitted):
            if notify(
                st, Notification.Type.MISSED_ASSIGNMENT,
                f"You missed the deadline for '{a.title}' ({a.subject.code}).",
                dedupe_key=f"missed:{a.id}",
            ):
                sent += 1
    return sent


def notify_high_risk(predictions):
    """Alert students and their teachers about high-risk predictions (once per week)."""
    week = timezone.now().strftime("%G-W%V")
    sent = 0
    for p in predictions:
        if p.risk_level != "HIGH":
            continue
        where = f" in {p.subject.code}" if p.subject else ""
        if notify(
            p.student, Notification.Type.HIGH_RISK,
            f"Our early-warning model flags you as at risk{where}. Please talk to your teacher about a study plan.",
            dedupe_key=f"risk:{p.subject_id}:{week}",
        ):
            sent += 1
        if p.subject and p.subject.teacher:
            notify(
                p.subject.teacher, Notification.Type.HIGH_RISK,
                f"{p.student.name} is predicted HIGH risk{where} (score {p.score:.2f}).",
                dedupe_key=f"risk:{p.subject_id}:{p.student_id}:{week}",
            )
    return sent


def run_all_alerts():
    return {"low_attendance": check_low_attendance(), "missed_assignments": check_missed_assignments()}
