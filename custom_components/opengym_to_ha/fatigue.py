"""Muscle fatigue the way openGym computes it (no Home Assistant imports).

openGym (Stats → Muscles → Fatigue) gives every muscle a fatigue between 0 and 1:

1. Every completed set adds ``effort × weight`` to each muscle the exercise trains
   (primary 1, secondary 0.4, deltoids split front 1 / side 0.6 / rear 0.4).
   Effort comes from the reps in reserve: RIR ≤ 3 counts fully, RIR ≥ 6 counts 0.3,
   linear in between. Without a logged RIR it is estimated from your best estimated
   1RM of the last 90 days (Epley); warm-ups without a logged RIR count 0.3.
   A cardio set counts ``minutes / 30``. One workout adds at most 12 per muscle.
2. A workout's stimulus is that load / 8, times an acute:chronic factor
   ``(last 7 days + 4) / (last 28 days / 4 + 4)``, clamped to 0.5–2.
3. Stimuli of the last 30 days decay with a half-life per muscle
   (small muscles 24 h, large upper body 30 h, legs and lower back 48 h);
   fatigue = ``1 − e^(−sum)``. Below 0.25 is *ready*, up to 0.5 *recovering*,
   above that *fatigued*.

The muscles are openGym's 21 anatomical slugs; :func:`fatigue_by_group` folds them
into Hevy's muscle groups (the highest value wins) for the cards.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
import math
from typing import Any

DAY_MS = 86_400_000
SLUGS = (
    "trapezius", "front-delts", "side-delts", "rear-delts", "chest", "lats", "upper-back", "serratus",
    "biceps", "triceps", "forearm", "abs", "obliques", "lower-back", "gluteal", "quadriceps",
    "hamstring", "adductors", "hip-flexors", "calves", "tibialis",
)  # fmt: skip
_SMALL, _LARGE, _LEGS = DAY_MS, 30 * 3_600_000, 2 * DAY_MS
HALF_LIFE_MS = {
    "trapezius": _LARGE, "front-delts": _SMALL, "side-delts": _SMALL, "rear-delts": _SMALL, "chest": _LARGE,
    "lats": _LARGE, "upper-back": _LARGE, "serratus": _SMALL, "biceps": _SMALL, "triceps": _SMALL,
    "forearm": _SMALL, "abs": _SMALL, "obliques": _SMALL, "lower-back": _LEGS, "gluteal": _LEGS,
    "quadriceps": _LEGS, "hamstring": _LEGS, "adductors": _LEGS, "hip-flexors": _SMALL, "calves": _LEGS,
    "tibialis": _SMALL,
}  # fmt: skip
SECONDARY_WEIGHT = 0.4
DELTOIDS = {"front-delts": 1.0, "side-delts": 0.6, "rear-delts": 0.4}
# openGym's library muscle names → slug ("deltoids" is split over the three heads).
MUSCLE_SLUGS: dict[str, str | None] = {
    "abs": "abs", "pectorals": "chest", "biceps": "biceps", "glutes": "gluteal", "delts": "deltoids",
    "front delts": "front-delts", "side delts": "side-delts", "rear delts": "rear-delts", "triceps": "triceps",
    "upper back": "upper-back", "lats": "lats", "calves": "calves", "quads": "quadriceps", "forearms": "forearm",
    "hamstrings": "hamstring", "spine": "lower-back", "traps": "trapezius", "adductors": "adductors",
    "serratus anterior": "serratus", "abductors": "gluteal", "levator scapulae": "trapezius",
    "shoulders": "deltoids", "deltoids": "deltoids", "rear deltoids": "rear-delts", "rotator cuff": "rear-delts",
    "quadriceps": "quadriceps", "core": "abs", "abdominals": "abs", "lower abs": "abs", "chest": "chest",
    "upper chest": "chest", "hip flexors": "hip-flexors", "obliques": "obliques", "lower back": "lower-back",
    "rhomboids": "upper-back", "trapezius": "trapezius", "back": "upper-back", "latissimus dorsi": "lats",
    "brachialis": "biceps", "soleus": "calves", "shins": "tibialis", "wrists": "forearm",
    "wrist flexors": "forearm", "wrist extensors": "forearm", "grip muscles": "forearm", "groin": "adductors",
    "inner thighs": "adductors",
}  # fmt: skip
# Body part → slugs, for exercises without muscle names (custom exercises).
BODY_PART_WEIGHTS: dict[str, dict[str, float]] = {
    "chest": {"chest": 1},
    "back": {"lats": 0.4, "upper-back": 0.4, "lower-back": 0.2},
    "shoulders": {"front-delts": 0.4, "side-delts": 0.4, "rear-delts": 0.2},
    "upper arms": {"biceps": 0.5, "triceps": 0.5},
    "lower arms": {"forearm": 1},
    "waist": {"abs": 0.7, "obliques": 0.3},
    "upper legs": {"quadriceps": 0.4, "hamstring": 0.35, "gluteal": 0.25},
    "lower legs": {"calves": 0.8, "tibialis": 0.2},
    "neck": {"trapezius": 1},
    "full body": {"chest": 0.2, "lats": 0.1, "upper-back": 0.1, "gluteal": 0.2, "quadriceps": 0.2, "hamstring": 0.1, "abs": 0.1},
}
# Slug → Hevy muscle group used by the cards. Hip flexors have no group of their own.
SLUG_GROUPS = {
    "trapezius": "traps", "front-delts": "shoulders", "side-delts": "shoulders", "rear-delts": "shoulders",
    "chest": "chest", "lats": "lats", "upper-back": "upper_back", "serratus": "chest", "biceps": "biceps",
    "triceps": "triceps", "forearm": "forearms", "abs": "abdominals", "obliques": "abdominals",
    "lower-back": "lower_back", "gluteal": "glutes", "quadriceps": "quadriceps", "hamstring": "hamstrings",
    "adductors": "adductors", "calves": "calves", "tibialis": "calves",
}  # fmt: skip
# openGym counts abductors as glutes; the body map has its own abductor shape, so give it the glute value.
GROUP_ALIASES = {"abductors": "glutes"}

READY_BELOW = 0.25
FATIGUED_ABOVE = 0.5
WINDOW_MS = 30 * DAY_MS
HISTORY_MS = 120 * DAY_MS
E1RM_WINDOW_MS = 90 * DAY_MS
MAX_PER_WORKOUT = 12.0
WARMUP_EFFORT = 0.3


def _num(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return [] if value is None or value == "" else [value]


def _slug(name: Any) -> str | None:
    key = str(name or "").lower().strip()
    return key if key in SLUGS or key == "deltoids" else MUSCLE_SLUGS.get(key)


def _add(weights: dict[str, float], name: Any, weight: float) -> None:
    slug = _slug(name)
    if not slug:
        return
    if slug == "deltoids":
        for head, share in DELTOIDS.items():
            weights[head] = max(weights.get(head, 0.0), round(weight * share, 2))
    else:
        weights[slug] = max(weights.get(slug, 0.0), weight)


def exercise_weights(record: Mapping[str, Any] | None) -> dict[str, float]:
    """Slug → weight for an exercise, in openGym's order of preference.

    1. ``muscleWeights`` (slug or muscle name → 0–1), 2. ``primaries``/``secondaries`` (1 and 0.4),
    3. ``tg`` 1 with ``mg`` and ``sm`` 0.4, 4. the body part.
    """
    if not record:
        return {}
    weights: dict[str, float] = {}
    explicit = record.get("muscleWeights")
    if isinstance(explicit, Mapping):
        for name, value in explicit.items():
            number = _num(value)
            if number is not None and 0 <= number <= 1:
                _add(weights, name, number)
        if weights:
            return {k: v for k, v in weights.items() if v > 0}
    primaries, secondaries = _as_list(record.get("primaries")), _as_list(record.get("secondaries"))
    if any(_slug(m) for m in primaries + secondaries):
        for name in primaries:
            _add(weights, name, 1.0)
        for name in secondaries:
            _add(weights, name, SECONDARY_WEIGHT)
    else:
        _add(weights, record.get("tg"), 1.0)
        _add(weights, record.get("mg"), SECONDARY_WEIGHT)
        for name in _as_list(record.get("sm")):
            _add(weights, name, SECONDARY_WEIGHT)
    if not weights:
        weights = dict(BODY_PART_WEIGHTS.get(str(record.get("bp") or "").lower(), {}))
    return {k: v for k, v in weights.items() if v > 0}


def effort(rir: float | None) -> float:
    """How much a set counts, from its reps in reserve (None counts fully)."""
    if rir is None or rir <= 3:
        return 1.0
    if rir >= 6:
        return WARMUP_EFFORT
    return 1 - 0.7 * (rir - 3) / 3


def _logged_rir(raw_set: Mapping[str, Any]) -> float | None:
    if (rir := _num(raw_set.get("rir"))) is not None:
        return rir
    if (rpe := _num(raw_set.get("rpe"))) is not None:
        return 10 - rpe
    return None


def _is_warmup(raw_set: Mapping[str, Any]) -> bool:
    return raw_set.get("phase") == "warmup" or raw_set.get("warmup") is True


def _is_cardio(entry: Mapping[str, Any], record: Mapping[str, Any] | None, sets: list[Mapping[str, Any]]) -> bool:
    mode = (entry.get("target") or {}).get("mode") if isinstance(entry.get("target"), Mapping) else None
    if mode:
        return mode == "cardio"
    if record and str(record.get("cat") or "").lower() == "cardio":
        return True
    return any(s.get("min") is not None or s.get("speed") is not None for s in sets)


def _epley(weight_kg: float, reps: float) -> float:
    return weight_kg if reps <= 1 else weight_kg * (1 + reps / 30)


def _start_ms(workout: Mapping[str, Any]) -> float | None:
    if (start := _num(workout.get("start"))) is not None:
        return start
    day = workout.get("d")
    if isinstance(day, str) and len(day) == 10:
        from datetime import datetime, timezone

        try:
            return datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=timezone.utc).timestamp() * 1000
        except ValueError:
            return None
    return None


def _done_sets(entry: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Completed sets, each drop of a dropset as an extra set (it inherits the parent's effort)."""
    out: list[Mapping[str, Any]] = []
    for s in entry.get("sets") or []:
        if not isinstance(s, Mapping) or s.get("done") is not True:
            continue
        out.append(s)
        for drop in s.get("drops") or []:
            if isinstance(drop, Mapping):
                out.append({**drop, "done": True, "_parent_rir": _logged_rir(s)})
    return out


