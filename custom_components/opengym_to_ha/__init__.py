"""openGym to HA: your self-hosted openGym training history in Home Assistant.

Milestone 1 (skeleton): the config entry checks the server and the token. Sensors, the
coordinator, statistics and the dashboard cards follow in the next milestones.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OpenGymApiClient, OpenGymApiError, OpenGymAuthError, missing_scopes
from .const import CONF_STATS_SUFFIX, CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL, DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = []
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class OpenGymRuntimeData:
    client: OpenGymApiClient
    user: dict


type OpenGymConfigEntry = ConfigEntry[OpenGymRuntimeData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OpenGymConfigEntry) -> bool:
    if CONF_STATS_SUFFIX not in entry.data:
        taken = {e.data.get(CONF_STATS_SUFFIX) for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id}
        suffix = "" if "" not in taken else "_" + re.sub(r"[^a-z0-9]+", "_", str(entry.unique_id or entry.entry_id).lower())[:12].strip("_")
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

    entry.runtime_data = OpenGymRuntimeData(client=client, user=me.get("user") or {})
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OpenGymConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: OpenGymConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
