from collections import defaultdict

from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from academics.models import (
    Note, QuestionPaper, Quiz, QuizQuestion, Room, Subject, Submission, TeacherUnavailability, Timetable,
    TimetableEntry,
)
from academics.serializers import QuestionPaperSerializer, TimetableSerializer
from academics.text_extract import extract_text
from accounts.permissions import IsHOD, IsHODOrTeacher, IsStudent
from accounts.scoping import can_manage_subject, department_of, visible_students, visible_subjects
from notifications.services import notify_high_risk

from . import llm, prompts, risk
from .models import ChatMessage, RiskPrediction
from .retrieval import search
from .timetable import TimetableError, solve


class AIThrottleMixin:
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"


def _llm_response(fn):
    """Run an LLM-backed handler and turn LLMError into a clean JSON error."""
    try:
        return fn()
    except llm.LLMError as e:
        return Response({"detail": e.message}, status=e.status)


def _get_note(user, pk):
    note = Note.objects.filter(pk=pk, subject__in=visible_subjects(user)).select_related("subject").first()
    if not note:
        raise PermissionDenied("Note not found.")
    if not can_manage_subject(user, note.subject):
        raise PermissionDenied("You don't manage this subject.")
    if not note.extracted_text.strip():
        raise ValidationError("No text could be extracted from this file (is it a scanned image?).")
    return note


class StatusView(APIView):
    def get(self, request):
        from pathlib import Path

        bundle_exists = Path(settings.RISK_MODEL_PATH).exists()
        metrics = risk.load_model()["metrics"] if bundle_exists else None
        return Response({
            "llm_configured": llm.is_configured(),
            "llm_model": settings.GEMINI_MODEL if llm._provider() == "gemini" else settings.LLM_MODEL,
            "risk_model_trained": bundle_exists,
            "risk_model_metrics": metrics,
            "disclaimer": llm.DISCLAIMER,
        })


# ---------- 1. At-risk prediction ----------

class RiskListView(APIView):
    permission_classes = [IsHODOrTeacher]

    def get(self, request):
        user = request.user
        qs = RiskPrediction.objects.filter(student__in=visible_students(user)).select_related("student__student_profile__batch", "subject")
        scope = request.query_params.get("scope", "subject" if user.role == "TEACHER" else "overall")
        if scope == "overall":
            qs = qs.filter(subject__isnull=True)
        else:
            qs = qs.filter(subject__in=visible_subjects(user))
        level = request.query_params.get("level")
        if level:
            qs = qs.filter(risk_level=level.upper())
        return Response([
            {
                "id": p.id, "student_id": p.student_id, "name": p.student.name,
                "roll_number": p.student.student_profile.roll_number, "batch": p.student.student_profile.batch.name,
                "subject_code": p.subject.code if p.subject else None, "risk_level": p.risk_level, "score": round(p.score, 3),
                "attendance_pct": p.attendance_pct, "marks_pct": p.marks_pct, "submission_rate": p.submission_rate,
                "generated_at": p.generated_at,
            }
            for p in qs[:500]
        ])


class RiskRefreshView(APIView):
    permission_classes = [IsHODOrTeacher]

    def post(self, request):
        students = visible_students(request.user).filter(is_active=True)
        preds = risk.refresh_predictions(students)
        alerts = notify_high_risk([p for p in preds if p.subject_id])
        counts = defaultdict(int)
        for p in preds:
            if p.subject_id is None:
                counts[p.risk_level] += 1
        return Response({"students": students.count(), "overall": counts, "alerts_sent": alerts})


# ---------- 2. Note summary + quiz ----------

class SummariseNoteView(AIThrottleMixin, APIView):
    permission_classes = [IsHODOrTeacher]

    def post(self, request, pk):
        note = _get_note(request.user, pk)

        def run():
            text = llm.check_size(note.extracted_text, "note")
            note.ai_summary = llm.generate_text(prompts.SUMMARY_SYSTEM, prompts.summary_prompt(note, text), max_tokens=4000)
            note.save(update_fields=["ai_summary"])
            return Response({"id": note.id, "ai_summary": note.ai_summary, "disclaimer": llm.DISCLAIMER})

        return _llm_response(run)


