import os

from django.conf import settings
from rest_framework import serializers

DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt"}
SUBMISSION_EXTENSIONS = {".pdf", ".docx", ".txt", ".zip", ".png", ".jpg", ".jpeg"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def validate_upload(file, allowed_extensions, max_bytes=None):
    """Validate an uploaded file's extension and size. Raises a DRF ValidationError."""
    if file is None:
        return file
    max_bytes = max_bytes or settings.MAX_UPLOAD_SIZE
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in allowed_extensions:
        raise serializers.ValidationError(
            f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(sorted(allowed_extensions))}."
        )
    if file.size > max_bytes:
        raise serializers.ValidationError(f"File too large. Maximum size is {max_bytes // (1024 * 1024)} MB.")
    if ext == ".pdf":
        head = file.read(5)
        file.seek(0)
        if head != b"%PDF-":
            raise serializers.ValidationError("File does not look like a valid PDF.")
    return file
