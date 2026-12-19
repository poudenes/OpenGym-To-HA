"""Normalisation of openGym's state into the internal (Hevy-shaped) model."""

from __future__ import annotations

from datetime import date
import json

import pytest

from custom_components.opengym_to_ha.const import HEVY_MUSCLE_GROUPS, OPENGYM_BODY_PART_MAP, OPENGYM_MUSCLE_MAP
from custom_components.opengym_to_ha.processing import (
    exercise_type,
    map_body_part,
    map_muscle,
    ms_to_iso,
    muscles_for,
    normalize_sets,
    normalize_state,
    plan_next,
    profile,
    set_type,
    title_case,
)

from .helpers import FIXTURES

ALLOWED_GROUPS = set(HEVY_MUSCLE_GROUPS) | {"cardio", "other"}


@pytest.fixture
def state() -> dict:
    return json.loads((FIXTURES / "state.json").read_text(encoding="utf-8"))


@pytest.fixture
def library() -> list[dict]:
    return json.loads((FIXTURES / "library.json").read_text(encoding="utf-8"))


@pytest.fixture
def model(state, library) -> dict:
    return normalize_state(state, library)


# ---------------------------------------------------------------- muscles


def test_muscle_tables_only_use_known_groups() -> None:
    assert set(OPENGYM_MUSCLE_MAP.values()) <= ALLOWED_GROUPS
    assert set(OPENGYM_BODY_PART_MAP.values()) <= ALLOWED_GROUPS
    assert set(OPENGYM_MUSCLE_MAP.values()) >= set(HEVY_MUSCLE_GROUPS)  # every card region reachable


@pytest.mark.parametrize(
    ("name", "group"),
    [
        ("pectorals", "chest"),
        ("Upper Chest", "chest"),
        ("quads", "quadriceps"),
        ("soleus", "calves"),
        ("obliques", "abdominals"),
        ("rear delts", "shoulders"),
        ("rhomboids", "upper_back"),
        ("latissimus dorsi", "lats"),
        ("spine", "lower_back"),
        ("levator scapulae", "traps"),
        ("brachialis", "biceps"),
        ("wrists", "forearms"),
        ("groin", "adductors"),
        ("sternocleidomastoid", "neck"),
        ("cardiovascular system", "cardio"),
        ("serratus anterior", "other"),
        ("something new", "other"),
    ],
)
def test_map_muscle(name: str, group: str) -> None:
    assert map_muscle(name) == group


def test_map_muscle_empty() -> None:
    assert map_muscle(None) is None
    assert map_muscle("  ") is None


@pytest.mark.parametrize(
    ("bp", "group"),
    [("chest", "chest"), ("back", "upper_back"), ("upper arms", "biceps"), ("lower legs", "calves"), ("waist", "abdominals"), ("full body", "other"), ("tail", "other"), (None, "other")],
)
def test_map_body_part(bp, group: str) -> None:
    assert map_body_part(bp) == group


def test_secondaries_are_deduplicated() -> None:
    # glutes primary + "glutes" secondary → not counted twice; lats + latissimus dorsi → once
    assert muscles_for({"tg": "glutes", "sm": ["hamstrings", "lower back", "glutes"]}) == ("glutes", ["hamstrings", "lower_back"])
    assert muscles_for({"tg": "lats", "sm": ["biceps", "wrists", "latissimus dorsi"]}) == ("lats", ["biceps", "forearms"])
    assert muscles_for({"tg": "pectorals", "sm": ["upper chest", "triceps"]}) == ("chest", ["triceps"])


@pytest.mark.parametrize(
    ("record", "timed", "expected"),
    [
        ({"cat": "cardio", "eq": "stationary bike"}, False, "distance_duration"),
        ({"cat": "isometric", "eq": "body weight"}, True, "duration"),
        ({"cat": "calisthenics", "eq": "body weight"}, False, "bodyweight_reps"),
        ({"cat": "strength", "eq": "barbell"}, False, "weight_reps"),
        ({"cat": "plyometrics", "eq": "body weight", "tg": "cardiovascular system"}, False, "bodyweight_reps"),
    ],
)
def test_exercise_type(record, timed, expected) -> None:
    assert exercise_type(record, timed) == expected


