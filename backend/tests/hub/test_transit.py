"""Public transport: a GTFS feed into a study area's package (#195; DP-007, OQ-52, R11).

The synthetic regional feed (DP-005) holds the two lines of the demo (DP-001) and a regional line
3 from A3 through B to D1 in M-D, with a stop in an industrial area 700 m off the network, and
exceptions by date. Published for study area A (core M-A, buffer M-B and M-C), the package
keeps the demo's timetable, so its round trips are the hand-checked ones of #64.
"""

from __future__ import annotations

import csv
import io
import json
import math
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import REPO
from tests.hub.conftest import SOURCES, onboard
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

DEMO = REPO / "data" / "synthetic" / "demo"
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SHORT = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


def _meta(**changes: Any) -> Any:
    from solidaritynode_backend.services.hub.sources import SourceMeta

    entry = next(
        e for e in json.loads((SOURCES / "sources.json").read_text()) if e["file"] == "gtfs.zip"
    )
    values = {k: v for k, v in entry.items() if k != "file"} | changes
    return SourceMeta(**values)


def _zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _feed_files() -> dict[str, str]:
    with zipfile.ZipFile(SOURCES / "gtfs.zip") as archive:
        return {n: archive.read(n).decode() for n in archive.namelist()}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda f: "not a zip", r"must be a GTFS \.zip"),
        (
            lambda f: _zip({k: v for k, v in f.items() if k != "stop_times.txt"}),
            r"lacks stop_times\.txt",
        ),
        (
            lambda f: _zip({**f, "stops.txt": "stop_id,stop_name\nS1,x\n"}),
            r"stops\.txt: the header row lacks stop_lat, stop_lon",
        ),
        (
            lambda f: _zip({**f, "calendar.txt": f["calendar.txt"].splitlines()[0] + "\n"}),
            r"calendar\.txt has no rows; a feed with dates only",
        ),
    ],
)
def test_a_feed_is_checked_when_registered(
    hub_db: Session, hub_settings: Any, change: Any, message: str
) -> None:
    from solidaritynode_backend.services.hub.common import HubError
    from solidaritynode_backend.services.hub.sources import register_source

    data = change(_feed_files())
    if isinstance(data, str):
        data = data.encode()
    with pytest.raises(HubError, match=message):
        register_source(
            hub_db, hub_settings, io.BytesIO(data), "feed.zip", _meta(version="x"), None
        )


