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
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
import logging
from typing import Any

from .const import (
    MUSCLE_CARDIO,
    MUSCLE_OTHER,
    OPENGYM_BODY_FIELDS,
    OPENGYM_BODY_PART_MAP,
    OPENGYM_MUSCLE_MAP,
)
from .effort import effort_log, effort_summary
from .fatigue import (
    fatigue_by_group,
    last_trained,
    muscle_fatigue,
    muscle_sets,
    muscle_strength,
    planned_sets,
    set_log,
    strength_by_group,
    workout_stimuli,
)

_LOGGER = logging.getLogger(__name__)

KG_TO_LBS = 2.20462
M_TO_KM = 0.001
M_TO_MI = 0.000621371
WORKING_SETS = ("normal", "dropset", "failure")
MUSCLE_DUE_THRESHOLD_DAYS = 3
MUSCLE_LOAD_PERIODS = {"7d": timedelta(days=7), "30d": timedelta(days=30)}
SECONDARY_MUSCLE_FACTOR = 0.5
BODY_HISTORY_IN_ATTRIBUTES = 30
BODY_FIELDS_BY_KEY = {key: (key, name, kind) for key, name, kind in OPENGYM_BODY_FIELDS.values()}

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


def parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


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


def _emoji(value: Any) -> str | None:
    """openGym's routine "emoji" can also be an icon name such as "figureStrength": keep real emoji only."""
    text = str(value or "").strip()
    if not text or any(c.isascii() and c.isalnum() for c in text):
        return None
    return text


