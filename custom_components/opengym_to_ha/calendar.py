"""Calendar with every openGym workout."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import OpenGymCoordinator
from .entity import OpenGymEntity
from .processing import best_set_string, parse_dt, workout_volume_kg


class OpenGymCalendar(OpenGymEntity, CalendarEntity):
    _attr_name = "Workouts"
    _attr_icon = "mdi:dumbbell"

    def __init__(self, coordinator: OpenGymCoordinator) -> None:
        super().__init__(coordinator, "calendar")

    def _event(self, w: dict[str, Any]) -> CalendarEvent | None:
        start = parse_dt(w["start_time"])
        if start is None:
            return None
        end = parse_dt(w.get("end_time")) or start + timedelta(hours=1)
        if end <= start:
            end = start + timedelta(minutes=1)
        units = self.coordinator.units
        lines = []
        for ex in w["exercises"]:
            lines.append(f"{ex['title']}: {best_set_string(ex['sets'], units)} ({len(ex['sets'])} sets)")
        vol = units.weight(workout_volume_kg(w), 0)
        if vol:
            lines.append(f"Volume: {vol:g} {units.weight_unit}")
        if w.get("description"):
            lines.insert(0, w["description"])
        return CalendarEvent(start=start, end=end, summary=w["title"], description="\n".join(lines) or None, uid=w["id"])

    @property
    def event(self) -> CalendarEvent | None:
        workouts = self.coordinator.workouts
        return self._event(workouts[0]) if workouts else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        events = (self._event(w) for w in self.coordinator.workouts_between(start_date, end_date))
        return [e for e in events if e]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: OpenGymCoordinator = entry.runtime_data
    async_add_entities([OpenGymCalendar(coordinator)])