# ---------------------------------------------------------------- sets


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"phase": "warmup"}, "warmup"),
        ({"warmup": True, "failure": True}, "warmup"),
        ({"failure": True}, "failure"),
        ({"drops": [{"w": 8, "r": 6}]}, "dropset"),
        ({"drops": []}, "normal"),
        ({}, "normal"),
    ],
)
def test_set_type(raw, expected) -> None:
    assert set_type(raw) == expected


def test_normalize_sets_rules() -> None:
    sets = normalize_sets(
        [
            {"w": 40, "r": 10, "done": True, "phase": "warmup"},
            {"w": 60, "r": 8, "done": True, "rir": 2},
            {"w": 60, "r": 8, "done": False},
            {"w": 60, "r": 8},  # no done flag → not completed
            {"w": 10, "r": 10, "done": True, "drops": [{"w": 8, "r": 6}]},
            {"min": 20, "km": 3.5, "done": True},
            {"min": 15, "speed": 10, "done": True},
            {"sec": 45, "done": True},
        ]
    )
    assert [s["type"] for s in sets] == ["warmup", "normal", "dropset", "dropset", "normal", "normal", "normal"]
    assert sets[1] == {"type": "normal", "weight_kg": 60.0, "reps": 8, "distance_meters": None, "duration_seconds": None, "rpe": 8.0}
    assert sets[3]["weight_kg"] == 8 and sets[3]["reps"] == 6
    assert sets[4]["distance_meters"] == 3500 and sets[4]["duration_seconds"] == 1200
    assert sets[5]["distance_meters"] == 2500 and sets[5]["duration_seconds"] == 900
    assert sets[6]["duration_seconds"] == 45 and sets[6]["weight_kg"] is None


def test_units_lb_and_mph() -> None:
    (lb,) = normalize_sets([{"w": 100, "r": 5, "done": True}], weights_in_lb=True)
    assert lb["weight_kg"] == pytest.approx(45.359, abs=0.001)
    (mph,) = normalize_sets([{"min": 60, "speed": 5, "done": True}], speed_in_mph=True)
    assert mph["distance_meters"] == pytest.approx(8046.7, abs=1)


def test_ms_to_iso() -> None:
    assert ms_to_iso(1796112000000.5) == "2026-12-01T08:00:00.000500+00:00"
    assert ms_to_iso(None) is None
    assert ms_to_iso("x") is None


# ---------------------------------------------------------------- state


def test_workouts_newest_first_and_broken_skipped(model) -> None:
    assert [w["id"] for w in model["workouts"]] == ["w-3", "w-2", "w-1"]


def test_workout_shape(model) -> None:
    push = model["workouts"][-1]
    assert push["title"] == "Push day"
    assert push["description"] == "Felt strong"
    assert push["routine_id"] == "r-push"
    assert push["start_time"].startswith("2026-12-01T08:00:00")
    assert push["end_time"].startswith("2026-12-01T09:00:00")
    assert push["volume_kg"] == 2152
    assert push["pr_template_ids"] == ["0025"]
    assert push["heart_rate"] == {"avg": 118, "max": 162}
    assert push["date"] == "2026-12-01" and push["timezone"] == "Europe/Amsterdam"
    bench, raise_, plank = push["exercises"]
    assert bench["title"] == "Bench press"  # exShownName wins over the library name
    assert bench["notes"] == "Pause reps"
    assert [s["type"] for s in bench["sets"]] == ["warmup", "normal", "normal", "failure"]
    assert bench["sets"][2]["rpe"] == 9  # rir 1
    assert bench["superset_id"] is None
    assert raise_["superset_id"] == plank["superset_id"] == "r-push:a"


def test_names_from_aliases_custom_and_library(model) -> None:
    pull = model["workouts"][1]
    titles = [e["title"] for e in pull["exercises"]]
    assert titles == ["Barbell Deadlift", "Chin-up bar pull-up", "Sled push", "9999"]