def workout_stimuli(
    raw_workouts: Iterable[Mapping[str, Any]],
    records: Mapping[str, Mapping[str, Any]],
    weights_in_lb: bool = False,
    newest_ms: float | None = None,
) -> list[dict[str, Any]]:
    """Per workout (oldest first, last 120 days): ``{"t": epoch ms, "s": {slug: stimulus}}``.

    This part does not depend on the current time, so the coordinator stores it with the model
    and :func:`muscle_fatigue` only applies the decay.
    """
    dated = [(t, w) for w in raw_workouts if isinstance(w, Mapping) and (t := _start_ms(w)) is not None]
    dated.sort(key=lambda x: x[0])
    if not dated:
        return []
    newest = newest_ms if newest_ms is not None else dated[-1][0]
    dated = [(t, w) for t, w in dated if t > newest - HISTORY_MS]

    best: dict[str, list[tuple[float, float]]] = {}  # exercise id → [(time, e1RM)] for the 90-day window
    loads: list[tuple[float, dict[str, float]]] = []
    to_kg = 0.45359237 if weights_in_lb else 1.0

    for t, workout in dated:
        load = dict.fromkeys(SLUGS, 0.0)
        entries = [e for e in workout.get("entries") or [] if isinstance(e, Mapping)]
        # openGym's best estimated 1RM per exercise includes the current session.
        session_best: dict[str, float] = {}
        for entry in entries:
            ex_id = str(entry.get("id") or "")
            for s in _done_sets(entry):
                w_kg, reps = (_num(s.get("w")) or 0) * to_kg, _num(s.get("r"))
                if w_kg > 0 and reps and 1 <= reps <= 12:
                    session_best[ex_id] = max(session_best.get(ex_id, 0.0), _epley(w_kg, reps + (_logged_rir(s) or 0)))
        for ex_id, e1rm in session_best.items():
            best.setdefault(ex_id, []).append((t, e1rm))
        for entry in entries:
            ex_id = str(entry.get("id") or "")
            record = records.get(ex_id)
            weights = exercise_weights(record)
            sets = _done_sets(entry)
            cardio = _is_cardio(entry, record, sets)
            history = [e for ts, e in best.get(ex_id, []) if ts > t - E1RM_WINDOW_MS]
            top = max(history) if history else None
            for s in sets:
                logged = _logged_rir(s)
                if logged is None and "_parent_rir" in s:
                    logged = s["_parent_rir"]
                rir = logged
                w_kg, reps = (_num(s.get("w")) or 0) * to_kg, _num(s.get("r"))
                if rir is None and top and w_kg > 0 and reps and 1 <= reps <= 12:
                    rir = min(10.0, max(0.0, 30 * (top / w_kg - 1) - reps))
                factor = WARMUP_EFFORT if logged is None and _is_warmup(s) else effort(rir)
                minutes = _num(s.get("min"))
                factor *= max(0.0, minutes) / 30 if cardio and minutes is not None else 1.0
                for slug, weight in weights.items():
                    if slug in load:
                        load[slug] += factor * weight
        loads.append((t, {k: min(v, MAX_PER_WORKOUT) for k, v in load.items()}))

    events: list[dict[str, Any]] = []
    for i, (t, load) in enumerate(loads):
        acute = dict.fromkeys(SLUGS, 0.0)
        chronic = dict.fromkeys(SLUGS, 0.0)
        for t2, load2 in loads[: i + 1]:
            age = t - t2
            if age < 0 or age > 28 * DAY_MS:
                continue
            for slug in SLUGS:
                chronic[slug] += load2[slug]
                if age <= 7 * DAY_MS:
                    acute[slug] += load2[slug]
        stimulus = {}
        for slug, value in load.items():
            if value > 0:
                factor = min(2.0, max(0.5, (acute[slug] + 4) / (chronic[slug] / 4 + 4)))
                stimulus[slug] = round(value / 8 * factor, 4)
        if stimulus:
            events.append({"t": t, "s": stimulus})
    return events


