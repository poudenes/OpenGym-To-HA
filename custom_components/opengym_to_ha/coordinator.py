"""Data coordinator: poll the cheap revision number, download the state only when it changed."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import OpenGymApiClient, OpenGymApiError, OpenGymAuthError, OpenGymRateLimitError
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_STATISTICS,
    CONF_UNIT_SYSTEM,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATISTICS,
    DOMAIN,
    EVENT_WORKOUT_ADDED,
    LIBRARY_REFRESH_HOURS,
    STORAGE_VERSION,
    UNIT_IMPERIAL,
)
from .processing import (
    Units,
    compute,
    normalize_state,
    parse_dt,
    queue_done,
    sort_workouts,
    workout_duration_minutes,
    workout_volume_kg,
)

_LOGGER = logging.getLogger(__name__)
LIBRARY_FIELDS_VERSION = 3  # 2: primaries, secondaries and muscleWeights; 3: openGym's curated muscle overrides

SCHEDULE_KEYS = ("dayPlan", "queue", "rotation", "week", "scheduleMode")
MAX_RATE_LIMIT_WAIT = 60  # seconds


class OpenGymCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Keeps the complete openGym history (normalised) and derived data."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: OpenGymApiClient) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=timedelta(minutes=minutes))
        self.client = client
        self.units = Units(metric=entry.options.get(CONF_UNIT_SYSTEM) != UNIT_IMPERIAL)
        self.statistics_enabled = entry.options.get(CONF_STATISTICS, DEFAULT_STATISTICS)
        self.account: dict[str, Any] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._db: dict[str, Any] = {}
        self._force_full = False
        self.history_changed = False
        self.last_sync_report: dict[str, Any] = {}

    # ----------------------------------------------------------- storage

    @property
    def workouts(self) -> list[dict[str, Any]]:
        """All stored workouts, newest first."""
        return self._db.get("model", {}).get("workouts", [])

    @property
    def body_entries(self) -> list[dict[str, Any]]:
        return self._db.get("model", {}).get("body", [])

    @property
    def routines(self) -> list[dict[str, Any]]:
        return self._db.get("model", {}).get("routines", [])

    @property
    def templates(self) -> dict[str, dict[str, Any]]:
        return self._db.get("model", {}).get("templates", {})

    @property
    def profile(self) -> dict[str, Any]:
        return self._db.get("model", {}).get("profile", {})

    @property
    def library_records(self) -> list[dict[str, Any]]:
        return self._db.get("library", {}).get("records", [])

    async def async_load(self, me: dict[str, Any]) -> None:
        self._db = await self._store.async_load() or {}
        self.account = (me or {}).get("user") or self._db.get("account", {})
        self._db["account"] = self.account

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self._db, 5)

    async def async_flush(self) -> None:
        await self._store.async_save(self._db)

    async def async_request_full_resync(self) -> None:
        """Forget the revision and the library cache, then download everything again."""
        self._force_full = True
        await self.async_request_refresh()

    # -------------------------------------------------------------- sync

    def _due(self, key: str, hours: float) -> bool:
        ts = parse_dt(self._db.get(key))
        return ts is None or dt_util.utcnow() - ts > timedelta(hours=hours)

    async def _refresh_library(self, force: bool, unknown_ids: list[str]) -> bool:
        """Keep the exercise bundle cached; download again when its hash changed. Returns True when it changed."""
        cached = self._db.get("library") or {}
        # Read the bundle again when a newer version keeps more fields of each exercise.
        force = force or (bool(cached.get("records")) and cached.get("fields") != LIBRARY_FIELDS_VERSION)
        if not force and cached.get("records") and not unknown_ids and not self._due("library_checked_at", LIBRARY_REFRESH_HOURS):
            return False
        if unknown_ids and not force and cached.get("records") and not self._due("library_checked_at", 1):
            return False  # unknown ids are probably custom or deleted exercises; do not hammer the server
        path = await self.client.get_library_bundle_path()
        self._db["library_checked_at"] = dt_util.utcnow().isoformat()
        name = path.rsplit("/", 1)[-1] if path else None
        if not force and cached.get("records") and name and name == cached.get("name"):
            return False
        try:
            name, records = await self.client.get_library(path)
        except OpenGymApiError as err:
            if cached.get("records"):
                _LOGGER.warning("openGym: could not refresh the exercise library, keeping %s: %s", cached.get("name"), err)
                return False
            from .library import load_snapshot

            name, records = "snapshot", await self.hass.async_add_executor_job(load_snapshot)
            _LOGGER.warning("openGym: exercise library unavailable (%s); using the bundled snapshot", err)
        self._db["library"] = {"name": name, "records": records, "fields": LIBRARY_FIELDS_VERSION}
        return True

    async def _fetch(self) -> bool:
        """Poll /rev and, when needed, the whole state. Returns True when the model changed."""
        rev = await self.client.get_rev()
        self._db["last_sync"] = dt_util.utcnow().isoformat()
        force = self._force_full
        self._force_full = False
        # A model stored by an older version lacks newer keys: rebuild it once.
        same = not force and "key_lifts" in (self._db.get("model") or {}) and rev.get("rev") == self._db.get("rev") and rev.get("wid") == self._db.get("wid")
        unknown = self._db.get("model", {}).get("unknown_exercise_ids") or []
        library_changed = await self._refresh_library(force, unknown if same else [])
        if same and not library_changed:
            self.last_sync_report = {"type": "unchanged", "rev": rev.get("rev"), "at": self._db["last_sync"]}
            return False

        data = await self.client.get_data()
        state = data.get("state") or {}
        if not library_changed and (unknown_now := self._unknown_ids(state)):
            if await self._refresh_library(False, unknown_now):
                _LOGGER.debug("openGym: library refreshed for %s", unknown_now)
        old_ids = {w["id"] for w in self.workouts}
        model = normalize_state(state, self.library_records)
        model["schedule"] = {k: state.get(k) for k in SCHEDULE_KEYS}
        model["schedule"]["queue_done"] = queue_done(state)
        self._db.update(model=model, rev=data.get("rev", rev.get("rev")), wid=data.get("wid", rev.get("wid")))
        self._db["full_sync"] = self._db["last_sync"]
        self.history_changed = True
        new_ids = [w["id"] for w in model["workouts"] if w["id"] not in old_ids]
        self.last_sync_report = {
            "type": "full",
            "rev": self._db["rev"],
            "workouts": len(model["workouts"]),
            "new": len(new_ids),
            "at": self._db["last_sync"],
        }
        if old_ids:  # not on the very first import
            self._fire_new_workouts(new_ids)
        return True

    def _unknown_ids(self, state: dict[str, Any]) -> list[str]:
        known = {str(r.get("id")) for r in self.library_records} | {str(c.get("id")) for c in state.get("customEx") or [] if isinstance(c, dict)}
        return sorted(
            {
                str(e.get("id"))
                for w in state.get("workouts") or []
                if isinstance(w, dict)
                for e in w.get("entries") or []
                if isinstance(e, dict) and e.get("id") and str(e.get("id")) not in known
            }
        )

    def _fire_new_workouts(self, new_ids: list[str]) -> None:
        by_id = {w["id"]: w for w in self.workouts}
        for wid in new_ids:
            w = by_id[wid]
            self.hass.bus.async_fire(
                EVENT_WORKOUT_ADDED,
                {
                    "config_entry_id": self.config_entry.entry_id,
                    "id": w["id"],
                    "title": w["title"],
                    "date": w.get("date") or w["start_time"][:10],
                    "start_time": w["start_time"],
                    # openGym's own total when present, else the Hevy-style sum of weight × reps
                    "volume": self.units.weight(w["volume_kg"] if w.get("volume_kg") is not None else workout_volume_kg(w), 1),
                    "volume_unit": self.units.weight_unit,
                    "duration_minutes": workout_duration_minutes(w),
                },
            )

    async def _async_update_data(self) -> dict[str, Any]:
        self.history_changed = False
        try:
            try:
                changed = await self._fetch()
            except OpenGymRateLimitError as err:
                wait = min(err.retry_after or 10, MAX_RATE_LIMIT_WAIT)
                _LOGGER.debug("openGym: rate limited, retrying in %ss", wait)
                await asyncio.sleep(wait)
                changed = await self._fetch()
        except OpenGymAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except OpenGymApiError as err:
            raise UpdateFailed(str(err)) from err

        if changed:
            await self.async_flush()
        else:
            self._save()
        return self._compute()

    def _compute(self) -> dict[str, Any]:
        now = dt_util.now()
        model = self._db.get("model", {})
        data = compute(
            self.workouts,
            self.templates,
            self.routines,
            self.body_entries,
            self.units,
            now,
            dt_util.get_default_time_zone(),
            schedule=model.get("schedule") or {},
            fatigue_events=model.get("fatigue_events") or [],
            last_trained_ms=model.get("last_trained") or {},
            sets_log=model.get("set_log") or {},
            first_weekday=0 if self.profile.get("first_day") == "sunday" else 1,
            planned=model.get("planned_sets") or {},
            effort=model.get("effort_log") or [],
            key_lift_ids=model.get("key_lifts") or [],
        )
        data["profile"] = self.profile
        data["sync"] = {
            "last_sync": self._db.get("last_sync"),
            "full_sync": self._db.get("full_sync"),
            "report": self.last_sync_report,
            "rev": self._db.get("rev"),
            "stored": len(self.workouts),
            "library": (self._db.get("library") or {}).get("name"),
            "library_exercises": len(self.library_records),
            "unknown_exercise_ids": model.get("unknown_exercise_ids", []),
        }
        return data

    def workout_by_id(self, workout_id: str) -> dict[str, Any] | None:
        return next((w for w in self.workouts if w["id"] == workout_id), None)

    def workouts_between(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        out = []
        for w in self.workouts:
            dt = parse_dt(w["start_time"])
            if dt and start <= dt < end:
                out.append(w)
        return sort_workouts(out)