def test_cardio_workout_without_routine(model) -> None:
    cardio = model["workouts"][0]
    assert cardio["routine_id"] is None
    assert len(cardio["exercises"]) == 1  # the deadlift had no completed sets
    assert [s["distance_meters"] for s in cardio["exercises"][0]["sets"]] == [3500, 2500]


def test_templates(model) -> None:
    t = model["templates"]
    assert set(t) == {"0025", "0032", "0294", "0464", "0652", "1161", "cx-sled", "9999"}
    assert t["0025"] == {
        "title": "Bench press",
        "muscle_group": "chest",
        "secondary_muscle_groups": ["shoulders", "triceps"],
        "equipment": "barbell",
        "type": "weight_reps",
        "is_custom": False,
    }
    assert t["0464"]["type"] == "duration"
    assert t["0652"]["type"] == "bodyweight_reps"
    assert t["1161"]["type"] == "distance_duration" and t["1161"]["muscle_group"] == "cardio"
    assert t["0294"]["secondary_muscle_groups"] == ["traps", "other"]
    assert t["cx-sled"] == {
        "title": "Sled push",
        "muscle_group": "quadriceps",
        "secondary_muscle_groups": [],
        "equipment": None,
        "type": "weight_reps",
        "is_custom": True,
    }
    assert t["9999"]["muscle_group"] == "other"
    assert model["unknown_exercise_ids"] == ["9999"]


def test_routines(model) -> None:
    push, pull, old = model["routines"]
    assert push == {
        "id": "r-push",
        "title": "Push day",
        "emoji": "💪",
        "folder_id": None,
        "archived": False,
        "exercises": ["Bench press", "Dumbbell Lateral Raise", "Front Plank"],
    }
    assert pull["exercises"][-1] == "Sled push"
    assert old["archived"] is True


def test_body(model) -> None:
    newest, oldest = model["body"]
    assert newest == {"date": "2026-12-03", "body_weight": 80.1, "body_fat": 18.2, "wrist_left": 17}
    assert oldest == {
        "date": "2026-12-01",
        "body_weight": 80.9,  # the last weigh-in of the day
        "body_fat": 18.5,
        "waist": 84,
        "blood_pressure_systolic": 121,
        "blood_pressure_diastolic": 79,
        "resting_pulse": 58,
    }


def test_profile(state) -> None:
    assert profile(state) == {
        "unit": "kg",
        "first_day": "monday",
        "body": "female",
        "lang": "en",
        "measure_unit": "cm",
        "schedule_mode": "rotation",
    }
    assert profile({"weekStart": 0, "unit": "stone"})["first_day"] == "sunday"


def test_empty_state() -> None:
    model = normalize_state({}, [])
    assert model["workouts"] == [] and model["templates"] == {} and model["body"] == []


# ---------------------------------------------------------------- schedule

ROUTINES = {"r-push": {}, "r-pull": {}, "r-legs": {}}
MONDAY = date(2026, 12, 7)


def test_plan_order_dayplan_first() -> None:
    state = {
        "dayPlan": {"2026-12-07": "r-legs"},
        "queue": {"ids": ["r-pull"]},
        "rotation": {"sequence": ["r-push"], "at": 0},
        "week": {"1": "r-push"},
    }
    assert plan_next(state, ROUTINES, MONDAY, None)["source"] == "dayPlan"
    assert plan_next(state, ROUTINES, MONDAY, None)["routine_id"] == "r-legs"


def test_plan_order_queue_rotation_week_fallback() -> None:
    state = {"queue": {"ids": ["r-pull", "r-push"]}, "rotation": {"sequence": ["r-push", "r-legs"], "at": 1}, "week": {"1": "r-push"}}
    result = plan_next(state, ROUTINES, MONDAY, None)
    assert (result["routine_id"], result["source"], result["days_until_next_workout"]) == ("r-pull", "queue", 0)

    state["queue"] = {"ids": []}
    result = plan_next(state, ROUTINES, MONDAY, None)
    assert (result["routine_id"], result["source"]) == ("r-legs", "rotation")
    assert (result["rotation_position"], result["rotation_total"]) == (2, 2)

    del state["rotation"]
    result = plan_next(state, ROUTINES, MONDAY, None)  # JS weekday 1 = Monday
    assert (result["routine_id"], result["source"]) == ("r-push", "week")

    result = plan_next({}, ROUTINES, MONDAY, "r-push")
    assert (result["routine_id"], result["source"]) == ("r-pull", "fallback")
    assert plan_next({}, ROUTINES, MONDAY, "r-legs")["routine_id"] == "r-push"  # wraps around
    assert plan_next({}, ROUTINES, MONDAY, "deleted")["routine_id"] == "r-push"
    assert plan_next({}, {}, MONDAY, None)["routine_id"] is None


