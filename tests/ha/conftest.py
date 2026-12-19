"""Fixtures for tests that run inside a real Home Assistant (CI)."""

from __future__ import annotations

import copy
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from ..helpers import ME, STATE  # noqa: E402


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def mock_api():
    """Patch every openGym API call with synthetic data."""
    mocks = {
        "get_me": AsyncMock(return_value=copy.deepcopy(ME)),
        "get_rev": AsyncMock(return_value={"rev": 1, "wid": "test"}),
        "get_data": AsyncMock(return_value={"state": copy.deepcopy(STATE), "rev": 1, "wid": "test"}),
        "get_health": AsyncMock(return_value={"ok": True, "users": 1, "writable": True}),
    }
    with patch.multiple("custom_components.opengym_to_ha.api.OpenGymApiClient", **mocks):
        yield mocks
