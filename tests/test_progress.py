"""Exercise progress per workout, as openGym's Exercise progress card."""

from datetime import datetime, timezone

from custom_components.opengym_to_ha.processing import Units, _exercises, exercise_progress, key_lifts


def _w(day: str, sets: list[dict], title: str = "Bench press") -> tuple[dict, datetime]:
    dt = datetime.fromisoformat(f"{day}T10:00:00+00:00")
    rows = [{"type": "normal", "weight_kg": None, "reps": None, "distance_meters": None, "duration_seconds": None, "rpe": None, **s} for s in sets]
    return {"id": day, "title": "W", "start_time": dt.isoformat(), "date": day, "exercises": [{"title": title, "template_id": "b1", "sets": rows}]}, dt


def test_progress_top_set_e1rm_and_effort() -> None:
    parsed = [  # newest first, like compute()
        _w("2026-12-16", [{"weight_kg": 60, "reps": 5, "rpe": 9}, {"weight_kg": 60, "reps": 8, "rpe": 10}, {"type": "dropset", "weight_kg": 80, "reps": 3}]),
        _w("2026-12-09", [{"type": "warmup", "weight_kg": 100, "reps": 1}, {"weight_kg": 55, "reps": 10}, {"weight_kg": 50, "reps": 14}]),
    ]
    pts = exercise_progress(parsed, Units())["bench press"]
    assert [p["date"] for p in pts] == ["2026-12-09", "2026-12-16"]
    old, new = pts
    assert (old["w"], old["r"], old["rpe"], old["max_reps"], old["sets"]) == (55, 10, None, 14, 2)
    assert old["e1rm"] == round(55 * (1 + 10 / 30), 1)  # 14 reps is past the rep cap
    assert (new["w"], new["r"], new["rpe"]) == (60, 8, 9.5)  # tie on weight: more reps wins
    assert new["e1rm"] == 76.0


def test_progress_and_key_lifts_on_exercise_sensor() -> None:
    parsed = [_w("2026-12-16", [{"weight_kg": 60, "reps": 5}])]
    ex = _exercises(parsed, {}, Units(), ["x", "b1"])["bench press"]
    assert ex["key_lift"] == 2 and len(ex["progress"]) == 1
    assert _exercises(parsed, {}, Units(), [])["bench press"]["key_lift"] is None


def test_key_lifts_unique_and_capped() -> None:
    assert key_lifts({"keyLifts": ["a", "a", "", 3, "b", "c", "d", "e", "f", "g"]}) == ["a", "b", "c", "d", "e", "f"]
    assert key_lifts({}) == []
