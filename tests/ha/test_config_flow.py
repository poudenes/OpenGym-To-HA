"""Config flow, reauth, reconfigure, options and setup inside Home Assistant."""

from __future__ import annotations

import copy

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries  # noqa: E402
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.opengym_to_ha.api import OpenGymApiError, OpenGymAuthError, OpenGymNotOpenGymError  # noqa: E402
from custom_components.opengym_to_ha.const import (  # noqa: E402
    CONF_SCAN_INTERVAL,
    CONF_STATISTICS,
    CONF_TOKEN,
    CONF_UNIT_SYSTEM,
    CONF_URL,
    CONF_VERIFY_SSL,
    DOMAIN,
)

from ..helpers import ME, TOKEN, URL  # noqa: E402

OPTIONS = {CONF_UNIT_SYSTEM: "metric", CONF_SCAN_INTERVAL: 5, CONF_STATISTICS: False}
USER_INPUT = {CONF_URL: f" {URL}/ ", CONF_TOKEN: f" {TOKEN} ", CONF_VERIFY_SSL: True}


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True},
        options=OPTIONS,
        unique_id="opengym.example.com:u-test-1",
        title="openGym (Tester)",
    )
    entry.add_to_hass(hass)
    return entry


async def test_flow_creates_entry(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "history"
    assert result["description_placeholders"] == {"name": "Tester", "count": "3"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_UNIT_SYSTEM: "metric", CONF_SCAN_INTERVAL: 10, CONF_STATISTICS: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "openGym (Tester)"
    assert result["data"] == {CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True}
    assert result["options"] == {CONF_UNIT_SYSTEM: "metric", CONF_SCAN_INTERVAL: 10, CONF_STATISTICS: True}
    assert result["result"].unique_id == "opengym.example.com:u-test-1"
    await hass.async_block_till_done()


async def test_flow_default_units_follow_opengym(hass: HomeAssistant, mock_api) -> None:
    mock_api["get_data"].return_value = {"state": {"unit": "lb", "workouts": []}, "rev": 1, "wid": "x"}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    schema = result["data_schema"].schema
    default = next(k for k in schema if k == CONF_UNIT_SYSTEM).default()
    assert default == "imperial"


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (OpenGymAuthError("nope"), "invalid_auth"),
        (OpenGymNotOpenGymError("html"), "not_opengym"),
        (OpenGymApiError("down"), "cannot_connect"),
    ],
)
async def test_flow_errors(hass: HomeAssistant, mock_api, side_effect, error) -> None:
    mock_api["get_me"].side_effect = side_effect
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_flow_invalid_url(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**USER_INPUT, CONF_URL: "ftp://x"})
    assert result["errors"] == {"base": "invalid_url"}
    mock_api["get_me"].assert_not_awaited()


async def test_flow_missing_scopes(hass: HomeAssistant, mock_api) -> None:
    me = copy.deepcopy(ME)
    me["token"]["scopes"].update(bodyweight="off", measurements="off")
    mock_api["get_me"].return_value = me
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "missing_scopes"}
    assert result["description_placeholders"]["missing"] == "bodyweight, measurements"


async def test_flow_already_configured(hass: HomeAssistant, mock_api) -> None:
    _entry(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_setup_and_unload(hass: HomeAssistant, mock_api) -> None:
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.account["name"] == "Tester"
    assert entry.data["statistics_suffix"] == ""
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_auth_failure_starts_reauth(hass: HomeAssistant, mock_api) -> None:
    mock_api["get_me"].side_effect = OpenGymAuthError("revoked")
    entry = _entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == config_entries.SOURCE_REAUTH for f in flows)


async def test_setup_not_ready(hass: HomeAssistant, mock_api) -> None:
    mock_api["get_me"].side_effect = OpenGymApiError("down")
    entry = _entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_reauth(hass: HomeAssistant, mock_api) -> None:
    entry = _entry(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "ogt_new"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == "ogt_new"


async def test_reauth_other_user(hass: HomeAssistant, mock_api) -> None:
    entry = _entry(hass)
    me = copy.deepcopy(ME)
    me["user"]["id"] = "someone-else"
    mock_api["get_me"].return_value = me
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "ogt_other"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "wrong_account"
    assert entry.data[CONF_TOKEN] == TOKEN


async def test_reconfigure(hass: HomeAssistant, mock_api) -> None:
    entry = _entry(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "https://new.example.com/gym/", CONF_VERIFY_SSL: False}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_URL] == "https://new.example.com/gym"
    assert entry.data[CONF_VERIFY_SSL] is False
    assert entry.unique_id == "new.example.com:u-test-1"


async def test_options_flow(hass: HomeAssistant, mock_api) -> None:
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_UNIT_SYSTEM: "imperial", CONF_SCAN_INTERVAL: 30.0, CONF_STATISTICS: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_UNIT_SYSTEM: "imperial", CONF_SCAN_INTERVAL: 30, CONF_STATISTICS: True}
    await hass.async_block_till_done()
