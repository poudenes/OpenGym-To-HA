"""Buttons for openGym to HA."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import OpenGymCoordinator
from .entity import OpenGymEntity


class OpenGymResyncButton(OpenGymEntity, ButtonEntity):
    """Forget the cached revision and exercise library, then download everything again."""

    _attr_name = "Resync history"
    _attr_icon = "mdi:cloud-refresh"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: OpenGymCoordinator) -> None:
        super().__init__(coordinator, "resync_history")

    async def async_press(self) -> None:
        await self.coordinator.async_request_full_resync()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: OpenGymCoordinator = entry.runtime_data
    async_add_entities([OpenGymResyncButton(coordinator)])
