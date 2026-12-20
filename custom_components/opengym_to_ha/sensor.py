"""Sensors for openGym to HA."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
import re
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfLength, UnitOfMass, UnitOfPressure
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import OpenGymCoordinator
from .entity import OpenGymEntity
from .processing import BODY_FIELDS_BY_KEY, parse_dt


@dataclass(frozen=True, kw_only=True)
class OpenGymSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] = lambda d: {}
    unit_fn: Callable[[dict[str, Any]], str | None] | None = None
    unrecorded: frozenset[str] = field(default_factory=frozenset)


def _ts(value: Any):
    return parse_dt(value)


def _last_attrs(d: dict[str, Any]) -> dict[str, Any]:
    last = d.get("last_workout") or {}
    return {
        "workout_title": last.get("title"),
        "duration_minutes": last.get("duration_minutes"),
        "first_workout_date": d.get("first_workout_date"),
        "workout_count_in_history": d.get("history_count"),
        "workout_dates": d.get("workout_dates", []),
        "workout_summaries": d.get("workout_summaries", {}),
    }


SENSORS: tuple[OpenGymSensorDescription, ...] = (
    OpenGymSensorDescription(
        key="workout_count",
        name="Workout count",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d.get("workout_count"),
        attrs=lambda d: {"first_workout_date": d.get("first_workout_date"), "workouts_in_history": d.get("history_count")},
    ),
    OpenGymSensorDescription(
        key="last_workout_date",
        name="Last workout date",
        icon="mdi:calendar-clock",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d: _ts(d.get("last_workout_date")),
        attrs=lambda d: {**_last_attrs(d), "first_day": (d.get("profile") or {}).get("first_day", "monday")},
        unrecorded=frozenset({"workout_dates", "workout_summaries"}),
    ),
    OpenGymSensorDescription(
        key="last_workout_summary",
        name="Last workout summary",
        icon="mdi:notebook",
        value=lambda d: (d.get("last_workout") or {}).get("title") or "No workouts",
        attrs=lambda d: {k: v for k, v in (d.get("last_workout") or {}).items() if k != "title"},
        unrecorded=frozenset({"exercises"}),
    ),
    OpenGymSensorDescription(
        key="weekly_workout_count",
        name="Weekly workout count",
        icon="mdi:calendar-week",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.get("weekly_workout_count", 0),
    ),
    OpenGymSensorDescription(
        key="current_streak",
        name="Current streak",
        icon="mdi:fire",
        native_unit_of_measurement="days",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.get("current_streak", 0),
    ),
    OpenGymSensorDescription(
        key="muscle_group_summary",
        name="Muscle group summary",
        icon="mdi:arm-flex",
        value=lambda d: ", ".join((d.get("muscle_groups") or {}).get("last_workout_primary_groups") or []) or "No data",
        attrs=lambda d: {**(d.get("muscle_groups") or {}), "body": (d.get("profile") or {}).get("body", "male")},
        unrecorded=frozenset({"muscle_load", "muscle_load_exercises", "muscle_fatigue", "muscle_strength", "muscle_sets", "muscle_planned"}),
    ),
    OpenGymSensorDescription(
        key="weekly_muscle_volume",
        name="Weekly muscle volume",
        icon="mdi:chart-bar",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: (d.get("weekly_volume") or {}).get("total_volume", 0),
        unit_fn=lambda d: (d.get("units") or {}).get("weight"),
        attrs=lambda d: {k: v for k, v in (d.get("weekly_volume") or {}).items() if k not in ("total_volume", "unit")},
        unrecorded=frozenset({"exercise_breakdown"}),
    ),
    OpenGymSensorDescription(
        key="weekly_distance",
        name="Weekly distance",
        icon="mdi:map-marker-distance",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: (d.get("weekly_distance") or {}).get("total_distance", 0),
        unit_fn=lambda d: (d.get("units") or {}).get("distance"),
        attrs=lambda d: {k: v for k, v in (d.get("weekly_distance") or {}).items() if k != "total_distance"},
    ),
    OpenGymSensorDescription(
        key="effort",
        name="Effort",
        icon="mdi:speedometer",
        native_unit_of_measurement="RPE",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda d: ((d.get("effort") or {}).get("90d") or {}).get("average_rpe"),
        attrs=lambda d: {
            "period": "90d",
            "hard_pct": ((d.get("effort") or {}).get("90d") or {}).get("hard_pct"),
            "periods": d.get("effort") or {},
        },
        unrecorded=frozenset({"periods"}),
    ),
    OpenGymSensorDescription(
        key="next_workout",
        name="Next workout",
        icon="mdi:calendar-arrow-right",
        value=lambda d: (d.get("next_workout") or {}).get("next_routine"),
        attrs=lambda d: {k: v for k, v in (d.get("next_workout") or {}).items() if k != "next_routine"},
    ),
    OpenGymSensorDescription(
        key="days_until_next_workout",
        name="Days until next workout",
        icon="mdi:calendar-start",
        native_unit_of_measurement="days",
        value=lambda d: (d.get("next_workout") or {}).get("days_until_next_workout"),
        attrs=lambda d: {
            "next_routine": (d.get("next_workout") or {}).get("next_routine"),
            "is_rest_day": (d.get("next_workout") or {}).get("is_rest_day"),
            "source": (d.get("next_workout") or {}).get("source"),
        },
    ),
    OpenGymSensorDescription(
        key="last_workout_heart_rate",
        name="Last workout heart rate",
        icon="mdi:heart-pulse",
        native_unit_of_measurement="bpm",
        value=lambda d: (d.get("last_workout_heart_rate") or {}).get("avg"),
        attrs=lambda d: {
            "max": (d.get("last_workout_heart_rate") or {}).get("max"),
            "workout_title": d.get("last_workout_title"),
            "workout_date": d.get("last_workout_date"),
        },
    ),
    OpenGymSensorDescription(
        key="last_body_measurement",
        name="Last body measurement",
        icon="mdi:human",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: date.fromisoformat((d.get("body") or {}).get("latest_date")) if (d.get("body") or {}).get("latest_date") else None,
        attrs=lambda d: {"history": (d.get("body") or {}).get("history", []), "measurements": (d.get("body") or {}).get("count", 0)},
        unrecorded=frozenset({"history"}),
    ),
    OpenGymSensorDescription(
        key="last_sync",
        name="Last sync",
        icon="mdi:cloud-sync",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: _ts((d.get("sync") or {}).get("last_sync")),
        attrs=lambda d: {
            "last_full_sync": (d.get("sync") or {}).get("full_sync"),
            "workouts_stored": (d.get("sync") or {}).get("stored"),
            "revision": (d.get("sync") or {}).get("rev"),
            "exercise_library": (d.get("sync") or {}).get("library"),
            "library_exercises": (d.get("sync") or {}).get("library_exercises"),
            "unknown_exercise_ids": (d.get("sync") or {}).get("unknown_exercise_ids"),
            "last_result": (d.get("sync") or {}).get("report"),
        },
    ),
)


class OpenGymSensor(OpenGymEntity, SensorEntity):
    entity_description: OpenGymSensorDescription

    def __init__(self, coordinator: OpenGymCoordinator, description: OpenGymSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._unrecorded_attributes = description.unrecorded

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.data) if self.data else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.unit_fn:
            return self.entity_description.unit_fn(self.data)
        return self.entity_description.native_unit_of_measurement

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = self.entity_description.attrs(self.data) if self.data else {}
        return {**attrs, "opengym_entry": self.coordinator.config_entry.entry_id}


# ----------------------------------------------------------------- exercises


def exercise_slug(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")


class OpenGymExerciseSensor(OpenGymEntity, SensorEntity):
    """Latest session and all-time records for one exercise."""

    _attr_icon = "mdi:weight-lifter"
    _unrecorded_attributes = frozenset({"last_workout_sets", "progress"})

    def __init__(self, coordinator: OpenGymCoordinator, key: str) -> None:
        super().__init__(coordinator, f"exercise_{exercise_slug(key)}")
        self._key = key
        item = (coordinator.data or {}).get("exercises", {}).get(key) or {}
        self._attr_name = item.get("display_name") or key.title()

    @property
    def _item(self) -> dict[str, Any] | None:
        return self.data.get("exercises", {}).get(self._key)

    @property
    def available(self) -> bool:
        return super().available and self._item is not None

    @property
    def native_value(self) -> str | None:
        item = self._item
        return item.get("best_set") if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self._item or {}
        attrs = {k: v for k, v in item.items() if k not in ("display_name", "has_weight", "has_distance") and v is not None}
        if not item.get("has_weight"):
            for k in ("weight", "max_weight", "weight_unit"):
                attrs.pop(k, None)
        attrs["opengym_entry"] = self.coordinator.config_entry.entry_id  # lets cards keep accounts apart
        attrs["exercise"] = item.get("display_name") or self._key.title()
        return attrs


# ---------------------------------------------------------------------- body


class OpenGymBodySensor(OpenGymEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"history"})

    def __init__(self, coordinator: OpenGymCoordinator, field_name: str) -> None:
        key, name, kind = BODY_FIELDS_BY_KEY[field_name]
        super().__init__(coordinator, key)
        self._field = field_name
        self._attr_name = name
        if kind == "weight":
            self._attr_device_class = SensorDeviceClass.WEIGHT
            self._attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
            self._attr_icon = "mdi:scale-bathroom"
            if not coordinator.units.metric:
                self._attr_suggested_unit_of_measurement = UnitOfMass.POUNDS
        elif kind == "percent":
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_icon = "mdi:percent-circle-outline"
        elif kind == "pressure":
            self._attr_device_class = SensorDeviceClass.PRESSURE
            self._attr_native_unit_of_measurement = UnitOfPressure.MMHG
            self._attr_icon = "mdi:heart-pulse"
        elif kind == "pulse":
            self._attr_native_unit_of_measurement = "bpm"
            self._attr_icon = "mdi:heart"
        else:
            inches = str(coordinator.profile.get("measure_unit") or "cm").lower() in ("in", "inch", "inches")
            self._attr_device_class = SensorDeviceClass.DISTANCE
            self._attr_native_unit_of_measurement = UnitOfLength.INCHES if inches else UnitOfLength.CENTIMETERS
            self._attr_icon = "mdi:tape-measure"
            if not coordinator.units.metric and not inches:
                self._attr_suggested_unit_of_measurement = UnitOfLength.INCHES

    @property
    def _value(self) -> dict[str, Any] | None:
        return ((self.data.get("body") or {}).get("values") or {}).get(self._field)

    @property
    def native_value(self) -> float | None:
        v = self._value
        return v.get("value") if v else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        v = self._value or {}
        return {
            "measured_on": v.get("date"),
            "previous_value": v.get("previous_value"),
            "previous_measured_on": v.get("previous_date"),
            "change": v.get("change"),
            "history": v.get("history", []),
        }


# --------------------------------------------------------------------- setup


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: OpenGymCoordinator = entry.runtime_data
    async_add_entities(OpenGymSensor(coordinator, d) for d in SENSORS)

    known_ex: set[str] = set()
    known_body: set[str] = set()

    @callback
    def _add_dynamic() -> None:
        data = coordinator.data or {}
        new: list[SensorEntity] = []
        for key in data.get("exercises", {}):
            if key not in known_ex:
                known_ex.add(key)
                new.append(OpenGymExerciseSensor(coordinator, key))
        for field_name in ((data.get("body") or {}).get("values") or {}):
            if field_name in BODY_FIELDS_BY_KEY and field_name not in known_body:
                known_body.add(field_name)
                new.append(OpenGymBodySensor(coordinator, field_name))
        if new:
            async_add_entities(new)

    _add_dynamic()
    entry.async_on_unload(coordinator.async_add_listener(_add_dynamic))


