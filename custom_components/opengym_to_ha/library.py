"""Find and parse openGym's exercise library (no Home Assistant imports).

The library is not an API endpoint: it ships inside the web app as ``assets/exercises-<hash>.js``.
Its metadata comes from https://github.com/hasaneyldrm/exercises-dataset (MIT). Images and videos
are never downloaded or stored.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

# The <script>/<link> reference in index.html, with or without a BASE_PATH prefix or "./".
_BUNDLE_RE = re.compile(r"""(?:\.?/)?(?:[A-Za-z0-9_.~-]+/)*assets/exercises-[A-Za-z0-9_-]+\.js""")
# One record: {"id":"0032","n":"barbell deadlift",...}. Records hold one array ("sm") and no nested objects.
_RECORD_RE = re.compile(r'\{"id":"\d{4}"[^{}]*?\}')

KEEP_FIELDS = ("id", "n", "tg", "mg", "sm", "eq", "bp", "cat", "primaries", "secondaries", "muscleWeights")


def find_exercise_bundle(index_html: str) -> str | None:
    """Return the bundle path as written in index.html (for example ``assets/exercises-DdlAXlhd.js``)."""
    match = _BUNDLE_RE.search(index_html)
    return match.group(0) if match else None


def bundle_name(path: str) -> str:
    """The file name only; it changes whenever the library changes, so it works as a cache key."""
    return path.rsplit("/", 1)[-1]


def parse_exercise_bundle(js: str) -> list[dict[str, Any]]:
    """Extract the exercise records, keeping only the metadata fields we use."""
    records: dict[str, dict[str, Any]] = {}
    for raw in _RECORD_RE.findall(js):
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(item, dict) or not item.get("id"):
            continue
        record = {key: item[key] for key in KEEP_FIELDS if key in item}
        if not isinstance(record.get("sm"), list):
            record["sm"] = []
        records[str(record["id"])] = record
    return list(records.values())


SNAPSHOT_FILE = Path(__file__).parent / "exercise_library.json"


def load_snapshot() -> list[dict[str, Any]]:
    """Bundled fallback (blocking file read: run it in an executor)."""
    data = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if isinstance(r, dict) and r.get("id")]
