"""Muscle fatigue, checked against openGym's formula by hand."""

from __future__ import annotations

import pytest

from custom_components.opengym_to_ha.fatigue import (
    DAY_MS,
    effort,
    exercise_weights,
    fatigue_by_group,
    last_trained,
    muscle_fatigue,
    muscle_sets,
    muscle_strength,
    planned_sets,
    set_log,
    status,
    strength_by_group,
    workout_stimuli,
)

BENCH = {"id": "b1", "n": "bench press", "tg": "pectorals", "sm": ["triceps", "delts"], "bp": "chest"}
T0 = 1_797_000_000_000


def _workout(t: float, sets: list[dict], ex: str = "b1") -> dict:
    return {"start": t, "d": "2026-12-01", "entries": [{"id": ex, "sets": sets}]}


def test_exercise_weights() -> None:
    assert exercise_weights(BENCH) == {"chest": 1.0, "triceps": 0.4, "front-delts": 0.4, "side-delts": 0.24, "rear-delts": 0.16}
    assert exercise_weights({"bp": "upper arms"}) == {"biceps": 0.5, "triceps": 0.5}
    assert exercise_weights(None) == {}


@pytest.mark.parametrize(("rir", "expected"), [(None, 1.0), (0, 1.0), (3, 1.0), (4.5, 0.65), (6, 0.3), (9, 0.3)])
def test_effort(rir, expected) -> None:
    assert effort(rir) == pytest.approx(expected)


def test_one_workout_decays_to_ready() -> None:
    sets = [{"w": 60, "r": 8, "rpe": 9, "done": True}] * 3
    events = workout_stimuli([_workout(T0, sets)], {"b1": BENCH})
    # 3 sets × chest 1 = 3; acute:chronic (3+4)/(3/4+4); stimulus = 3/8 × that.
    assert events[0]["s"]["chest"] == pytest.approx(3 / 8 * 7 / 4.75, abs=1e-4)

    now = muscle_fatigue(events, T0)
    assert now["chest"]["fatigue"] == pytest.approx(0.4245, abs=1e-3)
    assert now["chest"]["status"] == "recovering"
    assert now["chest"]["ready_in_hours"] == pytest.approx(28.3, abs=0.1)
    assert now["chest"]["recovering_in_hours"] is None
    assert now["quadriceps"] == {"fatigue": 0.0, "status": "ready", "ready_in_hours": None, "recovering_in_hours": None}

    later = muscle_fatigue(events, T0 + 30 * 3_600_000)  # one chest half-life
    assert later["chest"]["status"] == "ready"
    # Older than 30 days: gone.
    assert muscle_fatigue(events, T0 + 31 * DAY_MS)["chest"]["fatigue"] == 0.0


def test_unlogged_effort_is_estimated_from_e1rm_and_warmups_count_less() -> None:
    heavy = [{"w": 100, "r": 5, "done": True}]
    light = [{"w": 50, "r": 5, "done": True}]  # far from the 1RM: high RIR → 0.3
    warm = [{"w": 100, "r": 5, "done": True, "phase": "warmup"}]
    e_heavy = workout_stimuli([_workout(T0, heavy)], {"b1": BENCH})[0]["s"]["chest"]
    e_light = workout_stimuli([_workout(T0 - DAY_MS, heavy), _workout(T0, light)], {"b1": BENCH})[1]["s"]["chest"]
    e_warm = workout_stimuli([_workout(T0, warm)], {"b1": BENCH})[0]["s"]["chest"]
    assert e_heavy == pytest.approx(1 / 8 * 5 / 4.25, abs=1e-4)
    assert e_light < e_heavy / 2
    assert e_warm == pytest.approx(0.3 / 8 * 4.3 / 4.075, abs=1e-4)


def test_cardio_counts_minutes() -> None:
    bike = {"id": "c1", "tg": "quads", "cat": "cardio"}
    events = workout_stimuli([_workout(T0, [{"min": 60, "speed": 25, "done": True}], "c1")], {"c1": bike})
    assert events[0]["s"]["quadriceps"] == pytest.approx(2 / 8 * 6 / 4.5, abs=1e-4)


