"""End-to-end inside Home Assistant: setup, entities, revision polling, event, button, actions, diagnostics."""

from __future__ import annotations

import copy

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.opengym_to_ha.api import OpenGymApiError
from custom_components.opengym_to_ha.const import (
    CONF_SCAN_INTERVAL,
    CONF_STATISTICS,
    CONF_TOKEN,
    CONF_UNIT_SYSTEM,
    CONF_URL,
    CONF_VERIFY_SSL,
    DOMAIN,
    EVENT_WORKOUT_ADDED,
)
from custom_components.opengym_to_ha.diagnostics import async_get_config_entry_diagnostics

from ..helpers import TOKEN, URL, full_state

OPTIONS = {CONF_UNIT_SYSTEM: "metric", CONF_SCAN_INTERVAL: 5, CONF_STATISTICS: False}


async def _setup(hass: HomeAssistant, options: dict | None = None, unique_id: str = "opengym.example.com:u-test-1") -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True},
        options=options or OPTIONS,
        unique_id=unique_id,
        title="openGym (Tester)",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, entity_id: str):
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} missing; have {sorted(hass.states.async_entity_ids())}"
    return state


async def test_entities_from_full_state(hass: HomeAssistant, mock_full_api) -> None:
    entry = await _setup(hass)

    assert _state(hass, "sensor.opengym_workout_count").state == "3"
    summary = _state(hass, "sensor.opengym_last_workout_summary")
    assert summary.state == "Cardio"
    assert summary.attributes["opengym_entry"] == entry.entry_id

    nxt = _state(hass, "sensor.opengym_next_workout")
    assert nxt.state == "Pull day"
    assert nxt.attributes["source"] == "rotation"
    assert nxt.attributes["rotation_position"] == 2 and nxt.attributes["rotation_total"] == 3
    assert nxt.attributes["exercises_preview"] == ["Barbell Deadlift", "Chin-up bar pull-up", "Sled push"]
    assert _state(hass, "sensor.opengym_days_until_next_workout").state == "0"

    bench = _state(hass, "sensor.opengym_bench_press")
    assert bench.attributes["personal_record_weight"] == 60
    assert bench.attributes["progress"][-1]["w"] == 60 and "e1rm" in bench.attributes["progress"][-1]
    assert bench.attributes["muscle_group"] == "chest"
    assert bench.attributes["pr_dates"] == ["2026-12-01T08:00:00.000500+00:00"]
    assert bench.attributes["opengym_entry"] == entry.entry_id

    assert float(_state(hass, "sensor.opengym_body_weight").state) == pytest.approx(80.1)
    assert float(_state(hass, "sensor.opengym_body_fat").state) == pytest.approx(18.2)
    assert _state(hass, "sensor.opengym_blood_pressure_systolic").attributes["unit_of_measurement"] == "mmHg"
    assert _state(hass, "sensor.opengym_resting_pulse").state == "58.0"

    muscles = _state(hass, "sensor.opengym_muscle_group_summary")
    assert "cardio" in muscles.state
    assert "muscle_load" in muscles.attributes

    assert _state(hass, "binary_sensor.opengym_worked_out_this_week").state in ("on", "off")
    assert _state(hass, "calendar.opengym_workouts") is not None
    assert _state(hass, "button.opengym_resync_history") is not None
    sync = _state(hass, "sensor.opengym_last_sync")
    assert sync.attributes["revision"] == 7
    assert sync.attributes["unknown_exercise_ids"] == ["9999"]


async def test_heart_rate_sensor(hass: HomeAssistant, mock_full_api) -> None:
    state = full_state()
    state["workouts"] = [w for w in state["workouts"] if w["id"] == "w-1"]
    mock_full_api["get_data"].return_value = {"state": state, "rev": 1, "wid": "x"}
    await _setup(hass)
    hr = _state(hass, "sensor.opengym_last_workout_heart_rate")
    assert hr.state == "118.0"
    assert hr.attributes["max"] == 162


