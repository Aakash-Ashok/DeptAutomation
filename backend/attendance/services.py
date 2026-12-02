"""Dynamic QR tokens + geofence validation for attendance check-in.

A token is ``<session_id>.<window>.<signature>`` where ``window`` is the current
rotation window (unix time // rotation seconds) and the signature is an HMAC of
the first two parts keyed by the session's secret. The teacher's screen fetches
a fresh token every rotation; a scanned token stays valid for the current and
previous window only (so at most ~2 rotations), which stops students from
sharing screenshots for long.
"""
import hashlib
import hmac
import math
import time

from django.conf import settings
from django.db import IntegrityError, transaction

from .models import AttendanceRecord, AttendanceSession

EARTH_RADIUS_M = 6_371_000


class CheckInError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _rotation():
    return settings.ATTENDANCE_QR_ROTATION_SECONDS


def current_window(now=None):
    return int((now if now is not None else time.time()) // _rotation())


def _sign(session, window):
    msg = f"{session.id}.{window}".encode()
    key = (session.secret + settings.SECRET_KEY).encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:32]


def make_token(session, now=None):
    window = current_window(now)
    now = now if now is not None else time.time()
    expires_in = _rotation() - (now % _rotation())
    return f"{session.id}.{window}.{_sign(session, window)}", round(expires_in, 1)


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def parse_and_verify_token(token, now=None):
    """Return the session for a valid, unexpired token, else raise CheckInError."""
    try:
        sid, window, sig = str(token).strip().split(".")
        sid, window = int(sid), int(window)
    except (ValueError, AttributeError):
        raise CheckInError("invalid_token", "This QR code is not valid.")
    session = AttendanceSession.objects.select_related("subject__batch").filter(id=sid).first()
    if not session or not hmac.compare_digest(_sign(session, window), sig):
        raise CheckInError("invalid_token", "This QR code is not valid.")
    now_window = current_window(now)
    if window > now_window or now_window - window > 1:
        raise CheckInError("expired_token", "This QR code has expired. Scan the code currently on screen.")
    if not session.active:
        raise CheckInError("session_closed", "This attendance session is closed.")
    return session


def check_in(student, token, latitude, longitude, now=None):
    """Validate everything and mark the student present. Returns (record, distance_m)."""
    session = parse_and_verify_token(token, now)

    profile = getattr(student, "student_profile", None)
    if student.role != "STUDENT" or profile is None or profile.batch_id != session.subject.batch_id:
        raise CheckInError("not_in_class", "You are not enrolled in this class.")

    if latitude is None or longitude is None:
        raise CheckInError("no_location", "Location is required to mark attendance.")
    distance = haversine_m(session.latitude, session.longitude, float(latitude), float(longitude))
    if distance > session.radius:
        raise CheckInError(
            "outside_geofence",
            f"You appear to be {distance:.0f} m from the classroom (allowed {session.radius} m).",
        )

    existing = AttendanceRecord.objects.filter(session=session, student=student).first()
    if existing and existing.status == AttendanceRecord.Status.PRESENT:
        raise CheckInError("already_marked", "You are already marked present for this session.")
    try:
        with transaction.atomic():
            if existing:
                existing.status = AttendanceRecord.Status.PRESENT
                existing.method = AttendanceRecord.Method.QR
                existing.latitude, existing.longitude = latitude, longitude
                existing.save()
                record = existing
            else:
                record = AttendanceRecord.objects.create(
                    session=session, student=student, status=AttendanceRecord.Status.PRESENT,
                    method=AttendanceRecord.Method.QR, latitude=latitude, longitude=longitude,
                )
    except IntegrityError:  # double scan race
        raise CheckInError("already_marked", "You are already marked present for this session.")
    return record, distance