def test_status_thresholds_and_groups() -> None:
    assert [status(v) for v in (0.0, 0.249, 0.25, 0.5, 0.51)] == ["ready", "ready", "recovering", "recovering", "fatigued"]
    slugs = {
        "front-delts": {"fatigue": 0.6, "status": "fatigued"},
        "rear-delts": {"fatigue": 0.2, "status": "ready"},
        "gluteal": {"fatigue": 0.3, "status": "recovering"},
        "hip-flexors": {"fatigue": 0.9, "status": "fatigued"},
    }
    groups = fatigue_by_group(slugs)
    assert groups["shoulders"]["fatigue"] == 0.6
    assert groups["abductors"] == groups["glutes"]
    assert "hip-flexors" not in groups


def test_library_muscle_fields_win() -> None:
    """muscleWeights and primaries/secondaries from openGym's library take precedence (checked against openGym)."""
    pulldown = {
        "tg": "lats", "mg": "biceps", "sm": ["biceps", "rhomboids", "rear delts"],
        "primaries": ["lats"], "secondaries": ["biceps", "rear-delts", "forearm", "trapezius", "triceps"],
        "muscleWeights": {"lats": 1, "biceps": 0.4, "rear-delts": 0.4, "forearm": 0.4, "trapezius": 0.4, "triceps": 0},
    }  # fmt: skip
    assert exercise_weights(pulldown) == {"lats": 1, "biceps": 0.4, "rear-delts": 0.4, "forearm": 0.4, "trapezius": 0.4}
    deadlift = {
        "tg": "glutes", "mg": "hamstrings", "sm": ["hamstrings", "lower back"], "bp": "full body",
        "primaries": ["gluteal", "hamstring", "lower-back"], "secondaries": ["quadriceps", "adductors", "calves", "abs", "obliques"],
    }  # fmt: skip
    assert exercise_weights(deadlift) == {
        "gluteal": 1, "hamstring": 1, "lower-back": 1, "quadriceps": 0.4, "adductors": 0.4, "calves": 0.4, "abs": 0.4, "obliques": 0.4,
    }  # fmt: skip


def test_last_trained_skips_warmups_and_open_sets() -> None:
    done = [{"w": 60, "r": 8, "done": True}]
    workouts = [
        _workout(T0, done),
        _workout(T0 + DAY_MS, [{"w": 20, "r": 10, "done": True, "warmup": True}]),  # warmup only
        _workout(T0 + 2 * DAY_MS, [{"w": 60, "r": 8, "done": False}]),  # nothing completed
    ]
    last = last_trained(workouts, {"b1": BENCH})
    assert last["chest"] == T0 and last["triceps"] == T0 and last["rear-delts"] == T0
    assert "quadriceps" not in last


def test_strength_detraining_curve() -> None:
    """openGym Tt: full for 14 days, then 0.5^((age-14d)/28d), never below 0.5."""
    last = {"chest": T0}
    assert muscle_strength(last, T0 + 14 * DAY_MS)["chest"] == {"strength": 1.0, "level": 4, "weeks_since": 2}
    assert muscle_strength(last, T0 + 28 * DAY_MS)["chest"]["strength"] == pytest.approx(0.5 ** 0.5, abs=1e-3)
    assert muscle_strength(last, T0 + 28 * DAY_MS)["chest"]["level"] == 1  # 0.707: between 0.625 and 0.75
    assert muscle_strength(last, T0 + 200 * DAY_MS)["chest"]["strength"] == 0.5
    assert muscle_strength(last, T0)["quadriceps"] == {"strength": 0.5, "level": 0, "weeks_since": None}


def test_strength_by_group_takes_best_slug() -> None:
    slugs = muscle_strength({"front-delts": T0, "rear-delts": T0 - 60 * DAY_MS, "gluteal": T0}, T0)
    groups = strength_by_group(slugs)
    assert groups["shoulders"]["strength"] == 1.0
    assert groups["abductors"] == groups["glutes"]


def test_set_log_counts_like_opengym() -> None:
    workout = {"start": T0, "d": "2026-12-16", "entries": [{"id": "b1", "sets": [
        {"w": 60, "r": 8, "done": True},
        {"w": 20, "r": 10, "done": True, "warmup": True},  # warmup: not counted
        {"w": 60, "r": 8, "done": False},  # not done
        {"sides": {"L": {"done": True}, "R": {"done": False}}},  # one side of two: half
        {"sec": 30, "side": "L", "done": True},  # timed, one side: half
    ]}]}
    log = set_log([workout], {"b1": BENCH})
    assert log["workouts"] == [{"t": T0, "d": "2026-12-16", "ex": [["b1", 2.0]]}]
    assert log["weights"]["b1"]["chest"] == 1.0 and log["weights"]["b1"]["triceps"] == 0.4


