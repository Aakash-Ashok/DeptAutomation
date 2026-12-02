from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from academics import stats
from accounts.models import User
from accounts.permissions import IsHODOrTeacher, IsStudent, IsTeacher
from accounts.scoping import can_manage_subject, visible_subjects
from notifications.services import check_low_attendance

from .models import AttendanceRecord, AttendanceSession
from .services import CheckInError, check_in, make_token


class SessionSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    batch_name = serializers.CharField(source="subject.batch.name", read_only=True)
    present_count = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceSession
        fields = [
            "id", "subject", "subject_code", "subject_name", "batch_name", "start_time", "end_time",
            "latitude", "longitude", "radius", "active", "present_count",
        ]
        read_only_fields = ["start_time", "end_time", "active"]

    def get_present_count(self, obj):
        return obj.records.filter(status="PRESENT").count()

    def validate_radius(self, v):
        if not 10 <= v <= 500:
            raise serializers.ValidationError("Radius must be between 10 and 500 metres.")
        return v

    def validate(self, attrs):
        for f, lim in (("latitude", 90), ("longitude", 180)):
            if f in attrs and not -lim <= attrs[f] <= lim:
                raise serializers.ValidationError({f: "Out of range."})
        return attrs


class CheckInSerializer(serializers.Serializer):
    token = serializers.CharField()
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)


class ManualMarkSerializer(serializers.Serializer):
    student = serializers.IntegerField()
    status = serializers.ChoiceField(choices=AttendanceRecord.Status.choices)


class AttendanceSessionViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = SessionSerializer
    permission_classes = [IsHODOrTeacher]

    def get_permissions(self):
        if self.action in ("create", "qr", "close", "manual"):
            return [IsTeacher()]
        return super().get_permissions()

    def get_queryset(self):
        qs = AttendanceSession.objects.filter(subject__in=visible_subjects(self.request.user)).select_related("subject__batch")
        subject = self.request.query_params.get("subject")
        if subject:
            qs = qs.filter(subject_id=subject)
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(active=True)
        return qs[:200] if self.action == "list" else qs

    def _own(self, session):
        if session.teacher_id != self.request.user.id:
            raise PermissionDenied("This is not your session.")

    def perform_create(self, serializer):
        subject = serializer.validated_data["subject"]
        if not can_manage_subject(self.request.user, subject):
            raise PermissionDenied("You don't teach this subject.")
        # Only one live session per subject.
        for old in AttendanceSession.objects.filter(subject=subject, active=True):
            _close(old)
        serializer.save(teacher=self.request.user, radius=serializer.validated_data.get("radius") or settings.ATTENDANCE_DEFAULT_RADIUS_M)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        session = self.get_object()
        self._own(session)
        if not session.active:
            raise ValidationError("Session is closed.")
        token, expires_in = make_token(session)
        return Response({"token": token, "expires_in": expires_in, "rotation_seconds": settings.ATTENDANCE_QR_ROTATION_SECONDS})

    @action(detail=True, methods=["get"])
    def live(self, request, pk=None):
        session = self.get_object()
        records = {r.student_id: r for r in session.records.all()}
        students = User.objects.filter(student_profile__batch=session.subject.batch, is_active=True).select_related("student_profile").order_by("student_profile__roll_number")
        roster = []
        for st in students:
            r = records.get(st.id)
            roster.append({
                "student": st.id, "name": st.name, "roll_number": st.student_profile.roll_number,
                "status": r.status if r else None, "method": r.method if r else None,
                "timestamp": r.timestamp if r else None,
            })
        present = sum(1 for x in roster if x["status"] == "PRESENT")
        return Response({"session": SessionSerializer(session).data, "present": present, "total": len(roster), "roster": roster})

    @action(detail=True, methods=["post"])
    def manual(self, request, pk=None):
        session = self.get_object()
        self._own(session)
        ser = ManualMarkSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        student = User.objects.filter(id=ser.validated_data["student"], student_profile__batch=session.subject.batch).first()
        if not student:
            raise ValidationError("Student is not in this class.")
        AttendanceRecord.objects.update_or_create(
            session=session, student=student,
            defaults={"status": ser.validated_data["status"], "method": AttendanceRecord.Method.MANUAL, "latitude": None, "longitude": None},
        )
        return Response({"detail": "Updated."})

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        session = self.get_object()
        self._own(session)
        _close(session)
        check_low_attendance(visible_subjects(request.user).filter(id=session.subject_id))
        return Response(SessionSerializer(session).data)


@transaction.atomic
def _close(session):
    """Close a session and record everyone who didn't check in as absent."""
    if not session.active:
        return
    session.active = False
    session.end_time = timezone.now()
    session.save(update_fields=["active", "end_time"])
    marked = set(session.records.values_list("student_id", flat=True))
    missing = User.objects.filter(student_profile__batch=session.subject.batch, is_active=True).exclude(id__in=marked)
    AttendanceRecord.objects.bulk_create(
        AttendanceRecord(session=session, student=s, status=AttendanceRecord.Status.ABSENT, method=AttendanceRecord.Method.MANUAL)
        for s in missing
    )


class CheckInView(APIView):
    permission_classes = [IsStudent]

    def post(self, request):
        ser = CheckInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            record, distance = check_in(request.user, d["token"], d["latitude"], d["longitude"])
        except CheckInError as e:
            return Response({"code": e.code, "detail": e.message}, status=status.HTTP_400_BAD_REQUEST)
        s = record.session.subject
        return Response({"detail": f"Marked present for {s.code} {s.name}.", "distance_m": round(distance)}, status=201)


class MyAttendanceView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        subjects = visible_subjects(request.user)
        recent = AttendanceRecord.objects.filter(student=request.user).select_related("session__subject").order_by("-session__start_time")[:30]
        return Response({
            "threshold": settings.LOW_ATTENDANCE_THRESHOLD,
            "subjects": stats.student_subject_summary(request.user, subjects),
            "recent": [
                {"subject_code": r.session.subject.code, "date": r.session.start_time, "status": r.status, "method": r.method}
                for r in recent
            ],
        })
