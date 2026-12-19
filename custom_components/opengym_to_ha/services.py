"""Read-only actions for openGym to HA. Everything is answered from the local cache."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .processing import exercise_summary, parse_dt, workout_duration_minutes, workout_volume_kg

if TYPE_CHECKING:
    from .coordinator import OpenGymCoordinator

SERVICE_GET_WORKOUT_HISTORY = "get_workout_history"
SERVICE_GET_EXERCISE_CATALOG = "get_exercise_catalog"
SERVICE_GET_ROUTINES = "get_routines"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
MAX_HISTORY_DAYS = 3650

ENTRY_SCHEMA = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}
HISTORY_SCHEMA = vol.Schema(
    {**ENTRY_SCHEMA, vol.Optional("days", default=30): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_HISTORY_DAYS))}
)
ENTRY_ONLY_SCHEMA = vol.Schema(ENTRY_SCHEMA)


# ------------------------------------------------------------- helpers


def _get_coordinator(hass: HomeAssistant, call: ServiceCall) -> OpenGymCoordinator:
    """The coordinator of the requested entry, or of the only loaded one."""
    entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_found", translation_placeholders={"entry_id": entry_id}
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_loaded", translation_placeholders={"title": entry.title}
            )
        return entry.runtime_data
    loaded = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    if not loaded:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_entries")
    if len(loaded) > 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_required")
    return loaded[0].runtime_data


def _history_response(coordinator: OpenGymCoordinator, days: int) -> dict[str, Any]:
    units = coordinator.units
    templates = coordinator.templates
    now = dt_util.now()
    workouts = coordinator.workouts_between(now - timedelta(days=days), now + timedelta(days=1))

    out: list[dict[str, Any]] = []
    total_volume = total_minutes = 0.0
    workout_days: list[str] = []
    for w in workouts:
        start = parse_dt(w["start_time"])
        day = dt_util.as_local(start).date().isoformat() if start else None
        if day and day not in workout_days:
            workout_days.append(day)
        minutes = workout_duration_minutes(w)
        total_minutes += minutes or 0
        volume_kg = workout_volume_kg(w)
        total_volume += volume_kg

        muscle_groups: list[str] = []
        exercises = []
        for ex in w["exercises"]:
            summary = exercise_summary(ex, units)
            group = templates.get(ex.get("template_id") or "", {}).get("muscle_group")
            summary["muscle_group"] = group
            if group and group not in muscle_groups:
                muscle_groups.append(group)
            exercises.append(summary)

        out.append(
            {
                "id": w["id"],
                "title": w["title"],
                "description": w.get("description") or None,
                "start_time": w["start_time"],
                "end_time": w.get("end_time"),
                "duration_minutes": minutes,
                "total_volume": units.weight(volume_kg, 1),
                "routine_id": w.get("routine_id"),
                "muscle_groups": muscle_groups,
                "exercises": exercises,
            }
        )

    count = len(out)
    return {
        "summary": {
            "days": days,
            "total_workouts": count,
            "total_volume": units.weight(total_volume, 1),
            "weight_unit": units.weight_unit,
            "distance_unit": units.distance_unit,
            "workout_days": workout_days,
            "avg_duration_minutes": round(total_minutes / count, 1) if count else 0,
            "avg_volume_per_workout": units.weight(total_volume / count, 1) if count else 0,
        },
        "workouts": out,
    }


def _catalog_response(coordinator: OpenGymCoordinator) -> dict[str, Any]:
    exercises = [
        {
            "id": tid,
            "title": t.get("title"),
            "muscle_group": t.get("muscle_group"),
            "secondary_muscle_groups": t.get("secondary_muscle_groups", []),
            "equipment": t.get("equipment"),
            "type": t.get("type"),
            "is_custom": t.get("is_custom", False),
        }
        for tid, t in coordinator.templates.items()
    ]
    exercises.sort(key=lambda e: (e["title"] or "").lower())
    return {"count": len(exercises), "exercises": exercises}


def _routines_response(coordinator: OpenGymCoordinator) -> dict[str, Any]:
    routines = [
        {
            "id": r["id"],
            "title": r["title"],
            "emoji": r.get("emoji"),
            "folder": r.get("folder_id"),
            "archived": r.get("archived", False),
            "exercises": r.get("exercises", []),
        }
        for r in coordinator.routines
    ]
    data = coordinator.data or {}
    return {"count": len(routines), "next_workout": (data.get("next_workout") or {}).get("routine_id"), "routines": routines}


# ------------------------------------------------------------- services


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the openGym actions (once, for all config entries)."""

    async def get_workout_history(call: ServiceCall) -> ServiceResponse:
        return _history_response(_get_coordinator(hass, call), call.data["days"])

    async def get_exercise_catalog(call: ServiceCall) -> ServiceResponse:
        return _catalog_response(_get_coordinator(hass, call))

    async def get_routines(call: ServiceCall) -> ServiceResponse:
        return _routines_response(_get_coordinator(hass, call))

    for name, handler, schema in (
        (SERVICE_GET_WORKOUT_HISTORY, get_workout_history, HISTORY_SCHEMA),
        (SERVICE_GET_EXERCISE_CATALOG, get_exercise_catalog, ENTRY_ONLY_SCHEMA),
        (SERVICE_GET_ROUTINES, get_routines, ENTRY_ONLY_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema, supports_response=SupportsResponse.ONLY)
