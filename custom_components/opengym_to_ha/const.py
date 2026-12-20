"""Constants for openGym to HA."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "opengym_to_ha"
NAME: Final = "openGym"
VERSION: Final = "1.6.1"

API_TIMEOUT: Final = 30  # seconds
LIBRARY_TIMEOUT: Final = 60  # the exercise bundle is about 1.2 MB

CONF_URL: Final = "url"
CONF_TOKEN: Final = "token"
CONF_VERIFY_SSL: Final = "verify_ssl"
CONF_UNIT_SYSTEM: Final = "unit_system"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_STATISTICS: Final = "statistics"
# Suffix for this account's statistic IDs ("" for the first account, so its IDs never change).
CONF_STATS_SUFFIX: Final = "statistics_suffix"

UNIT_METRIC: Final = "metric"
UNIT_IMPERIAL: Final = "imperial"

DEFAULT_SCAN_INTERVAL: Final = 5  # minutes; one poll is a single small /rev request
MIN_SCAN_INTERVAL: Final = 1
MAX_SCAN_INTERVAL: Final = 240
DEFAULT_STATISTICS: Final = True
DEFAULT_VERIFY_SSL: Final = True

# Token scopes. Each category is "off", "view" or "apply"; this integration only reads.
REQUIRED_SCOPES: Final = ("workouts", "plans", "bodyweight", "measurements")
OPTIONAL_SCOPES: Final = ("notes",)
READ_LEVELS: Final = frozenset({"view", "apply"})

# How often the exercise bundle name in index.html is checked for a new hash.
LIBRARY_REFRESH_HOURS: Final = 24

STORAGE_VERSION: Final = 1

EVENT_WORKOUT_ADDED: Final = f"{DOMAIN}_workout_added"

FRONTEND_URL_BASE: Final = f"/{DOMAIN}"
FRONTEND_CARDS_FILE: Final = "opengym-cards.js"

# ------------------------------------------------------------- muscle groups

# The 17 muscle groups of Hevy; the cards (muscle map, recovery, volume) are built on these ids.
HEVY_MUSCLE_GROUPS: Final = (
    "abdominals",
    "abductors",
    "adductors",
    "biceps",
    "calves",
    "chest",
    "forearms",
    "glutes",
    "hamstrings",
    "lats",
    "lower_back",
    "neck",
    "quadriceps",
    "shoulders",
    "traps",
    "triceps",
    "upper_back",
)
MUSCLE_CARDIO: Final = "cardio"
MUSCLE_OTHER: Final = "other"

# openGym target ("tg") and secondary ("sm") muscle names → Hevy muscle group.
OPENGYM_MUSCLE_MAP: Final[dict[str, str]] = {
    "pectorals": "chest",
    "chest": "chest",
    "upper chest": "chest",
    "quads": "quadriceps",
    "quadriceps": "quadriceps",
    "glutes": "glutes",
    "hamstrings": "hamstrings",
    "calves": "calves",
    "soleus": "calves",
    "abs": "abdominals",
    "abdominals": "abdominals",
    "lower abs": "abdominals",
    "obliques": "abdominals",
    "core": "abdominals",
    "front delts": "shoulders",
    "side delts": "shoulders",
    "rear delts": "shoulders",
    "rotator cuff": "shoulders",
    "upper back": "upper_back",
    "rhomboids": "upper_back",
    "back": "upper_back",
    "lats": "lats",
    "latissimus dorsi": "lats",
    "spine": "lower_back",
    "lower back": "lower_back",
    "traps": "traps",
    "trapezius": "traps",
    "levator scapulae": "traps",
    "biceps": "biceps",
    "brachialis": "biceps",
    "triceps": "triceps",
    "forearms": "forearms",
    "grip muscles": "forearms",
    "wrist flexors": "forearms",
    "wrist extensors": "forearms",
    "wrists": "forearms",
    "hands": "forearms",
    "abductors": "abductors",
    "adductors": "adductors",
    "inner thighs": "adductors",
    "groin": "adductors",
    "sternocleidomastoid": "neck",
    "cardiovascular system": MUSCLE_CARDIO,
    "hip flexors": MUSCLE_OTHER,
    "shins": MUSCLE_OTHER,
    "ankles": MUSCLE_OTHER,
    "ankle stabilizers": MUSCLE_OTHER,
    "feet": MUSCLE_OTHER,
    "serratus anterior": MUSCLE_OTHER,
}

# Body part ("bp") → Hevy muscle group, for custom exercises (they have no tg/sm).
OPENGYM_BODY_PART_MAP: Final[dict[str, str]] = {
    "chest": "chest",
    "back": "upper_back",
    "shoulders": "shoulders",
    "upper arms": "biceps",
    "lower arms": "forearms",
    "upper legs": "quadriceps",
    "lower legs": "calves",
    "waist": "abdominals",
    "neck": "neck",
    "cardio": MUSCLE_CARDIO,
    "full body": MUSCLE_OTHER,
}

# --------------------------------------------------------------- body data

# openGym field: (key, name, kind). Body weight comes from state.bodyweight, the rest from state.measurements.
OPENGYM_BODY_FIELDS: Final[dict[str, tuple[str, str, str]]] = {
    "weight": ("body_weight", "Body weight", "weight"),
    "bodyFat": ("body_fat", "Body fat", "percent"),
    "neck": ("neck", "Neck", "length"),
    "shoulders": ("shoulders", "Shoulders", "length"),
    "chest": ("chest", "Chest", "length"),
    "waist": ("waist", "Waist", "length"),
    "hips": ("hips", "Hips", "length"),
    "abdomen": ("abdomen", "Abdomen", "length"),
    "upperArmLeft": ("upper_arm_left", "Left upper arm", "length"),
    "upperArmRight": ("upper_arm_right", "Right upper arm", "length"),
    "forearmLeft": ("forearm_left", "Left forearm", "length"),
    "forearmRight": ("forearm_right", "Right forearm", "length"),
    "wristLeft": ("wrist_left", "Left wrist", "length"),
    "wristRight": ("wrist_right", "Right wrist", "length"),
    "thighLeft": ("thigh_left", "Left thigh", "length"),
    "thighRight": ("thigh_right", "Right thigh", "length"),
    "calfLeft": ("calf_left", "Left calf", "length"),
    "calfRight": ("calf_right", "Right calf", "length"),
    "ankleLeft": ("ankle_left", "Left ankle", "length"),
    "ankleRight": ("ankle_right", "Right ankle", "length"),
    "bpSys": ("blood_pressure_systolic", "Blood pressure (systolic)", "pressure"),
    "bpDia": ("blood_pressure_diastolic", "Blood pressure (diastolic)", "pressure"),
    "pulse": ("resting_pulse", "Resting pulse", "pulse"),
}