async def test_card_defaults_from_profile(hass: HomeAssistant, mock_full_api) -> None:
    """The cards follow openGym's week start and body type unless the card config says otherwise."""
    await _setup(hass)
    assert _state(hass, "sensor.opengym_last_workout_date").attributes["first_day"] == "monday"
    assert _state(hass, "sensor.opengym_muscle_group_summary").attributes["body"] == "female"
    fatigue = _state(hass, "sensor.opengym_muscle_group_summary").attributes["muscle_fatigue"]
    assert set(fatigue["chest"]) == {"fatigue", "status", "ready_in_hours", "recovering_in_hours"}
    strength = _state(hass, "sensor.opengym_muscle_group_summary").attributes["muscle_strength"]
    assert set(strength["chest"]) == {"strength", "level", "weeks_since"}
    sets = _state(hass, "sensor.opengym_muscle_group_summary").attributes["muscle_sets"]
    assert set(sets) == {"week", "30d", "90d", "all"}
    assert set(sets["all"]) == {"sets", "per_week", "total_sets", "workouts", "exercises"}
    planned = _state(hass, "sensor.opengym_muscle_group_summary").attributes["muscle_planned"]
    effort = _state(hass, "sensor.opengym_effort")
    assert set(effort.attributes["periods"]) == {"30d", "90d", "1y", "all"}
    assert set(effort.attributes["periods"]["all"]["histogram"]) == {"10", "9", "8", "7", "6"}
    assert set(planned) == {"sets", "per_week", "total_sets", "sessions", "exercises"}


async def test_unchanged_revision_skips_download(hass: HomeAssistant, mock_full_api) -> None:
    entry = await _setup(hass)
    assert mock_full_api["get_data"].await_count == 1
    await entry.runtime_data.async_refresh()
    assert mock_full_api["get_rev"].await_count == 2
    assert mock_full_api["get_data"].await_count == 1
    assert entry.runtime_data.data["sync"]["report"]["type"] == "unchanged"


async def test_new_workout_fires_event(hass: HomeAssistant, mock_full_api) -> None:
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_WORKOUT_ADDED)
    state = full_state()
    new = copy.deepcopy(state["workouts"][0])
    new.update(id="w-new", name="Leg day", start=1796457600000, end=1796461200000, d="2026-12-05")
    state["workouts"].append(new)
    mock_full_api["get_rev"].return_value = {"rev": 8, "wid": "test"}
    mock_full_api["get_data"].return_value = {"state": state, "rev": 8, "wid": "test"}
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert len(events) == 1
    data = events[0].data
    assert (data["id"], data["title"], data["date"], data["config_entry_id"]) == ("w-new", "Leg day", "2026-12-05", entry.entry_id)
    assert data["volume"] == 2152  # openGym's own "vol"
    assert data["duration_minutes"] == 60
    assert _state(hass, "sensor.opengym_workout_count").state == "4"


async def test_resync_button(hass: HomeAssistant, mock_full_api) -> None:
    await _setup(hass)
    await hass.services.async_call("button", "press", {"entity_id": "button.opengym_resync_history"}, blocking=True)
    await hass.async_block_till_done()
    assert mock_full_api["get_data"].await_count == 2
    assert mock_full_api["get_library"].await_count == 2


async def test_library_snapshot_fallback(hass: HomeAssistant, mock_full_api) -> None:
    mock_full_api["get_library"].side_effect = OpenGymApiError("bundle changed shape")
    entry = await _setup(hass)
    sync = entry.runtime_data.data["sync"]
    assert sync["library"] == "snapshot"
    assert sync["library_exercises"] > 1000
    # 0025 (bench press) is in the dataset snapshot too, so it still has a muscle group.
    assert entry.runtime_data.templates["0025"]["muscle_group"] == "chest"


async def test_actions(hass: HomeAssistant, mock_full_api) -> None:
    await _setup(hass)
    history = await hass.services.async_call(DOMAIN, "get_workout_history", {"days": 3650}, blocking=True, return_response=True)
    assert history["summary"]["total_workouts"] == 3
    assert history["workouts"][0]["title"] == "Cardio"

    catalog = await hass.services.async_call(DOMAIN, "get_exercise_catalog", {}, blocking=True, return_response=True)
    assert {e["id"] for e in catalog["exercises"]} >= {"0025", "cx-sled"}

    routines = await hass.services.async_call(DOMAIN, "get_routines", {}, blocking=True, return_response=True)
    assert routines["count"] == 3 and routines["next_workout"] == "r-pull"


async def test_actions_need_entry_when_several(hass: HomeAssistant, mock_full_api) -> None:
    await _setup(hass)
    second = await _setup(hass, unique_id="opengym.example.com:u-test-2")
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "get_routines", {}, blocking=True, return_response=True)
    result = await hass.services.async_call(
        DOMAIN, "get_routines", {"config_entry_id": second.entry_id}, blocking=True, return_response=True
    )
    assert result["count"] == 3
    assert second.data["statistics_suffix"] != ""


async def test_diagnostics_redact(hass: HomeAssistant, mock_full_api) -> None:
    entry = await _setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert TOKEN not in text and "opengym.example.com" not in text
    assert diag["workouts_stored"] == 3
    assert "body_weight" in diag["body_fields"]
    assert "80.1" not in text  # no personal measurement values
