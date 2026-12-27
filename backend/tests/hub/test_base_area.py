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


def _add_the_facility(db: Session, settings: Any, y_km: float = 5) -> None:
    """Import the demo's community centre in FA1, at the node or ``y_km`` across the road."""
    x, y = _point(80, y_km)
    rows = list(csv.DictReader((IMPORTS / "facilities-M-B.csv").open(encoding="utf-8")))
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]))
    writer.writeheader()
    writer.writerows({**r, "municipality": "M-FA", "x": x, "y": y} for r in rows)
    _import(db, settings, out.getvalue().encode())


def _import(db: Session, settings: Any, data: bytes) -> None:
    from solidaritynode_backend.services.hub.facilities import (
        ImportRequest,
        approve_changeset,
        create_import,
    )

    request = ImportRequest("M-FA", source="Synthetic municipal register")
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


# --- The limit against the base step of a facility's municipality (#399) --------------------


def _card(db: Session, settings: Any) -> dict[str, Any]:
    from solidaritynode_backend.services.hub.publish import list_study_areas

    return list_study_areas(db, settings)[0]


@pytest.mark.usefixtures("motorway", "hub_users")
def test_a_short_base_step_of_a_facilitys_municipality_is_named(
    hub_db: Session, travel_settings: Any, hub_worker: Any
) -> None:
    """With 25 min a base step loads what lies within 54.2 km, so M-FA's ends before FR1 (65 km
    from it). FR1 is 37.5 min from the facility: with a limit of 45 it competes and is missing.
    """
    from solidaritynode_backend.services.hub.publish import pending_changes

    short = travel_settings.model_copy(update={"hub_buffer_time_limit_min": 25.0})
    onboard(hub_db, short, hub_worker, "M-FA")
    onboard(hub_db, short, hub_worker, "M-CO")
    _add_the_facility(hub_db, short)
    _area(hub_db, short, "study-area-co", "M-CO")
    # Limit 25: the facility is 37.5 min away, out of the buffer, and nothing is short.
    assert _card(hub_db, short)["base_steps_below"] == []

    onboard(hub_db, travel_settings, hub_worker, "M-CO")  # the core only, with 45
    card = _card(hub_db, travel_settings)
    assert card["buffer_municipalities"] == ["M-FA", "M-ST"]  # FR1 competes, but is not there
    assert card["base_steps_below"] == [{"municipality_id": "M-FA", "limit_min": 25}]

    onboard(hub_db, travel_settings, hub_worker, "M-FA")
    card = _card(hub_db, travel_settings)
    # M-ST and M-FR have no facility in the buffer: their own base steps are not needed.
    assert card["buffer_municipalities"] == ["M-FA", "M-FR", "M-ST"]
    assert card["base_steps_below"] == []

    # Once the package has the facility it stays in every later one; with the limit back at 25
    # it is not in the buffer that this limit selects, so its base step is not asked for.
    _publish(hub_db, travel_settings, hub_worker, "study-area-co")
    onboard(
        hub_db, short.model_copy(update={"hub_buffer_time_limit_min": 10.0}), hub_worker, "M-FA"
    )
    assert "M-FA" in pending_changes(hub_db, short, "study-area-co")["buffer"]
    assert _card(hub_db, short)["base_steps_below"] == []
    assert _card(hub_db, travel_settings)["base_steps_below"] == [
        {"municipality_id": "M-FA", "limit_min": 10}
    ]


# --- Facilities linked to a far node (#399) --------------------------------------------------


def _facility(db: Session) -> dict[str, Any]:
    row = db.execute(text("SELECT * FROM hub_features WHERE layer = 'facilities'")).mappings().one()
    return dict(row)


def _far(record: dict[str, Any]) -> list[dict[str, Any]]:
    assert record["status"] == "succeeded", record["checks"]
    return [c for c in record["checks"] if c["code"] == "hub.base.facility_far_node"]


