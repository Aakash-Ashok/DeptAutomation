"""Clash-free weekly timetable generation with Google OR-Tools CP-SAT.

Hard constraints:
  * each subject gets exactly `hours_per_week` periods
  * a batch, a teacher or a room is used at most once per (day, period)
  * teachers are never scheduled in their unavailable slots
  * a subject has at most 2 periods per day
Soft goal: spread each subject across the week (penalise 2-per-day) and prefer
earlier periods.
"""
from collections import defaultdict


class TimetableError(Exception):
    pass


def _diagnose(subjects, unavailable, days, periods):
    slots = days * periods
    problems = []
    by_batch, by_teacher = defaultdict(int), defaultdict(int)
    for s in subjects:
        by_batch[s["batch"]] += s["hours"]
        if s["teacher"]:
            by_teacher[s["teacher"]] += s["hours"]
    for b, h in by_batch.items():
        if h > slots:
            problems.append(f"Batch {b} needs {h} periods but the week only has {slots}.")
    for t, h in by_teacher.items():
        free = slots - len(unavailable.get(t, ()))
        if h > free:
            problems.append(f"Teacher {t} needs {h} periods but is only available for {free}.")
    for s in subjects:
        if s["hours"] > 2 * days:
            problems.append(f"{s['code']} needs {s['hours']} periods; at most {2 * days} fit with 2 per day.")
    return problems


def solve(subjects, rooms, unavailable, days=5, periods=6, time_limit=20):
    """
    subjects: list of {"id", "code", "batch", "teacher", "hours"} (batch/teacher are ids or labels)
    rooms: list of room ids (may be empty: then rooms are not assigned)
    unavailable: {teacher: {(day, period), ...}}
    Returns list of {"subject", "day", "period", "room"}.
    """
    subjects = [s for s in subjects if s["hours"] > 0]
    problems = _diagnose(subjects, unavailable, days, periods)
    if problems:
        raise TimetableError(" ".join(problems))
    if not subjects:
        return []
    if rooms and len(rooms) * days * periods < sum(s["hours"] for s in subjects):
        raise TimetableError("Not enough rooms for the total number of periods.")

    try:
        from ortools.sat.python import cp_model
    except ImportError:  # pragma: no cover - fallback when OR-Tools is not installed
        return _greedy(subjects, rooms, unavailable, days, periods)

    m = cp_model.CpModel()
    D, P = range(days), range(periods)
    x = {(s["id"], d, p): m.NewBoolVar(f"x{s['id']}_{d}_{p}") for s in subjects for d in D for p in P}
    y = {}
    if rooms:
        y = {(s["id"], d, p, r): m.NewBoolVar(f"y{s['id']}_{d}_{p}_{r}") for s in subjects for d in D for p in P for r in rooms}

    by_batch, by_teacher = defaultdict(list), defaultdict(list)
    for s in subjects:
        by_batch[s["batch"]].append(s)
        if s["teacher"]:
            by_teacher[s["teacher"]].append(s)
        m.Add(sum(x[s["id"], d, p] for d in D for p in P) == s["hours"])
        for d in D:
            m.Add(sum(x[s["id"], d, p] for p in P) <= 2)
        if s["teacher"] in unavailable:
            for d, p in unavailable[s["teacher"]]:
                if d < days and p < periods:
                    m.Add(x[s["id"], d, p] == 0)
        if rooms:
            for d in D:
                for p in P:
                    m.Add(sum(y[s["id"], d, p, r] for r in rooms) == x[s["id"], d, p])

    for group in list(by_batch.values()) + list(by_teacher.values()):
        for d in D:
            for p in P:
                m.Add(sum(x[s["id"], d, p] for s in group) <= 1)
    if rooms:
        for r in rooms:
            for d in D:
                for p in P:
                    m.Add(sum(y[s["id"], d, p, r] for s in subjects) <= 1)

    penalties = []
    for s in subjects:
        for d in D:
            double = m.NewBoolVar(f"dbl{s['id']}_{d}")
            m.Add(sum(x[s["id"], d, p] for p in P) <= 1 + double)
            penalties.append(10 * double)
    late = [p * x[s["id"], d, p] for s in subjects for d in D for p in P]
    m.Minimize(sum(penalties) + sum(late))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = 8
    status = solver.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise TimetableError("No clash-free timetable exists with these constraints. Reduce hours or free up teacher slots.")

    out = []
    for s in subjects:
        for d in D:
            for p in P:
                if solver.Value(x[s["id"], d, p]):
                    room = next((r for r in rooms if solver.Value(y[s["id"], d, p, r])), None) if rooms else None
                    out.append({"subject": s["id"], "day": d, "period": p, "room": room})
    return out


def _greedy(subjects, rooms, unavailable, days, periods):
    busy = set()
    out = []
    for s in sorted(subjects, key=lambda s: -s["hours"]):
        placed, per_day = 0, defaultdict(int)
        for rnd in range(2):
            for p in range(periods):
                for d in range(days):
                    if placed == s["hours"] or per_day[d] > rnd:
                        continue
                    if (d, p) in unavailable.get(s["teacher"], ()):
                        continue
                    if ("b", s["batch"], d, p) in busy or ("t", s["teacher"], d, p) in busy:
                        continue
                    room = next((r for r in rooms if ("r", r, d, p) not in busy), None) if rooms else None
                    if rooms and room is None:
                        continue
                    busy.update({("b", s["batch"], d, p), ("t", s["teacher"], d, p), ("r", room, d, p)})
                    per_day[d] += 1
                    placed += 1
                    out.append({"subject": s["id"], "day": d, "period": p, "room": room})
        if placed < s["hours"]:
            raise TimetableError(f"Could not place all periods for {s['code']}.")
    return out
