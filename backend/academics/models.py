from django.conf import settings
from django.db import models

User = settings.AUTH_USER_MODEL


class Batch(models.Model):
    """A class/batch of students, e.g. 'CSE 2024 - Sem 3'."""

    name = models.CharField(max_length=100)
    year = models.PositiveIntegerField()
    semester = models.PositiveSmallIntegerField()
    department = models.ForeignKey("accounts.Department", on_delete=models.CASCADE, related_name="batches")

    class Meta:
        ordering = ["year", "semester", "name"]
        constraints = [models.UniqueConstraint(fields=["department", "name"], name="unique_batch_name_per_department")]

    def __str__(self):
        return self.name


class Subject(models.Model):
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20)
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="subjects")
    teacher = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="subjects")
    hours_per_week = models.PositiveSmallIntegerField(default=3)

    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["batch", "code"], name="unique_subject_code_per_batch")]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Assessment(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="assessments")
    name = models.CharField(max_length=100)
    max_marks = models.DecimalField(max_digits=6, decimal_places=2)
    date = models.DateField()

    class Meta:
        ordering = ["date", "id"]

    def __str__(self):
        return f"{self.subject.code} {self.name}"


class Mark(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="marks")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="marks")
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assessment", "student"], name="unique_mark")]


class Note(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="notes")
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="uploaded_notes")
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to="notes/")
    extracted_text = models.TextField(blank=True)
    ai_summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class NoteChunk(models.Model):
    """A slice of a note's text used for retrieval by the study assistant."""

    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="chunks")
    index = models.PositiveIntegerField()
    text = models.TextField()

    class Meta:
        ordering = ["note", "index"]


class Quiz(models.Model):
    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="quizzes")
    title = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)


class QuizQuestion(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    question = models.TextField()
    options = models.JSONField(default=list)
    correct_index = models.PositiveSmallIntegerField()
    explanation = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]


class QuizAttempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="quiz_attempts")
    score = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class Assignment(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="assignments")
    title = models.CharField(max_length=200)
    description = models.TextField()
    rubric = models.TextField(blank=True, help_text="Optional grading rubric used by the AI grading assistant.")
    max_marks = models.DecimalField(max_digits=6, decimal_places=2, default=10)
    due_date = models.DateTimeField()
    attachment = models.FileField(upload_to="assignments/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return self.title


class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="submissions")
    file = models.FileField(upload_to="submissions/", blank=True, null=True)
    text_answer = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now=True)
    grade = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    ai_suggested_grade = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    ai_feedback = models.TextField(blank=True)
    released = models.BooleanField(default=False, help_text="Grade is visible to the student once released.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assignment", "student"], name="unique_submission")]

    @property
    def is_late(self):
        return self.submitted_at and self.submitted_at > self.assignment.due_date


class Announcement(models.Model):
    class Scope(models.TextChoices):
        DEPARTMENT = "DEPARTMENT", "Department"
        BATCH = "BATCH", "Batch"

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="announcements")
    department = models.ForeignKey("accounts.Department", on_delete=models.CASCADE, related_name="announcements")
    scope = models.CharField(max_length=12, choices=Scope.choices, default=Scope.DEPARTMENT)
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, null=True, blank=True, related_name="announcements")
    title = models.CharField(max_length=200)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class QuestionPaper(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="question_papers")
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="question_papers")
    title = models.CharField(max_length=200)
    total_marks = models.PositiveIntegerField()
    config = models.JSONField(default=dict, blank=True)
    # {"sections": [{"title", "type", "questions": [{"text","marks","options","answer","difficulty"}]}]}
    content = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


# ---- Timetable ----

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


class Room(models.Model):
    department = models.ForeignKey("accounts.Department", on_delete=models.CASCADE, related_name="rooms")
    name = models.CharField(max_length=50)
    capacity = models.PositiveIntegerField(default=60)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["department", "name"], name="unique_room_per_department")]

    def __str__(self):
        return self.name


class TeacherUnavailability(models.Model):
    """A (day, period) slot in which a teacher cannot be scheduled."""

    teacher = models.ForeignKey(User, on_delete=models.CASCADE, related_name="unavailable_slots")
    day = models.PositiveSmallIntegerField()  # 0 = Mon
    period = models.PositiveSmallIntegerField()  # 0-based

    class Meta:
        constraints = [models.UniqueConstraint(fields=["teacher", "day", "period"], name="unique_unavailability")]


class Timetable(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"

    department = models.ForeignKey("accounts.Department", on_delete=models.CASCADE, related_name="timetables")
    name = models.CharField(max_length=100)
    days = models.PositiveSmallIntegerField(default=5)
    periods_per_day = models.PositiveSmallIntegerField(default=6)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class TimetableEntry(models.Model):
    timetable = models.ForeignKey(Timetable, on_delete=models.CASCADE, related_name="entries")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="timetable_entries")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True)
    day = models.PositiveSmallIntegerField()
    period = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["day", "period"]
