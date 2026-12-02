from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsHOD, IsHODOrTeacher, IsStudent, ReadOnlyOrHOD
from accounts.scoping import (
    announcement_filter, can_manage_subject, department_of, visible_batches, visible_students, visible_subjects,
)
from notifications.models import Notification
from notifications.services import notify, notify_many

from . import stats
from .models import (
    DAYS, Announcement, Assessment, Assignment, Mark, Note, QuestionPaper, Quiz, QuizAttempt, Room, Subject,
    Submission, TeacherUnavailability, Timetable, TimetableEntry,
)
from .serializers import (
    AnnouncementSerializer, AssessmentSerializer, AssignmentSerializer, BatchSerializer, BulkMarkItemSerializer,
    MarkSerializer, NoteSerializer, QuestionPaperSerializer, QuizSerializer, RoomSerializer, SubjectSerializer,
    SubmissionSerializer, SubmitSerializer, TeacherUnavailabilitySerializer, TimetableEntrySerializer,
    TimetableSerializer,
)
from .text_extract import index_note

READ_METHODS = ("GET", "HEAD", "OPTIONS")


def _check_subject(user, subject):
    if not can_manage_subject(user, subject):
        raise PermissionDenied("You don't manage this subject.")


class DeptContextMixin:
    def get_serializer_context(self):
        return {**super().get_serializer_context(), "department": department_of(self.request.user)}


# ---------------- Batches, subjects, rooms (HOD) ----------------

class BatchViewSet(DeptContextMixin, viewsets.ModelViewSet):
    serializer_class = BatchSerializer
    permission_classes = [ReadOnlyOrHOD]

    def get_queryset(self):
        return visible_batches(self.request.user)

    def perform_create(self, serializer):
        serializer.save(department=department_of(self.request.user))

    def perform_destroy(self, instance):
        if instance.students.exists():
            raise ValidationError("Move or remove this class's students before deleting it.")
        instance.delete()


class SubjectViewSet(DeptContextMixin, viewsets.ModelViewSet):
    serializer_class = SubjectSerializer
    permission_classes = [ReadOnlyOrHOD]

    def get_queryset(self):
        qs = visible_subjects(self.request.user).select_related("batch", "teacher")
        batch = self.request.query_params.get("batch")
        return qs.filter(batch_id=batch) if batch else qs

    @action(detail=True, methods=["get"], permission_classes=[IsHODOrTeacher])
    def students(self, request, pk=None):
        subject = self.get_object()
        rows = []
        for st in User.objects.filter(student_profile__batch=subject.batch, is_active=True).select_related("student_profile").order_by("student_profile__roll_number"):
            present, total, pct = stats.subject_attendance(st, subject)
            rows.append({
                "id": st.id, "name": st.name, "roll_number": st.student_profile.roll_number,
                "attendance_pct": pct, "attended": present, "total_sessions": total,
                "marks_pct": stats.subject_marks_pct(st, subject),
                "submission_rate": stats.subject_submission_rate(st, subject),
            })
        return Response(rows)


class RoomViewSet(viewsets.ModelViewSet):
    serializer_class = RoomSerializer
    permission_classes = [IsHOD]

    def get_queryset(self):
        return Room.objects.filter(department=department_of(self.request.user))

    def perform_create(self, serializer):
        serializer.save(department=department_of(self.request.user))


# ---------------- Assessments & marks ----------------

class AssessmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssessmentSerializer

    def get_permissions(self):
        if self.request.method in READ_METHODS:
            return [IsAuthenticated()]
        return [IsHODOrTeacher()]

    def get_queryset(self):
        qs = Assessment.objects.filter(subject__in=visible_subjects(self.request.user)).select_related("subject")
        subject = self.request.query_params.get("subject")
        return qs.filter(subject_id=subject) if subject else qs

    def perform_create(self, serializer):
        _check_subject(self.request.user, serializer.validated_data["subject"])
        serializer.save()

    def perform_update(self, serializer):
        _check_subject(self.request.user, serializer.instance.subject)
        if "subject" in serializer.validated_data:
            _check_subject(self.request.user, serializer.validated_data["subject"])
        serializer.save()

    def perform_destroy(self, instance):
        _check_subject(self.request.user, instance.subject)
        instance.delete()

    @action(detail=True, methods=["get", "post"], url_path="marks")
    def marks(self, request, pk=None):
        """GET: marks for every student in the batch. POST: bulk upsert [{student, marks_obtained}]."""
        assessment = self.get_object()
        subject = assessment.subject
        if request.user.role == "STUDENT":
            raise PermissionDenied()
        if request.method == "POST":
            _check_subject(request.user, subject)
            items = BulkMarkItemSerializer(data=request.data, many=True)
            items.is_valid(raise_exception=True)
            valid_ids = set(User.objects.filter(student_profile__batch=subject.batch).values_list("id", flat=True))
            with transaction.atomic():
                for item in items.validated_data:
                    if item["student"] not in valid_ids:
                        raise ValidationError(f"Student {item['student']} is not in {subject.batch.name}.")
                    if item["marks_obtained"] is None:
                        Mark.objects.filter(assessment=assessment, student_id=item["student"]).delete()
                        continue
                    if item["marks_obtained"] > assessment.max_marks:
                        raise ValidationError(f"Marks cannot exceed {assessment.max_marks}.")
                    Mark.objects.update_or_create(
                        assessment=assessment, student_id=item["student"],
                        defaults={"marks_obtained": item["marks_obtained"]},
                    )
        existing = {m.student_id: m.marks_obtained for m in assessment.marks.all()}
        students = User.objects.filter(student_profile__batch=subject.batch, is_active=True).select_related("student_profile").order_by("student_profile__roll_number")
        return Response([
            {"student": s.id, "name": s.name, "roll_number": s.student_profile.roll_number, "marks_obtained": existing.get(s.id)}
            for s in students
        ])


class MarkViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Read-only list of marks: students see their own, staff see their subjects'."""

    serializer_class = MarkSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Mark.objects.select_related("assessment__subject", "student__student_profile")
        if user.role == "STUDENT":
            qs = qs.filter(student=user)
        else:
            qs = qs.filter(assessment__subject__in=visible_subjects(user))
        subject = self.request.query_params.get("subject")
        return qs.filter(assessment__subject_id=subject) if subject else qs


# ---------------- Notes & quizzes ----------------

class NoteViewSet(viewsets.ModelViewSet):
    serializer_class = NoteSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method in READ_METHODS:
            return [IsAuthenticated()]
        return [IsHODOrTeacher()]

    def get_queryset(self):
        qs = Note.objects.filter(subject__in=visible_subjects(self.request.user)).select_related("subject", "uploaded_by")
        subject = self.request.query_params.get("subject")
        return qs.filter(subject_id=subject) if subject else qs

    def perform_create(self, serializer):
        _check_subject(self.request.user, serializer.validated_data["subject"])
        note = serializer.save(uploaded_by=self.request.user)
        index_note(note)

    def perform_update(self, serializer):
        _check_subject(self.request.user, serializer.instance.subject)
        note = serializer.save()
        if "file" in serializer.validated_data:
            index_note(note)

    def perform_destroy(self, instance):
        _check_subject(self.request.user, instance.subject)
        instance.file.delete(save=False)
        instance.delete()


class QuizAttemptSerializer(serializers.Serializer):
    answers = serializers.ListField(child=serializers.IntegerField(allow_null=True))


class QuizViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = QuizSerializer

    def get_queryset(self):
        qs = Quiz.objects.filter(note__subject__in=visible_subjects(self.request.user)).select_related("note__subject")
        subject = self.request.query_params.get("subject")
        return qs.filter(note__subject_id=subject) if subject else qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["include_questions"] = self.action == "retrieve"
        ctx["show_answers"] = self.request.user.role != "STUDENT"
        return ctx

    def perform_destroy(self, instance):
        _check_subject(self.request.user, instance.note.subject)
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsStudent])
    def attempt(self, request, pk=None):
        quiz = self.get_object()
        ser = QuizAttemptSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        questions = list(quiz.questions.all())
        answers = ser.validated_data["answers"]
        results, score = [], 0
        for i, q in enumerate(questions):
            given = answers[i] if i < len(answers) else None
            correct = given == q.correct_index
            score += int(correct)
            results.append({"question": q.id, "given": given, "correct_index": q.correct_index, "correct": correct, "explanation": q.explanation})
        QuizAttempt.objects.create(quiz=quiz, student=request.user, score=score, total=len(questions))
        return Response({"score": score, "total": len(questions), "results": results})


