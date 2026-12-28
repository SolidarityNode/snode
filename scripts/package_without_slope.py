#!/usr/bin/env python3
"""Take the slope out of a copy of a demo data package, for the manual test (UAT 01, step 52d).

    python3 scripts/package_without_slope.py /tmp/flat

Drops the column ``slope_pct`` of ``network_edges`` and the hand-check times (which include the
slope), gives the package the version 1.2.0 and renews the checksums. Run it on a **copy**: it
changes the package in place. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

VERSION = "1.2.0"
HAND_CHECK = "checks/hand_check_travel_times.csv"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: package_without_slope.py <copy of a data package>", file=sys.stderr)
        return 2
    package = Path(sys.argv[1])
    with sqlite3.connect(package / "layers.gpkg") as db:
        db.execute("ALTER TABLE network_edges DROP COLUMN slope_pct")
    (package / HAND_CHECK).unlink()
    path = package / "manifest.json"
    manifest = json.loads(path.read_text("utf-8"))
    manifest["version"] = VERSION
    entry = {"version": VERSION, "date": manifest["created"], "changes": "Slope left out (test)."}
    manifest["changelog"].append(entry)
    manifest["files"] = [f for f in manifest["files"] if f["path"] != HAND_CHECK]
    for listed in manifest["files"]:
        data = (package / listed["path"]).read_bytes()
        listed["sha256"], listed["bytes"] = hashlib.sha256(data).hexdigest(), len(data)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(f"{package}: version {VERSION}, without slope")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