def status(value: float) -> str:
    if value < READY_BELOW:
        return "ready"
    return "recovering" if value <= FATIGUED_ABOVE else "fatigued"


def _hours_until(value: float, half_life_ms: float, threshold: float) -> float | None:
    """Hours until the fatigue decays to ``threshold`` (None when it already is below)."""
    if value <= threshold:
        return None
    total = -math.log(1 - min(value, 1 - 1e-9))
    return round(max(0.0, half_life_ms * math.log2(total / -math.log(1 - threshold))) / 3_600_000, 1)


def muscle_fatigue(events: Iterable[Mapping[str, Any]], now_ms: float) -> dict[str, dict[str, Any]]:
    """Slug → ``{fatigue, status, ready_in_hours, recovering_in_hours}`` at ``now_ms``."""
    recent = sorted((e for e in events if now_ms - WINDOW_MS < e["t"] <= now_ms), key=lambda e: e["t"])
    result: dict[str, dict[str, Any]] = {}
    for slug in SLUGS:
        half_life = HALF_LIFE_MS[slug]
        total, last = 0.0, None
        for e in recent:
            if slug not in e["s"]:
                continue
            if last is not None:
                total *= 0.5 ** ((e["t"] - last) / half_life)
            total += e["s"][slug]
            last = e["t"]
        if last is not None:
            total *= 0.5 ** (max(0.0, now_ms - last) / half_life)
        value = 1 - math.exp(-total)
        result[slug] = {
            "fatigue": round(value, 3),
            "status": status(value),
            "ready_in_hours": _hours_until(value, half_life, READY_BELOW),
            "recovering_in_hours": _hours_until(value, half_life, FATIGUED_ABOVE),
        }
    return result