def test_plan_rest_day_in_rotation() -> None:
    state = {"rotation": {"sequence": ["r-push", "rest", "rest", "r-pull"], "at": 1}}
    result = plan_next(state, ROUTINES, MONDAY, None)
    assert result["is_rest_day"] is True
    assert (result["routine_id"], result["days_until_next_workout"]) == ("r-pull", 2)


def test_plan_rest_day_in_week_and_dayplan() -> None:
    state = {"week": {"1": "rest", "3": "r-legs"}}  # Monday rest, Wednesday legs
    result = plan_next(state, ROUTINES, MONDAY, None)
    assert result["is_rest_day"] is True
    assert (result["routine_id"], result["days_until_next_workout"]) == ("r-legs", 2)

    state = {"dayPlan": {"2026-12-07": "rest", "2026-12-08": "r-pull"}}
    result = plan_next(state, ROUTINES, MONDAY, None)
    assert (result["source"], result["routine_id"], result["days_until_next_workout"]) == ("dayPlan", "r-pull", 1)


def test_plan_only_rest() -> None:
    result = plan_next({"rotation": {"sequence": ["rest"], "at": 0}}, ROUTINES, MONDAY, None)
    assert result["is_rest_day"] is True and result["routine_id"] is None


def test_title_case() -> None:
    assert title_case("barbell bench press") == "Barbell Bench Press"
    assert title_case("EZ bar curl") == "EZ Bar Curl"


def test_profile_week_start_sunday() -> None:
    from custom_components.opengym_to_ha.processing import profile

    assert profile({"weekStart": 0, "body": "male"})["first_day"] == "sunday"
    assert profile({"weekStart": 1})["first_day"] == "monday"
    assert profile({})["body"] == "male"


def test_routine_icon_name_is_not_an_emoji() -> None:
    from custom_components.opengym_to_ha.processing import _emoji

    assert _emoji("💪") == "💪"
    assert _emoji("figureStrength") is None
    assert _emoji(None) is None


def test_queue_skips_routines_done_since_it_started() -> None:
    """openGym moves on to the next queue entry once a routine of the queue was trained (seen on a real server)."""
    from custom_components.opengym_to_ha.processing import plan_next, queue_done

    state = {
        "queue": {"ids": ["up", "low"], "startsOn": "2026-12-19", "since": 1797684768939, "rotationId": "rot"},
        "rotation": {"id": "rot", "at": 0, "sequence": ["up", "low", "rest"]},
        "scheduleMode": "rotation",
        "routines": [{"id": "up", "name": "Upper body"}, {"id": "low", "name": "Lower body"}],
        "workouts": [
            {"d": "2026-12-19", "start": 1797651272242, "routineIds": ["up"], "name": "Upper body"},
            {"d": "2026-12-18", "start": 1797563498000, "routineId": None, "name": "Lower body"},
        ],
    }
    assert queue_done(state) == ["up"]
    routines = {"up": {"id": "up"}, "low": {"id": "low"}}
    plan = plan_next({**state, "queue_done": queue_done(state)}, routines, date(2026, 12, 19), "up")
    assert plan["routine_id"] == "low"
    assert plan["source"] == "queue"

    # A strict queue only counts workouts started after it was set.
    strict = {**state, "queue": {**state["queue"], "strict": True}}
    assert queue_done(strict) == []
    # "A + B" sessions count for both routines.
    combo = {**state, "workouts": [{"d": "2026-12-19", "routineIds": ["up", "low"], "name": "Upper body + Lower body"}]}
    assert queue_done(combo) == ["up", "low"]