def normalize_routine(raw: Mapping[str, Any], names: Mapping[str, str]) -> dict[str, Any] | None:
    rid = raw.get("id")
    if not rid:
        return None
    folder = raw.get("folder") or None
    return {
        "id": str(rid),
        "title": raw.get("name") or "Untitled",
        "emoji": _emoji(raw.get("emoji")),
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


def _workout_routine_ids(workout: Mapping[str, Any]) -> list[str]:
    ids = workout.get("routineIds")
    if isinstance(ids, list):
        return [str(i) for i in ids]
    return [str(workout["routineId"])] if workout.get("routineId") else []


def _name_matches(workout_name: Any, routine_name: str | None) -> bool:
    """openGym names a combined session "A + B"; a part counts as that routine."""
    if not routine_name:
        return False
    name = str(workout_name or "")
    return (
        name == routine_name
        or name.startswith(f"{routine_name} + ")
        or name.endswith(f" + {routine_name}")
        or f" + {routine_name} + " in name
    )


def queue_done(state: Mapping[str, Any]) -> list[str]:
    """Queue entries openGym counts as done, so "next" skips them (mirrors openGym's own queue check).

    An entry is done when a workout of that routine started after the queue was set (``since``) or,
    unless the queue is ``strict``, a workout of it with the same name was logged on or after ``startsOn``.
    """
    queue = state.get("queue")
    if not isinstance(queue, Mapping) or not isinstance(queue.get("ids"), list):
        return []
    since = _num(queue.get("since")) or 0
    strict = queue.get("strict") is True
    if strict and not since > 0:
        return []
    starts_on = queue.get("startsOn") if isinstance(queue.get("startsOn"), str) else None
    if starts_on is None and since > 0:
        starts_on = datetime.fromtimestamp(since / 1000).date().isoformat()
    if starts_on is None:
        return []
    names = {str(r.get("id")): r.get("name") for r in state.get("routines") or [] if isinstance(r, Mapping)}
    workouts = [w for w in state.get("workouts") or [] if isinstance(w, Mapping)]
    done = []
    for rid in (str(i) for i in queue["ids"]):
        for w in workouts:
            if rid not in _workout_routine_ids(w):
                continue
            if (since > 0 and (_num(w.get("start")) or 0) >= since) or (
                not strict and str(w.get("d") or "") >= starts_on and _name_matches(w.get("name"), names.get(rid))
            ):
                done.append(rid)
                break
    return done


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
    done = set(state.get("queue_done") or [])
    queue = [str(q) for q in ((state.get("queue") or {}).get("ids") or []) if q and str(q) not in done] if isinstance(state.get("queue"), Mapping) else []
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


KEY_LIFTS_MAX = 6


def key_lifts(state: Mapping[str, Any]) -> list[str]:
    """openGym's key lifts (lib/key-lifts.ts): unique exercise ids, at most six."""
    out: list[str] = []
    raw = state.get("keyLifts")
    for ex_id in raw if isinstance(raw, list) else []:
        if isinstance(ex_id, str) and ex_id and ex_id not in out:
            out.append(ex_id)
            if len(out) >= KEY_LIFTS_MAX:
                break
    return out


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
    records = {**library, **{str(c["id"]): c for c in state.get("customEx") or [] if isinstance(c, Mapping) and c.get("id")}}
    return {
        "fatigue_events": workout_stimuli(state.get("workouts") or [], records, weights_in_lb),
        "last_trained": last_trained(state.get("workouts") or [], records),
        "set_log": set_log(state.get("workouts") or [], records),
        "planned_sets": planned_sets(state, records, names),
        "effort_log": effort_log(state.get("workouts") or [], records, weights_in_lb),
        "key_lifts": key_lifts(state),
        "workouts": workouts,
        "templates": build_templates(library, state.get("customEx") or [], names, timed, used),
        "routines": routines,
        "body": normalize_body(state, weights_in_lb),
        "profile": profile(state),
        "unknown_exercise_ids": sorted(i for i in used if i not in library and i not in {str(c.get("id")) for c in state.get("customEx") or [] if isinstance(c, Mapping)}),
    }


# ================================================================ compute (from Hevy to HA)

# ----------------------------------------------------------------- units


@dataclass(frozen=True)
class Units:
    metric: bool = True

    @property
    def weight_unit(self) -> str:
        return "kg" if self.metric else "lbs"

    @property
    def distance_unit(self) -> str:
        return "km" if self.metric else "mi"

    def weight(self, kg: float | None, digits: int = 2) -> float | None:
        if kg is None:
            return None
        return round(kg if self.metric else kg * KG_TO_LBS, digits)

    def distance(self, meters: float | None, digits: int = 2) -> float | None:
        if meters is None:
            return None
        return round(meters * (M_TO_KM if self.metric else M_TO_MI), digits)


# --------------------------------------------------------------- helpers


def _fmt_num(value: float) -> str:
    return f"{value:g}" if value == int(value) else f"{value:.2f}".rstrip("0").rstrip(".")


def format_duration(seconds: int | None) -> str:
    if not seconds:
        return "0s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


def best_set_string(sets: list[dict[str, Any]], units: Units) -> str:
    if not sets:
        return "No sets"
    has_weight = any(s.get("weight_kg") is not None for s in sets)
    has_distance = any(s.get("distance_meters") is not None for s in sets)
    if has_distance and not has_weight:
        best = max(sets, key=lambda s: s.get("distance_meters") or 0)
        dist = units.distance(best.get("distance_meters"))
        if best.get("duration_seconds"):
            return f"{_fmt_num(dist or 0)} {units.distance_unit} in {format_duration(best['duration_seconds'])}"
        return f"{_fmt_num(dist or 0)} {units.distance_unit}"
    if not has_weight and any(s.get("duration_seconds") for s in sets):
        return format_duration(max(s.get("duration_seconds") or 0 for s in sets))
    best = max(sets, key=lambda s: (s.get("weight_kg") or 0, s.get("reps") or 0))
    weight = units.weight(best.get("weight_kg"))
    reps = best.get("reps")
    if weight is not None and reps:
        return f"{_fmt_num(weight)} {units.weight_unit} × {reps}"
    if weight is not None:
        return f"{_fmt_num(weight)} {units.weight_unit}"
    if reps:
        return f"{reps} reps"
    return "No data"


def workout_volume_kg(workout: dict[str, Any]) -> float:
    total = 0.0
    for ex in workout["exercises"]:
        for s in ex["sets"]:
            if s.get("weight_kg") is not None and s.get("reps") is not None:
                total += s["weight_kg"] * s["reps"]
    return total


def workout_duration_minutes(workout: dict[str, Any]) -> float | None:
    start, end = parse_dt(workout.get("start_time")), parse_dt(workout.get("end_time"))
    if start is None or end is None:
        return None
    return round((end - start).total_seconds() / 60, 1)


def _convert_sets(sets: list[dict[str, Any]], units: Units) -> list[dict[str, Any]]:
    return [
        {
            "type": s.get("type", "normal"),
            "weight": units.weight(s.get("weight_kg")),
            "weight_unit": units.weight_unit,
            "reps": s.get("reps"),
            "duration_seconds": s.get("duration_seconds"),
            "distance": units.distance(s.get("distance_meters")),
            "distance_unit": units.distance_unit,
            "rpe": s.get("rpe"),
        }
        for s in sets
    ]


def exercise_summary(ex: dict[str, Any], units: Units) -> dict[str, Any]:
    sets = ex["sets"]
    reps = sum(s.get("reps") or 0 for s in sets)
    dur = sum(s.get("duration_seconds") or 0 for s in sets)
    dist_m = sum(s.get("distance_meters") or 0 for s in sets if s.get("distance_meters") is not None)
    has_dist = any(s.get("distance_meters") is not None for s in sets)
    return {
        "name": ex["title"],
        "exercise_template_id": ex.get("template_id"),
        "sets": _convert_sets(sets, units),
        "best_set": best_set_string(sets, units),
        "total_reps": reps or None,
        "total_duration_seconds": dur or None,
        "total_distance": units.distance(dist_m) if has_dist else None,
        "distance_unit": units.distance_unit if has_dist else None,
        "notes": ex.get("notes"),
    }


# ------------------------------------------------------------------ streak


def current_streak(dates: set[date], today: date) -> int:
    """Consecutive days with workouts, allowing one rest day between sessions."""
    if not dates:
        return 0
    ordered = sorted(dates, reverse=True)
    if ordered[0] not in (today, today - timedelta(days=1)):
        return 0
    streak = (today - ordered[0]).days + 1
    last = ordered[0]
    for d in ordered[1:]:
        gap = (last - d).days
        if gap > 2:
            break
        streak += gap
        last = d
    return streak


# ---------------------------------------------------------------- compute


def compute(
    workouts: list[dict[str, Any]],
    templates: dict[str, dict[str, Any]],
    routines: list[dict[str, Any]],
    body_entries: list[dict[str, Any]],
    units: Units,
    now: datetime,
    tz: tzinfo,
    workout_count: int | None = None,
    schedule: Mapping[str, Any] | None = None,
    fatigue_events: list[dict[str, Any]] | None = None,
    last_trained_ms: Mapping[str, float] | None = None,
    sets_log: Mapping[str, Any] | None = None,
    first_weekday: int = 1,
    planned: Mapping[str, Any] | None = None,
    effort: list[dict[str, Any]] | None = None,
    key_lift_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compute everything the entities need from the full workout history.

    ``workouts`` must be sorted newest first; ``now`` must be timezone aware.
    """
    local = lambda dt: dt.astimezone(tz)  # noqa: E731
    today = local(now).date()
    week_ago = now - timedelta(days=7)
    wu = units.weight_unit

    parsed = [(w, parse_dt(w["start_time"])) for w in workouts]
    parsed = [(w, dt) for w, dt in parsed if dt is not None]
    last = parsed[0][0] if parsed else None
    last_dt = parsed[0][1] if parsed else None

    # --- history: dates + per-day summaries (all workouts, compact)
    summaries: dict[str, dict[str, Any]] = {}
    dates: set[date] = set()
    for w, dt in reversed(parsed):  # oldest first so same-day titles keep order
        day = local(dt).date()
        dates.add(day)
        key = day.isoformat()
        vol = units.weight(workout_volume_kg(w), 1) or 0.0
        dur = workout_duration_minutes(w) or 0.0
        sets = sum(len(ex["sets"]) for ex in w["exercises"])
        if key in summaries:
            s = summaries[key]
            s["title"] = f"{s['title']} + {w['title']}"
            s["duration_minutes"] = round(s["duration_minutes"] + dur, 1)
            s["total_volume"] = round(s["total_volume"] + vol, 1)
            s["exercise_count"] += len(w["exercises"])
            s["set_count"] += sets
            s["workouts"] += 1
        else:
            summaries[key] = {
                "title": w["title"],
                "duration_minutes": dur,
                "total_volume": vol,
                "total_volume_unit": wu,
                "exercise_count": len(w["exercises"]),
                "set_count": sets,
                "workouts": 1,
            }

    weekly = [(w, dt) for w, dt in parsed if dt > week_ago]

    # --- last workout
    last_summary: dict[str, Any] = {}
    if last:
        last_summary = {
            "id": last["id"],
            "title": last["title"],
            "date": last["start_time"],
            "end_time": last["end_time"],
            "description": last["description"] or None,
            "duration_minutes": workout_duration_minutes(last),
            "total_volume": units.weight(workout_volume_kg(last), 1),
            "total_volume_unit": wu,
            "exercise_count": len(last["exercises"]),
            "set_count": sum(len(ex["sets"]) for ex in last["exercises"]),
            "exercises": [exercise_summary(ex, units) for ex in last["exercises"]],
            "heart_rate_avg": (last.get("heart_rate") or {}).get("avg"),
            "heart_rate_max": (last.get("heart_rate") or {}).get("max"),
            "routine_id": last.get("routine_id"),
        }

    return {
        "workout_count": workout_count if workout_count is not None else len(parsed),
        "history_count": len(parsed),
        "first_workout_date": parsed[-1][0]["start_time"] if parsed else None,
        "last_workout_date": last["start_time"] if last else None,
        "last_workout_title": last["title"] if last else None,
        "last_workout": last_summary,
        "weekly_workout_count": len(weekly),
        "worked_out_today": bool(last_dt and local(last_dt).date() == today),
        "worked_out_this_week": bool(weekly),
        "current_streak": current_streak(dates, today),
        "workout_dates": sorted(d.isoformat() for d in dates),
        "workout_summaries": summaries,
        "muscle_groups": {
            **_muscle_groups(parsed, templates, now),
            "muscle_fatigue": fatigue_by_group(muscle_fatigue(fatigue_events or [], now.timestamp() * 1000)),
            "muscle_strength": strength_by_group(muscle_strength(last_trained_ms or {}, now.timestamp() * 1000)),
            "muscle_sets": muscle_sets(
                sets_log or {},
                now.timestamp() * 1000,
                today,
                first_weekday,
                {ex_id: t.get("title") for ex_id, t in templates.items()},
            ),
            "muscle_planned": dict(planned or {}),
        },
        "weekly_volume": _weekly_volume(weekly, templates, units, now),
        "weekly_distance": _weekly_distance(weekly, units, now),
        "effort": effort_summary(effort or [], now.timestamp() * 1000, first_weekday),
        "exercises": _exercises(parsed, templates, units, key_lift_ids or []),
        "workout_ids": [w["id"] for w, _dt in parsed],
        "next_workout": _next_workout(last, routines, schedule or {}, today),
        "last_workout_heart_rate": (last.get("heart_rate") or {}) if last else {},
        "body": summarize_body(body_entries),
        "units": {"weight": wu, "distance": units.distance_unit},
    }


def _muscle_groups(parsed, templates, now: datetime) -> dict[str, Any]:
    last_trained: dict[str, datetime] = {}
    for w, dt in parsed:
        for ex in w["exercises"]:
            t = templates.get(ex.get("template_id") or "")
            if not t:
                continue
            for group in [t.get("muscle_group"), *t.get("secondary_muscle_groups", [])]:
                if group and (group not in last_trained or dt > last_trained[group]):
                    last_trained[group] = dt
    primary: list[str] = []
    secondary: list[str] = []
    if parsed:
        for ex in parsed[0][0]["exercises"]:
            t = templates.get(ex.get("template_id") or "")
            if not t:
                continue
            if t.get("muscle_group") and t["muscle_group"] not in primary:
                primary.append(t["muscle_group"])
            for g in t.get("secondary_muscle_groups", []):
                if g not in secondary:
                    secondary.append(g)
    days = {g: max(0, (now - dt).days) for g, dt in last_trained.items()}
    load: dict[str, Any] = {}
    load_exercises: dict[str, Any] = {}
    for key, period in MUSCLE_LOAD_PERIODS.items():
        load[key], load_exercises[key] = _muscle_load(parsed, templates, now - period)
    return {
        "last_workout_primary_groups": primary,
        "last_workout_secondary_groups": secondary,
        "last_workout_date": parsed[0][0]["start_time"] if parsed else None,
        "days_since_last": dict(sorted(days.items())),
        "muscles_due": sorted(g for g, d in days.items() if d >= MUSCLE_DUE_THRESHOLD_DAYS),
        "muscle_load": load,
        "muscle_load_exercises": load_exercises,
    }


def _muscle_load(parsed, templates, since: datetime) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """Working sets per muscle group since a moment: a primary muscle counts a set fully, a secondary one half."""
    sets: dict[str, float] = {}
    exercises: dict[str, dict[str, dict[str, Any]]] = {}
    total = 0
    workouts = 0
    for w, dt in parsed:
        if dt <= since:
            continue
        workouts += 1
        for ex in w["exercises"]:
            n = sum(1 for s in ex["sets"] if s.get("type", "normal") in WORKING_SETS)
            if not n:
                continue
            total += n
            t = templates.get(ex.get("template_id") or "")
            if not t:
                continue
            roles = [(t.get("muscle_group"), 1.0, "primary")]
            roles += [(g, SECONDARY_MUSCLE_FACTOR, "secondary") for g in t.get("secondary_muscle_groups", [])]
            seen: set[str] = set()
            for group, factor, role in roles:
                if not group or group in seen:
                    continue
                seen.add(group)
                sets[group] = sets.get(group, 0.0) + n * factor
                item = exercises.setdefault(group, {}).setdefault(ex["title"], {"exercise": ex["title"], "sets": 0, "role": role})
                item["sets"] += n
    summary = {
        "sets": {g: round(v, 1) for g, v in sorted(sets.items(), key=lambda kv: (-kv[1], kv[0]))},
        "total_sets": total,
        "workouts": workouts,
    }
    breakdown = {
        g: sorted(items.values(), key=lambda i: (i["role"] != "primary", -i["sets"], i["exercise"]))
        for g, items in sorted(exercises.items())
    }
    return summary, breakdown


def _weekly_volume(weekly, templates, units: Units, now: datetime) -> dict[str, Any]:
    by_group: dict[str, float] = {}
    breakdown: dict[str, list[dict[str, Any]]] = {}
    total = 0.0
    total_sets = 0
    for w, _dt in weekly:
        for ex in w["exercises"]:
            t = templates.get(ex.get("template_id") or "")
            group = t.get("muscle_group") if t else None
            if not group:
                continue
            vol = 0.0
            n = 0
            for s in ex["sets"]:
                if s.get("type", "normal") not in WORKING_SETS:
                    continue
                if s.get("weight_kg") is None or s.get("reps") is None:
                    continue
                vol += (units.weight(s["weight_kg"], 4) or 0) * s["reps"]
                n += 1
            if vol <= 0:
                continue
            by_group[group] = by_group.get(group, 0) + vol
            total += vol
            total_sets += n
            items = breakdown.setdefault(group, [])
            for item in items:
                if item["exercise"] == ex["title"]:
                    item["volume"] = round(item["volume"] + vol, 1)
                    item["sets"] += n
                    break
            else:
                items.append({"exercise": ex["title"], "volume": round(vol, 1), "sets": n})
    return {
        "total_volume": round(total, 1),
        "unit": units.weight_unit,
        "period_start": (now - timedelta(days=7)).isoformat(),
        "period_end": now.isoformat(),
        "total_sets": total_sets,
        "total_workouts": len(weekly),
        "muscle_groups": {g: round(v, 1) for g, v in by_group.items()},
        "exercise_breakdown": breakdown,
    }


def _weekly_distance(weekly, units: Units, now: datetime) -> dict[str, Any]:
    per_ex: dict[str, float] = {}
    for w, _dt in weekly:
        for ex in w["exercises"]:
            for s in ex["sets"]:
                if s.get("type", "normal") in WORKING_SETS and s.get("distance_meters") is not None:
                    per_ex[ex["title"]] = per_ex.get(ex["title"], 0) + s["distance_meters"]
    return {
        "total_distance": units.distance(sum(per_ex.values())) or 0,
        "distance_unit": units.distance_unit,
        "exercise_breakdown": {k: units.distance(v) for k, v in per_ex.items()},
        "period_start": (now - timedelta(days=7)).isoformat(),
        "period_end": now.isoformat(),
    }


E1RM_REP_CAP = 12  # openGym lib/onerm.ts REP_CAP


def _e1rm(weight_kg: float | None, reps: int | None) -> float | None:
    """openGym's estimate1RM with the default Epley formula; None past the rep cap."""
    if not weight_kg or weight_kg <= 0 or not reps or reps < 1 or reps > E1RM_REP_CAP:
        return None
    return weight_kg if reps == 1 else weight_kg * (1 + reps / 30)


def exercise_progress(parsed, units: Units) -> dict[str, list[dict[str, Any]]]:
    """Per exercise, one point per workout (oldest first), as openGym's Exercise progress.

    ``w``/``r``: the top set (heaviest, more reps on a tie; the most reps when the exercise was
    never loaded), ``e1rm``: best Epley estimate (reps 1..12), ``rpe``: average logged effort,
    ``max_reps``: most reps in one set. Warm-ups and drops are left out, like openGym does.
    """
    out: dict[str, list[dict[str, Any]]] = {}
    for w, dt in reversed(parsed):  # oldest first
        per: dict[str, list[dict[str, Any]]] = {}
        for ex in w["exercises"]:
            rows = [s for s in ex["sets"] if s.get("type") not in ("warmup", "dropset") and (s.get("reps") or 0) > 0]
            if rows:
                per.setdefault(ex["title"].lower(), []).extend(rows)
        for key, rows in per.items():
            top = None
            for s in rows:
                wkg, reps = s.get("weight_kg") or 0, s.get("reps") or 0
                if top is None or wkg > (top.get("weight_kg") or 0) or (wkg == (top.get("weight_kg") or 0) and reps > (top.get("reps") or 0)):
                    top = s
            e1 = max((v for s in rows if (v := _e1rm(s.get("weight_kg"), s.get("reps"))) is not None), default=None)
            rpes = [s["rpe"] for s in rows if s.get("rpe") is not None]
            out.setdefault(key, []).append(
                {
                    "date": w.get("date") or dt.date().isoformat(),
                    "w": units.weight(top.get("weight_kg")) if top.get("weight_kg") else None,
                    "r": top.get("reps"),
                    "e1rm": units.weight(e1, 1) if e1 else None,
                    "rpe": round(sum(rpes) / len(rpes), 1) if rpes else None,
                    "max_reps": max(s.get("reps") or 0 for s in rows),
                    "sets": len(rows),
                }
            )
    return out


def _exercises(parsed, templates, units: Units, key_lift_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Per exercise: latest session plus all-time records."""
    out: dict[str, dict[str, Any]] = {}
    prs: dict[str, dict[str, Any]] = {}
    dist_prs: dict[str, float] = {}
    sessions: dict[str, int] = {}
    pr_dates: dict[str, list[str]] = {}
    for w, _dt in parsed:  # newest first
        for ex in w["exercises"]:
            key = ex["title"].lower()
            sessions[key] = sessions.get(key, 0) + 1
            if ex.get("template_id") and ex["template_id"] in (w.get("pr_template_ids") or []):
                pr_dates.setdefault(key, []).append(w["start_time"])
            for s in ex["sets"]:
                wkg, reps = s.get("weight_kg"), s.get("reps") or 0
                if wkg is not None:
                    cur = prs.get(key)
                    if cur is None or wkg > cur["weight_kg"] or (wkg == cur["weight_kg"] and reps > cur["reps"]):
                        prs[key] = {"weight_kg": wkg, "reps": reps, "date": w["start_time"]}
                dm = s.get("distance_meters")
                if dm is not None and dm > dist_prs.get(key, -1):
                    dist_prs[key] = dm
            if key in out:
                continue
            sets = ex["sets"]
            weights = [s["weight_kg"] for s in sets if s.get("weight_kg")]
            dist_m = [s["distance_meters"] for s in sets if s.get("distance_meters") is not None]
            t = templates.get(ex.get("template_id") or "") or {}
            out[key] = {
                "display_name": ex["title"],
                "exercise_template_id": ex.get("template_id"),
                "muscle_group": t.get("muscle_group"),
                "secondary_muscles": t.get("secondary_muscle_groups"),
                "equipment": t.get("equipment"),
                "exercise_type": t.get("type"),
                "last_workout_date": w["start_time"],
                "last_workout_title": w["title"],
                "last_workout_sets": _convert_sets(sets, units),
                "best_set": best_set_string(sets, units),
                "total_sets": len(sets),
                "notes": ex.get("notes"),
                "weight": units.weight(weights[-1]) if weights else None,
                "max_weight": units.weight(max(weights)) if weights else None,
                "weight_unit": units.weight_unit,
                "total_reps": sum(s.get("reps") or 0 for s in sets) or None,
                "total_duration_seconds": sum(s.get("duration_seconds") or 0 for s in sets) or None,
                "distance": units.distance(sum(dist_m)) if dist_m else None,
                "distance_unit": units.distance_unit if dist_m else None,
                "has_weight": bool(weights),
                "has_distance": bool(dist_m),
            }
    progress = exercise_progress(parsed, units)
    keys = list(key_lift_ids or [])
    for key, item in out.items():
        item["sessions"] = sessions.get(key, 0)
        item["progress"] = progress.get(key, [])
        tid = item.get("exercise_template_id")
        item["key_lift"] = keys.index(tid) + 1 if tid in keys else None
        item["pr_dates"] = sorted(pr_dates.get(key, []))
        pr = prs.get(key)
        if pr and item["has_weight"]:
            item["personal_record_weight"] = units.weight(pr["weight_kg"])
            item["personal_record_reps"] = pr["reps"]
            item["personal_record_date"] = pr["date"]
            item["estimated_1rm"] = (
                units.weight(pr["weight_kg"] * (1 + pr["reps"] / 30), 1) if pr["reps"] > 1 else units.weight(pr["weight_kg"])
            )
        if key in dist_prs and item["has_distance"]:
            item["personal_record_distance"] = units.distance(dist_prs[key])
            item["personal_record_distance_unit"] = units.distance_unit
    return out


def _next_workout(last: dict[str, Any] | None, routines: list[dict[str, Any]], schedule: Mapping[str, Any], today: date) -> dict[str, Any]:
    """Hevy's next_workout attributes, filled from openGym's own schedule (see plan_next)."""
    active = [r for r in routines if not r.get("archived")]
    by_id = {r["id"]: r for r in routines}
    plan = plan_next(schedule, {r["id"]: r for r in active}, today, last.get("routine_id") if last else None)
    routine = by_id.get(plan["routine_id"] or "")
    base = {
        "routine_id": routine["id"] if routine else None,
        "routine_title": routine["title"] if routine else None,
        "routine_emoji": routine.get("emoji") if routine else None,
        "last_workout_title": last["title"] if last else None,
        "last_workout_routine_id": last.get("routine_id") if last else None,
        "rotation_position": plan["rotation_position"],
        "rotation_total": plan["rotation_total"] or len(active),
        "exercises_preview": routine["exercises"] if routine else [],
        "source": plan["source"],
        "is_rest_day": plan["is_rest_day"],
        "days_until_next_workout": plan["days_until_next_workout"],
    }
    if routine:
        return {**base, "next_routine": routine["title"]}
    if plan["is_rest_day"]:
        return {**base, "next_routine": "Rest day"}
    if not active:
        return {**base, "next_routine": "No routines configured"}
    return {**base, "next_routine": "No routine planned"}


def summarize_body(entries: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Latest value, previous value and history per body field (keys from OPENGYM_BODY_FIELDS)."""
    entries = sorted((e for e in entries if isinstance(e.get("date"), str)), key=lambda e: e["date"], reverse=True)
    values: dict[str, dict[str, Any]] = {}
    for key in BODY_FIELDS_BY_KEY:
        logged = [(e["date"], e[key]) for e in entries if _num(e.get(key)) is not None]
        if not logged:
            continue
        (day, value), prev = logged[0], (logged[1] if len(logged) > 1 else None)
        values[key] = {
            "value": value,
            "date": day,
            "previous_value": prev[1] if prev else None,
            "previous_date": prev[0] if prev else None,
            "change": round(value - prev[1], 2) if prev else None,
            "history": [{"date": d, "value": v} for d, v in logged],
        }
    return {
        "latest_date": entries[0]["date"] if entries else None,
        "values": values,
        "history": entries[:BODY_HISTORY_IN_ATTRIBUTES],
        "count": len(entries),
    }
