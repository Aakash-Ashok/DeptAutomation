"""Per-student statistics shared by dashboards, alerts and the risk model."""
from django.db.models import Count, Sum
from django.utils import timezone

from attendance.models import AttendanceRecord, AttendanceSession

from .models import Assignment, Mark, Submission


def subject_attendance(student, subject):
    """Return (present, total, pct) over closed sessions of a subject. pct is None if no sessions."""
    total = AttendanceSession.objects.filter(subject=subject, active=False).count()
    if total == 0:
        return 0, 0, None
    present = AttendanceRecord.objects.filter(
        session__subject=subject, session__active=False, student=student, status=AttendanceRecord.Status.PRESENT
    ).count()
    return present, total, round(100.0 * present / total, 1)


def subject_marks_pct(student, subject):
    agg = Mark.objects.filter(student=student, assessment__subject=subject).aggregate(
        got=Sum("marks_obtained"), max=Sum("assessment__max_marks")
    )
    if not agg["max"]:
        return None
    return round(100.0 * float(agg["got"]) / float(agg["max"]), 1)


def subject_submission_rate(student, subject):
    """Share of past-due assignments the student submitted (None if nothing was due yet)."""
    due = Assignment.objects.filter(subject=subject, due_date__lte=timezone.now())
    total = due.count()
    if total == 0:
        return None
    done = Submission.objects.filter(student=student, assignment__in=due).count()
    return round(100.0 * done / total, 1)


def student_subject_summary(student, subjects):
    rows = []
    for s in subjects:
        present, total, pct = subject_attendance(student, s)
        rows.append({
            "subject_id": s.id,
            "subject_code": s.code,
            "subject_name": s.name,
            "attended": present,
            "total_sessions": total,
            "attendance_pct": pct,
            "marks_pct": subject_marks_pct(student, s),
            "submission_rate": subject_submission_rate(student, s),
        })
    return rows


def subject_attendance_overview(subject):
    """Average attendance % across the subject's batch for closed sessions."""
    sessions = AttendanceSession.objects.filter(subject=subject, active=False)
    n_sessions = sessions.count()
    n_students = subject.batch.students.count()
    if not n_sessions or not n_students:
        return None
    present = AttendanceRecord.objects.filter(session__in=sessions, status="PRESENT").count()
    return round(100.0 * present / (n_sessions * n_students), 1)


def pass_rates(subjects, pass_pct=40.0):
    """Per subject: share of students whose total marks are >= pass_pct of max."""
    out = []
    for s in subjects:
        rows = (
            Mark.objects.filter(assessment__subject=s)
            .values("student")
            .annotate(got=Sum("marks_obtained"), max=Sum("assessment__max_marks"))
        )
        total = len(rows)
        passed = sum(1 for r in rows if r["max"] and float(r["got"]) / float(r["max"]) * 100 >= pass_pct)
        out.append({
            "subject_id": s.id, "subject_code": s.code, "subject_name": s.name,
            "students_with_marks": total,
            "pass_rate": round(100.0 * passed / total, 1) if total else None,
        })
    return out


def weekly_attendance_trend(subjects, weeks=8):
    """Department-level attendance % per week for the last `weeks` weeks."""
    now = timezone.now()
    out = []
    for i in range(weeks - 1, -1, -1):
        start = now - timezone.timedelta(days=7 * (i + 1))
        end = now - timezone.timedelta(days=7 * i)
        sessions = AttendanceSession.objects.filter(subject__in=subjects, active=False, start_time__gte=start, start_time__lt=end)
        stats = sessions.aggregate(
            n=Count("id", distinct=True),
        )
        expected = sum(s.subject.batch.students.count() for s in sessions.select_related("subject__batch"))
        present = AttendanceRecord.objects.filter(session__in=sessions, status="PRESENT").count()
        out.append({
            "week_start": start.date().isoformat(),
            "sessions": stats["n"],
            "attendance_pct": round(100.0 * present / expected, 1) if expected else None,
        })
    return out


def low_attendance_students(subjects, threshold):
    """List of (student, subject, pct) with attendance below threshold."""
    from accounts.models import User

    results = []
    for s in subjects.select_related("batch"):
        students = User.objects.filter(student_profile__batch=s.batch, is_active=True)
        total = AttendanceSession.objects.filter(subject=s, active=False).count()
        if not total:
            continue
        present_counts = dict(
            AttendanceRecord.objects.filter(session__subject=s, session__active=False, status="PRESENT")
            .values_list("student")
            .annotate(c=Count("id"))
        )
        for st in students:
            pct = 100.0 * present_counts.get(st.id, 0) / total
            if pct < threshold:
                results.append((st, s, round(pct, 1)))
    return results

