from django.db import IntegrityError
from django.db.models import ProtectedError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """DRF's handler, plus clean 400s for database constraint errors (duplicates, protected rows)."""
    if isinstance(exc, IntegrityError):
        return Response({"detail": "This conflicts with an existing record (for example a duplicate name or code)."}, status=400)
    if isinstance(exc, ProtectedError):
        return Response({"detail": "This record is still in use and can't be deleted."}, status=400)
    return exception_handler(exc, context)