@pytest.mark.usefixtures("hub_users")
def test_a_base_step_lists_a_facility_that_has_a_nearer_open_node(
    hub_db: Session, travel_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    """The facility is imported while the node of FA1, 2.2 km from it, is closed. By hand: its
    node is then N-ST1, 25 km along the road and 2.2 across: sqrt(25 000² + 2 200²) = 25 097 m."""
    from solidaritynode_backend.services.hub.facilities import facilities_export

    _write_sources(tmp_path / "all", "all")
    _write_sources(tmp_path / "closed", "closed", without_nodes=frozenset({"FA1"}))
    _write_sources(tmp_path / "open", "open")
    for name in ("all", "closed"):
        _register(hub_db, travel_settings, tmp_path / name)
        onboard(hub_db, travel_settings, hub_worker, "M-FA")
    assert "N-FA1" not in _open(hub_db, "network_nodes")
    _add_the_facility(hub_db, travel_settings, y_km=7.2)
    assert _facility(hub_db)["properties"]["node_id"] == "N-ST1"
    # The nearest of the nodes that are open: nothing to report yet.
    assert _far(onboard(hub_db, travel_settings, hub_worker, "M-FA")) == []

    _register(hub_db, travel_settings, tmp_path / "open")
    before = _facility(hub_db)
    # The base step of another municipality lists it too: the facility is in the area it read.
    for municipality in ("M-FA", "M-CO"):
        [listed] = _far(onboard(hub_db, travel_settings, hub_worker, municipality))
        assert listed["severity"] == "warning"
        assert listed["params"] == {
            "id": before["feature_id"],
            "municipality": "M-FA",
            "node": "N-ST1",
            "distance_m": 25097,
            "nearest": "N-FA1",
            "nearest_m": 2200,
        }
        assert _facility(hub_db) == before  # only an import changes a facility

    # As the user guide says: import the current facilities again, without editing the file.
    file, _, _ = facilities_export(hub_db, "M-FA", "csv")
    _import(hub_db, travel_settings, file)
    after = _facility(hub_db)
    assert (after["feature_id"], after["properties"]["node_id"]) == (before["feature_id"], "N-FA1")
    assert _far(onboard(hub_db, travel_settings, hub_worker, "M-FA")) == []


@pytest.mark.usefixtures("motorway", "hub_users")
def test_a_facility_whose_node_was_closed_is_listed(
    hub_db: Session, travel_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    """Its node is gone from the source: the nearest open one is farther, 25 km away."""
    onboard(hub_db, travel_settings, hub_worker, "M-FA")
    _add_the_facility(hub_db, travel_settings)
    _write_sources(tmp_path / "two", "two", without_nodes=frozenset({"FA1"}))
    _register(hub_db, travel_settings, tmp_path / "two")
    [listed] = _far(onboard(hub_db, travel_settings, hub_worker, "M-FA"))
    assert (listed["params"]["node"], listed["params"]["distance_m"]) == ("N-FA1", 0)
    assert (listed["params"]["nearest"], listed["params"]["nearest_m"]) == ("N-ST1", 25000)


@pytest.mark.usefixtures("motorway", "hub_users")
def test_a_facility_on_its_nearest_node_or_as_near_to_another_is_not_listed(
    hub_db: Session, travel_settings: Any, hub_worker: Any
) -> None:
    """Halfway between N-ST1 (105) and N-J2 (115) either node is the nearest; so is one within
    the millimetre to which an import rounds the coordinates. A closed facility is not listed."""
    onboard(hub_db, travel_settings, hub_worker, "M-FA")
    _add_the_facility(hub_db, travel_settings)
    fid = _facility(hub_db)["feature_id"]
    for x_km, node, listed in (
        (110, "N-ST1", 0),
        (110, "N-J2", 0),
        (110.000001, "N-ST1", 0),
        (110.001, "N-ST1", 1),
    ):
        x, y = _point(x_km, 5)
        hub_db.execute(
            text(
                "UPDATE hub_features SET geom = ST_SetSRID(ST_MakePoint(:x, :y), 2100), "
                "properties = properties || jsonb_build_object('node_id', CAST(:n AS text)), "
                "valid_to = NULL WHERE feature_id = :f"
            ),
            {"x": x, "y": y, "n": node, "f": fid},
        )
        hub_db.commit()
        assert len(_far(onboard(hub_db, travel_settings, hub_worker, "M-FA"))) == listed
    hub_db.execute(
        text("UPDATE hub_features SET valid_to = current_date WHERE feature_id = :f"), {"f": fid}
    )
    hub_db.commit()
    assert _far(onboard(hub_db, travel_settings, hub_worker, "M-FA")) == []