def test_muscle_sets_periods() -> None:
    from datetime import date

    # Wednesday 2026-12-16 is "today"; T0 is its timestamp for this test.
    done = [{"w": 60, "r": 8, "done": True}] * 3
    workouts = [
        {"start": T0, "d": "2026-12-16", "entries": [{"id": "b1", "sets": done}]},  # this week (Mon 14th)
        {"start": T0 - 3 * DAY_MS, "d": "2026-12-13", "entries": [{"id": "b1", "sets": done}]},  # Sunday: last week
        {"start": T0 - 60 * DAY_MS, "d": "2026-10-17", "entries": [{"id": "b1", "sets": done}]},
    ]
    log = set_log(workouts, {"b1": BENCH})
    sets = muscle_sets(log, T0, date(2026, 12, 16), 1, {"b1": "Bench press"})
    assert sets["week"]["sets"]["chest"] == 3 and sets["week"]["per_week"] is False
    assert sets["week"]["sets"]["triceps"] == 1.2  # secondary 0.4
    assert sets["week"]["sets"]["shoulders"] == 1.2  # front delts 0.4 (the most of the three heads)
    # With Sunday as first day, Sunday the 13th belongs to this week.
    assert muscle_sets(log, T0, date(2026, 12, 16), 0)["week"]["sets"]["chest"] == 6
    assert sets["30d"]["sets"]["chest"] == round(6 / (30 / 7), 1)
    assert sets["90d"]["sets"]["chest"] == round(9 / (90 / 7), 1)
    assert sets["all"]["sets"]["chest"] == round(9 / (60 / 7), 1)  # weeks since the first workout
    assert sets["week"]["exercises"]["chest"] == [{"exercise": "Bench press", "sets": 3.0, "role": "primary"}]
    assert sets["week"]["exercises"]["triceps"][0]["role"] == "secondary"
    assert sets["all"]["workouts"] == 3


ROUTINES = [
    {"id": "up", "name": "Upper", "ex": [{"id": "b1", "sets": 3}]},
    {"id": "lo", "name": "Lower", "ex": [{"id": "sq", "sets": 4}]},
]
SQUAT = {"id": "sq", "n": "squat", "tg": "quads", "sm": ["glutes"], "bp": "upper legs"}


def test_planned_sets_weekdays_plus_queue() -> None:
    state = {"routines": ROUTINES, "week": {"1": ["up"], "4": "lo"}, "queue": {"ids": ["lo", "lo", "zz"], "startsOn": "2026-12-14"}}
    plan = planned_sets(state, {"b1": BENCH, "sq": SQUAT}, {"b1": "Bench press"})
    # "lo" is in the queue, so its weekday drops out; the queue counts it once (repeat and unknown id dropped).
    assert plan["sets"]["chest"] == 3 and plan["sets"]["triceps"] == 1.2
    assert plan["sets"]["quadriceps"] == 4
    assert plan["total_sets"] == 7 and plan["sessions"] == 2
    assert plan["exercises"]["chest"] == [{"exercise": "Bench press", "sets": 3.0, "role": "primary"}]


def test_planned_sets_rotation_with_weekly_target() -> None:
    state = {
        "routines": ROUTINES,
        "rotation": {"id": "rot", "sequence": ["up", "rest", "lo"]},
        "queue": {"ids": ["up"], "since": 1, "rotationId": "rot"},
        "weekTarget": 3,
        "week": {"1": ["up"]},
    }
    plan = planned_sets(state, {"b1": BENCH, "sq": SQUAT})
    # 3 sessions a week spread over a loop of 2 routines: each 1.5 times.
    assert plan["sets"]["chest"] == 4.5 and plan["sets"]["quadriceps"] == 6
    assert plan["sessions"] == 3


def test_planned_sets_without_plan() -> None:
    assert planned_sets({}, {})["sets"] == {}
