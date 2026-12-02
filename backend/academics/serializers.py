from rest_framework import serializers

from accounts.models import User
from accounts.validators import DOCUMENT_EXTENSIONS, SUBMISSION_EXTENSIONS, validate_upload

from .models import (
    Announcement, Assessment, Assignment, Batch, Mark, Note, QuestionPaper, Quiz, QuizQuestion, Room, Subject,
    Submission, TeacherUnavailability, Timetable, TimetableEntry,
)


class BatchSerializer(serializers.ModelSerializer):
    student_count = serializers.IntegerField(source="students.count", read_only=True)

    class Meta:
        model = Batch
        fields = ["id", "name", "year", "semester", "student_count"]


class SubjectSerializer(serializers.ModelSerializer):
    batch_name = serializers.CharField(source="batch.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.name", read_only=True, default=None)

    class Meta:
        model = Subject
        fields = ["id", "name", "code", "batch", "batch_name", "teacher", "teacher_name", "hours_per_week"]

    def validate_batch(self, batch):
        if batch.department_id != self.context["department"].id:
            raise serializers.ValidationError("Batch is not in your department.")
        return batch

    def validate_teacher(self, teacher):
        if teacher is None:
            return teacher
        if teacher.role != User.Role.TEACHER or teacher.teacher_profile.department_id != self.context["department"].id:
            raise serializers.ValidationError("Teacher must belong to your department.")
        return teacher


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ["id", "name", "capacity"]


class AssessmentSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)

    class Meta:
        model = Assessment
        fields = ["id", "subject", "subject_code", "name", "max_marks", "date"]


class MarkSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    roll_number = serializers.CharField(source="student.student_profile.roll_number", read_only=True)
    assessment_name = serializers.CharField(source="assessment.name", read_only=True)
    max_marks = serializers.DecimalField(source="assessment.max_marks", max_digits=6, decimal_places=2, read_only=True)
    subject_code = serializers.CharField(source="assessment.subject.code", read_only=True)

    class Meta:
        model = Mark
        fields = [
            "id", "assessment", "assessment_name", "subject_code", "max_marks",
            "student", "student_name", "roll_number", "marks_obtained",
        ]


class BulkMarkItemSerializer(serializers.Serializer):
    student = serializers.IntegerField()
    marks_obtained = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0, allow_null=True)


class NoteSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.name", read_only=True, default=None)
    has_text = serializers.SerializerMethodField()
    quiz_ids = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = [
            "id", "subject", "subject_code", "title", "file", "uploaded_by_name", "ai_summary",
            "has_text", "quiz_ids", "created_at",
        ]
        read_only_fields = ["ai_summary"]

    def get_has_text(self, obj):
        return bool(obj.extracted_text.strip())

    def get_quiz_ids(self, obj):
        return list(obj.quizzes.values_list("id", flat=True))

    def validate_file(self, f):
        return validate_upload(f, DOCUMENT_EXTENSIONS)


class QuizQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizQuestion
        fields = ["id", "question", "options", "correct_index", "explanation"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if not self.context.get("show_answers"):
            data.pop("correct_index")
            data.pop("explanation")
        return data


class QuizSerializer(serializers.ModelSerializer):
    note_title = serializers.CharField(source="note.title", read_only=True)
    subject_code = serializers.CharField(source="note.subject.code", read_only=True)
    questions = serializers.SerializerMethodField()
    question_count = serializers.IntegerField(source="questions.count", read_only=True)
    best_score = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = ["id", "title", "note", "note_title", "subject_code", "question_count", "questions", "best_score", "created_at"]

    def get_questions(self, obj):
        if not self.context.get("include_questions"):
            return None
        return QuizQuestionSerializer(obj.questions.all(), many=True, context=self.context).data

    def get_best_score(self, obj):
        user = self.context["request"].user
        if user.role != "STUDENT":
            return None
        best = obj.attempts.filter(student=user).order_by("-score").first()
        return {"score": best.score, "total": best.total} if best else None


class AssignmentSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    submission_count = serializers.IntegerField(source="submissions.count", read_only=True)
    my_submission = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = [
            "id", "subject", "subject_code", "subject_name", "title", "description", "rubric", "max_marks",
            "due_date", "attachment", "created_at", "submission_count", "my_submission",
        ]

    def validate_attachment(self, f):
        return validate_upload(f, DOCUMENT_EXTENSIONS)

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if self.context["request"].user.role == "STUDENT":
            data.pop("rubric", None)
            data.pop("submission_count", None)
        return data

    def get_my_submission(self, obj):
        user = self.context["request"].user
        if user.role != "STUDENT":
            return None
        sub = obj.submissions.filter(student=user).first()
        return SubmissionSerializer(sub, context=self.context).data if sub else None


class SubmissionSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    roll_number = serializers.CharField(source="student.student_profile.roll_number", read_only=True)
    assignment_title = serializers.CharField(source="assignment.title", read_only=True)
    max_marks = serializers.DecimalField(source="assignment.max_marks", max_digits=6, decimal_places=2, read_only=True)
    is_late = serializers.BooleanField(read_only=True)

    class Meta:
        model = Submission
        fields = [
            "id", "assignment", "assignment_title", "student", "student_name", "roll_number", "file", "text_answer",
            "submitted_at", "is_late", "grade", "feedback", "ai_suggested_grade", "ai_feedback", "released", "max_marks",
        ]
        read_only_fields = ["assignment", "student", "file", "text_answer", "submitted_at", "ai_suggested_grade", "ai_feedback"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if self.context["request"].user.role == "STUDENT":
            data.pop("ai_suggested_grade")
            data.pop("ai_feedback")
            if not obj.released:
                data["grade"] = None
                data["feedback"] = ""
        return data

    def validate(self, attrs):
        grade = attrs.get("grade")
        if grade is not None and grade > self.instance.assignment.max_marks:
            raise serializers.ValidationError({"grade": "Grade cannot exceed the assignment's max marks."})
        if attrs.get("released") and (grade if "grade" in attrs else self.instance.grade) is None:
            raise serializers.ValidationError({"released": "Set a grade before releasing it."})
        return attrs


class SubmitSerializer(serializers.Serializer):
    file = serializers.FileField(required=False, allow_null=True)
    text_answer = serializers.CharField(required=False, allow_blank=True)

    def validate_file(self, f):
        return validate_upload(f, SUBMISSION_EXTENSIONS)

    def validate(self, attrs):
        if not attrs.get("file") and not attrs.get("text_answer", "").strip():
            raise serializers.ValidationError("Upload a file or type an answer.")
        return attrs


class AnnouncementSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.name", read_only=True)
    batch_name = serializers.CharField(source="batch.name", read_only=True, default=None)

    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "scope", "batch", "batch_name", "author_name", "created_at"]

    def validate(self, attrs):
        user = self.context["request"].user
        scope = attrs.get("scope", Announcement.Scope.DEPARTMENT)
        batch = attrs.get("batch")
        if scope == Announcement.Scope.BATCH:
            if not batch:
                raise serializers.ValidationError({"batch": "Choose a batch for a class announcement."})
            if batch.id not in self.context["allowed_batch_ids"]:
                raise serializers.ValidationError({"batch": "You cannot post to this batch."})
        else:
            if user.role != "HOD":
                raise serializers.ValidationError({"scope": "Only the HOD can post department-wide announcements."})
            attrs["batch"] = None
        return attrs


class QuestionPaperSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)

    class Meta:
        model = QuestionPaper
        fields = ["id", "subject", "subject_code", "subject_name", "title", "total_marks", "config", "content", "created_at", "updated_at"]
        read_only_fields = ["subject", "config"]


class TimetableEntrySerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    batch = serializers.IntegerField(source="subject.batch_id", read_only=True)
    batch_name = serializers.CharField(source="subject.batch.name", read_only=True)
    teacher = serializers.IntegerField(source="subject.teacher_id", read_only=True)
    teacher_name = serializers.CharField(source="subject.teacher.name", read_only=True, default=None)
    room_name = serializers.CharField(source="room.name", read_only=True, default=None)

    class Meta:
        model = TimetableEntry
        fields = [
            "id", "subject", "subject_code", "subject_name", "batch", "batch_name", "teacher", "teacher_name",
            "room", "room_name", "day", "period",
        ]


class TimetableSerializer(serializers.ModelSerializer):
    entries = TimetableEntrySerializer(many=True, read_only=True)

    class Meta:
        model = Timetable
        fields = ["id", "name", "days", "periods_per_day", "status", "created_at", "entries"]
        read_only_fields = ["status"]


class TeacherUnavailabilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = TeacherUnavailability
        fields = ["id", "teacher", "day", "period"]