class QuizRequest(serializers.Serializer):
    num_questions = serializers.IntegerField(min_value=3, max_value=25, default=8)


class GenerateQuizView(AIThrottleMixin, APIView):
    permission_classes = [IsHODOrTeacher]

    def post(self, request, pk):
        note = _get_note(request.user, pk)
        req = QuizRequest(data=request.data)
        req.is_valid(raise_exception=True)
        n = req.validated_data["num_questions"]

        def run():
            text = llm.check_size(note.extracted_text, "note")
            data = llm.generate_json(prompts.QUIZ_SYSTEM, prompts.quiz_prompt(note, text, n), prompts.QUIZ_SCHEMA)
            questions = [
                q for q in data.get("questions", [])
                if isinstance(q.get("options"), list) and len(q["options"]) >= 2 and 0 <= q.get("correct_index", -1) < len(q["options"])
            ]
            if not questions:
                raise llm.LLMError("The AI did not return usable questions. Please try again.")
            with transaction.atomic():
                quiz = Quiz.objects.create(note=note, title=data.get("title") or f"Quiz: {note.title}")
                QuizQuestion.objects.bulk_create(
                    QuizQuestion(quiz=quiz, question=q["question"], options=q["options"], correct_index=q["correct_index"],
                                 explanation=q.get("explanation", ""))
                    for q in questions
                )
            return Response({"quiz_id": quiz.id, "title": quiz.title, "questions": len(questions), "disclaimer": llm.DISCLAIMER}, status=201)

        return _llm_response(run)


# ---------- 3. Study assistant chatbot ----------

class ChatRequest(serializers.Serializer):
    message = serializers.CharField(max_length=2000)
    subject = serializers.IntegerField(required=False, allow_null=True)


class ChatView(AIThrottleMixin, APIView):
    permission_classes = [IsStudent]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        msgs = ChatMessage.objects.filter(student=request.user).order_by("-created_at", "-id")[:50]
        return Response([
            {"id": m.id, "role": m.role, "content": m.content, "sources": m.sources, "subject": m.subject_id, "created_at": m.created_at}
            for m in reversed(list(msgs))
        ])

    def delete(self, request):
        ChatMessage.objects.filter(student=request.user).delete()
        return Response(status=204)

    def post(self, request):
        req = ChatRequest(data=request.data)
        req.is_valid(raise_exception=True)
        question = req.validated_data["message"].strip()
        subjects = visible_subjects(request.user)
        subject = None
        if req.validated_data.get("subject"):
            subject = subjects.filter(id=req.validated_data["subject"]).first()
            if not subject:
                raise PermissionDenied("That subject is not one of yours.")
            subjects = subjects.filter(id=subject.id)

        hits = search(question, subjects)
        history = list(ChatMessage.objects.filter(student=request.user, subject=subject).order_by("-created_at", "-id")[:6])[::-1]

        def run():
            messages = [{"role": m.role, "content": m.content} for m in history]
            messages.append({"role": "user", "content": prompts.chat_user_turn(question, hits)})
            # The API requires alternating turns starting with the user.
            while messages and messages[0]["role"] != "user":
                messages.pop(0)
            merged = []
            for m in messages:
                if merged and merged[-1]["role"] == m["role"]:
                    merged[-1]["content"] += "\n\n" + m["content"]
                else:
                    merged.append(dict(m))
            answer = llm.generate_text(prompts.CHAT_SYSTEM, messages=merged, max_tokens=3000)
            sources = []
            seen = set()
            for i, (score, c) in enumerate(hits, 1):
                if c.note_id not in seen:
                    seen.add(c.note_id)
                    sources.append({"ref": i, "note_id": c.note_id, "title": c.note.title, "subject_code": c.note.subject.code})
            ChatMessage.objects.create(student=request.user, subject=subject, role="user", content=question)
            reply = ChatMessage.objects.create(student=request.user, subject=subject, role="assistant", content=answer, sources=sources)
            return Response({"id": reply.id, "role": "assistant", "content": answer, "sources": sources, "disclaimer": llm.DISCLAIMER})

        return _llm_response(run)


