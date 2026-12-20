"""Effort, checked against openGym's lib/effort.ts rules by hand."""

from __future__ import annotations

from custom_components.opengym_to_ha.effort import effort_log, effort_summary, rir_of
from custom_components.opengym_to_ha.fatigue import DAY_MS

BENCH = {"id": "b1", "n": "bench press", "tg": "pectorals", "bp": "chest"}
RUN = {"id": "r1", "n": "run", "cat": "cardio", "bp": "cardio"}
T0 = 1_797_000_000_000  # an arbitrary moment; week grouping goes by the "d" dates below


def _w(t: float, d: str, sets: list[dict], ex: str = "b1") -> dict:
    return {"start": t, "d": d, "entries": [{"id": ex, "sets": sets}]}


def test_rir_of() -> None:
    assert rir_of({"rir": 2}) == 2
    assert rir_of({"rpe": 8.5}) == 1.5
    assert rir_of({"failure": True}) == 0
    assert rir_of({"w": 50, "r": 5}) is None


def test_rated_period_reads_ratings_only() -> None:
    sets = [{"w": 60, "r": 8, "rpe": rpe, "done": True} for rpe in (10, 9, 8, 7, 6, 9)]
    sets += [{"w": 20, "r": 10, "rpe": 5, "done": True, "warmup": True}]  # warmup: ignored
    log = effort_log([_w(T0, "2026-12-13", sets), _w(T0 + DAY_MS, "2026-12-14", [{"min": 30, "done": True}], "r1")], {"b1": BENCH, "r1": RUN})
    assert [r["done"] for r in log] == [6]  # cardio takes no rating
    p = effort_summary(log, T0 + DAY_MS)["30d"]
    assert p["estimated"] is False and p["rated"] == 6 and p["sets"] == 6
    assert p["average_rpe"] == 8.2  # (10+9+8+7+6+9)/6 = 8.17
    assert p["hard_pct"] == 83  # RPE 7 or harder: 5 of 6
    assert {k: v["sets"] for k, v in p["histogram"].items()} == {"10": 1, "9": 2, "8": 1, "7": 1, "6": 1}


def test_unrated_history_is_estimated_from_the_best_set() -> None:
    # 100 kg x 5 sets the anchor: e1RM = 100 * (1 + 5/30). 80 kg x 5 then has 30*(116.7/80-1)-5 = 8.75 RIR, capped 10.
    workouts = [
        _w(T0, "2026-12-13", [{"w": 100, "r": 5, "done": True}] * 3),
        _w(T0 + 2 * DAY_MS, "2026-12-15", [{"w": 80, "r": 5, "done": True}] * 3),
    ]
    log = effort_log(workouts, {"b1": BENCH})
    p = effort_summary(log, T0 + 3 * DAY_MS)["90d"]
    assert p["estimated"] is True and p["estimated_sets"] == 6 and p["rated"] == 0
    assert p["histogram"]["10"]["sets"] == 3  # the anchor's own sets are all-out
    assert p["histogram"]["6"]["sets"] == 3
    # Two weeks (Monday start): Sunday the 13th, then Monday the 14th onwards.
    assert [w["week"] for w in p["weeks"]] == ["2026-12-07", "2026-12-14"]
    assert effort_summary(log, T0 + 3 * DAY_MS, 0)["90d"]["weeks"][0]["week"] == "2026-12-13"


def test_too_few_sets_has_no_average() -> None:
    log = effort_log([_w(T0, "2026-12-13", [{"w": 60, "r": 8, "rpe": 9, "done": True}] * 2)], {"b1": BENCH})
    p = effort_summary(log, T0)["all"]
    assert p["average_rpe"] is None and p["hard_pct"] is None and p["sets"] == 2
    assert p["weeks"] == [{"week": "2026-12-07", "rpe": 9.0, "sets": 2}]
