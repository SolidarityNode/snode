"""Zone types for traffic and parking in a data package (schema 2.1, optional; #208).

OQ-53 keys traffic and parking by zone type; OQ-54: the package carries the zones as polygons
of urban, peri_urban or rural, and every spatial unit, facility and network edge carries the
zone type it lies in. Without a zone layer the package still imports, and one value per
parameter applies to the whole study area.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from solidaritynode_core.model import FacilityId, UnitId

from solidaritynode_backend.services.packages import PackageError, read_package
from solidaritynode_backend.services.parameter_set import (
    KEY_COLUMNS,
    parameter_set_sha256,
)
from solidaritynode_backend.services.study_area import load_study_area
from tests.conftest import import_version

PACKAGES = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "packages"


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


def _without_zones(pkg: Path) -> None:
    """Remove the zone layer and every zone type, as in a package made before #208."""
    manifest = json.loads((pkg / "manifest.json").read_text())
    del manifest["layers"]["zones"]
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    _sql(
        pkg,
        "UPDATE spatial_units SET zone_type = NULL",
        "UPDATE facilities SET zone_type = NULL",
        "UPDATE network_edges SET zone_type = NULL",
    )


def _rewrite_values(pkg: Path, keep: object) -> None:
    """Rewrite ``parameters/values.csv``, keeping the rows and columns ``keep`` allows."""
    path = pkg / "parameters" / "values.csv"
    rows = list(csv.DictReader(io.StringIO(path.read_text())))
    columns = [c for c in rows[0] if keep(c, None)]  # type: ignore[operator]
    out = io.StringIO()
    writer = csv.DictWriter(out, columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(r for r in rows if keep(None, r))  # type: ignore[operator]
    path.write_text(out.getvalue())
    _rechecksum(pkg)


def test_the_demo_package_carries_three_zone_types_and_the_split_edges() -> None:
    features = read_package(PACKAGES / "demo-1.0.0").features
    zones = features["zones"]
    assert {p["zone_type"] for p, _ in zones.values()} == {"urban", "peri_urban", "rural"}
    assert features["spatial_units"]["A2"][0]["zone_type"] == "urban"
    assert features["spatial_units"]["A4"][0]["zone_type"] == "peri_urban"
    assert features["facilities"]["F2"][0]["zone_type"] == "peri_urban"
    edges = features["network_edges"]
    # F1 to A5 leaves the town: split at the zone boundary, one part in each zone (OQ-53).
    assert (edges["E08a"][0]["zone_type"], edges["E08b"][0]["zone_type"]) == (
        "urban",
        "peri_urban",
    )
    assert edges["E08a"][0]["to_node_id"] == edges["E08b"][0]["from_node_id"] == "N-Z08"
    assert "E08" not in edges
    # Where it crosses into M-B, each part belongs to its own municipality.
    assert edges["E03b"][0]["municipality_id"] == "M-B"


def test_a_package_without_a_zone_layer_still_imports(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _without_zones(pkg)
    features = read_package(pkg).features
    assert features["zones"] == {}
    assert all(p.get("zone_type") is None for p, _ in features["network_edges"].values())


def test_a_parameter_set_made_before_zone_types_still_imports(tmp_path: Path) -> None:
    """No ``zone_type`` column and no traffic or parking rows (packages before #208)."""
    pkg = _copy(tmp_path)
    _without_zones(pkg)
    _rewrite_values(
        pkg,
        lambda c, r: (c != "zone_type") if r is None else r["parameter"] not in _ZONE_PARAMS,
    )
    content = read_package(pkg)
    assert content.parameter_set is not None
    assert content.parameter_set.values == 40


_ZONE_PARAMS = ("traffic_factor", "parking_min")


def test_zone_rows_without_a_zone_type_apply_to_the_whole_area(tmp_path: Path) -> None:
    """Without a zone layer, one traffic and one parking row for the whole area (OQ-53 point 4)."""
    pkg = _copy(tmp_path)
    _without_zones(pkg)
    seen: set[str] = set()

    def keep(column: str | None, row: dict[str, str] | None) -> bool:
        if row is None:
            return True
        if row["parameter"] not in _ZONE_PARAMS:
            return True
        if row["parameter"] in seen:
            return False
        seen.add(row["parameter"])
        row["zone_type"] = ""
        return True

    _rewrite_values(pkg, keep)
    summary = read_package(pkg).parameter_set
    assert summary is not None
    assert summary.per_parameter["traffic_factor"] == summary.per_parameter["parking_min"] == 1


@pytest.mark.parametrize(
    ("statement", "message"),
    [
        (
            "UPDATE network_edges SET zone_type = 'suburban' WHERE edge_id = 'E07'",
            r"network_edges/E07: zone_type 'suburban' is not one of urban, peri_urban, rural",
        ),
        (
            "UPDATE facilities SET zone_type = NULL WHERE facility_id = 'F1'",
            r"facilities/F1: zone_type is missing",
        ),
        (
            "UPDATE zones SET zone_type = '' WHERE zone_id = 'Z-A-URBAN'",
            r"zones/Z-A-URBAN: zone_type is missing",
        ),
    ],
)
def test_wrong_or_missing_zone_types_are_refused(
    tmp_path: Path, statement: str, message: str
) -> None:
    pkg = _copy(tmp_path)
    _sql(pkg, statement)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_a_zone_type_without_a_zone_layer_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _without_zones(pkg)
    _sql(pkg, "UPDATE spatial_units SET zone_type = 'urban' WHERE unit_id = 'A2'")
    with pytest.raises(PackageError, match=r"spatial_units/A2: has a zone_type, but the package"):
        read_package(pkg)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"zone_type": "downtown"}, r"unknown zone_type 'downtown'"),
        ({"mode": "car"}, r"traffic_factor takes no mode"),
        ({"unit": "minutes"}, r"unit of traffic_factor is 'factor'"),
    ],
)
def test_wrong_traffic_rows_are_refused(
    tmp_path: Path, change: dict[str, str], message: str
) -> None:
    pkg = _copy(tmp_path)

    def keep(column: str | None, row: dict[str, str] | None) -> bool:
        if row is not None and row["parameter"] == "traffic_factor" and row["zone_type"] == "urban":
            row.update(change)
        return True

    _rewrite_values(pkg, keep)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_rows_without_a_zone_type_keep_their_hash() -> None:
    """Sets and override rows stored before #208 keep their SHA-256 (ADR 0021)."""
    row = {
        "parameter": "t0",
        **{c: "" for c in KEY_COLUMNS},
        "mode": "car",
        "family": "pert",
        "low": "20",
        "most_likely": "30",
        "high": "45",
    }
    before = {k: v for k, v in row.items() if k != "zone_type"}
    assert parameter_set_sha256([row], []) == parameter_set_sha256([before], [])
    assert parameter_set_sha256([{**row, "zone_type": "urban"}], []) != parameter_set_sha256(
        [row], []
    )


def test_import_reads_the_zone_types_into_the_study_area(as_admin: Any, db: Any) -> None:
    """The model gets the zone type of every edge, unit and facility (OQ-53; #204)."""
    outcome = import_version(as_admin, "1.0.0")
    area = load_study_area(db, outcome["data_version_id"])
    edges = {e.id: e for e in area.edges}
    assert (edges["E08a"].zone_type, edges["E08b"].zone_type) == ("urban", "peri_urban")
    assert area.paper1 is not None
    assert area.paper1.unit_zone[UnitId("A4")] == "peri_urban"
    assert area.paper1.facility_zone[FacilityId("F1")] == "urban"
