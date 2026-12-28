"""Direction of network edges in the hub base step (ADR 0024; DP-003)."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.services.hub.direction import direction_columns, edge_direction
from tests.hub.conftest import SOURCES, onboard

TIMES = {"travel_time_walk_min": 6.0, "travel_time_car_min": 2.0}


@pytest.mark.parametrize(
    ("column", "value", "car"),
    [
        ("oneway", "yes", (2.0, None)),  # OSM
        ("oneway", "-1", (None, 2.0)),
        ("oneway", "no", (2.0, 2.0)),
        ("dir_travel", "FT", (2.0, None)),  # ArcGIS
        ("dir_travel", "TF", (None, 2.0)),
        ("direction", "inOppositeDirection", (None, 2.0)),  # INSPIRE
        ("direction", "bothDirections", (2.0, 2.0)),
        ("oneway_car", "forward", (2.0, None)),  # QGIS direction field
        ("oneway_car", "Backward", (None, 2.0)),
        ("oneway_car", "both", (2.0, 2.0)),
    ],
)
def test_direction_values_of_osm_arcgis_inspire_and_qgis(
    column: str, value: str, car: tuple[float | None, float | None]
) -> None:
    found = edge_direction({**TIMES, column: value})
    assert found.times["car"] == car
    assert found.unknown == []


def test_pedestrians_ignore_the_general_one_way_field() -> None:
    found = edge_direction({**TIMES, "oneway": "yes", "oneway_walk": "no"})
    assert found.times == {"walk": (6.0, 6.0), "car": (2.0, None)}
    assert edge_direction({**TIMES, "oneway_walk": "-1"}).times["walk"] == (None, 6.0)


def test_times_per_direction_win_and_unknown_values_are_reported() -> None:
    explicit = edge_direction({**TIMES, "travel_time_walk_tf_min": 4.0, "oneway_walk": "yes"})
    assert explicit.times["walk"] == (6.0, 4.0)
    odd = edge_direction({**TIMES, "oneway": "sometimes"})
    assert odd.times["car"] == (2.0, 2.0)
    assert odd.unknown == [("oneway", "sometimes")]
    assert edge_direction(TIMES).times == {"walk": (6.0, 6.0), "car": (2.0, 2.0)}
    assert direction_columns(["edge_code", "ONEWAY", "length_m"]) == ["oneway"]
    assert direction_columns(TIMES) == []


def _props(db: Session, edge: str) -> dict[str, Any]:
    return dict(
        db.execute(
            text(
                "SELECT properties FROM hub_features "
                "WHERE layer = 'network_edges' AND feature_id = :e"
            ),
            {"e": edge},
        ).scalar_one()
    )


@pytest.mark.usefixtures("demo_sources")
def test_onboarding_reads_direction_from_the_demo_sources(
    hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    e11, e04 = _props(hub_db, "E11"), _props(hub_db, "E04")
    assert (e11["travel_time_car_min"], e11["travel_time_car_tf_min"]) == (None, 4.0)
    assert (e04["travel_time_walk_min"], e04["travel_time_walk_tf_min"]) == (6.0, 6.0)
    codes = {(c["code"], c["params"].get("mode")) for c in record["checks"]}
    assert ("hub.base.one_way", "car") in codes
    assert ("hub.base.components", "walk") in codes
    assert ("hub.base.components", "car") in codes
    unwanted = {"hub.base.no_direction", "hub.base.unit_no_return", "hub.base.slope_twice"}
    assert not {c for c, _ in codes} & unwanted


def _register(db: Session, settings: Any, directory: Path) -> None:
    from solidaritynode_backend.services.hub.sources import register_from_metadata

    register_from_metadata(db, settings, directory, None)
    db.commit()


def _sources(tmp_path: Path, *statements: str) -> Path:
    """A copy of the demo sources with the network changed, registered as a new version."""
    target = tmp_path / "sources"
    shutil.copytree(SOURCES, target)
    with sqlite3.connect(target / "network.gpkg") as db:
        for statement in statements:
            db.execute(statement)
    entries = json.loads((target / "sources.json").read_text())
    for entry in entries:
        if entry["layer_type"] == "network":
            entry["version"] = "test-direction"
    (target / "sources.json").write_text(json.dumps(entries))
    return target


def test_a_one_way_dead_end_is_reported_per_mode(
    hub_db: Session, hub_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    """E13 (drawn A4 → A5) one-way for cars: A4, C1 and C2 can leave but not come back.

    C1 and C2 lie behind A4 (E21, E22), so they share its fate.
    """
    _register(
        hub_db,
        hub_settings,
        _sources(tmp_path, "UPDATE edges SET oneway_car = 'yes' WHERE edge_code = 'E13'"),
    )
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]  # a warning, not an error
    warnings = [c for c in record["checks"] if c["severity"] == "warning"]
    assert [(c["code"], c["params"]["id"], c["params"]["mode"]) for c in warnings] == [
        ("hub.base.unit_no_return", unit, "car") for unit in ("A4", "C1", "C2")
    ]
    assert "but the way back is missing" in warnings[0]["message"]


def test_a_source_without_direction_says_so(
    hub_db: Session, hub_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    _register(
        hub_db,
        hub_settings,
        _sources(
            tmp_path,
            "ALTER TABLE edges DROP COLUMN oneway_car",
            "ALTER TABLE edges DROP COLUMN travel_time_walk_tf_min",
        ),
    )
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    assert "hub.base.no_direction" in {c["code"] for c in record["checks"]}
    e11 = _props(hub_db, "E11")
    assert e11["travel_time_car_min"] == e11["travel_time_car_tf_min"] == 4.0


def test_an_edge_whose_slope_may_count_twice_is_reported(
    hub_db: Session, hub_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    """#93, OQ-36: walking times are for flat ground. E04 climbs 2 % from F4 to B1; a source with
    9 min up and 6 down is taken, with a warning. The demo source itself gives none."""
    changed = "UPDATE edges SET travel_time_walk_min = 9 WHERE edge_code = 'E04'"
    _register(hub_db, hub_settings, _sources(tmp_path, changed))
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]  # a warning, not an error
    (found,) = [c for c in record["checks"] if c["severity"] == "warning"]
    assert (found["code"], found["params"]) == (
        "hub.base.slope_twice",
        {"count": 1, "edges": "E04"},
    )
    e04 = _props(hub_db, "E04")
    assert (e04["travel_time_walk_min"], e04["travel_time_walk_tf_min"]) == (9.0, 6.0)
