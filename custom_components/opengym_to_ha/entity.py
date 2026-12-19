"""Base entity for openGym to HA."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_URL, DOMAIN, NAME, VERSION
from .coordinator import OpenGymCoordinator


class OpenGymEntity(CoordinatorEntity[OpenGymCoordinator]):
    """Common device info and unique ids.

    Entity names are fixed English strings (not translated) so entity ids stay
    predictable (``sensor.opengym_workout_count``) whatever language HA runs in;
    the bundled cards rely on these ids.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: OpenGymCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        account = coordinator.account or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="openGym",
            model=f"User {account.get('name')}" if account.get("name") else "openGym user",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data.get(CONF_URL),
        )

    @property
    def data(self) -> dict:
        return self.coordinator.data or {}
