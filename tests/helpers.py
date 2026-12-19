"""Shared synthetic test data. Everything here is made up: never put real user data or tokens in tests."""

from __future__ import annotations

import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"

TOKEN = "ogt_test_not_a_real_token"
URL = "https://opengym.example.com"

ALL_SCOPES = {"workouts": "view", "plans": "view", "bodyweight": "view", "measurements": "view", "notes": "off"}

ME = {
    "user": {"id": "u-test-1", "name": "Tester"},
    "token": {"id": "t-1", "name": "Home Assistant", "scopes": ALL_SCOPES, "exp": None},
}

STATE = {"unit": "kg", "weekStart": 1, "workouts": [{"id": "w1"}, {"id": "w2"}, {"id": "w3"}]}


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def full_state() -> dict:
    return json.loads(fixture_text("state.json"))


def library_records() -> list[dict]:
    return json.loads(fixture_text("library.json"))
