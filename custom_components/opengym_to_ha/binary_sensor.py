"""Binary sensors for openGym to HA."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import OpenGymCoordinator
from .entity import OpenGymEntity

BINARY_SENSORS = (
    ("worked_out_today", "Worked out today", "mdi:check-circle"),
    ("worked_out_this_week", "Worked out this week", "mdi:calendar-check"),
)


class OpenGymBinarySensor(OpenGymEntity, BinarySensorEntity):
    def __init__(self, coordinator: OpenGymCoordinator, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator, key)
        self._key = key
        self._attr_name = name
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        return bool(self.data.get(self._key))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: OpenGymCoordinator = entry.runtime_data
    async_add_entities(OpenGymBinarySensor(coordinator, *spec) for spec in BINARY_SENSORS)
