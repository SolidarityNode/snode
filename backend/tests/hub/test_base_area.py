"""What the base steps of a hub load together for a ``travel_time`` buffer (DP-003; #385).

A buffer has two legs, each up to the limit: from the municipality to a facility, then from that
facility to the units that compete for it (OQ-28 decision 1). The base step of one municipality
loads one leg around it. Known answers by hand, on five units along a straight motorway
(120 km/h, 2 km a minute; limit 45 min, so a base step loads what lies within 97.5 km):

====  ============  =========  ==============================================
Unit  Municipality  x (km)     Node (km); car minutes
====  ============  =========  ==============================================
CO1   M-CO (core)   0-10       5
FA1   M-FA          75-85      80; 37.5 from CO1; the only facility is here
ST1   M-ST          100-110    105; 12.5 from FA1
ST2   M-ST          110-150    130; 25 from FA1
FR1   M-FR          150-160    155; 37.5 from FA1
====  ============  =========  ==============================================

A junction (N-J2) lies in ST2 at x = 115. M-CO's own base step ends at x = 107.5 km, so ST2 (62.5
min from CO1) and FR1 (75 min) are beyond it. Both compete for the facility of FA1, which CO1
reaches, so both belong to the buffer.
"""

from __future__ import annotations

import csv
import io
import json
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import IMPORTS, SOURCES, onboard
from tests.hub.test_publish import _area, _package_dir, _publish

X0, Y0 = 130_000.0, 3_880_000.0  # the demo's grid origin, in open sea (DP-001)
STAMP = "2026-12-26T00:00:00.000Z"
MUNICIPALITIES = {"M-CO": (0, 10), "M-FA": (75, 85), "M-ST": (100, 150), "M-FR": (150, 160)}
UNITS = {
    # unit: municipality, from km, to km
    "CO1": ("M-CO", 0, 10),
    "FA1": ("M-FA", 75, 85),
    "ST1": ("M-ST", 100, 110),
    "ST2": ("M-ST", 110, 150),
    "FR1": ("M-FR", 150, 160),
}
MOTORWAY = {"CO1": 5, "FA1": 80, "ST1": 105, "J2": 115, "ST2": 130, "FR1": 155}  # node: km
NODES = {f"N-{n}" for n in MOTORWAY}
MIN_PER_KM = 0.5  # 120 km/h


def _point(x_km: float, y_km: float) -> list[float]:
    return [X0 + 1000 * x_km, Y0 + 1000 * y_km]


def _box(x0: float, x1: float) -> dict[str, Any]:
    corners = ((x0, 0), (x1, 0), (x1, 10), (x0, 10), (x0, 0))
    return {"type": "Polygon", "coordinates": [[_point(*c) for c in corners]]}


