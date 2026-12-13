"""Public transport in data packages: GTFS subset, stops and lines (schema 2.1, #64; OQ-52)."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text

from solidaritynode_backend.services.packages import PackageError, read_package
from tests.conftest import PACKAGES, import_version
from tests.test_packages import _copy, _drop, _rechecksum


def test_the_timetable_and_stops_are_read() -> None:
    content = read_package(PACKAGES / "demo-1.0.0")
    stops = content.features["transit_stops"]
    assert len(stops) == 8
    assert (stops["ST-A4"][0]["node_id"], stops["ST-A4"][0]["walk_min"]) == ("N-A4", 3)
    assert len(content.records["transit_routes"]) == 2
    assert len(content.records["transit_calendar"]) == 3
    assert len(content.records["hand_check_transit"]) == 222
    assert ("M-A", "transit", "open_data", "1.0.0") in content.coverage


def _edit(pkg: Path, rel: str, old: str, new: str) -> None:
    path = pkg / rel
    content = path.read_text()
    assert old in content
    path.write_text(content.replace(old, new, 1))
    _rechecksum(pkg)


@pytest.mark.parametrize(
    ("rel", "old", "new", "message"),
    [
        (
            "transit/trips.txt",
            "L2,MWF,",
            "L9,MWF,",
            r"transit/trips.txt line \d+: unknown route_id 'L9'",
        ),
        (
            "transit/trips.txt",
            "L2,MWF,",
            "L2,SUN,",
            r"service_id 'SUN' not in the calendar",
        ),
        (
            "transit/stop_times.txt",
            "07:06:00,07:06:00,ST-A2",
            "07:06:00,07:06:00,ST-ZZ",
            r"stop 'ST-ZZ' not in transit_stops",
        ),
        (
            "transit/stop_times.txt",
            "07:06:00,07:06:00,ST-A2",
            "06:50:00,06:50:00,ST-A2",
            r"trip L1-WD-0-0700 arrives before it left the stop before",
        ),
        (
            "transit/stop_times.txt",
            "07:06:00,07:06:00",
            "7.06,7.06",
            r"arrival_time: '7.06' is not a time HH:MM:SS",
        ),
        (
            "transit/calendar.txt",
            "MWF,1,0,1",
            "MWF,1,0,2",
            r"weekday columns must be 0 or 1",
        ),
        (
            "transit/calendar.txt",
            "20260101",
            "2026-01-01",
            r"start_date: '2026-01-01' is not a date YYYYMMDD",
        ),
    ],
)
def test_a_broken_timetable_is_refused_with_its_line(
    tmp_path: Path, rel: str, old: str, new: str, message: str
) -> None:
    pkg = _copy(tmp_path)
    _edit(pkg, rel, old, new)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_a_stop_must_link_to_the_network(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute("UPDATE transit_stops SET node_id = 'N-XX' WHERE stop_id = 'ST-A1'")
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"transit_stops/ST-A1: node N-XX not in the network"):
        read_package(pkg)


def test_an_incomplete_timetable_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _drop(pkg, "transit/calendar.txt")
    with pytest.raises(PackageError, match=r"timetable incomplete: missing transit/calendar.txt"):
        read_package(pkg)


def test_a_package_without_public_transport_still_imports(tmp_path: Path) -> None:
    """The class without a car then walks (R11); earlier schema 2.1 packages keep their meaning."""
    pkg = _copy(tmp_path)
    for name in ("routes", "trips", "stop_times", "calendar"):
        _drop(pkg, f"transit/{name}.txt")
    _drop(pkg, "checks/hand_check_transit.csv")
    manifest = json.loads((pkg / "manifest.json").read_text())
    del manifest["layers"]["transit_stops"]
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    content = read_package(pkg)
    assert content.features["transit_stops"] == {}
    assert content.records["transit_routes"] == []


def test_the_lines_are_listed_with_stops_and_days(as_admin, as_analyst) -> None:  # type: ignore[no-untyped-def]
    dv = import_version(as_admin, "1.0.0")["data_version_id"]
    lines = {
        line["route_id"]: line for line in as_analyst.get(f"/data-versions/{dv}/transit").json()
    }
    assert set(lines) == {"L1", "L2"}
    town, village = lines["L1"], lines["L2"]
    assert town["days"] == ["mo", "tu", "we", "th", "fr", "sa"]
    assert village["days"] == ["mo", "we", "fr"]
    assert [s["stop_id"] for s in village["stops"]] == ["ST-A4", "ST-A5", "ST-A6", "ST-F2", "ST-A3"]
    assert village["stops"][0]["name"] == "A4 crossroads (fictional)"
    # Town: 25 + 25 trips on five weekdays and 6 + 6 on Saturday; village: 2 + 2 on three days.
    assert (town["trips_per_week"], village["trips_per_week"]) == (262, 12)
    stops = as_analyst.get(f"/data-versions/{dv}/layers/transit_stops").json()["features"]
    assert len(stops) == 8
    lon, lat = next(f for f in stops if f["id"] == "ST-A1")["geometry"]["coordinates"]
    assert 19 < lon < 21
    assert 34 < lat < 36


def test_gtfs_stop_positions_match_the_layer(as_admin, db) -> None:  # type: ignore[no-untyped-def]
    """``gtfs/stops.txt`` of the demo (WGS 84) and the layer (EPSG:2100) are the same place."""
    dv = import_version(as_admin, "1.0.0")["data_version_id"]
    demo = PACKAGES.parent / "demo" / "gtfs" / "stops.txt"
    with demo.open(encoding="utf-8") as fh:
        gtfs = {
            r["stop_id"]: (float(r["stop_lon"]), float(r["stop_lat"])) for r in csv.DictReader(fh)
        }
    for sid, lon, lat in db.execute(
        text(
            "SELECT feature_id, ST_X(ST_Transform(geom, 4326)), ST_Y(ST_Transform(geom, 4326)) "
            "FROM data_features WHERE data_version_id = :dv AND layer = 'transit_stops'"
        ),
        {"dv": dv},
    ):
        assert gtfs[sid] == pytest.approx((lon, lat), abs=2e-6), sid  # about 0.2 m


def test_lines_of_an_unknown_data_version(as_analyst) -> None:  # type: ignore[no-untyped-def]
    assert as_analyst.get("/data-versions/999999/transit").status_code == 404