# ---------------- Assignments & submissions ----------------

class AssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssignmentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method in READ_METHODS or self.action == "submit":
            return [IsAuthenticated()]
        return [IsHODOrTeacher()]

    def get_queryset(self):
        qs = Assignment.objects.filter(subject__in=visible_subjects(self.request.user)).select_related("subject")
        subject = self.request.query_params.get("subject")
        if subject:
            qs = qs.filter(subject_id=subject)
        if self.request.query_params.get("upcoming") == "1":
            qs = qs.filter(due_date__gte=timezone.now())
        return qs

    def perform_create(self, serializer):
        subject = serializer.validated_data["subject"]
        _check_subject(self.request.user, subject)
        a = serializer.save()
        notify_many(
            User.objects.filter(student_profile__batch=subject.batch, is_active=True),
            Notification.Type.ASSIGNMENT,
            f"New assignment in {subject.code}: '{a.title}', due {timezone.localtime(a.due_date):%d %b %Y %H:%M}.",
        )

    def perform_update(self, serializer):
        _check_subject(self.request.user, serializer.instance.subject)
        serializer.save()

    def perform_destroy(self, instance):
        _check_subject(self.request.user, instance.subject)
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsStudent], parser_classes=[MultiPartParser, FormParser, JSONParser])
    def submit(self, request, pk=None):
        assignment = self.get_object()  # scoped: student can only see their batch's assignments
        ser = SubmitSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        sub, created = Submission.objects.get_or_create(assignment=assignment, student=request.user)
        if sub.released:
            raise ValidationError("This submission has already been graded.")
        if ser.validated_data.get("file"):
            if sub.file:
                sub.file.delete(save=False)
            sub.file = ser.validated_data["file"]
        if "text_answer" in ser.validated_data:
            sub.text_answer = ser.validated_data["text_answer"]
        sub.save()
        return Response(SubmissionSerializer(sub, context={"request": request}).data, status=status.HTTP_201_CREATED if created else 200)


class SubmissionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = SubmissionSerializer

    def get_permissions(self):
        if self.request.method in READ_METHODS:
            return [IsAuthenticated()]
        return [IsHODOrTeacher()]

    def get_queryset(self):
        user = self.request.user
        qs = Submission.objects.select_related("assignment__subject", "student__student_profile")
        if user.role == "STUDENT":
            qs = qs.filter(student=user)
        else:
            qs = qs.filter(assignment__subject__in=visible_subjects(user))
        assignment = self.request.query_params.get("assignment")
        return qs.filter(assignment_id=assignment) if assignment else qs

    def perform_update(self, serializer):
        sub = serializer.instance
        _check_subject(self.request.user, sub.assignment.subject)
        was_released = sub.released
        sub = serializer.save()
        if sub.released and not was_released:
            notify(sub.student, Notification.Type.GRADE, f"Your grade for '{sub.assignment.title}' is now available.")


# ---------------- Announcements ----------------

class AnnouncementViewSet(viewsets.ModelViewSet):
    serializer_class = AnnouncementSerializer

    def get_permissions(self):
        if self.request.method in READ_METHODS:
            return [IsAuthenticated()]
        return [IsHODOrTeacher()]

    def get_queryset(self):
        user = self.request.user
        qs = Announcement.objects.filter(announcement_filter(user)).select_related("author", "batch")
        if self.request.method not in READ_METHODS and user.role != "HOD":
            qs = qs.filter(author=user)
        return qs

    def get_serializer_context(self):
        user = self.request.user
        return {**super().get_serializer_context(), "allowed_batch_ids": set(visible_batches(user).values_list("id", flat=True))}

    def perform_create(self, serializer):
        user = self.request.user
        a = serializer.save(author=user, department=department_of(user))
        if a.scope == Announcement.Scope.BATCH:
            recipients = User.objects.filter(student_profile__batch=a.batch, is_active=True)
        else:
            dept = a.department
            recipients = User.objects.filter(
                Q(student_profile__department=dept) | Q(teacher_profile__department=dept), is_active=True
            ).exclude(id=user.id)
        notify_many(recipients, Notification.Type.ANNOUNCEMENT, f"{a.title}")