# ---------- 6. AI-assisted grading ----------

class SuggestGradeView(AIThrottleMixin, APIView):
    permission_classes = [IsHODOrTeacher]

    def post(self, request, pk):
        sub = Submission.objects.filter(pk=pk).select_related("assignment__subject", "student").first()
        if not sub or not can_manage_subject(request.user, sub.assignment.subject):
            raise PermissionDenied("Submission not found.")
        answer = sub.text_answer.strip()
        if sub.file:
            file_text = extract_text(sub.file)
            answer = f"{answer}\n\n{file_text}".strip()
        if not answer:
            raise ValidationError("This submission has no readable text (only text, PDF and DOCX can be graded by AI).")

        def run():
            a = sub.assignment
            llm.check_size(answer, "submission")
            data = llm.generate_json(
                prompts.GRADE_SYSTEM, prompts.grade_prompt(a, answer), prompts.GRADE_SCHEMA, max_tokens=4000, effort="medium"
            )
            marks = max(0.0, min(float(data.get("suggested_marks", 0)), float(a.max_marks)))
            sub.ai_suggested_grade = round(marks, 2)
            fb = data.get("feedback", "").strip()
            strengths = data.get("strengths") or []
            improvements = data.get("improvements") or []
            parts = [fb]
            if strengths:
                parts.append("Strengths:\n" + "\n".join(f"- {s}" for s in strengths))
            if improvements:
                parts.append("To improve:\n" + "\n".join(f"- {s}" for s in improvements))
            sub.ai_feedback = "\n\n".join(p for p in parts if p)
            sub.save(update_fields=["ai_suggested_grade", "ai_feedback"])
            return Response({
                "ai_suggested_grade": sub.ai_suggested_grade, "ai_feedback": sub.ai_feedback,
                "max_marks": a.max_marks, "disclaimer": "Suggestion only. Review and edit before releasing the grade.",
            })

        return _llm_response(run)


# ---------- 7. Question paper generator ----------

class QuestionPaperRequest(serializers.Serializer):
    subject = serializers.IntegerField()
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)
    note_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    units = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    total_marks = serializers.IntegerField(min_value=5, max_value=300)
    mcq_count = serializers.IntegerField(min_value=0, max_value=50, default=0)
    mcq_marks = serializers.IntegerField(min_value=1, max_value=10, default=1)
    short_count = serializers.IntegerField(min_value=0, max_value=30, default=0)
    short_marks = serializers.IntegerField(min_value=1, max_value=20, default=5)
    long_count = serializers.IntegerField(min_value=0, max_value=15, default=0)
    long_marks = serializers.IntegerField(min_value=1, max_value=40, default=10)
    easy = serializers.IntegerField(min_value=0, max_value=100, default=30)
    medium = serializers.IntegerField(min_value=0, max_value=100, default=50)
    hard = serializers.IntegerField(min_value=0, max_value=100, default=20)

    def validate(self, d):
        if d["mcq_count"] + d["short_count"] + d["long_count"] == 0:
            raise serializers.ValidationError("Ask for at least one question.")
        planned = d["mcq_count"] * d["mcq_marks"] + d["short_count"] * d["short_marks"] + d["long_count"] * d["long_marks"]
        if planned != d["total_marks"]:
            raise serializers.ValidationError(f"Question marks add up to {planned}, but total marks is {d['total_marks']}.")
        if d["easy"] + d["medium"] + d["hard"] != 100:
            raise serializers.ValidationError("Difficulty mix must add up to 100%.")
        return d


