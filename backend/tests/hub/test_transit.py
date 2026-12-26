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
from datetime import date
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
    # D1 lies outside the study area; the industrial area is 700 m from the nearest walking edge.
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
    # Only the position: the model computes the walk to the network from it (OQ-59, #94).
    assert stops["ST-A4"]["name"] == "A4 crossroads (fictional)"
    assert not {"node_id", "walk_min"} & set(stops["ST-A4"])
    assert (stops["ST-F4"]["municipality_id"], stops["ST-F4"]["role"]) == ("M-B", "buffer")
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
    """The conventions of DP-001: one bus each way, walking only on the stop links (OQ-52).

    The links are the hand-check convention of the demo (``transit_stop_links.csv``), not part of
    the package; the stop of line 3 at F4 has none and serves neither case.
    """
    pkg = _package_dir(hub_settings, published)
    with (DEMO / "transit_stop_links.csv").open(encoding="utf-8") as fh:
        link = {r["stop_id"]: (r["node_id"], float(r["walk_min"])) for r in csv.DictReader(fh)}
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
            if a in link and b in link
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


def _feed_with_a_stop_between_a1_and_a2() -> bytes:
    """The regional feed with ST-MID, halfway along the 2 km road E01 (A1 – A2) and 83 m off it.

    The first bus of line 1 calls there three minutes after A1.
    """
    files = _feed_files()
    rows = {r["stop_id"]: r for r in csv.DictReader(io.StringIO(files["stops.txt"]))}
    lat, lon = (
        (float(rows["ST-A1"][c]) + float(rows["ST-A2"][c])) / 2 for c in ("stop_lat", "stop_lon")
    )
    files["stops.txt"] += f"ST-MID,Halfway (fictional),{lat},{lon}\n"
    calls = list(csv.DictReader(io.StringIO(files["stop_times.txt"])))
    for call in calls:
        call["stop_sequence"] = str(10 * int(call["stop_sequence"]))
    calls.append(
        {
            "trip_id": "L1-WD-0-0700",
            "arrival_time": "07:03:00",
            "departure_time": "07:03:00",
            "stop_id": "ST-MID",
            "stop_sequence": "15",
        }
    )
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, list(calls[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(calls)
    files["stop_times.txt"] = buffer.getvalue()
    return _zip(files)


def test_a_stop_beside_a_long_edge_far_from_its_nodes_is_kept(
    hub_db: Session, hub_settings: Any, hub_worker: Any, published: dict[str, Any]
) -> None:
    """What counts is the nearest walking edge, not its nodes (OQ-59 point 1; #292).

    By hand: E01 runs along y = 3 881 000 from x = 131 000 to 133 000; ST-MID is at (132 000,
    3 880 916.7), so 83 m from the edge and √(1000² + 83²) = 1 003 m from both nodes.
    """
    from solidaritynode_backend.services.hub.sources import register_source
    from solidaritynode_backend.services.packages import read_package

    feed = _feed_with_a_stop_between_a1_and_a2()
    register_source(
        hub_db, hub_settings, io.BytesIO(feed), "gtfs.zip", _meta(version="2026-12"), None
    )
    hub_db.commit()
    second = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    pkg = _package_dir(hub_settings, second)
    content = read_package(pkg)
    props, wkb = content.features["transit_stops"]["ST-MID"]
    assert props["valid_to"] is None
    distances = hub_db.execute(
        text(
            "SELECT feature_id, ST_Distance(geom, ST_SetSRID(ST_GeomFromWKB(:wkb), 2100)) "
            "FROM hub_features WHERE feature_id IN ('E01', 'N-A1', 'N-A2')"
        ),
        {"wkb": wkb},
    )
    assert {i: round(d) for i, d in distances} == {"E01": 83, "N-A1": 1003, "N-A2": 1003}
    calls = [r["stop_id"] for r in _table(pkg, "stop_times.txt") if r["trip_id"] == "L1-WD-0-0700"]
    assert calls == ["ST-A1", "ST-MID", "ST-A2", "ST-F1"]
    report = hub_db.execute(
        text(
            "SELECT outputs -> 'transit' FROM hub_processing_records "
            "WHERE kind = 'package_publish' ORDER BY id DESC LIMIT 1"
        )
    ).scalar_one()
    assert [s["stop_id"] for s in report["stops_far"]] == ["ST-IND"]


def test_a_stop_without_a_walking_edge_near_it_is_reported_and_left_out(
    hub_db: Session, published: dict[str, Any], tmp_path: Path
) -> None:
    """The road is missing from the network data, closed, or for cars only."""
    from solidaritynode_backend.services.hub.transit import convert_feed

    feed = tmp_path / "feed.zip"
    feed.write_bytes(_feed_with_a_stop_between_a1_and_a2())

    def ids(layer: str) -> list[str]:
        return list(
            hub_db.scalars(
                text("SELECT feature_id FROM hub_features WHERE layer = :l"), {"l": layer}
            )
        )

    def convert(edges: list[str]) -> Any:
        return convert_feed(
            hub_db,
            feed,
            srid=2100,
            quality="open_data",
            units=ids("spatial_units"),
            walk_edges=edges,
            max_link_m=400,
            publish_date=date(2026, 12, 26),
        )

    # Without E01 the nearest walking edges are those at A1 and A2, 1 km away.
    result = convert([e for e in ids("network_edges") if e != "E01"])
    far = {s["stop_id"]: s["distance_m"] for s in result.report["stops_far"]}
    assert far["ST-MID"] >= 1000
    assert "ST-MID" not in {s["feature_id"] for s in result.stops}
    assert b"ST-MID" not in result.files["transit/stop_times.txt"]
    warning = next(c for c in result.checks if c["code"] == "hub.transit.far")
    assert f"ST-MID ({far['ST-MID']} m)" in warning["message"]
    # No walking edge at all: every stop is reported, without a distance.
    nothing = convert([])
    assert (nothing.stops, nothing.files) == ([], {})
    assert {"stop_id": "ST-MID", "distance_m": None} in nothing.report["stops_far"]


def test_publication_places_no_stop_on_a_road_for_cars_only(
    hub_db: Session, hub_settings: Any, hub_worker: Any, published: dict[str, Any]
) -> None:
    """ST-MID is 83 m from E01, now for cars only; the nearest walking edges are 1 km away."""
    from solidaritynode_backend.services.hub.sources import register_source
    from solidaritynode_backend.services.packages import read_package

    hub_db.execute(
        text(
            "UPDATE hub_features SET properties = properties "
            '|| \'{"travel_time_walk_min": null, "travel_time_walk_tf_min": null}\' '
            "WHERE layer = 'network_edges' AND feature_id = 'E01'"
        )
    )
    feed = _feed_with_a_stop_between_a1_and_a2()
    register_source(
        hub_db, hub_settings, io.BytesIO(feed), "gtfs.zip", _meta(version="2026-12"), None
    )
    hub_db.commit()
    second = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    content = read_package(_package_dir(hub_settings, second))
    e01 = content.features["network_edges"]["E01"][0]
    assert e01["travel_time_car_min"] is not None  # still in the package, for cars
    assert "ST-MID" not in content.features["transit_stops"]
    report = hub_db.execute(
        text(
            "SELECT outputs -> 'transit' FROM hub_processing_records "
            "WHERE kind = 'package_publish' ORDER BY id DESC LIMIT 1"
        )
    ).scalar_one()
    far = {s["stop_id"]: s["distance_m"] for s in report["stops_far"]}
    assert sorted(far) == ["ST-IND", "ST-MID"]
    assert far["ST-MID"] >= 1000


def test_a_stop_is_placed_only_on_an_open_edge_that_can_be_walked() -> None:
    from solidaritynode_backend.services.hub.transit import walking_edges

    def edge(fid: str, valid_to: date | None = None, **times: float) -> dict[str, Any]:
        return {"feature_id": fid, "valid_to": valid_to, "properties": times}

    today = date(2026, 12, 26)
    edges = [
        edge("walk", travel_time_walk_min=5),
        edge("one-way", travel_time_walk_tf_min=5),
        edge("car-only", travel_time_car_min=1),
        edge("closed", today, travel_time_walk_min=5),
        edge("closes-later", date(2027, 1, 1), travel_time_walk_min=5),
    ]
    assert walking_edges(edges, today) == ["closes-later", "one-way", "walk"]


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
