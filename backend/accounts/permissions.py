from rest_framework.permissions import SAFE_METHODS, BasePermission


def _has_role(request, *roles):
    user = request.user
    return bool(user and user.is_authenticated and user.is_active and user.role in roles)


class IsHOD(BasePermission):
    message = "Only the Head of Department can do this."

    def has_permission(self, request, view):
        return _has_role(request, "HOD")


class IsTeacher(BasePermission):
    message = "Only teachers can do this."

    def has_permission(self, request, view):
        return _has_role(request, "TEACHER")


class IsStudent(BasePermission):
    message = "Only students can do this."

    def has_permission(self, request, view):
        return _has_role(request, "STUDENT")


class IsHODOrTeacher(BasePermission):
    message = "Only HOD or teachers can do this."

    def has_permission(self, request, view):
        return _has_role(request, "HOD", "TEACHER")


class ReadOnlyOrHOD(BasePermission):
    """Any authenticated user may read; only HOD may write."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return _has_role(request, "HOD", "TEACHER", "STUDENT")
        return _has_role(request, "HOD")
