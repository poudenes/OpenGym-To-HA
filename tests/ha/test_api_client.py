"""OpenGymApiClient against a mocked aiohttp session (status codes, BASE_PATH, library)."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers.aiohttp_client import async_get_clientsession  # noqa: E402

from custom_components.opengym_to_ha.api import (  # noqa: E402
    OpenGymApiClient,
    OpenGymAuthError,
    OpenGymNotOpenGymError,
    OpenGymRateLimitError,
)

from ..helpers import ME, TOKEN, fixture_text  # noqa: E402

BASE = "https://example.com/gym"


def _client(hass: HomeAssistant) -> OpenGymApiClient:
    return OpenGymApiClient(f"{BASE}/", TOKEN, async_get_clientsession(hass))


async def test_me_sends_bearer_token(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/api/token/me", json=ME)
    assert (await _client(hass).get_me())["user"]["id"] == "u-test-1"
    _method, _url, _data, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_errors(hass: HomeAssistant, aioclient_mock, status: int) -> None:
    aioclient_mock.get(f"{BASE}/api/token/data/rev", status=status)
    with pytest.raises(OpenGymAuthError):
        await _client(hass).get_rev()


async def test_rate_limit(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/api/token/data", status=429, headers={"Retry-After": "12"})
    with pytest.raises(OpenGymRateLimitError) as err:
        await _client(hass).get_data()
    assert err.value.retry_after == 12


async def test_html_is_not_opengym(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/api/token/me", text="<html>router login</html>")
    with pytest.raises(OpenGymNotOpenGymError):
        await _client(hass).get_me()


async def test_library_behind_base_path(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/", text=fixture_text("index.html"))
    aioclient_mock.get(f"{BASE}/assets/exercises-DdlAXlhd.js", text=fixture_text("exercises-bundle.js"))
    name, records = await _client(hass).get_library()
    assert name == "exercises-DdlAXlhd.js"
    assert {r["id"] for r in records} == {"0032", "0025", "5965"}
    # The library is public: no token is sent with it.
    assert all("Authorization" not in (call[3] or {}) for call in aioclient_mock.mock_calls)
