"""Direction in data packages: travel time per direction and hand checks both ways (ADR 0024)."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from solidaritynode_core.model import TransportMode

from solidaritynode_backend.services.packages import PackageError, read_package
from solidaritynode_backend.services.study_area import load_study_area
from tests.conftest import PACKAGES, import_version

CAR, WALK = TransportMode.CAR, TransportMode.WALK
REVERSE_COLUMNS = ("travel_time_walk_tf_min", "travel_time_car_tf_min")


def _copy(tmp_path: Path) -> Path:
    target = tmp_path / "pkg"
    shutil.copytree(PACKAGES / "demo-1.0.0", target)
    return target


def _rechecksum(pkg: Path) -> None:
    manifest = json.loads((pkg / "manifest.json").read_text())
    for entry in manifest["files"]:
        entry["sha256"] = hashlib.sha256((pkg / entry["path"]).read_bytes()).hexdigest()
    (pkg / "manifest.json").write_text(json.dumps(manifest))


def _sql(pkg: Path, *statements: str) -> None:
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        for statement in statements:
            db.execute(statement)
    _rechecksum(pkg)


def test_the_demo_package_carries_a_one_way_edge_and_a_time_per_direction() -> None:
    edges = read_package(PACKAGES / "demo-1.0.0").features["network_edges"]
    e11, e04 = edges["E11"][0], edges["E04"][0]
    assert (e11["travel_time_car_min"], e11["travel_time_car_tf_min"]) == (None, 4.0)
    # On foot the times are for flat ground, the same both ways: the slope makes them differ.
    assert (e04["travel_time_walk_min"], e04["travel_time_walk_tf_min"]) == (6.0, 6.0)
    assert e04["slope_pct"] == 2.0


def test_import_reads_direction_into_the_study_area(as_admin: Any, db: Any) -> None:
    outcome = import_version(as_admin, "1.0.0")
    area = load_study_area(db, outcome["data_version_id"])
    edges = {e.id: e for e in area.edges}
    assert (edges["E11"].minutes(CAR), edges["E11"].minutes(CAR, forward=False)) == (None, 4.0)
    assert (edges["E04"].minutes(WALK), edges["E04"].minutes(WALK, forward=False)) == (6.0, 6.0)
    assert edges["E04"].slope_pct == 2.0  # from → to: 80 m up to 90 m in 500 m (OQ-36)
    assert area.node_elevations["N-B1"] == 90.0
    assert area.node_positions["N-F4"] == (136500.0, 3881000.0)
    assert edges["E01"].minutes(CAR, forward=False) == edges["E01"].minutes(CAR)
    directions = {h.direction for h in area.hand_checks}
    assert directions == {"to_facility", "from_facility"}


def test_a_package_without_the_reverse_columns_is_the_same_both_ways(tmp_path: Path) -> None:
    """Every package made before ADR 0024: no ``_tf_`` columns, no hand-check direction."""
    pkg = _copy(tmp_path)
    _sql(pkg, *(f"ALTER TABLE network_edges DROP COLUMN {c}" for c in REVERSE_COLUMNS))
    checks = pkg / "checks" / "hand_check_travel_times.csv"
    lines = checks.read_text().splitlines()
    kept = [",".join(p for i, p in enumerate(line.split(",")) if i != 2) for line in lines]
    rows = [kept[0]] + [
        k for k, line in zip(kept[1:], lines[1:], strict=True) if "to_facility" in line
    ]
    checks.write_text("\n".join(rows) + "\n")
    _rechecksum(pkg)
    content = read_package(pkg)
    e04 = content.features["network_edges"]["E04"][0]
    assert not set(REVERSE_COLUMNS) & set(e04)
    assert "direction" not in content.records["hand_checks"][0]


@pytest.mark.parametrize(
    ("statement", "message"),
    [
        (
            "UPDATE network_edges SET travel_time_car_tf_min = -1 WHERE edge_id = 'E01'",
            "network_edges/E01: travel_time_car_tf_min must be a number of minutes >= 0",
        ),
        (
            "UPDATE network_edges SET travel_time_walk_min = 1e999 WHERE edge_id = 'E02'",
            "network_edges/E02: travel_time_walk_min must be a number of minutes >= 0",
        ),
    ],
)
def test_bad_edge_times_are_refused(tmp_path: Path, statement: str, message: str) -> None:
    pkg = _copy(tmp_path)
    _sql(pkg, statement)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_a_bad_hand_check_direction_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    checks = pkg / "checks" / "hand_check_travel_times.csv"
    checks.write_text(checks.read_text().replace(",from_facility,", ",to_unit,", 1))
    _rechecksum(pkg)
    with pytest.raises(PackageError, match="direction: 'to_unit' is not to_facility or"):
        read_package(pkg)


def test_import_warns_when_a_slope_may_count_twice(tmp_path: Path) -> None:
    """#93, OQ-36: walking times are for flat ground. An edge with a slope and different times per
    direction is reported, never refused; one without a slope, or one-way on foot, is not."""
    pkg = _copy(tmp_path)
    _sql(
        pkg,
        "UPDATE network_edges SET travel_time_walk_min = 9 WHERE edge_id IN ('E04', 'E12')",
        "UPDATE network_edges SET travel_time_walk_min = 9, slope_pct = NULL WHERE edge_id = 'E07'",
        "UPDATE network_edges SET travel_time_walk_tf_min = NULL WHERE edge_id = 'E03b'",
    )
    (warning,) = [w for w in read_package(pkg).warnings if "slope" in w]
    assert warning.startswith(
        "network_edges: 2 walking edge(s) have a slope and different walking times per direction "
        "(E04, E12)."
    )


def test_a_time_per_direction_on_foot_is_read(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _sql(pkg, "UPDATE network_edges SET travel_time_walk_min = 9 WHERE edge_id = 'E04'")
    e04 = read_package(pkg).features["network_edges"]["E04"][0]
    assert (e04["travel_time_walk_min"], e04["travel_time_walk_tf_min"]) == (9.0, 6.0)


def test_the_demo_packages_have_no_reach_warnings() -> None:
    for version in ("1.0.0", "1.1.0"):
        assert read_package(PACKAGES / f"demo-{version}").warnings == []


def test_package_checks_warn_about_a_unit_that_cannot_come_back(tmp_path: Path) -> None:
    """E13 is A4's only road (drawn A4 → A5): one-way for cars, A4 can leave but not return."""
    pkg = _copy(tmp_path)
    _sql(pkg, "UPDATE network_edges SET travel_time_car_tf_min = NULL WHERE edge_id = 'E13'")
    content = read_package(pkg)
    assert content.warnings == [
        "network, car: spatial unit A4 reaches the main network but cannot come back from it"
    ]
