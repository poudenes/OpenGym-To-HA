"""Config flow for openGym to HA."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    OpenGymApiClient,
    OpenGymApiError,
    OpenGymAuthError,
    OpenGymNotOpenGymError,
    missing_scopes,
    normalize_url,
    url_host,
)
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_STATISTICS,
    CONF_TOKEN,
    CONF_UNIT_SYSTEM,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATISTICS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    REQUIRED_SCOPES,
    UNIT_IMPERIAL,
    UNIT_METRIC,
)

UNIT_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(options=[UNIT_METRIC, UNIT_IMPERIAL], translation_key="unit_system")
)
INTERVAL_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL, step=1, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX
    )
)
URL_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL))
TOKEN_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))


def _options_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_UNIT_SYSTEM, default=defaults.get(CONF_UNIT_SYSTEM, UNIT_METRIC)): UNIT_SELECTOR,
            vol.Required(CONF_SCAN_INTERVAL, default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)): INTERVAL_SELECTOR,
            vol.Required(CONF_STATISTICS, default=defaults.get(CONF_STATISTICS, DEFAULT_STATISTICS)): bool,
        }
    )


class OpenGymToHaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one openGym user."""

    VERSION = 1

    def __init__(self) -> None:
        self._url: str | None = None
        self._token: str | None = None
        self._verify_ssl = DEFAULT_VERIFY_SSL
        self._me: dict[str, Any] = {}
        self._missing: list[str] = []

    async def _validate(self, url: str, token: str, verify_ssl: bool) -> str | None:
        """Check the server and the token. Returns an error key or None."""
        try:
            url = normalize_url(url)
        except ValueError:
            return "invalid_url"
        client = OpenGymApiClient(url, token, async_get_clientsession(self.hass, verify_ssl=verify_ssl))
        try:
            me = await client.get_me()
        except OpenGymAuthError:
            return "invalid_auth"
        except OpenGymNotOpenGymError:
            return "not_opengym"
        except OpenGymApiError:
            return "cannot_connect"
        self._missing = missing_scopes((me.get("token") or {}).get("scopes"))
        if self._missing:
            return "missing_scopes"
        self._url, self._token, self._verify_ssl, self._me = url, token, verify_ssl, me
        return None

    def _placeholders(self) -> dict[str, str]:
        return {
            "missing": ", ".join(self._missing) or "-",
            "scopes": ", ".join(REQUIRED_SCOPES),
            "example_url": "https://opengym.example.com",
        }

    @property
    def _user_id(self) -> str:
        return str((self._me.get("user") or {}).get("id", ""))

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = (user_input.get(CONF_TOKEN) or "").strip()
            error = await self._validate(user_input[CONF_URL], token, user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL))
            if error is None:
                assert self._url is not None
                await self.async_set_unique_id(f"{url_host(self._url)}:{self._user_id}")
                self._abort_if_unique_id_configured()
                return await self.async_step_history()
            errors["base"] = error

        defaults = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=defaults.get(CONF_URL, "")): URL_SELECTOR,
                    vol.Required(CONF_TOKEN): TOKEN_SELECTOR,
                    vol.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)): bool,
                }
            ),
            errors=errors,
            description_placeholders=self._placeholders(),
        )

    async def async_step_history(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show what will be imported and choose options."""
        name = (self._me.get("user") or {}).get("name") or ""
        if user_input is not None:
            return self.async_create_entry(
                title=f"openGym ({name})" if name else "openGym",
                data={CONF_URL: self._url, CONF_TOKEN: self._token, CONF_VERIFY_SSL: self._verify_ssl},
                options={
                    CONF_UNIT_SYSTEM: user_input[CONF_UNIT_SYSTEM],
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_STATISTICS: user_input[CONF_STATISTICS],
                },
            )

        # Default units follow the openGym profile, else Home Assistant's own setting.
        count = "?"
        unit = None
        assert self._url is not None and self._token is not None
        client = OpenGymApiClient(self._url, self._token, async_get_clientsession(self.hass, verify_ssl=self._verify_ssl))
        try:
            state = (await client.get_data()).get("state") or {}
            count = str(len(state.get("workouts") or []))
            unit = state.get("unit")
        except OpenGymApiError:
            pass
        if unit not in ("kg", "lb"):
            unit = "kg" if self.hass.config.units is None or self.hass.config.units.mass_unit == "kg" else "lb"
        return self.async_show_form(
            step_id="history",
            data_schema=_options_schema({CONF_UNIT_SYSTEM: UNIT_METRIC if unit == "kg" else UNIT_IMPERIAL}),
            description_placeholders={"name": name or "your account", "count": count},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            error = await self._validate(
                entry.data[CONF_URL], user_input[CONF_TOKEN].strip(), entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
            )
            if error is None:
                await self.async_set_unique_id(f"{url_host(entry.data[CONF_URL])}:{self._user_id}")
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: self._token})
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): TOKEN_SELECTOR}),
            errors=errors,
            description_placeholders={**self._placeholders(), "url": entry.data[CONF_URL]},
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the server URL (for example after moving openGym behind a new domain)."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            error = await self._validate(
                user_input[CONF_URL], entry.data[CONF_TOKEN], user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
            )
            if error is None:
                assert self._url is not None
                old_user = str(entry.unique_id or "").rsplit(":", 1)[-1]
                if old_user and old_user != self._user_id:
                    return self.async_abort(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=f"{url_host(self._url)}:{self._user_id}",
                    data_updates={CONF_URL: self._url, CONF_VERIFY_SSL: self._verify_ssl},
                )
            errors["base"] = error
        defaults = user_input or entry.data
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=defaults.get(CONF_URL, "")): URL_SELECTOR,
                    vol.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)): bool,
                }
            ),
            errors=errors,
            description_placeholders=self._placeholders(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OpenGymOptionsFlow()


class OpenGymOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init", data_schema=_options_schema(self.config_entry.options))
