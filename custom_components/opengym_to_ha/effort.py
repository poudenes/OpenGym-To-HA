"""Effort (how close to failure) the way openGym's Stats → Effort card computes it (lib/effort.ts).

No Home Assistant imports. Everything aggregates in RIR (reps in reserve); RPE = 10 - RIR.
A set without a logged rating gets an estimate from the 90-day best set (Epley inverse), the same
estimate fatigue uses. A period is read from its ratings alone once enough sets are rated.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from .fatigue import DAY_MS, E1RM_WINDOW_MS, _epley, _is_cardio, _is_warmup, _num, _start_ms

HARD_RIR = 3  # at or below: a hard set ("RPE 7 or harder")
MIN_RATED = 5  # fewer rated sets: no average
RATED_SHARE = 0.25  # share of rated sets for a period to be read from ratings alone
BUCKETS = 4  # RIR 0, 1, 2, 3 and a "4+" tail (RPE 10, 9, 8, 7, <=6)
REP_CAP = 12
EFFORT_PERIODS = {"30d": 30, "90d": 90, "1y": 365, "all": 0}


def rir_of(raw_set: Mapping[str, Any]) -> float | None:
    """Logged effort in RIR: rir, else 10 - rpe, else 0 for a set marked as taken to failure."""
    if (rir := _num(raw_set.get("rir"))) is not None:
        return rir
    if (rpe := _num(raw_set.get("rpe"))) is not None:
        return 10 - rpe
    if raw_set.get("failure") is True or raw_set.get("type") == "failure":
        return 0.0
    return None


def _scored(raw_set: Mapping[str, Any]) -> bool:
    """A real rating (a failure tick alone is not one, see openGym readsRatingsOnly)."""
    sides = raw_set.get("sides") if isinstance(raw_set.get("sides"), Mapping) else {}
    return any(
        isinstance(x, Mapping) and (x.get("rir") is not None or x.get("rpe") is not None)
        for x in (raw_set, sides.get("L"), sides.get("R"))
    )


def _empty() -> dict[str, Any]:
    return {"n": 0, "sum": 0.0, "hard": 0, "est": 0, "hist": [0] * (BUCKETS + 1)}


def _add(bucket: dict[str, Any], rir: float, estimated: bool) -> None:
    bucket["n"] += 1
    bucket["sum"] += rir
    bucket["hard"] += 1 if rir <= HARD_RIR else 0
    bucket["est"] += 1 if estimated else 0
    bucket["hist"][min(BUCKETS, max(0, int(rir // 1)))] += 1


def effort_log(
    raw_workouts: Iterable[Mapping[str, Any]],
    records: Mapping[str, Mapping[str, Any]],
    weights_in_lb: bool = False,
) -> list[dict[str, Any]]:
    """Per workout (oldest first): finished working sets, how many are rated, and two readings.

    ``logged``: the rated sets only. ``resolved``: rated sets plus estimates for the rest.
    Independent of the current time, so the coordinator stores it with the model.
    """
    dated = sorted(
        ((t, w) for w in raw_workouts if isinstance(w, Mapping) and (t := _start_ms(w)) is not None),
        key=lambda x: x[0],
    )
    to_kg = 0.45359237 if weights_in_lb else 1.0
    best: dict[str, list[tuple[float, float]]] = {}
    out: list[dict[str, Any]] = []
    for t, workout in dated:
        entries = [e for e in workout.get("entries") or [] if isinstance(e, Mapping)]
        # openGym sessionBests: the session's own best counts towards its anchor.
        for entry in entries:
            ex_id = str(entry.get("id") or "")
            for s in entry.get("sets") or []:
                if not isinstance(s, Mapping) or s.get("done") is not True:
                    continue
                w_kg, reps = (_num(s.get("w")) or 0) * to_kg, _num(s.get("r"))
                if w_kg > 0 and reps and reps >= 1:
                    effective = reps + (rir_of(s) or 0)
                    if 1 <= reps <= REP_CAP:
                        best.setdefault(ex_id, []).append((t, _epley(w_kg, effective)))
        row = {"t": t, "d": str(workout.get("d") or "")[:10], "done": 0, "scored": 0, "logged": _empty(), "resolved": _empty()}
        for entry in entries:
            ex_id = str(entry.get("id") or "")
            sets = [s for s in entry.get("sets") or [] if isinstance(s, Mapping)]
            if _is_cardio(entry, records.get(ex_id), sets):
                continue
            anchors = [e for ts, e in best.get(ex_id, []) if t - E1RM_WINDOW_MS < ts <= t]
            anchor = max(anchors) if anchors else None
            for s in sets:
                if s.get("done") is not True or _is_warmup(s):
                    continue
                row["done"] += 1
                row["scored"] += 1 if _scored(s) else 0
                logged = rir_of(s)
                if logged is not None:
                    _add(row["logged"], logged, False)
                    _add(row["resolved"], logged, False)
                    continue
                w_kg, reps = (_num(s.get("w")) or 0) * to_kg, _num(s.get("r"))
                if anchor and w_kg > 0 and reps and 1 <= reps <= REP_CAP:
                    _add(row["resolved"], min(10.0, max(0.0, 30 * (anchor / w_kg - 1) - reps)), True)
        if row["done"]:
            out.append(row)
    return out


def _week_start(day: date, first_weekday: int) -> date:
    offset = (day.weekday() + 1) % 7 if first_weekday == 0 else day.weekday()
    return day - timedelta(days=offset)


def _rpe(rir: float | None) -> float | None:
    return None if rir is None else round(10 - rir, 1)


def effort_summary(log: Iterable[Mapping[str, Any]], now_ms: float, first_weekday: int = 1) -> dict[str, Any]:
    """Per period (30d, 90d, 1y, all): average, share of hard sets, the RPE histogram and the weeks."""
    rows = list(log)
    result: dict[str, Any] = {}
    for key, days in EFFORT_PERIODS.items():
        picked = [r for r in rows if not days or r["t"] > now_ms - days * DAY_MS]
        done = sum(r["done"] for r in picked)
        scored = sum(r["scored"] for r in picked)
        ratings_only = scored >= MIN_RATED and scored >= done * RATED_SHARE
        reading = "logged" if ratings_only else "resolved"
        total = _empty()
        weeks: dict[date, dict[str, Any]] = {}
        for r in picked:
            b = r[reading]
            for k in ("n", "sum", "hard", "est"):
                total[k] += b[k]
            total["hist"] = [a + c for a, c in zip(total["hist"], b["hist"])]
            try:
                wk = _week_start(date.fromisoformat(r["d"]), first_weekday)
            except ValueError:
                continue
            week = weeks.setdefault(wk, {"sum": 0.0, "n": 0, "sets": 0})
            week["sum"] += b["sum"]
            week["n"] += b["n"]
            week["sets"] += r["done"]
        covered = total["n"]
        avg = total["sum"] / covered if covered >= MIN_RATED else None
        labels = ("10", "9", "8", "7", "6")  # RPE; "6" stands for 6 and below
        result[key] = {
            "average_rpe": _rpe(avg),
            "average_rir": None if avg is None else round(avg, 1),
            "hard_pct": round(100 * total["hard"] / covered) if covered >= MIN_RATED else None,
            "estimated": not ratings_only and total["est"] > 0,
            "rated": covered - total["est"],
            "estimated_sets": total["est"],
            "sets": done,
            "histogram": {
                label: {"sets": n, "pct": round(100 * n / covered) if covered else 0}
                for label, n in zip(labels, total["hist"])
            },
            "weeks": [
                {"week": wk.isoformat(), "rpe": _rpe(v["sum"] / v["n"]), "sets": v["sets"]}
                for wk, v in sorted(weeks.items())
                if v["n"] >= 2
            ],
        }
    return result