def _write_sources(out: Path, version: str, without_nodes: frozenset[str] = frozenset()) -> None:
    """The six source files of the motorway example, with their registration metadata."""
    from solidaritynode_backend.gpkg import Srs, write_geopackage

    out.mkdir(parents=True)
    srs = [Srs("GGRS87 / Greek Grid", 2100, "EPSG", 2100, "undefined")]
    node = {n: _point(x, 5) for n, x in MOTORWAY.items()}

    def polygons(name: str, columns: list[str], rows: list[Any]) -> None:
        typed = tuple((c, "TEXT") for c in columns)
        write_geopackage(
            out / f"{name}.gpkg", srs, [(name, "POLYGON", 2100, name, typed, rows)], STAMP
        )

    polygons(
        "boundaries",
        ["municipality_code", "name"],
        [(_box(*x), [m, f"{m} (fictional)"]) for m, x in MUNICIPALITIES.items()],
    )
    polygons(
        "spatial_units",
        ["unit_code", "name", "municipality_code"],
        [(_box(a, b), [u, f"{u} (fictional)", m]) for u, (m, a, b) in UNITS.items()],
    )
    edges = [
        (a, b, MOTORWAY[b] - MOTORWAY[a])
        for a, b in pairwise(MOTORWAY)
        if not {a, b} & without_nodes
    ]
    write_geopackage(
        out / "network.gpkg",
        srs,
        [
            (
                "nodes",
                "POINT",
                2100,
                "nodes",
                (("node_code", "TEXT"),),
                [
                    ({"type": "Point", "coordinates": xy}, [f"N-{u}"])
                    for u, xy in node.items()
                    if u not in without_nodes
                ],
            ),
            (
                "edges",
                "LINESTRING",
                2100,
                "edges",
                (
                    ("edge_code", "TEXT"),
                    ("from_node", "TEXT"),
                    ("to_node", "TEXT"),
                    ("length_m", "REAL"),
                    ("travel_time_walk_min", "REAL"),
                    ("travel_time_car_min", "REAL"),
                ),
                [
                    (
                        {"type": "LineString", "coordinates": [node[a], node[b]]},
                        # A motorway: no walking.
                        [f"{a}-{b}", f"N-{a}", f"N-{b}", 1000.0 * km, None, km * MIN_PER_KM],
                    )
                    for a, b, km in edges
                ],
            ),
        ],
        STAMP,
    )
    groups = [r["group_id"] for r in csv.DictReader((SOURCES / "groups.csv").open())]
    rows = [f"{u},{g},100" for u in UNITS for g in groups]
    (out / "population.csv").write_text("\n".join(["unit_code,group_id,population", *rows]) + "\n")
    for name in ("groups.csv", "services.csv"):
        (out / name).write_bytes((SOURCES / name).read_bytes())
    listed = json.loads((SOURCES / "sources.json").read_text())
    kept = [{**e, "version": version} for e in listed if (out / e["file"]).exists()]
    (out / "sources.json").write_text(json.dumps(kept))


@pytest.fixture
def travel_settings(hub_settings: Any) -> Any:
    return hub_settings.model_copy(update={"hub_buffer_rule": "travel_time"})


def _register(db: Session, settings: Any, out: Path) -> None:
    from solidaritynode_backend.services.hub.sources import register_from_metadata

    register_from_metadata(db, settings, out, None)
    db.commit()


@pytest.fixture
def motorway(hub_db: Session, travel_settings: Any, tmp_path: Path) -> None:
    _write_sources(tmp_path / "one", "one")
    _register(hub_db, travel_settings, tmp_path / "one")


def _add_the_facility(db: Session, settings: Any) -> None:
    """The demo's community centre, moved to the node of FA1."""
    from solidaritynode_backend.services.hub.facilities import (
        ImportRequest,
        approve_changeset,
        create_import,
    )

    x, y = _point(80, 5)
    rows = list(csv.DictReader((IMPORTS / "facilities-M-B.csv").open(encoding="utf-8")))
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]))
    writer.writeheader()
    writer.writerows({**r, "municipality": "M-FA", "x": x, "y": y} for r in rows)
    request = ImportRequest("M-FA", source="Synthetic municipal register")
    data = out.getvalue().encode()
    approve_changeset(db, settings, create_import(db, settings, request, "f.csv", data, 1), 1)
    db.commit()


def _open(db: Session, layer: str) -> set[str]:
    return set(
        db.scalars(
            text("SELECT feature_id FROM hub_features WHERE layer = :l AND valid_to IS NULL"),
            {"l": layer},
        )
    )


@pytest.mark.usefixtures("motorway", "hub_users")
def test_one_base_step_loads_one_leg_and_a_facility_brings_the_other(
    hub_db: Session, travel_settings: Any, hub_worker: Any
) -> None:
    """Why the hub holds both legs: no facility enters it before its municipality's base step."""
    from solidaritynode_backend.services.hub.common import HubError

    record = onboard(hub_db, travel_settings, hub_worker, "M-CO")
    assert record["status"] == "succeeded", record["checks"]
    assert _open(hub_db, "spatial_units") == {"CO1", "FA1", "ST1"}
    with pytest.raises(HubError, match="M-FA"):
        _add_the_facility(hub_db, travel_settings)
    hub_db.rollback()
    onboard(hub_db, travel_settings, hub_worker, "M-FA")
    assert _open(hub_db, "spatial_units") == set(UNITS)
    _add_the_facility(hub_db, travel_settings)