def fatigue_by_group(by_slug: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Fold openGym's slugs into the cards' muscle groups: the most fatigued slug wins."""
    groups: dict[str, dict[str, Any]] = {}
    for slug, info in by_slug.items():
        group = SLUG_GROUPS.get(slug)
        if group and (group not in groups or info["fatigue"] > groups[group]["fatigue"]):
            groups[group] = dict(info)
    for alias, source in GROUP_ALIASES.items():
        if source in groups:
            groups[alias] = dict(groups[source])
    return groups


# Strength: openGym's detraining curve (health-connect Tt). A muscle keeps full strength for two weeks
# after it was last trained, then halves every four weeks, down to a floor of half.
STRENGTH_FULL_MS = 14 * DAY_MS
STRENGTH_HALF_LIFE_MS = 28 * DAY_MS
STRENGTH_FLOOR = 0.5
# openGym's colour steps (Stats STRENGTH_LEVELS): level 0 at the floor up to level 4 at full strength.
STRENGTH_LEVELS = ((1.0, 4), (0.875, 3), (0.75, 2), (0.625, 1))


def last_trained(raw_workouts: Iterable[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]]) -> dict[str, float]:
    """Slug → epoch ms of the newest workout with a completed, non-warmup set that works it.

    Does not depend on the current time, so the coordinator stores it with the model.
    """
    last: dict[str, float] = {}
    for workout in raw_workouts:
        if not isinstance(workout, Mapping) or (t := _start_ms(workout)) is None:
            continue
        for entry in workout.get("entries") or []:
            if not isinstance(entry, Mapping):
                continue
            sets = entry.get("sets") or []
            if not any(isinstance(s, Mapping) and s.get("done") is True and not _is_warmup(s) for s in sets):
                continue
            for slug in exercise_weights(records.get(str(entry.get("id") or ""))):
                if slug in SLUGS and t > last.get(slug, float("-inf")):
                    last[slug] = t
    return last


def strength_level(value: float) -> int:
    for at, level in STRENGTH_LEVELS:
        if value >= at:
            return level
    return 0


def muscle_strength(last: Mapping[str, float], now_ms: float) -> dict[str, dict[str, Any]]:
    """Slug → ``{strength, level, weeks_since}`` at ``now_ms`` (an untrained muscle sits at the floor)."""
    result: dict[str, dict[str, Any]] = {}
    for slug in SLUGS:
        t = last.get(slug)
        if t is None:
            value, weeks = STRENGTH_FLOOR, None
        else:
            age = now_ms - t
            value = 1.0 if age <= STRENGTH_FULL_MS else max(STRENGTH_FLOOR, 0.5 ** ((age - STRENGTH_FULL_MS) / STRENGTH_HALF_LIFE_MS))
            weeks = max(0, math.floor(age / DAY_MS / 7))
        result[slug] = {"strength": round(value, 3), "level": strength_level(value), "weeks_since": weeks}
    return result


def strength_by_group(by_slug: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Fold slugs into the cards' muscle groups: the slug with the most retained strength wins."""
    groups: dict[str, dict[str, Any]] = {}
    for slug, info in by_slug.items():
        group = SLUG_GROUPS.get(slug)
        if group and (group not in groups or info["strength"] > groups[group]["strength"]):
            groups[group] = dict(info)
    for alias, source in GROUP_ALIASES.items():
        if source in groups:
            groups[alias] = dict(groups[source])
    return groups


# Sets per muscle, as openGym's Stats "Muscles → Sets → Completed" view (sync-merge Nn/An/Pn, Stats oi).
SET_PERIODS = ("week", "30d", "90d", "all")


def _set_count(raw_set: Mapping[str, Any]) -> float:
    """openGym Mn: a set done on both sides counts half per side; a timed one-side set counts half."""
    sides = raw_set.get("sides")
    if isinstance(sides, Mapping):
        return ((1 if (sides.get("L") or {}).get("done") is True else 0) + (1 if (sides.get("R") or {}).get("done") is True else 0)) / 2
    if raw_set.get("done") is not True:
        return 0.0
    timed = raw_set.get("sec") is not None and raw_set.get("r") is None
    return 0.5 if raw_set.get("side") in ("L", "R") and timed else 1.0


def set_log(raw_workouts: Iterable[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Completed working sets per exercise per workout, plus each exercise's muscle weights.

    Independent of the current time, so the coordinator stores it with the model.
    """
    workouts: list[dict[str, Any]] = []
    weights: dict[str, dict[str, float]] = {}
    for workout in raw_workouts:
        if not isinstance(workout, Mapping) or (t := _start_ms(workout)) is None:
            continue
        exercises = []
        for entry in workout.get("entries") or []:
            if not isinstance(entry, Mapping):
                continue
            n = sum(_set_count(s) for s in entry.get("sets") or [] if isinstance(s, Mapping) and not _is_warmup(s))
            ex_id = str(entry.get("id") or "")
            if n <= 0 or not ex_id:
                continue
            exercises.append([ex_id, n])
            if ex_id not in weights:
                weights[ex_id] = {k: round(v, 3) for k, v in exercise_weights(records.get(ex_id)).items()}
        workouts.append({"t": t, "d": str(workout.get("d") or "")[:10], "ex": exercises})
    return {"workouts": workouts, "weights": weights}


def _week_start(day: date, first_weekday: int) -> date:
    """first_weekday: 0 = Sunday, 1 = Monday (openGym's weekStart)."""
    offset = (day.weekday() + 1) % 7 if first_weekday == 0 else day.weekday()
    return day - timedelta(days=offset)


def muscle_sets(
    log: Mapping[str, Any],
    now_ms: float,
    today: date,
    first_weekday: int = 1,
    names: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Per period: sets per muscle group as openGym shows them.

    ``week`` is the current calendar week (plain sets); ``30d``, ``90d`` and ``all`` are sets per week
    (openGym divides by the period's weeks; for ``all`` by the weeks since the first workout, at least 1).
    """
    weights = log.get("weights") or {}
    names = names or {}
    week = _week_start(today, first_weekday)
    result: dict[str, dict[str, Any]] = {}
    for period in SET_PERIODS:
        if period == "week":
            picked = [w for w in log.get("workouts") or [] if _parse_day(w.get("d")) and _week_start(_parse_day(w["d"]), first_weekday) == week]
        elif period == "all":
            picked = list(log.get("workouts") or [])
        else:
            days = int(period[:-1])
            picked = [w for w in log.get("workouts") or [] if w["t"] > now_ms - days * DAY_MS]
        if period == "week":
            divisor = 1.0
        elif period == "all":
            first = min((w["t"] for w in picked), default=None)
            divisor = max(1.0, (now_ms - first) / (7 * DAY_MS)) if first is not None else 1.0
        else:
            divisor = int(period[:-1]) / 7
        by_slug: dict[str, float] = {}
        per_exercise: dict[str, float] = {}
        total = 0.0
        for w in picked:
            for ex_id, n in w["ex"]:
                total += n
                per_exercise[ex_id] = per_exercise.get(ex_id, 0.0) + n
                for slug, weight in (weights.get(ex_id) or {}).items():
                    by_slug[slug] = by_slug.get(slug, 0.0) + weight * n
        groups: dict[str, float] = {}
        exercises: dict[str, list[dict[str, Any]]] = {}
        for slug, value in by_slug.items():
            group = SLUG_GROUPS.get(slug)
            if group:
                groups[group] = max(groups.get(group, 0.0), value / divisor)
        for alias, source in GROUP_ALIASES.items():
            if source in groups:
                groups[alias] = groups[source]
        for ex_id, n in per_exercise.items():
            best: dict[str, float] = {}
            for slug, weight in (weights.get(ex_id) or {}).items():
                if (group := SLUG_GROUPS.get(slug)) and weight > best.get(group, 0.0):
                    best[group] = weight
            for group, weight in best.items():
                exercises.setdefault(group, []).append({
                    "exercise": names.get(ex_id) or ex_id,
                    "sets": round(n / divisor, 1),
                    "role": "primary" if weight >= 1 else "secondary",
                })
        for alias, source in GROUP_ALIASES.items():
            if source in exercises:
                exercises[alias] = exercises[source]
        result[period] = {
            "sets": {g: round(v, 1) for g, v in sorted(groups.items(), key=lambda kv: (-kv[1], kv[0])) if round(v, 1) > 0},
            "per_week": period != "week",
            "total_sets": round(total / divisor, 1),
            "workouts": len(picked),
            "exercises": {
                g: sorted(items, key=lambda i: (i["role"] != "primary", -i["sets"], i["exercise"]))
                for g, items in sorted(exercises.items())
            },
        }
    return result


def _parse_day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


# Planned sets per week, as openGym's Muscles → Sets → Planned (lib/muscles.ts loadOfWeeklyPlan).
REST = "rest"


def _queue_of(state: Mapping[str, Any]) -> dict[str, Any] | None:
    """openGym queueOf: the queue with unknown and repeated ids dropped, or None when unreadable."""
    q = state.get("queue")
    if not isinstance(q, Mapping) or not isinstance(q.get("ids"), list):
        return None
    since = _num(q.get("since")) or 0
    if q.get("strict") is True and not since > 0:
        return None
    known = {r.get("id") for r in state.get("routines") or [] if isinstance(r, Mapping)}
    ids: list[Any] = []
    for i in q["ids"]:
        if i in known and i not in ids:
            ids.append(i)
    if not ids or not (isinstance(q.get("startsOn"), str) or since > 0):
        return None
    return {**q, "ids": ids}


def _sequence_of(state: Mapping[str, Any]) -> list[Any]:
    rotation = state.get("rotation")
    seq = rotation.get("sequence") if isinstance(rotation, Mapping) else None
    if not isinstance(seq, list):
        return []
    known = {r.get("id") for r in state.get("routines") or [] if isinstance(r, Mapping)}
    out = [i for i in seq if i == REST or i in known]
    return out if any(i != REST for i in out) else []


def planned_sets(
    state: Mapping[str, Any],
    records: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The sets per muscle group that the plan programs in one week.

    A rotation with a weekly target spreads that many sessions over the loop; otherwise every
    routine on a weekday plus every session of the queue (or loop) counts once.
    """
    names = names or {}
    routines = {r.get("id"): r for r in state.get("routines") or [] if isinstance(r, Mapping)}
    custom = {str(c["id"]): c for c in state.get("customEx") or [] if isinstance(c, Mapping) and c.get("id")}
    q = _queue_of(state)
    rotation = state.get("rotation") if isinstance(state.get("rotation"), Mapping) else None
    target_raw = _num(state.get("weekTarget"))
    target = round(target_raw) if target_raw is not None and 1 <= round(target_raw) <= 7 else None
    loop = [i for i in _sequence_of(state) if i != REST] if q and rotation and q.get("rotationId") == rotation.get("id") else []

    sessions: list[tuple[Any, float]] = []  # (routine id, how many times a week)
    if loop and target:
        sessions = [(i, target / len(loop)) for i in loop]
    else:
        queued = set(loop or (q["ids"] if q else []))
        week = state.get("week") if isinstance(state.get("week"), Mapping) else {}
        for value in week.values():
            for i in value if isinstance(value, list) else [value]:
                if i is not None and i not in queued:
                    sessions.append((i, 1.0))
        sessions += [(i, 1.0) for i in (loop or (q["ids"] if q else []))]

    by_slug: dict[str, float] = {}
    per_exercise: dict[str, float] = {}
    weights_of: dict[str, dict[str, float]] = {}
    total = 0.0
    counted = 0
    for routine_id, times in sessions:
        routine = routines.get(routine_id)
        if not routine:
            continue
        counted += 1
        for item in routine.get("ex") or []:
            if not isinstance(item, Mapping) or not item.get("id"):
                continue
            ex_id = str(item["id"])
            n = (_num(item.get("sets")) or 1) * times
            source = custom.get(ex_id) or item
            if not source.get("muscleWeights"):
                source = records.get(ex_id) or source
            weights = weights_of.setdefault(ex_id, exercise_weights(source))
            total += n
            per_exercise[ex_id] = per_exercise.get(ex_id, 0.0) + n
            for slug, weight in weights.items():
                by_slug[slug] = by_slug.get(slug, 0.0) + weight * n

    groups: dict[str, float] = {}
    for slug, value in by_slug.items():
        if group := SLUG_GROUPS.get(slug):
            groups[group] = max(groups.get(group, 0.0), value)
    exercises: dict[str, list[dict[str, Any]]] = {}
    for ex_id, n in per_exercise.items():
        best: dict[str, float] = {}
        for slug, weight in weights_of[ex_id].items():
            if (group := SLUG_GROUPS.get(slug)) and weight > best.get(group, 0.0):
                best[group] = weight
        for group, weight in best.items():
            exercises.setdefault(group, []).append(
                {"exercise": names.get(ex_id) or ex_id, "sets": round(n, 1), "role": "primary" if weight >= 1 else "secondary"}
            )
    for alias, source_group in GROUP_ALIASES.items():
        if source_group in groups:
            groups[alias] = groups[source_group]
        if source_group in exercises:
            exercises[alias] = exercises[source_group]
    return {
        "sets": {g: round(v, 1) for g, v in sorted(groups.items(), key=lambda kv: (-kv[1], kv[0])) if round(v, 1) > 0},
        "per_week": True,
        "total_sets": round(total, 1),
        "sessions": round(sum(t for i, t in sessions if i in routines), 1),
        "exercises": {
            g: sorted(items, key=lambda i: (i["role"] != "primary", -i["sets"], i["exercise"]))
            for g, items in sorted(exercises.items())
        },
    }
