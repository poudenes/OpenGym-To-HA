"""Long-term statistics backfill (needs the recorder, which must start before hass)."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant  # noqa: E402

from .test_integration import OPTIONS, _setup  # noqa: E402
from custom_components.opengym_to_ha.const import CONF_STATISTICS  # noqa: E402


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Override: start the recorder before hass is created."""
    yield


async def test_statistics_are_backfilled(recorder_mock, hass: HomeAssistant, mock_full_api) -> None:
    from homeassistant.components.recorder.statistics import list_statistic_ids
    from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

    await _setup(hass, {**OPTIONS, CONF_STATISTICS: True})
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)
    ids = await recorder_mock.async_add_executor_job(list_statistic_ids, hass)
    found = {i["statistic_id"] for i in ids}
    assert {"opengym_to_ha:workouts", "opengym_to_ha:volume", "opengym_to_ha:duration", "opengym_to_ha:body_weight"} <= found
