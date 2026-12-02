from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from academics.models import Assignment, Batch, Subject, Submission
from accounts.models import Department, StudentProfile, TeacherProfile, User

PW = "Password@123"


def make_world():
    hod = User.objects.create_user("hod@x.edu", PW, name="HOD", role="HOD")
    dept = Department.objects.create(name="CSE", hod=hod)
    other_hod = User.objects.create_user("hod2@x.edu", PW, name="HOD2", role="HOD")
    other_dept = Department.objects.create(name="ECE", hod=other_hod)

    t1 = User.objects.create_user("t1@x.edu", PW, name="T1", role="TEACHER")
    TeacherProfile.objects.create(user=t1, department=dept)
    t2 = User.objects.create_user("t2@x.edu", PW, name="T2", role="TEACHER")
    TeacherProfile.objects.create(user=t2, department=dept)

    b1 = Batch.objects.create(name="B1", year=2024, semester=1, department=dept)
    b2 = Batch.objects.create(name="B2", year=2024, semester=1, department=dept)
    s1 = Subject.objects.create(name="Sub1", code="S1", batch=b1, teacher=t1)
    s2 = Subject.objects.create(name="Sub2", code="S2", batch=b2, teacher=t2)

    st1 = User.objects.create_user("st1@x.edu", PW, name="St1", role="STUDENT")
    StudentProfile.objects.create(user=st1, roll_number="R1", batch=b1, department=dept)
    st2 = User.objects.create_user("st2@x.edu", PW, name="St2", role="STUDENT")
    StudentProfile.objects.create(user=st2, roll_number="R2", batch=b2, department=dept)
    return locals()


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


