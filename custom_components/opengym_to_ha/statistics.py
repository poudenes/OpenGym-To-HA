"""Backfill Home Assistant long-term statistics from the full openGym history.

Creates external statistics (usable in the Statistics graph card and the
history panel) with the correct historical timestamps:

  opengym_to_ha:workouts      workouts per hour   (sum)
  opengym_to_ha:volume        lifted volume       (sum, kg/lbs)
  opengym_to_ha:duration      training time       (sum, minutes)
  opengym_to_ha:sets          sets                (sum)
  opengym_to_ha:body_weight   body weight         (mean, kg/lbs)
"""

from __future__ import annotations

from datetime import datetime, time
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CONF_STATS_SUFFIX, DOMAIN
from .coordinator import OpenGymCoordinator
from .processing import parse_dt, workout_duration_minutes, workout_volume_kg

_LOGGER = logging.getLogger(__name__)


def _metadata(statistic_id: str, name: str, unit: str | None, *, mean: bool, unit_class: str | None) -> dict[str, Any]:
    """Build StatisticMetaData compatible with old and new HA versions."""
    from homeassistant.components.recorder.models import StatisticMetaData

    fields = getattr(StatisticMetaData, "__annotations__", {})
    meta: dict[str, Any] = {
        "source": DOMAIN,
        "statistic_id": statistic_id,
        "name": name,
        "unit_of_measurement": unit,
        "has_sum": not mean,
    }
    if "mean_type" in fields:
        from homeassistant.components.recorder.models import StatisticMeanType

        meta["mean_type"] = StatisticMeanType.ARITHMETIC if mean else StatisticMeanType.NONE
    if "has_mean" in fields:
        meta["has_mean"] = mean
    if "unit_class" in fields:
        meta["unit_class"] = unit_class
    return meta


def _hour(dt: datetime) -> datetime:
    return dt.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)


def _sum_rows(points: dict[datetime, float]) -> list[dict[str, Any]]:
    rows, running = [], 0.0
    for start in sorted(points):
        running += points[start]
        rows.append({"start": start, "state": round(points[start], 2), "sum": round(running, 2)})
    return rows


async def async_import_statistics(hass: HomeAssistant, coordinator: OpenGymCoordinator) -> None:
    """(Re)write all openGym statistics. Safe to call repeatedly."""
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import async_add_external_statistics
    except ImportError:  # recorder not available
        return

    units = coordinator.units
    workouts: dict[datetime, float] = {}
    volume: dict[datetime, float] = {}
    duration: dict[datetime, float] = {}
    sets: dict[datetime, float] = {}
    for w in coordinator.workouts:
        start = parse_dt(w["start_time"])
        if start is None:
            continue
        h = _hour(start)
        workouts[h] = workouts.get(h, 0) + 1
        volume[h] = volume.get(h, 0) + (units.weight(workout_volume_kg(w), 2) or 0)
        duration[h] = duration.get(h, 0) + (workout_duration_minutes(w) or 0)
        sets[h] = sets.get(h, 0) + sum(len(ex["sets"]) for ex in w["exercises"])

    tz = dt_util.get_default_time_zone()
    weights: list[dict[str, Any]] = []
    for entry in coordinator.body_entries:
        kg = entry.get("body_weight")
        day = entry.get("date")
        if not isinstance(kg, (int, float)) or not isinstance(day, str):
            continue
        try:
            local_noon = datetime.combine(datetime.fromisoformat(day).date(), time(12), tz)
        except ValueError:
            continue
        value = units.weight(float(kg), 2)
        weights.append({"start": _hour(local_noon), "mean": value, "min": value, "max": value})

    series = [
        ("workouts", "openGym workouts", None, False, None, _sum_rows(workouts)),
        ("volume", "openGym volume", units.weight_unit, False, "mass", _sum_rows(volume)),
        ("duration", "openGym training time", "min", False, "duration", _sum_rows(duration)),
        ("sets", "openGym sets", None, False, None, _sum_rows(sets)),
        ("body_weight", "openGym body weight", units.weight_unit, True, "mass", sorted(weights, key=lambda r: r["start"])),
    ]

    suffix = coordinator.config_entry.data.get(CONF_STATS_SUFFIX, "")
    label = f" ({coordinator.account.get('name') or 'account'})" if suffix else ""
    ids = [f"{DOMAIN}:{key}{suffix}" for key, *_ in series]
    recorder = get_instance(hass)
    # Clear first so deleted workouts and unit changes do not leave stale rows behind.
    # The recorder queue is FIFO, so the clear runs before the imports below.
    recorder.async_clear_statistics(ids)

    for key, name, unit, mean, unit_class, rows in series:
        if not rows:
            continue
        meta = _metadata(f"{DOMAIN}:{key}{suffix}", name + label, unit, mean=mean, unit_class=unit_class)
        try:
            async_add_external_statistics(hass, meta, rows)
        except Exception:  # noqa: BLE001 - never let statistics break the integration
            _LOGGER.exception("openGym: could not import statistics for %s", key)
    _LOGGER.debug("openGym: statistics imported (%d workouts)", sum(workouts.values()))
