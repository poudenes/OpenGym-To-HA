"""Constants for openGym to HA."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "opengym_to_ha"
NAME: Final = "openGym"
VERSION: Final = "0.1.0"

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

FRONTEND_URL_BASE: Final = f"/{DOMAIN}"
FRONTEND_CARDS_FILE: Final = "opengym-cards.js"
