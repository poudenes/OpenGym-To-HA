"""Exercise-library parsing against a saved, shortened copy of openGym's bundle."""

from __future__ import annotations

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
    bench = records["0025"]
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


def test_parse_garbage() -> None:
    assert parse_exercise_bundle("") == []
    assert parse_exercise_bundle("console.log('no exercises here')") == []
