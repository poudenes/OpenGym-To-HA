"""Exercise-library parsing against a saved, shortened copy of openGym's bundle."""

from __future__ import annotations

from custom_components.opengym_to_ha.fatigue import exercise_weights
from custom_components.opengym_to_ha.library import bundle_name, find_exercise_bundle, parse_exercise_bundle

from .helpers import fixture_text


def test_find_bundle_with_base_path() -> None:
    path = find_exercise_bundle(fixture_text("index.html"))
    assert path == "/gym/assets/exercises-DdlAXlhd.js"
    assert bundle_name(path) == "exercises-DdlAXlhd.js"


def test_find_bundle_relative_and_missing() -> None:
    assert find_exercise_bundle('<script src="./assets/exercises-Ab_c-1.js">') == "./assets/exercises-Ab_c-1.js"
    assert find_exercise_bundle('<script src="assets/exercises-X.js">') == "assets/exercises-X.js"
    assert find_exercise_bundle("<html></html>") is None


def test_parse_bundle_keeps_metadata_only() -> None:
    records = {r["id"]: r for r in parse_exercise_bundle(fixture_text("exercises-bundle.js"))}
    assert set(records) == {"0032", "0025", "5965"}  # broken record skipped, duplicate merged
    bench = {k: v for k, v in records["0025"].items() if k not in ("primaries", "secondaries", "muscleWeights")}
    assert bench == {
        "id": "0025",
        "n": "barbell bench press",
        "tg": "pectorals",
        "mg": "front delts",
        "sm": ["front delts", "triceps"],
        "eq": "barbell",
        "bp": "chest",
        "cat": "strength",
    }
    assert "img" not in bench and "gif" not in bench
    assert records["0032"]["n"] == "duplicate id wins last"


def test_parse_bundle_merges_curated_muscles() -> None:
    """openGym merges a JS object literal over the records ({...record, ...override}); so do we."""
    records = {r["id"]: r for r in parse_exercise_bundle(fixture_text("exercises-bundle.js"))}
    deadlift = records["0032"]
    assert deadlift["bp"] == "full body"
    assert deadlift["primaries"] == ["gluteal", "hamstring", "lower-back"]
    assert deadlift["secondaries"] == ["quadriceps", "adductors", "calves", "abs", "obliques"]
    assert records["0025"]["muscleWeights"] == {"chest": 1, "front-delts": 0.4, "triceps": 0.4, "biceps": 0}
    assert records["0025"]["tg"] == "pectorals"  # fields not in the override stay
    assert "primaries" not in records["5965"]
    assert "1010" not in records  # an override without a record is ignored


def test_curated_muscles_match_opengym_weights() -> None:
    """openGym's own weights (sync-merge $) for the merged deadlift, checked in the browser."""
    records = {r["id"]: r for r in parse_exercise_bundle(fixture_text("exercises-bundle.js"))}
    weights = {k: v for k, v in exercise_weights(records["0032"]).items() if v}
    assert weights == {
        "gluteal": 1, "hamstring": 1, "lower-back": 1,
        "quadriceps": 0.4, "adductors": 0.4, "calves": 0.4, "abs": 0.4, "obliques": 0.4,
    }


def test_parse_garbage() -> None:
    assert parse_exercise_bundle("") == []
    assert parse_exercise_bundle("console.log('no exercises here')") == []
