"""Turn openGym's state document into the internal model of Hevy to HA.

This module has no Home Assistant imports so it can be unit tested directly.

The output matches what Hevy to HA's ``processing.compute()`` expects, so the
sensors and cards can be shared almost 1:1:

* workout → ``{id, title, description, routine_id, start_time, end_time, updated_at,
  exercises:[{title, template_id, notes, superset_id, sets:[{type, weight_kg, reps,
  distance_meters, duration_seconds, rpe}]}]}`` plus openGym extras (``date``,
  ``volume_kg``, ``pr_template_ids``, ``heart_rate``, ``timezone``).
* template → ``{title, muscle_group, secondary_muscle_groups, equipment, type, is_custom}``.
* routine → ``{id, title, folder_id, exercises:[titles]}`` plus ``emoji`` and ``archived``.

Weights are kg, distances metres and durations seconds.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
import logging
from typing import Any

from .const import (
    MUSCLE_CARDIO,
    MUSCLE_OTHER,
    OPENGYM_BODY_FIELDS,
    OPENGYM_BODY_PART_MAP,
    OPENGYM_MUSCLE_MAP,
)

_LOGGER = logging.getLogger(__name__)

LB_TO_KG = 0.45359237
MI_TO_KM = 1.609344
REST = "rest"
ARCHIVE_FOLDERS = frozenset({"archive", "archived"})
NEXT_WORKOUT_LOOKAHEAD_DAYS = 14

_unknown_logged: set[str] = set()


# --------------------------------------------------------------- basics


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    number = _num(value)
    return None if number is None else int(round(number))


def ms_to_iso(value: Any) -> str | None:
    """openGym epoch milliseconds (sometimes with decimals) → ISO 8601 in UTC."""
    number = _num(value)
    if number is None or number <= 0:
        return None
    return datetime.fromtimestamp(number / 1000, UTC).isoformat()


def _log_unknown(kind: str, name: str) -> None:
    key = f"{kind}:{name}"
    if key not in _unknown_logged:
        _unknown_logged.add(key)
        _LOGGER.debug("Unknown openGym %s %r, mapped to %r; please report it so the table can grow", kind, name, MUSCLE_OTHER)


# --------------------------------------------------------------- muscles


def map_muscle(name: Any) -> str | None:
    """openGym muscle name → Hevy muscle group (``cardio``/``other`` outside the 17 groups)."""
    if not isinstance(name, str) or not name.strip():
        return None
    key = name.strip().lower()
    if key in OPENGYM_MUSCLE_MAP:
        return OPENGYM_MUSCLE_MAP[key]
    _log_unknown("muscle", key)
    return MUSCLE_OTHER


def map_body_part(name: Any) -> str:
    """openGym body part (``bp``) → Hevy muscle group, for custom exercises."""
    key = name.strip().lower() if isinstance(name, str) else ""
    if key in OPENGYM_BODY_PART_MAP:
        return OPENGYM_BODY_PART_MAP[key]
    if key:
        _log_unknown("body part", key)
    return MUSCLE_OTHER


def muscles_for(record: Mapping[str, Any]) -> tuple[str, list[str]]:
    """(primary, secondaries) for a library record or custom exercise, de-duplicated."""
    primary = map_muscle(record.get("tg")) or map_body_part(record.get("bp"))
    secondaries: list[str] = []
    for name in record.get("sm") or []:
        group = map_muscle(name)
        if group and group != primary and group not in secondaries:
            secondaries.append(group)
    return primary, secondaries


def exercise_type(record: Mapping[str, Any], has_timed_sets: bool = False) -> str:
    """Hevy exercise type from openGym's category, equipment and the logged sets."""
    if record.get("cat") == MUSCLE_CARDIO:
        return "distance_duration"
    if has_timed_sets:
        return "duration"
    if record.get("eq") == "body weight":
        return "bodyweight_reps"
    return "weight_reps"


# --------------------------------------------------------------- names