@pytest.fixture
def published(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> dict[str, Any]:
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    return _publish(hub_db, hub_settings, hub_worker, "study-area-a")


def _table(pkg: Path, name: str) -> list[dict[str, str]]:
    with (pkg / "transit" / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_the_package_keeps_the_timetable_and_reports_what_it_left_out(
    hub_db: Session, hub_settings: Any, published: dict[str, Any]
) -> None:
    from solidaritynode_backend.services.packages import read_package

    pkg = _package_dir(hub_settings, published)
    content = read_package(pkg)
    stops = {sid: p for sid, (p, _) in content.features["transit_stops"].items()}
    # D1 lies outside the study area; the industrial area is 700 m from the network.
    assert sorted(stops) == [
        "ST-A1",
        "ST-A2",
        "ST-A3",
        "ST-A4",
        "ST-A5",
        "ST-A6",
        "ST-F1",
        "ST-F2",
        "ST-F4",
    ]
    assert (stops["ST-A4"]["node_id"], stops["ST-A4"]["walk_min"]) == ("N-A4", 3.0)
    assert (stops["ST-F4"]["municipality_id"], stops["ST-F4"]["role"]) == ("M-B", "buffer")
    assert {p["walk_min"] for sid, p in stops.items() if sid != "ST-A4"} == {1.0}
    m = content.manifest
    assert m["coverage"]["M-A"]["transit"]["status"] == "open_data"
    assert m["coverage"]["M-B"]["transit"]["status"] == "open_data"  # ST-F4
    assert m["coverage"]["M-C"]["transit"]["status"] == "missing"
    assert "DP-007" in m["processing_notes"]
    assert any(s["layer_type"] == "transit" for s in m["sources"])
    # Departure times, both directions and service days survive the conversion.
    trips = {t["trip_id"]: t for t in _table(pkg, "trips.txt")}
    assert {(t["route_id"], t["direction_id"]) for t in trips.values()} == {
        (r, d) for r in ("L1", "L2", "L3") for d in ("0", "1")
    }
    assert "L1-XMAS-0-2000" not in trips  # runs on 24 December only
    line3 = [r for r in _table(pkg, "stop_times.txt") if r["trip_id"] == "L3-WD-0-0745"]
    assert [(r["stop_id"], r["departure_time"], r["stop_sequence"]) for r in line3] == [
        ("ST-A3", "07:45:00", "1"),
        ("ST-F4", "07:49:00", "2"),
    ]
    calendar = {c["service_id"]: c for c in _table(pkg, "calendar.txt")}
    assert [d for d in DAYS if calendar["MWF"][d] == "1"] == ["monday", "wednesday", "friday"]
    assert _table(pkg, "calendar_dates.txt") == [
        {"service_id": "WD", "date": "20261225", "exception_type": "2"}
    ]
    record = hub_db.execute(
        text("SELECT outputs, checks FROM hub_processing_records WHERE kind = 'package_publish'")
    ).one()
    report = record.outputs["transit"]
    assert report["stops_outside"] == ["ST-D1"]
    assert report["stops_far"] == [{"stop_id": "ST-IND", "distance_m": 700}]
    assert report["trips_dates_only"] == 1
    codes = {c["code"]: c for c in record.checks}
    assert codes["hub.transit.far"]["severity"] == "warning"
    assert "ST-IND (700 m)" in codes["hub.transit.far"]["message"]


def _weight(t: float, t0: float) -> float:
    if t > t0:
        return 0.0
    edge = math.exp(-0.5)
    return (math.exp(-0.5 * (t / t0) ** 2) - edge) / (1 - edge)


def _minutes(value: str) -> int:
    return int(value[:2]) * 60 + int(value[3:5])


def test_its_round_trips_are_the_hand_checked_ones(
    hub_settings: Any, published: dict[str, Any]
) -> None:
    """The conventions of DP-001: one bus each way, walking only on the stop links (OQ-52)."""
    pkg = _package_dir(hub_settings, published)
    from solidaritynode_backend.services.packages import read_package

    content = read_package(pkg)
    link = {
        sid: (p["node_id"], p["walk_min"])
        for sid, (p, _) in content.features["transit_stops"].items()
    }
    calendar = {c["service_id"]: c for c in _table(pkg, "calendar.txt")}
    days_of = {t["trip_id"]: calendar[t["service_id"]] for t in _table(pkg, "trips.txt")}
    calls: dict[str, list[tuple[int, str, int]]] = defaultdict(list)
    for r in _table(pkg, "stop_times.txt"):
        calls[r["trip_id"]].append(
            (int(r["stop_sequence"]), r["stop_id"], _minutes(r["departure_time"]))
        )
    with (DEMO / "hand_check_transit.csv").open(encoding="utf-8") as fh:
        expected = [r for r in csv.DictReader(fh) if r["day"] != "week"]
    hours = {"F1": (8 * 60, 20 * 60), "F2": (8 * 60, 18 * 60)}  # the desk, Mo–Fr (DP-001)
    for row in expected:
        home, fnode = f"N-{row['unit_id']}", f"N-{row['facility_id']}"
        d = SHORT.index(row["day"])
        tau = _minutes(row["examined_time"])
        assert hours[row["facility_id"]][0] <= tau < hours[row["facility_id"]][1]
        rides = [
            (a, dep, b, arr)
            for trip, stops in calls.items()
            if days_of[trip][DAYS[d]] == "1"
            for k, (_, a, dep) in enumerate(sorted(stops))
            for _, b, arr in sorted(stops)[k + 1 :]
        ]
        out = [
            tau - dep + link[a][1]
            for a, dep, b, arr in rides
            if link[a][0] == home and link[b][0] == fnode and arr + link[b][1] <= tau
        ]
        back = [
            arr + link[b][1] - (tau + 30)
            for a, dep, b, arr in rides
            if link[a][0] == fnode and link[b][0] == home and dep >= tau + 30 + link[a][1]
        ]
        o = min(out, default=None)
        r = min(back, default=None)
        got = (
            "" if o is None else f"{o:g}",
            "" if r is None else f"{r:g}",
            "" if o is None or r is None else f"{o + r:g}",
        )
        assert got == (row["outward_min"], row["return_min"], row["round_trip_min"]), row
        w = 0.0 if o is None or r is None else _weight(o + r, 90)
        assert f"{w:.6f}" == row["weight"], row


def test_a_new_feed_closes_a_stop_it_no_longer_has(
    hub_db: Session, hub_settings: Any, hub_worker: Any, published: dict[str, Any]
) -> None:
    """Packages never drop a feature: a stop the new feed lacks stays, closed (ADR 0013)."""
    from solidaritynode_backend.services.hub.publish import pending_changes
    from solidaritynode_backend.services.hub.sources import register_source
    from solidaritynode_backend.services.packages import read_package

    files = _feed_files()
    files["stops.txt"] = (
        "\n".join(line for line in files["stops.txt"].splitlines() if not line.startswith("ST-F4,"))
        + "\n"
    )
    files["stop_times.txt"] = (
        "\n".join(line for line in files["stop_times.txt"].splitlines() if ",ST-F4," not in line)
        + "\n"
    )
    register_source(
        hub_db, hub_settings, io.BytesIO(_zip(files)), "gtfs.zip", _meta(version="2026-12"), None
    )
    hub_db.commit()
    pending = pending_changes(hub_db, hub_settings, "study-area-a")
    assert pending["changed"] is True
    assert pending["bump"] == "minor"
    assert (
        "public transport: Synthetic regional bus timetable (GTFS) 2026-12" in pending["changelog"]
    )
    second = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    assert second["version"] == "1.1.0"
    stops = read_package(_package_dir(hub_settings, second)).features["transit_stops"]
    assert stops["ST-F4"][0]["valid_to"] == second["created"].isoformat()
    assert stops["ST-A1"][0]["valid_to"] is None


def test_without_a_feed_the_package_has_no_public_transport(
    hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any
) -> None:
    from solidaritynode_backend.services.hub.sources import register_from_metadata
    from solidaritynode_backend.services.packages import read_package

    staging = hub_settings.hub_storage_dir.parent / "no-feed"
    shutil.copytree(SOURCES, staging)
    entries = [
        e
        for e in json.loads((staging / "sources.json").read_text())
        if e["layer_type"] != "transit"
    ]
    (staging / "sources.json").write_text(json.dumps(entries))
    register_from_metadata(hub_db, hub_settings, staging, None)
    hub_db.commit()
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    row = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    content = read_package(_package_dir(hub_settings, row))
    assert content.features["transit_stops"] == {}
    assert content.records["transit_routes"] == []
    assert content.manifest["coverage"]["M-A"]["transit"]["status"] == "missing"
