"""AI feature tests. The Claude API call is mocked, so these run offline."""
import json
from datetime import timedelta
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone

from academics.models import Assignment, Note, NoteChunk, QuestionPaper, Quiz, Submission
from academics.text_extract import chunk_text, index_note
from accounts.tests import client_for, make_world
from ai import risk
from ai.retrieval import search
from ai.timetable import TimetableError, solve

NOTE_TEXT = (
    "A stack is a LIFO data structure. Push adds to the top and pop removes from the top.\n\n"
    "A queue is a FIFO data structure. Enqueue adds at the rear and dequeue removes from the front.\n\n"
    "Binary heaps implement priority queues with O(log n) insertion."
)


def fake_call(responses):
    """Return a stand-in for ai.llm._call that replies with the next canned response."""
    calls = []

    def _call(system, messages, max_tokens, effort=None, json_schema=None):
        calls.append({"system": system, "messages": messages, "schema": json_schema})
        r = responses.pop(0)
        return r if isinstance(r, str) else json.dumps(r)

    _call.calls = calls
    return _call


@override_settings(ANTHROPIC_API_KEY="test-key")
class LLMFeatureTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.note = Note(subject=self.w["s1"], uploaded_by=self.w["t1"], title="Stacks")
        self.note.file.save("stacks.txt", ContentFile(NOTE_TEXT.encode()), save=True)
        index_note(self.note)

    def test_note_indexing(self):
        self.assertIn("LIFO", self.note.extracted_text)
        self.assertGreaterEqual(NoteChunk.objects.filter(note=self.note).count(), 1)

    def test_summary(self):
        with patch("ai.llm._call", fake_call(["**Stacks** are LIFO."])):
            r = client_for(self.w["t1"]).post(f"/api/ai/notes/{self.note.id}/summarise/")
        self.assertEqual(r.status_code, 200, r.data)
        self.note.refresh_from_db()
        self.assertEqual(self.note.ai_summary, "**Stacks** are LIFO.")

    def test_quiz_generation_and_attempt(self):
        quiz = {"title": "Stacks quiz", "questions": [
            {"question": "Stack order?", "options": ["LIFO", "FIFO", "Random", "Sorted"], "correct_index": 0, "explanation": "Last in first out."},
            {"question": "Bad", "options": ["only one"], "correct_index": 3, "explanation": ""},  # filtered out
        ]}
        with patch("ai.llm._call", fake_call([quiz])):
            r = client_for(self.w["t1"]).post(f"/api/ai/notes/{self.note.id}/quiz/", {"num_questions": 5}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        q = Quiz.objects.get(id=r.data["quiz_id"])
        self.assertEqual(q.questions.count(), 1)

        st = client_for(self.w["st1"])
        detail = st.get(f"/api/quizzes/{q.id}/").data
        self.assertNotIn("correct_index", detail["questions"][0])  # answers hidden from students
        res = st.post(f"/api/quizzes/{q.id}/attempt/", {"answers": [0]}, format="json").data
        self.assertEqual((res["score"], res["total"]), (1, 1))
        # student in another batch cannot see it
        self.assertEqual(client_for(self.w["st2"]).get(f"/api/quizzes/{q.id}/").status_code, 404)

    def test_chat_uses_retrieved_notes(self):
        fc = fake_call(["A stack is LIFO [1]."])
        with patch("ai.llm._call", fc):
            r = client_for(self.w["st1"]).post("/api/ai/chat/", {"message": "what is a stack push pop"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["sources"][0]["title"], "Stacks")
        sent = fc.calls[0]["messages"][-1]["content"]
        self.assertIn("<context>", sent)
        self.assertIn("LIFO", sent)
        history = client_for(self.w["st1"]).get("/api/ai/chat/").data
        self.assertEqual([m["role"] for m in history], ["user", "assistant"])

    def test_chat_only_searches_own_subjects(self):
        self.assertEqual(search("stack push pop", [self.w["s2"]]), [])
        self.assertTrue(search("stack push pop", [self.w["s1"]]))

    def test_grade_suggestion_is_not_released(self):
        a = Assignment.objects.create(subject=self.w["s1"], title="A", description="Explain stacks", max_marks=10,
                                      due_date=timezone.now() + timedelta(days=1))
        sub = Submission.objects.create(assignment=a, student=self.w["st1"], text_answer="Stacks are LIFO")
        reply = {"suggested_marks": 14, "feedback": "Good.", "strengths": ["Correct"], "improvements": ["Add example"]}
        with patch("ai.llm._call", fake_call([reply])):
            r = client_for(self.w["t1"]).post(f"/api/ai/submissions/{sub.id}/suggest-grade/")
        self.assertEqual(r.status_code, 200, r.data)
        sub.refresh_from_db()
        self.assertEqual(float(sub.ai_suggested_grade), 10.0)  # clamped to max marks
        self.assertFalse(sub.released)
        self.assertIsNone(sub.grade)
        # other teacher cannot use it
        self.assertEqual(client_for(self.w["t2"]).post(f"/api/ai/submissions/{sub.id}/suggest-grade/").status_code, 403)

    def test_question_paper_generation_and_pdf(self):
        paper = {"title": "Midterm", "sections": [
            {"title": "Section A", "type": "mcq", "questions": [
                {"text": "Stack order?", "marks": 2, "options": ["LIFO", "FIFO", "x", "y"], "answer": "LIFO", "difficulty": "easy"}]},
            {"title": "Section B", "type": "short", "questions": [
                {"text": "Define queue", "marks": 3, "options": [], "answer": "FIFO", "difficulty": "medium"}]},
        ]}
        body = {"subject": self.w["s1"].id, "total_marks": 5, "mcq_count": 1, "mcq_marks": 2, "short_count": 1, "short_marks": 3}
        t1 = client_for(self.w["t1"])
        with patch("ai.llm._call", fake_call([paper])):
            r = t1.post("/api/ai/question-papers/generate/", body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        p = QuestionPaper.objects.get(id=r.data["id"])
        pdf = t1.get(f"/api/question-papers/{p.id}/pdf/?answer_key=1")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        # marks must add up
        bad = t1.post("/api/ai/question-papers/generate/", {**body, "total_marks": 50}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_refusal_and_errors_are_clean(self):
        from ai.llm import LLMError

        def boom(*a, **k):
            raise LLMError("The AI service is busy right now. Please try again in a minute.", status=429)

        with patch("ai.llm._call", boom):
            r = client_for(self.w["t1"]).post(f"/api/ai/notes/{self.note.id}/summarise/")
        self.assertEqual(r.status_code, 429)
        self.assertIn("busy", r.data["detail"])


class RiskModelTests(TestCase):
    def test_model_separates_good_and_struggling_students(self):
        good, bad = risk.predict_scores([
            {"attendance_pct": 95, "marks_pct": 85, "submission_rate": 100},
            {"attendance_pct": 40, "marks_pct": 25, "submission_rate": 20},
        ])
        self.assertLess(good, 0.35)
        self.assertGreater(bad, 0.65)
        self.assertEqual(risk.level_for(bad), "HIGH")

    def test_refresh_endpoint(self):
        w = make_world()
        r = client_for(w["t1"]).post("/api/ai/risk/refresh/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(client_for(w["st1"]).post("/api/ai/risk/refresh/").status_code, 403)


class TimetableSolverTests(TestCase):
    def test_no_clashes_and_respects_availability(self):
        subjects = [
            {"id": 1, "code": "A", "batch": "b1", "teacher": "t1", "hours": 4},
            {"id": 2, "code": "B", "batch": "b1", "teacher": "t2", "hours": 4},
            {"id": 3, "code": "C", "batch": "b2", "teacher": "t1", "hours": 4},
            {"id": 4, "code": "D", "batch": "b2", "teacher": "t2", "hours": 3},
        ]
        unavailable = {"t1": {(0, 0), (0, 1)}}
        out = solve(subjects, rooms=[10, 11], unavailable=unavailable, days=5, periods=4, time_limit=5)
        self.assertEqual(len(out), 15)
        meta = {s["id"]: s for s in subjects}
        seen = set()
        for e in out:
            s = meta[e["subject"]]
            for key in (("b", s["batch"]), ("t", s["teacher"]), ("r", e["room"])):
                slot = (*key, e["day"], e["period"])
                self.assertNotIn(slot, seen)
                seen.add(slot)
            if s["teacher"] == "t1":
                self.assertNotIn((e["day"], e["period"]), unavailable["t1"])

    def test_impossible_is_reported(self):
        with self.assertRaises(TimetableError):
            solve([{"id": 1, "code": "A", "batch": "b", "teacher": "t", "hours": 40}], [], {}, days=5, periods=6)


class ChunkingTests(TestCase):
    def test_chunks_cover_text(self):
        text = "\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(20))
        chunks = chunk_text(text, size=500, overlap=50)
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(c) <= 600 for c in chunks))
        self.assertIn("Paragraph 19", chunks[-1])
