"""openGym to HA: your self-hosted openGym training history and dashboard cards in Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path
import re

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OpenGymApiClient, OpenGymApiError, OpenGymAuthError, missing_scopes
from .const import (
    CONF_STATS_SUFFIX,
    CONF_TOKEN,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    FRONTEND_CARDS_FILE,
    FRONTEND_URL_BASE,
    VERSION,
)
from .coordinator import OpenGymCoordinator
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type OpenGymConfigEntry = ConfigEntry[OpenGymCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and serve the bundled Lovelace cards on every dashboard."""
    async_setup_services(hass)
    path = Path(__file__).parent / "frontend" / FRONTEND_CARDS_FILE
    if getattr(hass, "http", None) is None or not path.exists():
        return True  # no web server (e.g. tests) or no cards yet
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    url = f"{FRONTEND_URL_BASE}/{FRONTEND_CARDS_FILE}"
    await hass.http.async_register_static_paths([StaticPathConfig(url, str(path), True)])
    try:
        add_extra_js_url(hass, f"{url}?v={VERSION}")
    except KeyError:
        _LOGGER.warning("Frontend not loaded; add %s as a dashboard resource to use the openGym cards", url)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OpenGymConfigEntry) -> bool:
    if CONF_STATS_SUFFIX not in entry.data:
        taken = {e.data.get(CONF_STATS_SUFFIX) for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id}
        suffix = "" if "" not in taken else "_" + re.sub(r"[^a-z0-9]+", "_", str(entry.unique_id or entry.entry_id).lower())[-12:].strip("_")
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_STATS_SUFFIX: suffix})

    session = async_get_clientsession(hass, verify_ssl=entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL))
    client = OpenGymApiClient(entry.data[CONF_URL], entry.data[CONF_TOKEN], session)
    try:
        me = await client.get_me()
    except OpenGymAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except OpenGymApiError as err:
        raise ConfigEntryNotReady(str(err)) from err
    if missing := missing_scopes((me.get("token") or {}).get("scopes")):
        raise ConfigEntryAuthFailed(f"The token can no longer read: {', '.join(missing)}")

    coordinator = OpenGymCoordinator(hass, entry, client)
    await coordinator.async_load(me)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if coordinator.statistics_enabled and "recorder" in hass.config.components:
        from .statistics import async_import_statistics

        @callback
        def _maybe_import(force: bool = False) -> None:
            if force or coordinator.history_changed:
                coordinator.history_changed = False
                entry.async_create_background_task(hass, async_import_statistics(hass, coordinator), f"{DOMAIN}_statistics")

        # Once per start (covers enabling statistics later or a unit change), then on every history change.
        _maybe_import(force=True)
        entry.async_on_unload(coordinator.async_add_listener(_maybe_import))

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OpenGymConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_flush()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: OpenGymConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
