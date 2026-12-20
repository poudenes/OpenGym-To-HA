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

# After the records the bundle holds a JS object literal with curated muscle data per exercise id,
# merged over the records ({...record, ...override}): c={1010:{bp:`upper legs`,primaries:[`gluteal`],...},
# "0032":{...}}. It is not JSON (bare keys, backtick strings, numbers such as .4).
_OVERRIDES_START_RE = re.compile(r"""[A-Za-z_$][\w$]*=\{(?:"\d+"|\d+):\{""")
_JS_TOKEN_RE = re.compile(
    r"""`([^`\\]*)`|"((?:[^"\\]|\\.)*)"|(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([A-Za-z_$][\w$-]*)|([{}\[\]:,])|(\s+)"""
)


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
    for ex_id, extra in _parse_overrides(js).items():
        if ex_id in records and isinstance(extra, dict):
            records[ex_id].update({key: extra[key] for key in KEEP_FIELDS if key in extra and key != "id"})
    return list(records.values())


def _object_end(js: str, start: int) -> int:
    """Index just past the object literal that opens at ``start`` (backtick and quoted strings skipped)."""
    depth, i, quote = 0, start, ""
    while i < len(js):
        ch = js[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "`\"":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _js_literal_to_json(text: str) -> str | None:
    """Turn a plain JS object literal (no expressions) into JSON, or None for anything else."""
    out: list[str] = []
    pos = 0
    while pos < len(text):
        match = _JS_TOKEN_RE.match(text, pos)
        if not match:
            return None
        backtick, quoted, number, word, punct, _space = match.groups()
        if backtick is not None:
            out.append(json.dumps(backtick))
        elif quoted is not None:
            out.append(f'"{quoted}"')
        elif number is not None:
            out.append(json.dumps(float(number)) if "." in number or "e" in number.lower() else number)
        elif word is not None:
            out.append(word if word in ("true", "false", "null") else json.dumps(word))
        elif punct is not None:
            out.append(punct)
        pos = match.end()
    return "".join(out)


def _parse_overrides(js: str) -> dict[str, Any]:
    """The curated muscle data per exercise id, or {} when the bundle has none we can read."""
    for match in _OVERRIDES_START_RE.finditer(js):
        start = match.start() + match.group(0).index("{")
        end = _object_end(js, start)
        if end < 0:
            continue
        literal = _js_literal_to_json(js[start:end])
        if literal is None:
            continue
        # A bare key followed by ":" became a JSON string already; numeric keys must be strings too.
        literal = re.sub(r"([{,])(\d+):", r'\1"\2":', literal)
        try:
            data = json.loads(literal)
        except ValueError:
            continue
        if isinstance(data, dict) and any(
            isinstance(v, dict) and ("primaries" in v or "secondaries" in v or "muscleWeights" in v) for v in data.values()
        ):
            return {str(k): v for k, v in data.items()}
    return {}


SNAPSHOT_FILE = Path(__file__).parent / "exercise_library.json"


def load_snapshot() -> list[dict[str, Any]]:
    """Bundled fallback (blocking file read: run it in an executor)."""
    data = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if isinstance(r, dict) and r.get("id")]
