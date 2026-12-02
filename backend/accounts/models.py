from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.HOD)
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    class Role(models.TextChoices):
        HOD = "HOD", "Head of Department"
        TEACHER = "TEACHER", "Teacher"
        STUDENT = "STUDENT", "Student"

    username = None
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=10, choices=Role.choices)
    phone = models.CharField(max_length=20, blank=True)
    profile_photo = models.ImageField(upload_to="profiles/", blank=True, null=True)
    bio = models.TextField(max_length=500, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = UserManager()

    def __str__(self):
        return f"{self.name} ({self.role})"

    @property
    def department(self):
        """The department this user belongs to (or heads)."""
        if self.role == self.Role.HOD:
            return Department.objects.filter(hod=self).first()
        if self.role == self.Role.TEACHER and hasattr(self, "teacher_profile"):
            return self.teacher_profile.department
        if self.role == self.Role.STUDENT and hasattr(self, "student_profile"):
            return self.student_profile.department
        return None


class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    hod = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="headed_departments")

    def __str__(self):
        return self.name


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="teacher_profile")
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="teachers")
    designation = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return self.user.name


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    roll_number = models.CharField(max_length=30)
    batch = models.ForeignKey("academics.Batch", on_delete=models.PROTECT, related_name="students")
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="students")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["department", "roll_number"], name="unique_roll_per_department")]

    def __str__(self):
        return f"{self.roll_number} {self.user.name}"