@pytest.mark.usefixtures("motorway", "hub_users")
@pytest.mark.parametrize(
    "order",
    [("M-CO", "M-FA"), ("M-FA", "M-CO"), ("M-CO", "M-FA", "M-CO")],
    ids=["core first", "facility first", "core again"],
)
def test_the_package_has_the_competitors_beyond_the_cores_own_area(
    hub_db: Session, travel_settings: Any, hub_worker: Any, order: tuple[str, ...]
) -> None:
    """UAT of #385: whichever base step runs last, the buffer has both legs."""
    from solidaritynode_backend.services.packages import read_package

    closed: list[str] = []
    for municipality in order:
        record = onboard(hub_db, travel_settings, hub_worker, municipality)
        assert record["status"] == "succeeded", record["checks"]
        closed += [f for v in record["outputs"]["layers"].values() for f in v["closed"]]
    _add_the_facility(hub_db, travel_settings)
    _area(hub_db, travel_settings, "study-area-co", "M-CO")
    content = read_package(
        _package_dir(
            travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-co")
        )
    )
    assert set(content.features["spatial_units"]) == set(UNITS)
    assert set(content.features["network_nodes"]) == NODES
    assert len(content.features["network_edges"]) == 5
    assert closed == []  # nothing disappeared from the sources


@pytest.mark.usefixtures("motorway")
def test_a_base_step_closes_only_what_is_gone_from_the_part_it_read(
    hub_db: Session, travel_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    """A new network source without the nodes of ST1 and ST2 (and so without their edges)."""
    onboard(hub_db, travel_settings, hub_worker, "M-CO")
    onboard(hub_db, travel_settings, hub_worker, "M-FA")
    assert _open(hub_db, "network_nodes") == NODES
    gone = frozenset({"ST1", "ST2"})
    _write_sources(tmp_path / "two", "two", without_nodes=gone)
    _register(hub_db, travel_settings, tmp_path / "two")

    record = onboard(hub_db, travel_settings, hub_worker, "M-CO")
    layers = record["outputs"]["layers"]
    assert layers["network_nodes"]["closed"] == ["N-ST1"]  # ST2 is beyond what it read
    assert sorted(layers["network_edges"]["closed"]) == ["FA1-ST1", "ST1-J2"]

    record = onboard(hub_db, travel_settings, hub_worker, "M-FA")
    layers = record["outputs"]["layers"]
    assert layers["network_nodes"]["closed"] == ["N-ST2"]
    assert sorted(layers["network_edges"]["closed"]) == ["J2-ST2", "ST2-FR1"]


def test_the_box_read_from_a_source_in_another_crs_holds_the_whole_area(hub_db: Session) -> None:
    """The north side of a 200 km box is an arc in degrees, higher in the middle than its ends."""
    from solidaritynode_backend.services.hub.base import _bbox

    area = "ST_MakeEnvelope(400000, 4100000, 600000, 4300000, 2100)"
    corners = hub_db.execute(
        text(f"SELECT ST_YMax(ST_Transform({area}, 4326))"),
    ).scalar_one()
    middle = hub_db.execute(
        text("SELECT ST_Y(ST_Transform(ST_SetSRID(ST_MakePoint(500000, 4300000), 2100), 4326))")
    ).scalar_one()
    assert middle > corners
    top = _bbox(hub_db, area, 4326, {})[3]
    assert top == pytest.approx(middle, abs=1e-5)
    assert _bbox(hub_db, area, 2100, {}) == (400000, 4100000, 600000, 4300000)
