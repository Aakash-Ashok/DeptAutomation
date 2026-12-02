"""At-risk student prediction (scikit-learn).

Features per student and subject: attendance %, internal marks %, assignment
submission rate %. The model is trained on synthetic but realistic data (see
`generate_synthetic_data`) because a new department has no history yet; once
real outcomes exist, replace the training set with past results.
"""
from pathlib import Path

import joblib
import numpy as np
from django.conf import settings
from django.db import transaction

FEATURES = ["attendance_pct", "marks_pct", "submission_rate"]
# Values used when a feature has no data yet (no evidence of risk).
NEUTRAL = {"attendance_pct": 85.0, "marks_pct": 60.0, "submission_rate": 100.0}
LEVELS = [(0.35, "LOW"), (0.65, "MEDIUM"), (1.01, "HIGH")]


def generate_synthetic_data(n=4000, seed=42):
    """Simulate students: attendance, marks and submissions are correlated, and failing
    becomes likely when they are low. Returns (X, y)."""
    rng = np.random.default_rng(seed)
    engagement = rng.beta(5, 2, n)  # hidden "effort" factor, most students engaged
    attendance = np.clip(engagement * 100 + rng.normal(0, 10, n), 15, 100)
    marks = np.clip(20 + 0.55 * attendance * engagement + rng.normal(0, 13, n), 0, 100)
    submission = np.clip(engagement * 110 + rng.normal(0, 15, n), 0, 100)
    logit = (
        -0.07 * (attendance - 70)
        - 0.11 * (marks - 42)
        - 0.03 * (submission - 65)
        + rng.normal(0, 0.8, n)
    )
    p_fail = 1 / (1 + np.exp(-logit))
    y = (rng.random(n) < p_fail).astype(int)
    X = np.column_stack([attendance, marks, submission])
    return X, y


def train(path=None, seed=42):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    X, y = generate_synthetic_data(seed=seed)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=seed, stratify=y)
    model = RandomForestClassifier(n_estimators=200, max_depth=6, min_samples_leaf=10, random_state=seed)
    model.fit(X_tr, y_tr)
    proba = model.predict_proba(X_te)[:, 1]
    metrics = {
        "accuracy": round(float(accuracy_score(y_te, proba >= 0.5)), 3),
        "roc_auc": round(float(roc_auc_score(y_te, proba)), 3),
        "fail_rate": round(float(y.mean()), 3),
        "n_samples": int(len(y)),
    }
    path = Path(path or settings.RISK_MODEL_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": FEATURES, "metrics": metrics}, path)
    return metrics


_cache = {}


def load_model():
    path = Path(settings.RISK_MODEL_PATH)
    if not path.exists():
        train(path)
    mtime = path.stat().st_mtime
    if _cache.get("mtime") != mtime:
        _cache.update(bundle=joblib.load(path), mtime=mtime)
    return _cache["bundle"]


def level_for(score):
    for limit, name in LEVELS:
        if score < limit:
            return name
    return "HIGH"


def predict_scores(rows):
    """rows: list of dicts with FEATURES (None allowed). Returns list of probabilities."""
    if not rows:
        return []
    model = load_model()["model"]
    X = np.array([[r.get(f) if r.get(f) is not None else NEUTRAL[f] for f in FEATURES] for r in rows], dtype=float)
    return model.predict_proba(X)[:, 1].tolist()


@transaction.atomic
def refresh_predictions(students):
    """Recompute per-subject and overall predictions for the given student users."""
    from academics import stats
    from academics.models import Subject

    from .models import RiskPrediction

    results = []
    for student in students.select_related("student_profile"):
        subjects = Subject.objects.filter(batch_id=student.student_profile.batch_id)
        rows = []
        for s in subjects:
            _, total, att = stats.subject_attendance(student, s)
            rows.append({
                "subject": s,
                "attendance_pct": att,
                "marks_pct": stats.subject_marks_pct(student, s),
                "submission_rate": stats.subject_submission_rate(student, s),
            })
        if not rows:
            continue

        def avg(key):
            vals = [r[key] for r in rows if r[key] is not None]
            return round(sum(vals) / len(vals), 1) if vals else None

        overall = {"subject": None, **{f: avg(f) for f in FEATURES}}
        all_rows = rows + [overall]
        scores = predict_scores(all_rows)
        for r, score in zip(all_rows, scores):
            pred, _ = RiskPrediction.objects.update_or_create(
                student=student, subject=r["subject"],
                defaults={
                    "risk_level": level_for(score), "score": round(score, 4),
                    "attendance_pct": r["attendance_pct"] if r["attendance_pct"] is not None else NEUTRAL["attendance_pct"],
                    "marks_pct": r["marks_pct"] if r["marks_pct"] is not None else NEUTRAL["marks_pct"],
                    "submission_rate": r["submission_rate"] if r["submission_rate"] is not None else NEUTRAL["submission_rate"],
                },
            )
            results.append(pred)
    return results
