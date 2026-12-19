"""Diagnostics for openGym to HA (token and URL redacted, no personal measurements)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_TOKEN, CONF_URL

TO_REDACT = {CONF_TOKEN, CONF_URL, "unique_id", "title"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    health: dict[str, Any] | str
    try:
        health = await coordinator.client.get_health()
    except Exception as err:  # noqa: BLE001 - diagnostics must never fail
        health = f"unavailable: {err}"
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "server_health": health,
        "sync": data.get("sync"),
        "workouts_stored": len(coordinator.workouts),
        "routines": len(coordinator.routines),
        "templates": len(coordinator.templates),
        "first_workout_date": data.get("first_workout_date"),
        "exercise_count": len(data.get("exercises", {})),
        "body_entries": (data.get("body") or {}).get("count"),
        "body_fields": sorted(((data.get("body") or {}).get("values") or {}).keys()),
        "next_workout_source": (data.get("next_workout") or {}).get("source"),
        "profile": {k: v for k, v in (data.get("profile") or {}).items() if k != "lang"},
        "units": data.get("units"),
    }
