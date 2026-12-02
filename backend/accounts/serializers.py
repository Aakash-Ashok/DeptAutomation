from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from academics.models import Batch

from .models import Department, StudentProfile, TeacherProfile, User
from .validators import IMAGE_EXTENSIONS, validate_upload


class RelativeImageField(serializers.ImageField):
    """Return '/media/...' rather than an absolute URL, so photos load behind proxies and on LAN/phone hosts."""

    def to_representation(self, value):
        return value.url if value else None


class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["name"] = user.name
        return token

    def validate(self, attrs):
        attrs[self.username_field] = attrs.get(self.username_field, "").lower()
        data = super().validate(attrs)
        data["user"] = MeSerializer(self.user).data
        return data


class MeSerializer(serializers.ModelSerializer):
    department = serializers.SerializerMethodField()
    profile = serializers.SerializerMethodField()
    profile_photo = RelativeImageField(required=False, allow_null=True)
    remove_photo = serializers.BooleanField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["id", "email", "name", "role", "phone", "bio", "profile_photo", "remove_photo", "department", "profile", "date_joined"]
        read_only_fields = ["id", "email", "role", "department", "profile", "date_joined"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name cannot be empty.")
        return value

    def validate_profile_photo(self, value):
        return validate_upload(value, IMAGE_EXTENSIONS, max_bytes=2 * 1024 * 1024)

    def update(self, user, data):
        remove = data.pop("remove_photo", False)
        new_photo = data.get("profile_photo")
        old_photo = user.profile_photo.name if user.profile_photo else None
        if remove and not new_photo:
            data["profile_photo"] = None
        user = super().update(user, data)
        # Delete the previous file once it has been replaced or removed.
        if old_photo and (remove or new_photo) and user.profile_photo.name != old_photo:
            user.profile_photo.storage.delete(old_photo)
        return user

    def get_department(self, obj):
        dept = obj.department
        return {"id": dept.id, "name": dept.name} if dept else None

    def get_profile(self, obj):
        if obj.role == User.Role.TEACHER and hasattr(obj, "teacher_profile"):
            return {"designation": obj.teacher_profile.designation}
        if obj.role == User.Role.STUDENT and hasattr(obj, "student_profile"):
            p = obj.student_profile
            return {"roll_number": p.roll_number, "batch": {"id": p.batch_id, "name": p.batch.name}}
        return {}


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField()
    new_password = serializers.CharField()

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value


class _PersonSerializer(serializers.Serializer):
    """Shared fields for teacher/student serializers (flattened user + profile)."""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    profile_photo = RelativeImageField(read_only=True)
    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    def validate_email(self, value):
        value = value.lower()
        qs = User.objects.filter(email=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def _update_user(self, user, data):
        for field in ("name", "email", "phone", "is_active"):
            if field in data:
                setattr(user, field, data[field])
        if data.get("password"):
            user.set_password(data["password"])
        user.save()


class TeacherSerializer(_PersonSerializer):
    designation = serializers.CharField(max_length=100, required=False, allow_blank=True, write_only=True)
    subjects = serializers.SerializerMethodField()

    def get_subjects(self, user):
        return [{"id": s.id, "code": s.code, "name": s.name, "batch": s.batch.name} for s in user.subjects.select_related("batch")]

    def to_representation(self, user):
        data = super().to_representation(user)
        data["designation"] = getattr(getattr(user, "teacher_profile", None), "designation", "")
        return data

    def validate(self, attrs):
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "Password is required for new teachers."})
        return attrs

    @transaction.atomic
    def create(self, data):
        dept = self.context["department"]
        user = User.objects.create_user(
            email=data["email"], password=data["password"], name=data["name"],
            phone=data.get("phone", ""), role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(user=user, department=dept, designation=data.get("designation", ""))
        return user

    @transaction.atomic
    def update(self, user, data):
        self._update_user(user, data)
        if "designation" in data:
            user.teacher_profile.designation = data["designation"]
            user.teacher_profile.save()
        return user


class StudentSerializer(_PersonSerializer):
    roll_number = serializers.CharField(max_length=30, write_only=True)
    batch = serializers.PrimaryKeyRelatedField(queryset=Batch.objects.all(), write_only=True)

    def to_representation(self, user):
        data = super().to_representation(user)
        p = getattr(user, "student_profile", None)
        data["roll_number"] = p.roll_number if p else ""
        data["batch"] = p.batch_id if p else None
        data["batch_name"] = p.batch.name if p else ""
        return data

    def validate_batch(self, batch):
        allowed = self.context["allowed_batch_ids"]
        if batch.id not in allowed:
            raise serializers.ValidationError("You can only manage students in your own classes.")
        return batch

    def validate(self, attrs):
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "Password is required for new students."})
        roll = attrs.get("roll_number")
        if roll:
            qs = StudentProfile.objects.filter(department=self.context["department"], roll_number=roll)
            if self.instance:
                qs = qs.exclude(user=self.instance)
            if qs.exists():
                raise serializers.ValidationError({"roll_number": "This roll number is already in use."})
        return attrs

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(
            email=data["email"], password=data["password"], name=data["name"],
            phone=data.get("phone", ""), role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(
            user=user, roll_number=data["roll_number"], batch=data["batch"], department=self.context["department"]
        )
        return user

    @transaction.atomic
    def update(self, user, data):
        self._update_user(user, data)
        profile = user.student_profile
        if "roll_number" in data:
            profile.roll_number = data["roll_number"]
        if "batch" in data:
            profile.batch = data["batch"]
        profile.save()
        return user


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]
