# Department Automation System

A full-stack system for a college department, with three roles:

| Role | Can do |
|---|---|
| **HOD** | Department dashboard and analytics; add, edit and deactivate teachers; create classes (batches) and subjects and assign them to teachers; rooms, teacher availability and the **AI timetable generator**; department announcements; at-risk overview |
| **Teacher** | Manage students in their classes; **dynamic QR + geofenced attendance** with manual fallback; internal marks; upload notes (AI summary + quiz); assignments with **AI-assisted grading**; **AI question paper generator** with PDF export; class announcements; AI at-risk alerts |
| **Student** | Dashboard (attendance per subject, marks, deadlines, announcements); scan QR to mark attendance; notes, AI summaries and practice quizzes; submit assignments; **AI study assistant** grounded in their notes; alerts when attendance drops below 75% |

**Stack:** Django 6 + Django REST Framework + SimpleJWT · React 19 (Vite) + React Router + Axios + Recharts + Tailwind CSS 4 · scikit-learn · Google OR-Tools · Claude API (Anthropic SDK).

---

## Quick start (Windows, macOS, Linux)

Prerequisites: **Python 3.11+** and **Node.js 20+**.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows:            .venv\Scripts\activate
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit .env (see below)
python manage.py migrate
python manage.py seed_demo    # demo department, users and sample data
python manage.py runserver
```

The API is now at `http://127.0.0.1:8000/api/`. The Django admin is at `/admin/` (log in as the HOD).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` and `/media` to the backend, so no CORS setup is needed in development.

### Demo accounts

All demo passwords are `Password@123`.

| Role | Email |
|---|---|
| HOD | `hod@dept.edu` |
| Teachers | `teacher1@dept.edu` … `teacher4@dept.edu` |
| Students | `student1@dept.edu` … `student40@dept.edu` (`student1` is a strong student; `student2` has low attendance and is flagged high risk) |

`python manage.py seed_demo --reset` wipes the database and recreates the demo data.

---

## Configuration (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | — | **Required in production.** Also used to sign attendance QR tokens. |
| `DJANGO_DEBUG` | `true` | Set `false` in production. |
| `DATABASE_ENGINE` | `sqlite` | Set `postgres` and the `POSTGRES_*` variables for PostgreSQL (`pip install "psycopg[binary]"`). |
| `ANTHROPIC_API_KEY` | empty | Enables the LLM features. Without it, everything else works and AI buttons return a clear "not configured" message. |
| `LLM_MODEL` | `claude-opus-5-5` | Claude model used for summaries, quizzes, chat, grading and question papers. |
| `LLM_EFFORT` | `low` | Default effort level (grading and question papers use `medium`). |
| `LLM_FALLBACKS` | `1` | Server-side refusal fallback (`fallbacks: "default"`); set `0` to turn off. |
| `AI_THROTTLE_RATE` | `30/hour` | Per-user rate limit on LLM endpoints. |
| `ATTENDANCE_QR_ROTATION_SECONDS` | `10` | How often the QR code changes. |
| `ATTENDANCE_DEFAULT_RADIUS_M` | `50` | Default geofence radius. |
| `LOW_ATTENDANCE_THRESHOLD` | `75` | Alert threshold (%). |
| `MAX_UPLOAD_MB` | `10` | Maximum upload size. |

`.env` is git-ignored. Never commit it.

---

## How the key features work

### Attendance: dynamic QR + geofencing

1. The teacher picks a subject and a radius and starts a session. The browser sends the teacher's GPS position, which becomes the geofence centre.
2. The teacher's screen shows a QR code that changes every 10 seconds. Each code is `session_id.window.HMAC` where `window = unix_time // 10` and the HMAC is keyed with a per-session secret plus `SECRET_KEY`.
3. The student scans the code in the web app (`html5-qrcode`) and the browser sends the token with the student's current GPS position.
4. The backend (`backend/attendance/services.py`) checks the signature, that the token is from the current or previous window (so a photo works for at most ~20 s), that the session is open, that the student belongs to the class, that they are within the radius (haversine distance), and that they aren't already marked present.
5. The teacher sees a live list (polled every 3 s), can mark anyone present or absent by hand, and closes the session. Everyone who didn't check in is recorded absent, and low-attendance alerts go out.

> **Phones need HTTPS.** Browsers only allow the camera and GPS on `https://` or `localhost`. To test from a phone on the same Wi-Fi:
> ```bash
> cd frontend
> HTTPS=1 npm run dev -- --host        # PowerShell: $env:HTTPS=1; npm run dev -- --host
> ```
> Open the printed `https://<your-ip>:5173` address on the phone and accept the self-signed certificate warning. In production, serve the site over HTTPS.

### AI features