class AuthTests(TestCase):
    def setUp(self):
        self.w = make_world()

    def test_login_returns_tokens_and_role(self):
        r = APIClient().post("/api/auth/login/", {"email": "T1@x.edu", "password": PW}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        self.assertEqual(r.data["user"]["role"], "TEACHER")

    def test_anonymous_is_rejected(self):
        self.assertEqual(APIClient().get("/api/dashboard/").status_code, 401)

    def test_deactivated_user_cannot_login(self):
        self.w["t1"].is_active = False
        self.w["t1"].save()
        r = APIClient().post("/api/auth/login/", {"email": "t1@x.edu", "password": PW}, format="json")
        self.assertEqual(r.status_code, 401)


class RolePermissionTests(TestCase):
    def setUp(self):
        self.w = make_world()

    def test_only_hod_manages_teachers(self):
        payload = {"name": "New", "email": "new@x.edu", "password": PW, "designation": "AP"}
        self.assertEqual(client_for(self.w["t1"]).post("/api/teachers/", payload).status_code, 403)
        self.assertEqual(client_for(self.w["st1"]).post("/api/teachers/", payload).status_code, 403)
        r = client_for(self.w["hod"]).post("/api/teachers/", payload)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(User.objects.get(email="new@x.edu").teacher_profile.department, self.w["dept"])

    def test_hod_sees_only_own_department_teachers(self):
        r = client_for(self.w["other_hod"]).get("/api/teachers/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, [])

    def test_hod_deactivates_teacher(self):
        r = client_for(self.w["hod"]).delete(f"/api/teachers/{self.w['t1'].id}/")
        self.assertEqual(r.status_code, 204)
        self.w["t1"].refresh_from_db()
        self.assertFalse(self.w["t1"].is_active)

    def test_teacher_adds_student_only_to_own_batch(self):
        c = client_for(self.w["t1"])
        ok = c.post("/api/students/", {"name": "A", "email": "a@x.edu", "password": PW, "roll_number": "R9", "batch": self.w["b1"].id})
        self.assertEqual(ok.status_code, 201)
        bad = c.post("/api/students/", {"name": "B", "email": "b@x.edu", "password": PW, "roll_number": "R10", "batch": self.w["b2"].id})
        self.assertEqual(bad.status_code, 400)

    def test_teacher_sees_only_own_students(self):
        r = client_for(self.w["t1"]).get("/api/students/")
        self.assertEqual([s["email"] for s in r.data], ["st1@x.edu"])
        # and cannot edit another teacher's student
        r = client_for(self.w["t1"]).patch(f"/api/students/{self.w['st2'].id}/", {"name": "hack"})
        self.assertEqual(r.status_code, 404)

    def test_student_cannot_list_students(self):
        self.assertEqual(client_for(self.w["st1"]).get("/api/students/").status_code, 403)

    def test_only_hod_creates_subjects(self):
        payload = {"name": "X", "code": "X1", "batch": self.w["b1"].id, "teacher": self.w["t1"].id}
        self.assertEqual(client_for(self.w["t1"]).post("/api/subjects/", payload).status_code, 403)
        self.assertEqual(client_for(self.w["hod"]).post("/api/subjects/", payload).status_code, 201)

    def test_hod_cannot_use_other_department_batch(self):
        payload = {"name": "X", "code": "X1", "batch": self.w["b1"].id}
        self.assertEqual(client_for(self.w["other_hod"]).post("/api/subjects/", payload).status_code, 400)

    def test_student_sees_only_own_subjects(self):
        r = client_for(self.w["st1"]).get("/api/subjects/")
        self.assertEqual([s["code"] for s in r.data], ["S1"])

    def test_teacher_cannot_enter_marks_for_other_subject(self):
        r = client_for(self.w["t1"]).post("/api/assessments/", {"subject": self.w["s2"].id, "name": "I1", "max_marks": 25, "date": "2026-01-01"})
        self.assertEqual(r.status_code, 403)

    def test_student_cannot_post_announcement(self):
        r = client_for(self.w["st1"]).post("/api/announcements/", {"title": "x", "body": "y"})
        self.assertEqual(r.status_code, 403)

    def test_teacher_cannot_post_department_wide(self):
        r = client_for(self.w["t1"]).post("/api/announcements/", {"title": "x", "body": "y", "scope": "DEPARTMENT"})
        self.assertEqual(r.status_code, 400)
        r = client_for(self.w["t1"]).post("/api/announcements/", {"title": "x", "body": "y", "scope": "BATCH", "batch": self.w["b1"].id})
        self.assertEqual(r.status_code, 201)

    def test_unreleased_grade_hidden_from_student(self):
        a = Assignment.objects.create(subject=self.w["s1"], title="A", description="d", due_date=timezone.now() + timedelta(days=1))
        Submission.objects.create(assignment=a, student=self.w["st1"], text_answer="hi", grade=8, feedback="good", ai_feedback="secret")
        r = client_for(self.w["st1"]).get("/api/submissions/")
        self.assertIsNone(r.data[0]["grade"])
        self.assertNotIn("ai_feedback", r.data[0])

    def test_student_cannot_submit_to_other_batch_assignment(self):
        a = Assignment.objects.create(subject=self.w["s2"], title="A", description="d", due_date=timezone.now() + timedelta(days=1))
        r = client_for(self.w["st1"]).post(f"/api/assignments/{a.id}/submit/", {"text_answer": "x"})
        self.assertEqual(r.status_code, 404)

    def test_upload_type_is_validated(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad = SimpleUploadedFile("evil.exe", b"MZ...", content_type="application/octet-stream")
        r = client_for(self.w["t1"]).post("/api/notes/", {"subject": self.w["s1"].id, "title": "n", "file": bad}, format="multipart")
        self.assertEqual(r.status_code, 400)
        fake_pdf = SimpleUploadedFile("x.pdf", b"not a pdf", content_type="application/pdf")
        r = client_for(self.w["t1"]).post("/api/notes/", {"subject": self.w["s1"].id, "title": "n", "file": fake_pdf}, format="multipart")
        self.assertEqual(r.status_code, 400)

    @override_settings(MAX_UPLOAD_SIZE=10)
    def test_upload_size_is_validated(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        big = SimpleUploadedFile("n.txt", b"x" * 100, content_type="text/plain")
        r = client_for(self.w["t1"]).post("/api/notes/", {"subject": self.w["s1"].id, "title": "n", "file": big}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_only_hod_generates_timetable(self):
        self.assertEqual(client_for(self.w["t1"]).post("/api/ai/timetable/generate/", {}).status_code, 403)
        r = client_for(self.w["hod"]).post("/api/ai/timetable/generate/", {"days": 5, "periods_per_day": 6, "use_rooms": False}, format="json")
        self.assertEqual(r.status_code, 201, r.data)

    @override_settings(ANTHROPIC_API_KEY="")
    def test_llm_feature_without_key_fails_gracefully(self):
        from academics.models import Note
        from django.core.files.base import ContentFile

        note = Note(subject=self.w["s1"], uploaded_by=self.w["t1"], title="n", extracted_text="Stacks are LIFO.")
        note.file.save("n.txt", ContentFile(b"Stacks are LIFO."), save=True)
        r = client_for(self.w["t1"]).post(f"/api/ai/notes/{note.id}/summarise/")
        self.assertEqual(r.status_code, 503)
        self.assertIn("ANTHROPIC_API_KEY", r.data["detail"])


class TimetableClashTests(TestCase):
    def setUp(self):
        from academics.models import Room, Timetable

        self.w = make_world()
        self.hod = client_for(self.w["hod"])
        self.tt = Timetable.objects.create(department=self.w["dept"], name="Manual")
        self.room = Room.objects.create(department=self.w["dept"], name="R1")
        # Same teacher (t1) teaches a subject in each batch.
        self.s1b = Subject.objects.create(name="Sub1b", code="S1B", batch=self.w["b2"], teacher=self.w["t1"])

    def add(self, subject, room=None, day=0, period=0):
        body = {"timetable": self.tt.id, "subject": subject.id, "room": room.id if room else None, "day": day, "period": period}
        return self.hod.post("/api/timetable-entries/", body, format="json")

    def test_same_teacher_two_batches_same_slot_is_rejected(self):
        self.assertEqual(self.add(self.w["s1"]).status_code, 201)
        r = self.add(self.s1b)
        self.assertEqual(r.status_code, 400)
        self.assertIn("T1 is already teaching S1", str(r.data))

    def test_same_room_two_batches_same_slot_is_rejected(self):
        self.assertEqual(self.add(self.w["s1"], self.room).status_code, 201)
        r = self.add(self.w["s2"], self.room)
        self.assertEqual(r.status_code, 400)
        self.assertIn("R1 is already used", str(r.data))

    def test_same_batch_twice_in_slot_is_rejected(self):
        s1c = Subject.objects.create(name="Sub1c", code="S1C", batch=self.w["b1"], teacher=self.w["t2"])
        self.assertEqual(self.add(self.w["s1"]).status_code, 201)
        self.assertEqual(self.add(s1c).status_code, 400)

    def test_teacher_unavailable_slot_is_rejected(self):
        from academics.models import TeacherUnavailability

        TeacherUnavailability.objects.create(teacher=self.w["t1"], day=1, period=2)
        r = self.add(self.w["s1"], day=1, period=2)
        self.assertEqual(r.status_code, 400)
        self.assertIn("unavailable at Tue P3", str(r.data))

    def test_no_clash_is_allowed_and_editing_own_cell_is_fine(self):
        r = self.add(self.w["s1"], self.room)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.add(self.w["s2"], day=0, period=1).status_code, 201)
        # Re-saving the same entry (e.g. changing only the room) must not clash with itself.
        r2 = self.hod.patch(f"/api/timetable-entries/{r.data['id']}/", {"room": None}, format="json")
        self.assertEqual(r2.status_code, 200, r2.data)

    def test_moving_entry_onto_clash_is_rejected(self):
        self.assertEqual(self.add(self.w["s1"]).status_code, 201)
        r = self.add(self.s1b, day=0, period=1)
        self.assertEqual(r.status_code, 201)
        r2 = self.hod.patch(f"/api/timetable-entries/{r.data['id']}/", {"period": 0}, format="json")
        self.assertEqual(r2.status_code, 400)

    def test_publish_blocked_when_teacher_marked_busy_afterwards(self):
        from academics.models import TeacherUnavailability

        self.assertEqual(self.add(self.w["s1"], day=2, period=3).status_code, 201)
        self.assertEqual(self.hod.post(f"/api/timetables/{self.tt.id}/publish/").status_code, 200)
        TeacherUnavailability.objects.create(teacher=self.w["t1"], day=2, period=3)
        clashes = self.hod.get(f"/api/timetables/{self.tt.id}/clashes/").data
        self.assertEqual([(c["kind"], c["label"], c["day"], c["period"]) for c in clashes], [("teacher unavailable", "T1", 2, 3)])
        self.assertEqual(self.hod.post(f"/api/timetables/{self.tt.id}/publish/").status_code, 400)


class ProfileTests(TestCase):
    def setUp(self):
        import tempfile

        self.w = make_world()
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        import shutil

        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def _png(self, name="me.png"):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(buf, "PNG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")

    def test_user_edits_own_profile_but_not_role_or_email(self):
        c = client_for(self.w["st1"])
        r = c.patch("/api/auth/me/", {"name": "New Name", "bio": "Hi", "phone": "999", "role": "HOD", "email": "z@x.edu"}, format="json")
        self.assertEqual(r.status_code, 200)
        u = User.objects.get(pk=self.w["st1"].pk)
        self.assertEqual((u.name, u.bio, u.phone, u.role, u.email), ("New Name", "Hi", "999", "STUDENT", "st1@x.edu"))
        self.assertEqual(r.data["profile"]["roll_number"], "R1")

    def test_blank_name_rejected(self):
        r = client_for(self.w["t1"]).patch("/api/auth/me/", {"name": "  "}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_upload_replace_and_remove_photo(self):
        import os

        c = client_for(self.w["t1"])
        r = c.patch("/api/auth/me/", {"profile_photo": self._png("a.png")}, format="multipart")
        self.assertEqual(r.status_code, 200, r.data)
        first = User.objects.get(pk=self.w["t1"].pk).profile_photo.path
        self.assertTrue(os.path.exists(first))

        r = c.patch("/api/auth/me/", {"profile_photo": self._png("b.png")}, format="multipart")
        self.assertEqual(r.status_code, 200)
        second = User.objects.get(pk=self.w["t1"].pk).profile_photo.path
        self.assertFalse(os.path.exists(first), "old photo should be deleted")

        r = c.patch("/api/auth/me/", {"remove_photo": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.data["profile_photo"])
        self.assertFalse(os.path.exists(second))

    def test_non_image_photo_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        r = client_for(self.w["t1"]).patch("/api/auth/me/", {"profile_photo": fake}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_photo_shown_in_student_list(self):
        client_for(self.w["st1"]).patch("/api/auth/me/", {"profile_photo": self._png()}, format="multipart")
        r = client_for(self.w["t1"]).get("/api/students/")
        row = next(s for s in r.data if s["id"] == self.w["st1"].id)
        self.assertIn("/media/profiles/", row["profile_photo"])