def _alias(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, list):
        return next((v.strip() for v in value if isinstance(v, str) and v.strip()), None)
    if isinstance(value, Mapping):
        return _alias(value.get("name") or value.get("n"))
    return None


def title_case(name: str) -> str:
    """'barbell bench press' → 'Barbell Bench Press' (keeps words that already hold capitals)."""
    return " ".join(w if any(c.isupper() for c in w) else w[:1].upper() + w[1:] for w in name.split(" "))


def display_names(state: Mapping[str, Any], library: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """Exercise id → the name the user sees: own name, then alias, then the library name."""
    names: dict[str, str] = {}
    for ex_id, record in library.items():
        if isinstance(record.get("n"), str):
            names[ex_id] = title_case(record["n"])
    for ex in state.get("customEx") or []:
        if isinstance(ex, Mapping) and ex.get("id") and isinstance(ex.get("n"), str):
            names[str(ex["id"])] = ex["n"]
    for source in ("exAliases", "exShownName"):  # exShownName wins
        mapping = state.get(source)
        if isinstance(mapping, Mapping):
            for ex_id, value in mapping.items():
                if alias := _alias(value):
                    names[str(ex_id)] = alias
    return names


# --------------------------------------------------------------- sets


def set_type(raw: Mapping[str, Any]) -> str:
    """warmup / failure / dropset / normal, like Hevy."""
    if raw.get("phase") == "warmup" or raw.get("warmup") is True:
        return "warmup"
    if raw.get("failure") is True:
        return "failure"
    if raw.get("drops"):
        return "dropset"
    return "normal"


def _weight_kg(value: Any, weights_in_lb: bool) -> float | None:
    number = _num(value)
    if number is None:
        return None
    return round(number * LB_TO_KG, 3) if weights_in_lb else number


def normalize_sets(raw_sets: Iterable[Any], weights_in_lb: bool = False, speed_in_mph: bool = False) -> list[dict[str, Any]]:
    """Completed sets in Hevy's format. Every drop of a dropset becomes its own ``dropset`` set."""
    sets: list[dict[str, Any]] = []
    for raw in raw_sets or []:
        if not isinstance(raw, Mapping) or raw.get("done") is not True:
            continue
        minutes, seconds = _num(raw.get("min")), _num(raw.get("sec"))
        duration = seconds if seconds is not None else (minutes * 60 if minutes is not None else None)
        km = _num(raw.get("km"))
        if km is None and minutes is not None and (speed := _num(raw.get("speed"))) is not None:
            km = round(speed * (MI_TO_KM if speed_in_mph else 1) * minutes / 60, 3)  # minutes at a speed
        rpe = _num(raw.get("rpe"))
        if rpe is None and (rir := _num(raw.get("rir"))) is not None:
            rpe = max(0.0, 10 - rir)
        sets.append(
            {
                "type": set_type(raw),
                "weight_kg": _weight_kg(raw.get("w"), weights_in_lb),
                "reps": _int(raw.get("r")),
                "distance_meters": round(km * 1000, 1) if km is not None else None,
                "duration_seconds": _int(duration),
                "rpe": rpe,
            }
        )
        for drop in raw.get("drops") or []:
            if isinstance(drop, Mapping) and (drop.get("w") is not None or drop.get("r") is not None):
                sets.append(
                    {
                        "type": "dropset",
                        "weight_kg": _weight_kg(drop.get("w"), weights_in_lb),
                        "reps": _int(drop.get("r")),
                        "distance_meters": None,
                        "duration_seconds": None,
                        "rpe": None,
                    }
                )
    return sets


# --------------------------------------------------------------- routines


def superset_index(routines: Iterable[Mapping[str, Any]]) -> dict[tuple[str, str], str]:
    """(routine id, exercise id) → superset id, from ``routine.ex[].sg``."""
    index: dict[tuple[str, str], str] = {}
    for routine in routines or []:
        rid = routine.get("id")
        for ex in routine.get("ex") or []:
            if isinstance(ex, Mapping) and ex.get("sg") not in (None, "", False) and rid and ex.get("id"):
                index[(str(rid), str(ex["id"]))] = f"{rid}:{ex['sg']}"
    return index


def normalize_routine(raw: Mapping[str, Any], names: Mapping[str, str]) -> dict[str, Any] | None:
    rid = raw.get("id")
    if not rid:
        return None
    folder = raw.get("folder") or None
    return {
        "id": str(rid),
        "title": raw.get("name") or "Untitled",
        "emoji": raw.get("emoji") or None,
        "folder_id": folder,
        "archived": isinstance(folder, str) and folder.strip().lower() in ARCHIVE_FOLDERS,
        "exercises": [
            names.get(str(ex.get("id")), str(ex.get("id")))
            for ex in raw.get("ex") or []
            if isinstance(ex, Mapping) and ex.get("id")
        ],
    }


# --------------------------------------------------------------- workouts


def normalize_workout(
    raw: Mapping[str, Any],
    names: Mapping[str, str],
    supersets: Mapping[tuple[str, str], str] | None = None,
    weights_in_lb: bool = False,
    speed_in_mph: bool = False,
) -> dict[str, Any] | None:
    wid = raw.get("id")
    start = ms_to_iso(raw.get("start"))
    if not wid or start is None:
        return None
    supersets = supersets or {}
    exercises = []
    for entry in raw.get("entries") or []:
        if not isinstance(entry, Mapping) or not entry.get("id"):
            continue
        ex_id = str(entry["id"])
        sets = normalize_sets(entry.get("sets") or [], weights_in_lb, speed_in_mph)
        if not sets:
            continue  # nothing completed
        rid = entry.get("rid") or raw.get("routineId")
        exercises.append(
            {
                "title": names.get(ex_id, ex_id),
                "template_id": ex_id,
                "notes": entry.get("note") or None,
                "superset_id": supersets.get((str(rid), ex_id)) if rid else None,
                "sets": sets,
            }
        )
    hr = raw.get("hr") if isinstance(raw.get("hr"), Mapping) else None
    return {
        "id": str(wid),
        "title": raw.get("name") or "Workout",
        "description": raw.get("note") or "",
        "routine_id": raw.get("routineId"),
        "start_time": start,
        "end_time": ms_to_iso(raw.get("end")),
        "updated_at": ms_to_iso(raw.get("_ts")) or ms_to_iso(raw.get("end")) or start,
        "exercises": exercises,
        # openGym extras
        "date": raw.get("d"),
        "timezone": raw.get("tz"),
        "volume_kg": _weight_kg(raw.get("vol"), weights_in_lb),
        "pr_template_ids": [str(p) for p in raw.get("prs") or []],
        "heart_rate": {"avg": _num(hr.get("avg")), "max": _num(hr.get("max"))} if hr else None,
        "body_weight_kg": _weight_kg(raw.get("bw"), weights_in_lb),
    }


def sort_workouts(workouts: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Newest first."""
    return sorted(workouts, key=lambda w: w["start_time"], reverse=True)


# --------------------------------------------------------------- templates


def build_templates(
    library: Mapping[str, Mapping[str, Any]],
    custom_ex: Iterable[Mapping[str, Any]],
    names: Mapping[str, str],
    timed_ids: Iterable[str] = (),
    used_ids: Iterable[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Hevy-style templates for the exercises that matter (``used_ids``, or the whole library)."""
    timed = set(timed_ids)
    custom = {str(ex["id"]): ex for ex in custom_ex or [] if isinstance(ex, Mapping) and ex.get("id")}
    wanted = set(used_ids) if used_ids is not None else set(library) | set(custom)
    templates: dict[str, dict[str, Any]] = {}
    for ex_id in sorted(wanted):
        record = custom.get(ex_id) or library.get(ex_id)
        if record is None:
            templates[ex_id] = {
                "title": names.get(ex_id, ex_id),
                "muscle_group": MUSCLE_OTHER,
                "secondary_muscle_groups": [],
                "equipment": None,
                "type": "duration" if ex_id in timed else "weight_reps",
                "is_custom": False,
            }
            continue
        is_custom = ex_id in custom
        if is_custom:
            primary, secondaries = map_body_part(record.get("bp")), []
        else:
            primary, secondaries = muscles_for(record)
        templates[ex_id] = {
            "title": names.get(ex_id) or title_case(str(record.get("n") or ex_id)),
            "muscle_group": primary,
            "secondary_muscle_groups": secondaries,
            "equipment": record.get("eq"),
            "type": exercise_type(record, ex_id in timed),
            "is_custom": is_custom,
        }
    return templates


# --------------------------------------------------------------- body


def normalize_body(state: Mapping[str, Any], weights_in_lb: bool = False) -> list[dict[str, Any]]:
    """One entry per day: ``{date, body_weight, body_fat, neck, …}`` (weights in kg), newest first."""
    days: dict[str, dict[str, Any]] = {}
    for item in state.get("bodyweight") or []:
        if not isinstance(item, Mapping) or not isinstance(item.get("d"), str):
            continue
        weight = item.get("w")
        ins = [i for i in item.get("ins") or [] if isinstance(i, Mapping) and _num(i.get("w")) is not None]
        if ins:
            weight = max(ins, key=lambda i: _num(i.get("at")) or _num(i.get("t")) or 0).get("w")
        if (kg := _weight_kg(weight, weights_in_lb)) is not None:
            days.setdefault(item["d"], {"date": item["d"]})["body_weight"] = kg
    for item in state.get("measurements") or []:
        if not isinstance(item, Mapping) or not isinstance(item.get("d"), str):
            continue
        for field, (key, _name, _kind) in OPENGYM_BODY_FIELDS.items():
            if field == "weight":
                continue
            if (value := _num(item.get(field))) is not None:
                days.setdefault(item["d"], {"date": item["d"]})[key] = value
    return sorted(days.values(), key=lambda e: e["date"], reverse=True)


# --------------------------------------------------------------- schedule


def _js_weekday(day: date) -> int:
    """JavaScript getDay(): 0 = Sunday."""
    return (day.weekday() + 1) % 7


def _lookup(mapping: Any, key: Any) -> Any:
    if isinstance(mapping, Mapping):
        return mapping.get(str(key), mapping.get(key)) if isinstance(key, int) else mapping.get(key)
    if isinstance(mapping, list) and isinstance(key, int) and 0 <= key < len(mapping):
        return mapping[key]
    return None


def _planned_for(state: Mapping[str, Any], day: date) -> tuple[str | None, str | None]:
    """(routine id or 'rest', source) from the calendar plans for one day."""
    if value := _lookup(state.get("dayPlan"), day.isoformat()):
        return str(value), "dayPlan"
    if value := _lookup(state.get("week"), _js_weekday(day)):
        return str(value), "week"
    return None, None


def plan_next(state: Mapping[str, Any], routines: Mapping[str, Mapping[str, Any]], today: date, last_routine_id: str | None) -> dict[str, Any]:
    """The next workout, in openGym's own order: dayPlan[today], queue, rotation, week[weekday], then Hevy's fallback.

    Returns ``{routine_id, source, is_rest_day, days_until_next_workout, rotation_position, rotation_total}``.
    """
    rotation = state.get("rotation") if isinstance(state.get("rotation"), Mapping) else {}
    sequence = [str(s) for s in rotation.get("sequence") or []]
    at = _int(rotation.get("at"))
    position = at % len(sequence) if sequence and at is not None else None
    result: dict[str, Any] = {
        "routine_id": None,
        "source": None,
        "is_rest_day": False,
        "days_until_next_workout": None,
        "rotation_position": position + 1 if position is not None else None,
        "rotation_total": len(sequence) or None,
    }

    day_plan = _lookup(state.get("dayPlan"), today.isoformat())
    queue = [str(q) for q in ((state.get("queue") or {}).get("ids") or []) if q] if isinstance(state.get("queue"), Mapping) else []
    week_today = _lookup(state.get("week"), _js_weekday(today))

    if day_plan:
        result.update(routine_id=str(day_plan), source="dayPlan")
    elif queue:
        result.update(routine_id=queue[0], source="queue")
    elif position is not None:
        result.update(routine_id=sequence[position], source="rotation")
    elif week_today:
        result.update(routine_id=str(week_today), source="week")
    else:
        ordered = list(routines)
        if ordered:
            idx = ordered.index(last_routine_id) if last_routine_id in routines else None
            result.update(routine_id=ordered[0] if idx is None else ordered[(idx + 1) % len(ordered)], source="fallback")
        return result

    if result["routine_id"] != REST:
        result["days_until_next_workout"] = 0
        return result

    # Today is a rest day: find the first training day.
    result["is_rest_day"] = True
    if result["source"] == "rotation" and position is not None:
        for step in range(1, len(sequence)):
            candidate = sequence[(position + step) % len(sequence)]
            if candidate != REST:
                result.update(routine_id=candidate, days_until_next_workout=step)
                return result
        result["routine_id"] = None
        return result
    for step in range(1, NEXT_WORKOUT_LOOKAHEAD_DAYS + 1):
        planned, _source = _planned_for(state, today + timedelta(days=step))
        if planned and planned != REST:
            result.update(routine_id=planned, days_until_next_workout=step)
            return result
    result["routine_id"] = None
    return result


# --------------------------------------------------------------- state


def profile(state: Mapping[str, Any]) -> dict[str, Any]:
    """Settings the integration and the cards use as defaults."""
    week_start = _int(state.get("weekStart"))
    body = state.get("body") or state.get("sex")
    return {
        "unit": state.get("unit") if state.get("unit") in ("kg", "lb") else None,
        "first_day": "sunday" if week_start == 0 else "monday",
        "body": body if body in ("male", "female") else "male",
        "lang": state.get("lang"),
        "measure_unit": state.get("measureUnit") or "cm",
        "schedule_mode": state.get("scheduleMode"),
    }


def normalize_state(
    state: Mapping[str, Any],
    library_records: Iterable[Mapping[str, Any]],
    weights_in_lb: bool = False,
) -> dict[str, Any]:
    """openGym state + exercise library → the internal model (workouts newest first)."""
    library = {str(r["id"]): r for r in library_records or [] if isinstance(r, Mapping) and r.get("id")}
    names = display_names(state, library)
    raw_routines = [r for r in state.get("routines") or [] if isinstance(r, Mapping)]
    supersets = superset_index(raw_routines)
    speed_in_mph = str(state.get("speedUnit") or "").lower() in ("mph", "mi/h")

    workouts = []
    for raw in state.get("workouts") or []:
        if isinstance(raw, Mapping) and (w := normalize_workout(raw, names, supersets, weights_in_lb, speed_in_mph)):
            workouts.append(w)
    workouts = sort_workouts(workouts)

    used = {ex["template_id"] for w in workouts for ex in w["exercises"]}
    used |= {str(ex.get("id")) for r in raw_routines for ex in r.get("ex") or [] if isinstance(ex, Mapping) and ex.get("id")}
    timed = {
        str(e.get("id"))
        for raw in state.get("workouts") or []
        if isinstance(raw, Mapping)
        for e in raw.get("entries") or []
        if isinstance(e, Mapping) and any(isinstance(s, Mapping) and s.get("sec") is not None for s in e.get("sets") or [])
    }
    routines = [r for raw in raw_routines if (r := normalize_routine(raw, names))]
    return {
        "workouts": workouts,
        "templates": build_templates(library, state.get("customEx") or [], names, timed, used),
        "routines": routines,
        "body": normalize_body(state, weights_in_lb),
        "profile": profile(state),
        "unknown_exercise_ids": sorted(i for i in used if i not in library and i not in {str(c.get("id")) for c in state.get("customEx") or [] if isinstance(c, Mapping)}),
    }
