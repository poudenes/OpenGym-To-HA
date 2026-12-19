"""Fail when VERSION in const.py, manifest.json and the cards file (once it exists) differ."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "custom_components" / "opengym_to_ha"


def main() -> int:
    versions: dict[str, str] = {}
    const = (PKG / "const.py").read_text(encoding="utf-8")
    if m := re.search(r'^VERSION: Final = "([^"]+)"', const, re.M):
        versions["const.py"] = m.group(1)
    versions["manifest.json"] = json.loads((PKG / "manifest.json").read_text(encoding="utf-8"))["version"]
    cards = PKG / "frontend" / "opengym-cards.js"
    if cards.exists() and (m := re.search(r'const VERSION = "([^"]+)"', cards.read_text(encoding="utf-8"))):
        versions["opengym-cards.js"] = m.group(1)
    print(", ".join(f"{k}={v}" for k, v in versions.items()))
    if len(set(versions.values())) != 1 or len(versions) < 2:
        print("Version numbers differ or are missing", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