# ---------------- Question papers ----------------

class QuestionPaperViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                           mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Created by the AI generator (see ai app); teachers can edit and export them."""

    serializer_class = QuestionPaperSerializer
    permission_classes = [IsHODOrTeacher]

    def get_queryset(self):
        return QuestionPaper.objects.filter(subject__in=visible_subjects(self.request.user)).select_related("subject")

    def perform_update(self, serializer):
        _check_subject(self.request.user, serializer.instance.subject)
        serializer.save()

    def perform_destroy(self, instance):
        _check_subject(self.request.user, instance.subject)
        instance.delete()

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        from .pdf_export import question_paper_pdf

        paper = self.get_object()
        with_key = request.query_params.get("answer_key") == "1"
        data = question_paper_pdf(paper, with_answer_key=with_key)
        resp = HttpResponse(data, content_type="application/pdf")
        suffix = "-answer-key" if with_key else ""
        resp["Content-Disposition"] = f'attachment; filename="{paper.subject.code}-question-paper{suffix}.pdf"'
        return resp


# ---------------- Timetable ----------------

class TimetableViewSet(viewsets.ModelViewSet):
    serializer_class = TimetableSerializer
    permission_classes = [IsHOD]

    def get_queryset(self):
        return Timetable.objects.filter(department=department_of(self.request.user)).prefetch_related(
            "entries__subject__batch", "entries__subject__teacher", "entries__room"
        )

    def perform_create(self, serializer):
        serializer.save(department=department_of(self.request.user))

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        tt = self.get_object()
        clashes = find_clashes(tt)
        if clashes:
            return Response({"detail": "Fix clashes before publishing.", "clashes": clashes}, status=400)
        with transaction.atomic():
            Timetable.objects.filter(department=tt.department, status=Timetable.Status.PUBLISHED).update(status=Timetable.Status.DRAFT)
            tt.status = Timetable.Status.PUBLISHED
            tt.save()
        return Response(TimetableSerializer(tt).data)

    @action(detail=True, methods=["get"])
    def clashes(self, request, pk=None):
        return Response(find_clashes(self.get_object()))


def find_clashes(tt):
    """Return human-readable clashes: batch, teacher or room double-booked in a slot, or a teacher scheduled
    in a slot they are marked unavailable in (e.g. marked busy after the period was added)."""
    seen, clashes = {}, []
    entries = list(tt.entries.select_related("subject__batch", "subject__teacher", "room"))
    busy = set(
        TeacherUnavailability.objects.filter(
            teacher_id__in={e.subject.teacher_id for e in entries if e.subject.teacher_id}
        ).values_list("teacher_id", "day", "period")
    )
    for e in entries:
        if (e.subject.teacher_id, e.day, e.period) in busy:
            clashes.append({"day": e.day, "period": e.period, "kind": "teacher unavailable", "label": e.subject.teacher.name, "entries": [e.id]})
        keys = [("batch", e.subject.batch_id, e.subject.batch.name)]
        if e.subject.teacher_id:
            keys.append(("teacher", e.subject.teacher_id, e.subject.teacher.name))
        if e.room_id:
            keys.append(("room", e.room_id, e.room.name))
        for kind, kid, label in keys:
            k = (kind, kid, e.day, e.period)
            if k in seen:
                clashes.append({"day": e.day, "period": e.period, "kind": kind, "label": label, "entries": [seen[k], e.id]})
            else:
                seen[k] = e.id
    return clashes


class TimetableEntryViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """HOD tweaks: move/add/remove a single slot."""

    serializer_class = TimetableEntrySerializer
    permission_classes = [IsHOD]

    class _Write(serializers.ModelSerializer):
        class Meta:
            model = TimetableEntry
            fields = ["id", "timetable", "subject", "room", "day", "period"]

    def get_serializer_class(self):
        return self._Write if self.action in ("create", "update", "partial_update") else TimetableEntrySerializer

    def get_queryset(self):
        return TimetableEntry.objects.filter(timetable__department=department_of(self.request.user))

    def _validate(self, data):
        dept = department_of(self.request.user)
        tt = data.get("timetable")
        if tt and tt.department_id != dept.id:
            raise PermissionDenied()
        subject = data.get("subject")
        if subject and subject.batch.department_id != dept.id:
            raise PermissionDenied()

    def _check_clashes(self, data, instance=None):
        """Refuse a period that double-books the class, the teacher or the room, or uses a slot the teacher is busy in."""
        get = lambda f: data[f] if f in data else getattr(instance, f, None)  # noqa: E731
        tt, subject, room, day, period = get("timetable"), get("subject"), get("room"), get("day"), get("period")
        slot = TimetableEntry.objects.filter(timetable=tt, day=day, period=period).select_related(
            "subject__batch", "subject__teacher", "room"
        )
        if instance:
            slot = slot.exclude(pk=instance.pk)
        where = f"{DAYS[day] if day is not None and day < len(DAYS) else f'Day {day}'} P{period + 1}"
        for other in slot:
            if other.subject.batch_id == subject.batch_id:
                raise ValidationError(f"{subject.batch.name} already has {other.subject.code} at {where}.")
            if subject.teacher_id and other.subject.teacher_id == subject.teacher_id:
                raise ValidationError(
                    f"{subject.teacher.name} is already teaching {other.subject.code} ({other.subject.batch.name}) at {where}."
                )
            if room and other.room_id == room.id:
                raise ValidationError(
                    f"{room.name} is already used by {other.subject.code} ({other.subject.batch.name}) at {where}."
                )
        if subject.teacher_id and TeacherUnavailability.objects.filter(
            teacher_id=subject.teacher_id, day=day, period=period
        ).exists():
            raise ValidationError(f"{subject.teacher.name} is marked unavailable at {where}.")

    def perform_create(self, serializer):
        self._validate(serializer.validated_data)
        self._check_clashes(serializer.validated_data)
        serializer.save()

    def perform_update(self, serializer):
        self._validate(serializer.validated_data)
        self._check_clashes(serializer.validated_data, serializer.instance)
        serializer.save()


class TeacherUnavailabilityViewSet(viewsets.ModelViewSet):
    serializer_class = TeacherUnavailabilitySerializer
    permission_classes = [IsHOD]

    def get_queryset(self):
        return TeacherUnavailability.objects.filter(teacher__teacher_profile__department=department_of(self.request.user))

    def perform_create(self, serializer):
        t = serializer.validated_data["teacher"]
        if t.role != "TEACHER" or t.teacher_profile.department_id != department_of(self.request.user).id:
            raise ValidationError("Teacher is not in your department.")
        serializer.save()


class MyTimetableView(APIView):
    """The published timetable, filtered for the current teacher or student (HOD sees everything)."""

    def get(self, request):
        user = request.user
        tt = Timetable.objects.filter(department=department_of(user), status=Timetable.Status.PUBLISHED).first()
        if not tt:
            return Response({"timetable": None, "entries": []})
        entries = tt.entries.select_related("subject__batch", "subject__teacher", "room")
        if user.role == "TEACHER":
            entries = entries.filter(subject__teacher=user)
        elif user.role == "STUDENT":
            entries = entries.filter(subject__batch_id=user.student_profile.batch_id)
        return Response({
            "timetable": {"id": tt.id, "name": tt.name, "days": tt.days, "periods_per_day": tt.periods_per_day},
            "entries": TimetableEntrySerializer(entries, many=True).data,
        })


# ---------------- Dashboards & analytics ----------------

def _risk_counts(students_qs, subjects_qs=None):
    from ai.models import RiskPrediction

    qs = RiskPrediction.objects.filter(student__in=students_qs)
    qs = qs.filter(subject__in=subjects_qs) if subjects_qs is not None else qs.filter(subject__isnull=True)
    return {lvl: qs.filter(risk_level=lvl).count() for lvl in ("LOW", "MEDIUM", "HIGH")}


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        if user.role == "HOD":
            return Response(self._hod(user))
        if user.role == "TEACHER":
            return Response(self._teacher(user))
        return Response(self._student(user))

    def _announcements(self, user):
        qs = Announcement.objects.filter(announcement_filter(user)).select_related("author", "batch")[:5]
        return AnnouncementSerializer(qs, many=True, context={"request": self.request}).data

    def _hod(self, user):
        dept = department_of(user)
        subjects = visible_subjects(user)
        students = visible_students(user).filter(is_active=True)
        att = [v for v in (stats.subject_attendance_overview(s) for s in subjects) if v is not None]
        return {
            "role": "HOD",
            "department": dept.name if dept else None,
            "counts": {
                "teachers": User.objects.filter(role="TEACHER", teacher_profile__department=dept, is_active=True).count(),
                "students": students.count(),
                "batches": visible_batches(user).count(),
                "subjects": subjects.count(),
            },
            "avg_attendance": round(sum(att) / len(att), 1) if att else None,
            "risk": _risk_counts(students),
            "announcements": self._announcements(user),
        }

    def _teacher(self, user):
        from ai.models import RiskPrediction

        subjects = visible_subjects(user).select_related("batch")
        at_risk = RiskPrediction.objects.filter(subject__in=subjects, risk_level__in=["HIGH", "MEDIUM"]).select_related(
            "student__student_profile", "subject"
        )[:20]
        pending = Submission.objects.filter(assignment__subject__in=subjects, released=False).count()
        return {
            "role": "TEACHER",
            "subjects": [
                {
                    "id": s.id, "code": s.code, "name": s.name, "batch": s.batch.name,
                    "students": s.batch.students.count(), "avg_attendance": stats.subject_attendance_overview(s),
                }
                for s in subjects
            ],
            "pending_grading": pending,
            "at_risk": [
                {
                    "student_id": p.student_id, "name": p.student.name, "roll_number": p.student.student_profile.roll_number,
                    "subject_code": p.subject.code, "risk_level": p.risk_level, "score": round(p.score, 2),
                    "attendance_pct": p.attendance_pct, "marks_pct": p.marks_pct, "submission_rate": p.submission_rate,
                }
                for p in at_risk
            ],
            "risk": _risk_counts(visible_students(user), subjects),
            "announcements": self._announcements(user),
        }

    def _student(self, user):
        from ai.models import RiskPrediction
        from django.conf import settings

        subjects = visible_subjects(user)
        summary = stats.student_subject_summary(user, subjects)
        upcoming = Assignment.objects.filter(subject__in=subjects, due_date__gte=timezone.now()).select_related("subject")[:10]
        submitted = set(Submission.objects.filter(student=user, assignment__in=upcoming).values_list("assignment_id", flat=True))
        overall = RiskPrediction.objects.filter(student=user, subject__isnull=True).first()
        return {
            "role": "STUDENT",
            "threshold": settings.LOW_ATTENDANCE_THRESHOLD,
            "subjects": summary,
            "upcoming_assignments": [
                {"id": a.id, "title": a.title, "subject_code": a.subject.code, "due_date": a.due_date, "submitted": a.id in submitted}
                for a in upcoming
            ],
            "recent_marks": MarkSerializer(
                Mark.objects.filter(student=user).select_related("assessment__subject").order_by("-assessment__date")[:8],
                many=True,
            ).data,
            "risk_level": overall.risk_level if overall else None,
            "announcements": self._announcements(user),
        }


class DepartmentAnalyticsView(APIView):
    permission_classes = [IsHODOrTeacher]

    def get(self, request):
        user = request.user
        subjects = visible_subjects(user).select_related("batch")
        students = visible_students(user).filter(is_active=True)
        return Response({
            "attendance_trend": stats.weekly_attendance_trend(subjects),
            "subject_attendance": [
                {"subject_code": s.code, "subject_name": s.name, "attendance_pct": stats.subject_attendance_overview(s)}
                for s in subjects
            ],
            "pass_rates": stats.pass_rates(subjects),
            "risk": _risk_counts(students),
            "low_attendance_count": len({st.id for st, _, _ in stats.low_attendance_students(subjects, 75)}),
        })

