import time

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.tests import PW, client_for, make_world
from accounts.models import StudentProfile, User
from attendance.models import AttendanceRecord, AttendanceSession
from attendance.services import CheckInError, check_in, haversine_m, make_token, parse_and_verify_token

LAT, LON = 12.9716, 77.5946


@override_settings(ATTENDANCE_QR_ROTATION_SECONDS=10)
class AttendanceValidationTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.session = AttendanceSession.objects.create(subject=self.w["s1"], teacher=self.w["t1"], latitude=LAT, longitude=LON, radius=50)

    def assertCode(self, code, fn):
        with self.assertRaises(CheckInError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, code)

    def test_haversine(self):
        self.assertAlmostEqual(haversine_m(LAT, LON, LAT + 0.001, LON), 111.2, delta=0.5)

    def test_valid_check_in(self):
        token, _ = make_token(self.session)
        record, dist = check_in(self.w["st1"], token, LAT + 0.0001, LON)
        self.assertEqual(record.status, "PRESENT")
        self.assertEqual(record.method, "QR")
        self.assertLess(dist, 50)

    def test_token_rotates_and_expires(self):
        now = time.time()
        token, _ = make_token(self.session, now=now)
        # still fine in the next window (grace), rejected two windows later
        parse_and_verify_token(token, now=now + 10)
        self.assertCode("expired_token", lambda: parse_and_verify_token(token, now=now + 25))
        self.assertNotEqual(token, make_token(self.session, now=now + 10)[0])

    def test_future_token_rejected(self):
        token, _ = make_token(self.session, now=time.time() + 60)
        self.assertCode("expired_token", lambda: parse_and_verify_token(token))

    def test_tampered_token_rejected(self):
        token, _ = make_token(self.session)
        sid, window, sig = token.split(".")
        self.assertCode("invalid_token", lambda: check_in(self.w["st1"], f"{sid}.{window}.{'0' * 32}", LAT, LON))
        self.assertCode("invalid_token", lambda: check_in(self.w["st1"], "garbage", LAT, LON))
        other = AttendanceSession.objects.create(subject=self.w["s1"], teacher=self.w["t1"], latitude=LAT, longitude=LON)
        self.assertCode("invalid_token", lambda: check_in(self.w["st1"], f"{other.id}.{window}.{sig}", LAT, LON))

    def test_outside_geofence_rejected(self):
        token, _ = make_token(self.session)
        self.assertCode("outside_geofence", lambda: check_in(self.w["st1"], token, LAT + 0.001, LON))  # ~111 m
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_student_from_other_class_rejected(self):
        token, _ = make_token(self.session)
        self.assertCode("not_in_class", lambda: check_in(self.w["st2"], token, LAT, LON))

    def test_teacher_cannot_check_in(self):
        token, _ = make_token(self.session)
        self.assertCode("not_in_class", lambda: check_in(self.w["t1"], token, LAT, LON))

    def test_duplicate_check_in_rejected(self):
        token, _ = make_token(self.session)
        check_in(self.w["st1"], token, LAT, LON)
        self.assertCode("already_marked", lambda: check_in(self.w["st1"], token, LAT, LON))
        self.assertEqual(AttendanceRecord.objects.count(), 1)

    def test_closed_session_rejected(self):
        token, _ = make_token(self.session)
        self.session.active = False
        self.session.save()
        self.assertCode("session_closed", lambda: check_in(self.w["st1"], token, LAT, LON))


@override_settings(ATTENDANCE_QR_ROTATION_SECONDS=10)
class AttendanceApiTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.t1 = client_for(self.w["t1"])

    def _start(self):
        r = self.t1.post("/api/attendance/sessions/", {"subject": self.w["s1"].id, "latitude": LAT, "longitude": LON, "radius": 50})
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["id"]

    def test_full_flow(self):
        sid = self._start()
        token = self.t1.get(f"/api/attendance/sessions/{sid}/qr/").data["token"]
        st = client_for(self.w["st1"])
        r = st.post("/api/attendance/check-in/", {"token": token, "latitude": LAT, "longitude": LON}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        r = st.post("/api/attendance/check-in/", {"token": token, "latitude": LAT, "longitude": LON}, format="json")
        self.assertEqual(r.data["code"], "already_marked")

        live = self.t1.get(f"/api/attendance/sessions/{sid}/live/").data
        self.assertEqual(live["present"], 1)

        # extra student in batch, then teacher closes: absentee gets an ABSENT record
        extra = User.objects.create_user("st3@x.edu", PW, name="St3", role="STUDENT")
        StudentProfile.objects.create(user=extra, roll_number="R3", batch=self.w["b1"], department=self.w["dept"])
        self.t1.post(f"/api/attendance/sessions/{sid}/close/")
        self.assertEqual(AttendanceRecord.objects.get(student=extra).status, "ABSENT")
        # attendance is 0% for st3 -> low attendance alert
        self.assertTrue(extra.notifications.filter(type="LOW_ATTENDANCE").exists())

        # manual correction
        r = self.t1.post(f"/api/attendance/sessions/{sid}/manual/", {"student": extra.id, "status": "PRESENT"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(AttendanceRecord.objects.get(student=extra).method, "MANUAL")

    def test_other_teacher_cannot_start_or_read_qr(self):
        t2 = client_for(self.w["t2"])
        r = t2.post("/api/attendance/sessions/", {"subject": self.w["s1"].id, "latitude": LAT, "longitude": LON})
        self.assertEqual(r.status_code, 403)
        sid = self._start()
        self.assertEqual(t2.get(f"/api/attendance/sessions/{sid}/qr/").status_code, 404)

    def test_student_cannot_get_qr(self):
        sid = self._start()
        self.assertEqual(client_for(self.w["st1"]).get(f"/api/attendance/sessions/{sid}/qr/").status_code, 403)

    def test_check_in_requires_location(self):
        sid = self._start()
        token = self.t1.get(f"/api/attendance/sessions/{sid}/qr/").data["token"]
        r = client_for(self.w["st1"]).post("/api/attendance/check-in/", {"token": token}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_anonymous_check_in_rejected(self):
        self.assertEqual(APIClient().post("/api/attendance/check-in/", {}).status_code, 401)