class GenerateQuestionPaperView(AIThrottleMixin, APIView):
    permission_classes = [IsHODOrTeacher]

    def post(self, request):
        req = QuestionPaperRequest(data=request.data)
        req.is_valid(raise_exception=True)
        cfg = req.validated_data
        subject = Subject.objects.filter(id=cfg["subject"]).first()
        if not subject or not can_manage_subject(request.user, subject):
            raise PermissionDenied("You don't manage this subject.")
        notes = Note.objects.filter(subject=subject)
        if cfg["note_ids"]:
            notes = notes.filter(id__in=cfg["note_ids"])
        material = "\n\n".join(f"### {n.title}\n{n.extracted_text}" for n in notes if n.extracted_text.strip())
        if not material and not cfg.get("units"):
            raise ValidationError("Select notes with text or describe the units to cover.")

        def run():
            llm.check_size(material, "set of notes")
            data = llm.generate_json(
                prompts.PAPER_SYSTEM, prompts.paper_prompt(subject, cfg, material), prompts.PAPER_SCHEMA,
                max_tokens=32000, effort="medium",
            )
            paper = QuestionPaper.objects.create(
                subject=subject, created_by=request.user,
                title=cfg.get("title") or data.get("title") or f"{subject.code} Question Paper",
                total_marks=cfg["total_marks"], config={k: v for k, v in cfg.items()}, content={"sections": data.get("sections", [])},
            )
            return Response({**QuestionPaperSerializer(paper).data, "disclaimer": llm.DISCLAIMER}, status=201)

        return _llm_response(run)


# ---------- 5. Timetable generator ----------

class TimetableRequest(serializers.Serializer):
    name = serializers.CharField(max_length=100, default="Weekly timetable")
    days = serializers.IntegerField(min_value=1, max_value=6, default=5)
    periods_per_day = serializers.IntegerField(min_value=1, max_value=10, default=6)
    batch_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    use_rooms = serializers.BooleanField(default=True)


class GenerateTimetableView(APIView):
    permission_classes = [IsHOD]

    def post(self, request):
        req = TimetableRequest(data=request.data)
        req.is_valid(raise_exception=True)
        cfg = req.validated_data
        dept = department_of(request.user)
        subjects = Subject.objects.filter(batch__department=dept).select_related("batch", "teacher")
        if cfg["batch_ids"]:
            subjects = subjects.filter(batch_id__in=cfg["batch_ids"])
        if not subjects.exists():
            raise ValidationError("There are no subjects to schedule.")
        rooms = list(Room.objects.filter(department=dept).values_list("id", flat=True)) if cfg["use_rooms"] else []
        unavailable = defaultdict(set)
        for u in TeacherUnavailability.objects.filter(teacher__teacher_profile__department=dept):
            unavailable[u.teacher_id].add((u.day, u.period))
        teacher_names = {s.teacher_id: s.teacher.name for s in subjects if s.teacher_id}
        batch_names = {s.batch_id: s.batch.name for s in subjects}
        payload = [{"id": s.id, "code": s.code, "batch": s.batch_id, "teacher": s.teacher_id, "hours": s.hours_per_week} for s in subjects]
        try:
            result = solve(payload, rooms, unavailable, cfg["days"], cfg["periods_per_day"])
        except TimetableError as e:
            msg = str(e)
            for tid, name in teacher_names.items():
                msg = msg.replace(f"Teacher {tid} ", f"Teacher {name} ")
            for bid, name in batch_names.items():
                msg = msg.replace(f"Batch {bid} ", f"Batch {name} ")
            return Response({"detail": msg}, status=400)
        with transaction.atomic():
            tt = Timetable.objects.create(department=dept, name=cfg["name"], days=cfg["days"], periods_per_day=cfg["periods_per_day"])
            TimetableEntry.objects.bulk_create(
                TimetableEntry(timetable=tt, subject_id=r["subject"], day=r["day"], period=r["period"], room_id=r["room"]) for r in result
            )
        return Response(TimetableSerializer(tt).data, status=201)
