from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import User
from .permissions import IsHOD, IsHODOrTeacher
from .scoping import department_of, teacher_batch_ids, visible_batches, visible_students
from .serializers import ChangePasswordSerializer, LoginSerializer, MeSerializer, StudentSerializer, TeacherSerializer


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    def post(self, request):
        ser = ChangePasswordSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save()
        return Response({"detail": "Password updated."})


class _SoftDeleteMixin:
    """DELETE deactivates the account instead of removing data."""

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        user.is_active = False
        user.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeacherViewSet(_SoftDeleteMixin, viewsets.ModelViewSet):
    """HOD: add, edit and deactivate teachers in their department."""

    serializer_class = TeacherSerializer
    permission_classes = [IsHOD]

    def get_queryset(self):
        return (
            User.objects.filter(role=User.Role.TEACHER, teacher_profile__department=department_of(self.request.user))
            .select_related("teacher_profile")
            .order_by("name")
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "department": department_of(self.request.user)}


class StudentViewSet(_SoftDeleteMixin, viewsets.ModelViewSet):
    """Teachers manage students in the classes they teach; the HOD can manage all of them."""

    serializer_class = StudentSerializer
    permission_classes = [IsHODOrTeacher]

    def get_queryset(self):
        qs = visible_students(self.request.user).order_by("student_profile__batch__name", "student_profile__roll_number")
        batch = self.request.query_params.get("batch")
        if batch:
            qs = qs.filter(student_profile__batch_id=batch)
        return qs

    def get_serializer_context(self):
        user = self.request.user
        allowed = set(visible_batches(user).values_list("id", flat=True))
        return {**super().get_serializer_context(), "department": department_of(user), "allowed_batch_ids": allowed}

    def perform_update(self, serializer):
        user = self.request.user
        if user.role == User.Role.TEACHER and serializer.instance.student_profile.batch_id not in teacher_batch_ids(user):
            raise PermissionDenied("Not your student.")
        serializer.save()
