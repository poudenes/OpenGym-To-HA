"""Async read-only client for a self-hosted openGym server (https://opengym.ch).

openGym has no REST API per resource: everything a user owns lives in one "state" document.
A scoped token (``ogt_…``, made under Settings → API tokens) reads it through ``/api/token/*``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

import aiohttp
from yarl import URL

from .const import API_TIMEOUT, LIBRARY_TIMEOUT, READ_LEVELS, REQUIRED_SCOPES
from .library import bundle_name, find_exercise_bundle, parse_exercise_bundle

_LOGGER = logging.getLogger(__name__)


class OpenGymApiError(Exception):
    """Generic API failure (network, timeout, HTTP 5xx)."""


class OpenGymAuthError(OpenGymApiError):
    """HTTP 401/403: the token is wrong, revoked or expired."""


class OpenGymRateLimitError(OpenGymApiError):
    """HTTP 429. ``retry_after`` is in seconds."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class OpenGymNotOpenGymError(OpenGymApiError):
    """The server answered, but not with openGym's JSON."""


def normalize_url(url: str) -> str:
    """``https://gym.example.com/base/`` → ``https://gym.example.com/base``. Raises ValueError when unusable."""
    value = (url or "").strip()
    if value and "://" not in value:
        value = f"https://{value}"
    parsed = URL(value)
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise ValueError(f"Not an http(s) URL: {url!r}")
    path = parsed.path.rstrip("/")
    return str(parsed.with_path(path or "/").with_query(None).with_fragment(None)).rstrip("/")


def url_host(url: str) -> str:
    """Host plus non-default port, used in the unique id."""
    parsed = URL(url)
    host = parsed.host or ""
    return f"{host}:{parsed.port}" if parsed.port and not parsed.is_default_port() else host


def missing_scopes(scopes: Mapping[str, Any] | None) -> list[str]:
    """Required categories the token cannot read."""
    scopes = scopes or {}
    return [name for name in REQUIRED_SCOPES if str(scopes.get(name) or "off") not in READ_LEVELS]


class OpenGymApiClient:
    """Thin wrapper around the openGym token endpoints."""

    def __init__(self, base_url: str, token: str, session: aiohttp.ClientSession) -> None:
        self.base_url = normalize_url(base_url)
        self._token = token
        self._session = session

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    async def _get(self, path: str, *, auth: bool = True, text: bool = False, timeout: float = API_TIMEOUT) -> Any:
        url = path if path.startswith(("http://", "https://")) else self._url(path)
        headers = {"accept": "text/plain, */*" if text else "application/json"}
        if auth:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            async with asyncio.timeout(timeout):
                async with self._session.get(url, headers=headers) as resp:
                    if resp.status in (401, 403):
                        raise OpenGymAuthError(f"openGym rejected the token (HTTP {resp.status})")
                    if resp.status == 429:
                        retry = resp.headers.get("Retry-After")
                        try:
                            retry_after = float(retry) if retry else None
                        except ValueError:
                            retry_after = None
                        raise OpenGymRateLimitError("openGym rate limit reached (HTTP 429)", retry_after)
                    if resp.status == 404 and not text:
                        raise OpenGymNotOpenGymError(f"{path} returned HTTP 404; is this an openGym server?")
                    if resp.status >= 400:
                        raise OpenGymApiError(f"{path} returned HTTP {resp.status}")
                    if text:
                        return await resp.text()
                    try:
                        return await resp.json(content_type=None)
                    except ValueError as err:
                        raise OpenGymNotOpenGymError(f"{path} did not return JSON") from err
        except TimeoutError as err:
            raise OpenGymApiError(f"Timeout calling {path}") from err
        except aiohttp.ClientError as err:
            raise OpenGymApiError(f"Could not reach openGym: {err}") from err

    # ------------------------------------------------------------------ calls

    async def get_me(self) -> dict[str, Any]:
        """``{user:{id,name}, token:{id,name,scopes,exp}}``."""
        data = await self._get("api/token/me")
        if not isinstance(data, dict) or not isinstance(data.get("user"), dict) or "id" not in data["user"]:
            raise OpenGymNotOpenGymError("api/token/me did not return an openGym user")
        return data

    async def get_rev(self) -> dict[str, Any]:
        """``{rev, wid}``: cheap; only fetch the state when ``rev`` changed."""
        data = await self._get("api/token/data/rev")
        if not isinstance(data, dict) or "rev" not in data:
            raise OpenGymNotOpenGymError("api/token/data/rev did not return a revision")
        return data

    async def get_data(self) -> dict[str, Any]:
        """``{state, rev, wid}`` (about 300 KB for 200 workouts, gzip handled by aiohttp)."""
        data = await self._get("api/token/data")
        if not isinstance(data, dict) or not isinstance(data.get("state"), dict):
            raise OpenGymNotOpenGymError("api/token/data did not return a state")
        return data

    async def get_health(self) -> dict[str, Any]:
        data = await self._get("api/health", auth=False)
        return data if isinstance(data, dict) else {}

    async def get_library_bundle_path(self) -> str | None:
        """The current ``assets/exercises-<hash>.js`` path from index.html, or None."""
        html = await self._get("", auth=False, text=True)
        return find_exercise_bundle(html or "")

    async def get_library(self, bundle_path: str | None = None) -> tuple[str, list[dict[str, Any]]]:
        """Download and parse the exercise library. Returns (bundle file name, records)."""
        path = bundle_path or await self.get_library_bundle_path()
        if not path:
            raise OpenGymNotOpenGymError("No exercises bundle found in index.html")
        if path.startswith("/"):
            url = str(URL(self.base_url).with_path(path))  # absolute path already holds any BASE_PATH
        else:
            url = self._url(path.removeprefix("./"))
        js = await self._get(url, auth=False, text=True, timeout=LIBRARY_TIMEOUT)
        records = parse_exercise_bundle(js or "")
        if not records:
            raise OpenGymNotOpenGymError(f"No exercises found in {bundle_name(path)}")
        return bundle_name(path), records
