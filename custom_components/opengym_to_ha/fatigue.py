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
