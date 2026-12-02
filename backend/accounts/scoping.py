"""Helpers that decide which rows a user is allowed to see.

Every view that returns department data should go through these so the
role rules live in one place.
"""
from django.db.models import Q

from academics.models import Batch, Subject

from .models import User


def department_of(user):
    return user.department if user and user.is_authenticated else None


def teacher_batch_ids(user):
    return set(Subject.objects.filter(teacher=user).values_list("batch_id", flat=True))


def visible_subjects(user):
    if user.role == User.Role.HOD:
        return Subject.objects.filter(batch__department=department_of(user))
    if user.role == User.Role.TEACHER:
        return Subject.objects.filter(teacher=user)
    if user.role == User.Role.STUDENT and hasattr(user, "student_profile"):
        return Subject.objects.filter(batch=user.student_profile.batch)
    return Subject.objects.none()


def visible_batches(user):
    if user.role == User.Role.HOD:
        return Batch.objects.filter(department=department_of(user))
    if user.role == User.Role.TEACHER:
        return Batch.objects.filter(id__in=teacher_batch_ids(user))
    if user.role == User.Role.STUDENT and hasattr(user, "student_profile"):
        return Batch.objects.filter(id=user.student_profile.batch_id)
    return Batch.objects.none()


def visible_students(user):
    """Student users the given user may see."""
    qs = User.objects.filter(role=User.Role.STUDENT).select_related("student_profile__batch")
    if user.role == User.Role.HOD:
        return qs.filter(student_profile__department=department_of(user))
    if user.role == User.Role.TEACHER:
        return qs.filter(student_profile__batch_id__in=teacher_batch_ids(user))
    if user.role == User.Role.STUDENT:
        return qs.filter(id=user.id)
    return qs.none()


def can_manage_subject(user, subject):
    """HOD of the subject's department, or the subject's teacher."""
    if user.role == User.Role.HOD:
        return subject.batch.department_id == getattr(department_of(user), "id", None)
    if user.role == User.Role.TEACHER:
        return subject.teacher_id == user.id
    return False


def announcement_filter(user):
    dept = department_of(user)
    if user.role == User.Role.STUDENT and hasattr(user, "student_profile"):
        return Q(department=dept) & (Q(scope="DEPARTMENT") | Q(batch_id=user.student_profile.batch_id))
    if user.role == User.Role.TEACHER:
        return Q(department=dept) & (Q(scope="DEPARTMENT") | Q(batch_id__in=teacher_batch_ids(user)))
    return Q(department=dept)