| Feature | Where | How |
|---|---|---|
| At-risk prediction | `backend/ai/risk.py` | Random forest (scikit-learn) on attendance %, internal marks % and submission rate. Trained on synthetic data (`python manage.py train_risk_model`); test ROC-AUC ≈ 0.92. Gives low / medium / high per student and per subject. Refresh from the At-risk page or `python manage.py refresh_risk`. |
| Note summariser + quiz | `backend/ai/views.py`, `prompts.py` | Text is extracted from PDF/DOCX/TXT on upload; Claude writes a Markdown summary and multiple-choice questions (structured JSON output). Students see quizzes without the answers until they submit. |
| Study assistant | `backend/ai/retrieval.py` | Notes are split into overlapping chunks; each question is matched to the most relevant chunks with TF-IDF vectors and cosine similarity, and Claude answers from those excerpts with `[n]` citations. Students only search notes of their own subjects. |
| Smart alerts | `backend/notifications/services.py` | Low attendance (< 75%, once a week per subject), missed deadlines (once per assignment), high-risk predictions. Run daily with `python manage.py run_alerts` (cron or Windows Task Scheduler); low-attendance checks also run whenever a session closes. |
| Timetable generator | `backend/ai/timetable.py` | Google OR-Tools CP-SAT model. Hard constraints: exact hours per subject, no class/teacher/room double-booking, teacher unavailability, max 2 periods of a subject per day. Soft: spread subjects across the week, prefer earlier periods. HOD reviews, edits cells (clashes are highlighted) and publishes; teachers and students see their own view. |
| AI grading assistant | `backend/ai/views.py` | Claude compares the answer (typed text or extracted PDF/DOCX text) with the question and optional rubric and suggests marks and feedback. The suggestion is stored separately; the student sees nothing until the teacher sets a grade and releases it. |
| Question paper generator | `backend/ai/views.py`, `academics/pdf_export.py` | Teacher picks notes/units, total marks, how many MCQ/short/long questions and the difficulty mix; Claude returns a structured paper with an answer key; the teacher edits it and exports a PDF with or without the key (ReportLab). |

LLM errors (missing key, rate limits, outages, refusals, oversized input) become clear messages in the UI. Every AI output carries a disclaimer that it may be wrong.

---

## Project structure

```
backend/
  config/            settings, URLs, API error handler
  accounts/          custom User (role: HOD/TEACHER/STUDENT), profiles, JWT auth,
                     role permissions, scoping helpers, teacher/student CRUD
  academics/         batches, subjects, marks, notes, quizzes, assignments,
                     submissions, announcements, question papers, timetable,
                     dashboards, analytics, seed_demo command
  attendance/        sessions, records, QR token + geofence validation
  notifications/     notifications + smart alerts (run_alerts command)
  ai/                LLM wrapper, prompts, risk model, retrieval, timetable solver
frontend/
  src/api.js         Axios client with JWT refresh
  src/components/    layout, notification bell, timetable grid, UI kit
  src/pages/         pages for each role (hod/, teacher/, student/, shared)
```

### API outline

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/login/`, `POST /api/auth/refresh/`, `GET/PATCH /api/auth/me/`, `POST /api/auth/change-password/` |
| HOD | `/api/teachers/`, `/api/batches/`, `/api/subjects/`, `/api/rooms/`, `/api/teacher-unavailability/`, `/api/timetables/` (+ `publish/`, `clashes/`), `/api/timetable-entries/`, `GET /api/analytics/` |
| Teacher | `/api/students/`, `/api/attendance/sessions/` (+ `qr/`, `live/`, `manual/`, `close/`), `/api/assessments/` (+ `marks/`), `/api/notes/`, `/api/assignments/`, `/api/submissions/`, `/api/announcements/`, `/api/question-papers/` (+ `pdf/`) |
| Student | `GET /api/dashboard/`, `POST /api/attendance/check-in/`, `GET /api/attendance/my/`, `/api/notes/`, `/api/quizzes/` (+ `attempt/`), `POST /api/assignments/{id}/submit/`, `/api/notifications/`, `GET /api/my-timetable/` |
| AI | `GET /api/ai/status/`, `GET /api/ai/risk/`, `POST /api/ai/risk/refresh/`, `POST /api/ai/notes/{id}/summarise/`, `POST /api/ai/notes/{id}/quiz/`, `GET/POST/DELETE /api/ai/chat/`, `POST /api/ai/submissions/{id}/suggest-grade/`, `POST /api/ai/question-papers/generate/`, `POST /api/ai/timetable/generate/` |

---

## Privacy and security

- Every endpoint checks the user's role, and all queries go through `accounts/scoping.py`, so HODs only see their department, teachers only their classes and subjects, and students only their own data.
- Location is stored only on QR check-in records, to validate the geofence. Manual marks store no location.
- Uploads are checked for type (extension, plus a `%PDF-` signature check for PDFs) and size.
- Deactivating a teacher or student blocks login but keeps their records.
- Secrets live in `.env` (git-ignored).
- **Before production:** uploaded files under `/media/` are served by Django only when `DEBUG=true`, and anyone with a file's URL can open it. Serve media through your web server behind authentication (for example Nginx `X-Accel-Redirect`) or private object storage with signed URLs. Also set `DEBUG=false`, a strong `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, and HTTPS.

---

## Tests

```bash
cd backend
python manage.py test
```

49 tests cover role permissions and data scoping, upload validation, the attendance token/geofence/duplicate rules and the full session flow, the risk model, the timetable solver, and the LLM features (with the Claude API mocked, so tests run offline).

## Production build

```bash
cd frontend && npm run build      # outputs frontend/dist
```

Serve `frontend/dist` as static files and route `/api` to Django (Gunicorn/Uvicorn) behind the same domain.
