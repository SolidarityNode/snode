"""Data packages: format, checksums, schema version, preview and import (ADR 0013)."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest
from solidaritynode_core.model import WeeklyHours, parse_opening_hours
from sqlalchemy import text

from solidaritynode_backend.services.packages import (
    IncompatibleSchemaError,
    PackageError,
    archive_directory,
    opened_package,
    read_package,
)
from tests.conftest import PACKAGES, REPO, import_version


def _load_builder():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "build_demo_packages", REPO / "scripts" / "build_demo_packages.py"
    )
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_demo_packages_are_current(tmp_path: Path) -> None:
    _load_builder().build(tmp_path)
    for version in ("1.0.0", "1.1.0"):
        built = sorted(
            p.relative_to(tmp_path / f"demo-{version}")
            for p in (tmp_path / f"demo-{version}").rglob("*")
            if p.is_file()
        )
        committed = PACKAGES / f"demo-{version}"
        for rel in built:
            assert (tmp_path / f"demo-{version}" / rel).read_bytes() == (
                committed / rel
            ).read_bytes(), rel


def test_reads_good_package() -> None:
    content = read_package(PACKAGES / "demo-1.0.0")
    assert content.package_id == "demo-study-area-a"
    assert content.version == "1.0.0"
    assert content.srid == 2100
    assert set(content.features["facilities"]) == {"F1", "F2", "F3"}
    assert len(content.features["spatial_units"]) == 8
    assert content.features["spatial_units"]["A1"][0]["population"]["G-OLD"] == 310
    assert content.features["facilities"]["F1"][0]["services"]["S-HC"]["staff"] == 4


def _copy(tmp_path: Path, version: str = "1.0.0") -> Path:
    target = tmp_path / f"pkg-{version}"
    shutil.copytree(PACKAGES / f"demo-{version}", target)
    return target


def _rechecksum(pkg: Path) -> None:
    manifest = json.loads((pkg / "manifest.json").read_text())
    for entry in manifest["files"]:
        entry["sha256"] = hashlib.sha256((pkg / entry["path"]).read_bytes()).hexdigest()
    (pkg / "manifest.json").write_text(json.dumps(manifest))


def test_total_population_is_read_per_unit() -> None:
    """All residents per unit (OQ-6), from the optional table of schema 2.1."""
    units = read_package(PACKAGES / "demo-1.0.0").features["spatial_units"]
    assert units["A1"][0]["population_total"] == 1450
    for props, _ in units.values():
        assert all(n <= props["population_total"] for n in props["population"].values())


def test_package_without_total_population_still_imports(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    (pkg / "tables" / "total_population.csv").unlink()
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["files"] = [f for f in manifest["files"] if f["path"] != "tables/total_population.csv"]
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    assert "population_total" not in read_package(pkg).features["spatial_units"]["A1"][0]


def test_group_larger_than_all_residents_is_refused(tmp_path: Path) -> None:
    """Spec 01 R5: a group of a unit is never larger than its total population."""
    pkg = _copy(tmp_path)
    path = pkg / "tables" / "total_population.csv"
    path.write_text(path.read_text().replace("A1,1450", "A1,300"))
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"unit A1 has 300 residents, fewer than group G-OLD"):
        read_package(pkg)


def test_parameter_set_is_read_and_its_rows_kept() -> None:
    content = read_package(PACKAGES / "demo-1.0.0")
    assert content.parameter_set is not None
    assert content.parameter_set.values == 48
    assert content.parameter_set.services == 2
    assert len(content.records["parameter_values"]) == 48


def _drop(pkg: Path, rel: str) -> None:
    (pkg / rel).unlink()
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["files"] = [f for f in manifest["files"] if f["path"] != rel]
    (pkg / "manifest.json").write_text(json.dumps(manifest))


def test_package_without_parameter_set_still_imports(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _drop(pkg, "parameters/values.csv")
    _drop(pkg, "parameters/services.csv")
    assert read_package(pkg).parameter_set is None


def test_parameter_set_with_one_file_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    _drop(pkg, "parameters/services.csv")
    with pytest.raises(PackageError, match=r"has both .* or neither"):
        read_package(pkg)


def test_parameter_set_needs_schema_2_1(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["schema_version"] = "2.0"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackageError, match=r"needs schema 2\.1"):
        read_package(pkg)


def test_broken_parameter_row_is_refused_with_its_line(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    path = pkg / "parameters" / "values.csv"
    good, bad = "t0,,,car,,,,,pert,20,30,45", "t0,,,car,,,,,pert,50,30,45"
    path.write_text(path.read_text().replace(good, bad))
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"parameters/values\.csv line \d+: needs low"):
        read_package(pkg)


def test_capacity_fields_per_oq42_are_read() -> None:
    """Staff hours, opening hours, declared maximum and source levels (OQ-42, #62)."""
    facilities = read_package(PACKAGES / "demo-1.1.0").features["facilities"]
    f1 = facilities["F1"][0]["services"]["S-HC"]
    assert f1["staff_hours_week"] == 130
    assert f1["opening_hours"] == "Mo-Fr 08:00-20:00; Sa 09:00-13:00"
    assert f1["opening_hours_week"] == 64
    assert f1["declared_max_week"] is None
    assert f1["throughput"] == 100
    assert f1["sources"] == {
        "places": "facility_data",
        "staff": "facility_data",
        "opening_hours": "facility_data",
    }
    f4 = facilities["F4"][0]["services"]["S-HC"]
    assert f4["declared_max_week"] == 140
    assert f4["sources"]["declared_max_week"] == "regulatory"
    assert facilities["F4"][0]["services"]["S-HC"]["opening_hours_week"] == 48


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_demo_services_are_open_only_while_their_facility_is(version: str) -> None:
    """#278: in the demo packages the facility's hours cover those of each of its services."""
    content = read_package(PACKAGES / f"demo-{version}")
    checked = 0
    for fid, (props, _) in content.features["facilities"].items():
        facility = WeeklyHours.from_json(props["operating_hours_pattern"])
        for sid, service in props["services"].items():
            assert facility.covers(parse_opening_hours(service["opening_hours"])), (fid, sid)
            checked += 1
    assert checked == (4 if version == "1.0.0" else 6)
    assert not any("opening hours" in w for w in content.warnings)


def test_a_service_open_while_its_facility_is_closed_gives_a_warning(tmp_path: Path) -> None:
    """#278: a warning, not an error; the package is still read."""
    pkg = _copy(tmp_path)
    _edit_capacity(pkg, "Mo-Fr 08:00-18:00", "Mo-Fr 08:00-18:30")  # F2 closes at 18:00
    warnings = [w for w in read_package(pkg).warnings if "opening hours" in w]
    assert warnings == [
        "facilities/F2, service S-SD: its opening hours (Mo-Fr 08:00-18:30) are not within the "
        "facility's (Mo-Fr 08:00-18:00)"
    ]


def _edit_capacity(pkg: Path, old: str, new: str) -> None:
    path = pkg / "tables" / "facility_services.csv"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    _rechecksum(pkg)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("Mo-Fr 08:00-18:00", "Mo-Fr 8-18", "opening_hours 'Mo-Fr 8-18' cannot be read"),
        (
            "regulatory,facility_data,facility_data,",
            "licence,facility_data,facility_data,",
            "places_source 'licence' is not a source level",
        ),
        ("F2,S-SD,8,2,100,45,", "F2,S-SD,8,2,100,-45,", "staff_hours_week must not be negative"),
        (
            "facility_data,facility_data,facility_data,\nF1,S-SD",
            "facility_data,facility_data,facility_data,declared\nF1,S-SD",
            "declared_source is given, but declared_max_week is empty",
        ),
    ],
)
def test_bad_capacity_fields_are_refused(tmp_path: Path, old: str, new: str, message: str) -> None:
    pkg = _copy(tmp_path)
    _edit_capacity(pkg, old, new)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_capacity_table_without_oq42_columns_still_imports(tmp_path: Path) -> None:
    """A schema 2.0 table with only places, staff and throughput is read as before."""
    pkg = _copy(tmp_path)
    path = pkg / "tables" / "facility_services.csv"
    rows = [line.split(",")[:5] for line in path.read_text().splitlines()]
    path.write_text("\n".join(",".join(r) for r in rows) + "\n")
    _rechecksum(pkg)
    services = read_package(pkg).features["facilities"]["F1"][0]["services"]["S-HC"]
    assert services["staff"] == 4
    assert services["staff_hours_week"] is None
    assert services["sources"] == {}


def test_bad_checksum_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    path = pkg / "tables" / "population.csv"
    path.write_text(path.read_text().replace("310", "311"))
    with pytest.raises(PackageError, match=r"checksum mismatch for tables/population\.csv"):
        read_package(pkg)


def test_unlisted_file_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    (pkg / "extra.txt").write_text("x")
    with pytest.raises(PackageError, match="not listed"):
        read_package(pkg)


def test_incompatible_schema_is_refused_with_a_clear_message(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["schema_version"] = "3.0"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(
        IncompatibleSchemaError, match=r"schema version 3\.0 is not supported.*schema 2\.x"
    ):
        read_package(pkg)


def test_zip_archive_and_unsafe_paths(tmp_path: Path) -> None:
    archive = tmp_path / "pkg.zip"
    archive.write_bytes(archive_directory(PACKAGES / "demo-1.1.0"))
    with opened_package(archive) as directory:
        assert read_package(directory).version == "1.1.0"
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../manifest.json", "{}")
    with pytest.raises(PackageError, match="unsafe path"), opened_package(evil):
        pass


def test_import_activates_and_reimport_is_noop(as_admin, db) -> None:  # type: ignore[no-untyped-def]
    first = import_version(as_admin, "1.0.0")
    assert first["noop"] is False
    assert first["baseline_run_id"]
    again = import_version(as_admin, "1.0.0")
    assert again["noop"] is True
    assert again["data_version_id"] == first["data_version_id"]
    assert db.scalar(text("SELECT count(*) FROM data_versions")) == 1
    active = as_admin.get("/data-versions/active").json()
    assert (active["version"], active["active"]) == ("1.0.0", True)
    preview = as_admin.post("/packages/preview", json={"name": "demo-1.0.0"}).json()
    assert preview["status"] == "same_version"


def test_preview_lists_exactly_the_expected_changes(as_admin) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    preview = as_admin.post("/packages/preview", json={"name": "demo-1.1.0"}).json()
    assert preview["status"] == "update"
    assert preview["problems"] == []
    assert preview["parameter_set"]["values"] == 48
    assert preview["parameter_set"]["placeholders"] == 48
    layers = preview["layers"]
    assert layers["facilities"]["added"] == ["F4"]
    assert layers["facilities"]["changed"] == [{"id": "F2", "fields": ["services"]}]
    assert layers["facilities"]["closed"] == ["F3"]
    assert layers["facilities"]["unchanged"] == 1
    for layer in ("municipalities", "spatial_units", "network_nodes", "network_edges"):
        diff = layers[layer]
        assert (diff["added"], diff["changed"], diff["closed"], diff["removed"]) == ([], [], [], [])
    assert preview["coverage_changes"] == [
        {
            "municipality_id": "M-B",
            "layer": "facilities",
            "before": "missing",
            "after": "verified_by_municipality",
        }
    ]
    # Nothing written by the preview.
    assert as_admin.get("/data-versions/active").json()["version"] == "1.0.0"


def test_upload_preview_and_import(as_admin) -> None:  # type: ignore[no-untyped-def]
    data = archive_directory(PACKAGES / "demo-1.0.0")
    preview = as_admin.post(
        "/packages/upload", content=data, headers={"Content-Type": "application/zip"}
    )
    assert preview.status_code == 200, preview.text
    staging_id = preview.json()["staging_id"]
    assert preview.json()["status"] == "new"
    response = as_admin.post("/packages/import", json={"staging_id": staging_id})
    assert response.status_code == 200
    assert response.json()["noop"] is False


def test_upload_with_bad_checksum_is_refused(as_admin, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    pkg = _copy(tmp_path)
    (pkg / "tables" / "groups.csv").write_text("group_id,name,definition_rule\n")
    response = as_admin.post(
        "/packages/upload",
        content=archive_directory(pkg),
        headers={"Content-Type": "application/zip"},
    )
    assert response.status_code == 422
    assert "checksum mismatch" in response.json()["detail"]
    assert as_admin.get("/data-versions").json() == []


def test_same_version_with_other_content_is_refused(as_admin, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    pkg = _copy(tmp_path)
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["description"] = "changed"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    buffer = io.BytesIO(archive_directory(pkg))
    response = as_admin.post(
        "/packages/upload", content=buffer.getvalue(), headers={"Content-Type": "application/zip"}
    )
    assert response.json()["status"] == "conflict"
    imported = as_admin.post("/packages/import", json={"staging_id": response.json()["staging_id"]})
    assert imported.status_code == 422
    assert "already imported with different content" in imported.json()["detail"]


def test_deleted_feature_is_refused(as_admin, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    pkg = _copy(tmp_path, "1.1.0")
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute("DELETE FROM facilities WHERE facility_id = 'F1'")
    rows = (pkg / "tables" / "facility_services.csv").read_text().splitlines()
    kept = [r for r in rows if not r.startswith("F1,")]
    (pkg / "tables" / "facility_services.csv").write_text("\n".join(kept) + "\n")
    _rechecksum(pkg)
    response = as_admin.post(
        "/packages/upload",
        content=archive_directory(pkg),
        headers={"Content-Type": "application/zip"},
    )
    assert "never delete them" in " ".join(response.json()["problems"])


def test_edge_effect_warnings_follow_coverage(as_admin) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    assert as_admin.get("/data-versions/active").json()["edge_effect_units"] == ["A3", "A6"]
    import_version(as_admin, "1.1.0")
    assert as_admin.get("/data-versions/active").json()["edge_effect_units"] == []


def test_edge_effect_neighbour_of_older_imports() -> None:
    from solidaritynode_backend.routers.data import _neighbour

    # Imported before #250: an English sentence; since then the neighbour's code only.
    old = "Neighbouring municipality M-B has no facility data (facilities: missing); results ..."
    assert (_neighbour(old), _neighbour("M-B")) == ("M-B", "M-B")


def test_layers_are_served_in_wgs84_with_metadata(as_admin) -> None:  # type: ignore[no-untyped-def]
    dv = import_version(as_admin, "1.0.0")["data_version_id"]
    units = as_admin.get(f"/data-versions/{dv}/layers/spatial_units").json()
    a3 = next(f for f in units["features"] if f["id"] == "A3")
    assert a3["properties"]["edge_effect_warning"] is True
    # The neighbour's code only: the interface writes the sentence in its language (#250).
    assert a3["properties"]["edge_effect_neighbours"] == ["M-B"]
    assert a3["properties"]["role"] == "core"
    lon, lat = a3["geometry"]["coordinates"][0][0]
    assert 19 < lon < 21
    assert 34 < lat < 36
    b1 = next(f for f in units["features"] if f["id"] == "B1")
    assert (b1["properties"]["role"], b1["properties"]["quality"]) == ("buffer", "estimated")
    assert as_admin.get(f"/data-versions/{dv}/layers/nope").status_code == 404


def test_cli_preview_only_signals_nothing_to_do(as_admin, settings, capsys) -> None:  # type: ignore[no-untyped-def]
    from solidaritynode_backend.cli import NOTHING_TO_DO, import_command

    pkg = str(PACKAGES / "demo-1.0.0")
    assert import_command(settings, pkg, yes=False, preview_only=True) == 0
    assert import_command(settings, pkg, yes=True, preview_only=False) == 0
    assert import_command(settings, pkg, yes=False, preview_only=True) == NOTHING_TO_DO
    assert "already imported: nothing to do" in capsys.readouterr().out


# --- Schema 2.0: GeoPackage layers, CRS, licences, CSV dialect (ADR 0013) ----------------------


def test_layers_come_from_the_geopackage_in_the_manifest_crs() -> None:
    content = read_package(PACKAGES / "demo-1.1.0")
    props, wkb = content.features["network_edges"]["E01"]
    assert props["closable"] is False
    assert props["length_m"] == 2000.0
    assert wkb[:5] == b"\x01\x02\x00\x00\x00"  # little-endian WKB LineString
    assert content.manifest["layers"]["facilities"]["licence"] == "AGPL-3.0-or-later"
    assert content.manifest["schema_version"] == "2.1"


def test_geojson_package_of_schema_1_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["schema_version"] = "1.0"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(IncompatibleSchemaError, match=r"schema version 1\.0 is not supported"):
        read_package(pkg)


def test_layer_in_another_crs_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute(
            "INSERT INTO gpkg_spatial_ref_sys VALUES ('WGS 84', 4326, 'EPSG', 4326, 'GEOGCS', NULL)"
        )
        db.execute("UPDATE gpkg_geometry_columns SET srs_id = 4326 WHERE table_name = 'facilities'")
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"facilities: geometries are in EPSG:4326.*EPSG:2100"):
        read_package(pkg)


def test_a_file_that_is_not_a_geopackage_is_refused(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    (pkg / "layers.gpkg").write_bytes(b'{"type": "FeatureCollection"}')
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"layers\.gpkg: .*not an SQLite database"):
        read_package(pkg)


@pytest.mark.parametrize("missing", ["licence", "attribution"])
def test_every_layer_needs_a_licence_and_attribution(tmp_path: Path, missing: str) -> None:
    pkg = _copy(tmp_path)
    manifest = json.loads((pkg / "manifest.json").read_text())
    del manifest["layers"]["network_edges"][missing]
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackageError, match=f"layer network_edges needs a {missing}"):
        read_package(pkg)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (
            "facility_id;service_id;places;staff;throughput\nF1;S-HC;10;4,5;100\n",
            "uses ';' as delimiter",
        ),
        (
            'facility_id,service_id,places,staff,throughput\nF1,S-HC,10,"4,5",100\n',
            r"staff: '4,5' uses a comma as decimal separator; use a dot",
        ),
        (
            "facility_id,service_id,places,staff,throughput\nF1,S-HC,10,4,5,100\n",
            "6 fields, the header has 5. A comma used as decimal separator",
        ),
        (
            "facility_id,service_id,places,staff\nF1,S-HC,10,4\n",
            "header row lacks throughput",
        ),
        ("facility_id,service_id,places,staff,throughput\nF1,S-HC,ten,4,100\n", "not a number"),
    ],
)
def test_csv_dialect_is_enforced(tmp_path: Path, content: str, message: str) -> None:
    pkg = _copy(tmp_path)
    (pkg / "tables" / "facility_services.csv").write_text(content, encoding="utf-8")
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_csv_in_a_greek_codepage_is_refused_and_a_bom_is_tolerated(tmp_path: Path) -> None:
    pkg = _copy(tmp_path)
    groups = pkg / "tables" / "groups.csv"
    text_ = groups.read_text(encoding="utf-8")
    groups.write_bytes(text_.replace("(synthetic)", "(συνθετικό)").encode("cp1253"))
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"not UTF-8.*Windows-1253"):
        read_package(pkg)
    groups.write_bytes(b"\xef\xbb\xbf" + text_.encode("utf-8"))
    _rechecksum(pkg)
    assert read_package(pkg).version == "1.0.0"


def test_package_of_another_study_area_needs_its_id_typed(as_admin, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    pkg = _copy(tmp_path, "1.1.0")
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["package_id"] = "other-study-area"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    response = as_admin.post(
        "/packages/upload",
        content=archive_directory(pkg),
        headers={"Content-Type": "application/zip"},
    )
    assert response.json()["status"] == "other_package"
    staging_id = response.json()["staging_id"]
    for confirm in (None, "demo-study-area-a", "yes"):
        refused = as_admin.post(
            "/packages/import", json={"staging_id": staging_id, "confirm_package_id": confirm}
        )
        assert refused.status_code == 409
        assert "type the package id other-study-area" in refused.json()["detail"]
    assert as_admin.get("/data-versions/active").json()["package_id"] == "demo-study-area-a"
    imported = as_admin.post(
        "/packages/import",
        json={"staging_id": staging_id, "confirm_package_id": "other-study-area"},
    )
    assert imported.status_code == 200, imported.text
    assert as_admin.get("/data-versions/active").json()["package_id"] == "other-study-area"


def test_elevation_and_steps_are_read(tmp_path: Path) -> None:
    """Schema 2.1 (#63; OQ-36): node elevation in metres and the steps flag of an edge."""
    content = read_package(_copy(tmp_path))
    nodes = {k: p for k, (p, _) in content.features["network_nodes"].items()}
    edges = {k: p for k, (p, _) in content.features["network_edges"].items()}
    assert (nodes["N-A6"]["elevation_m"], nodes["N-F2"]["elevation_m"]) == (125, 85)
    assert [eid for eid, p in edges.items() if p["steps"]] == ["E14"]
    assert edges["E14"]["travel_time_car_min"] is None  # steps: people on foot only
    assert all(p["steps"] in (True, False) for p in edges.values())


@pytest.mark.parametrize(
    ("statement", "message"),
    [
        (
            "UPDATE network_nodes SET elevation_m = 'high' WHERE node_id = 'N-A1'",
            r"network_nodes row 1 elevation_m: REAL column holds str 'high'",
        ),
        (
            "UPDATE network_edges SET steps = 2 WHERE edge_id = 'E01'",
            r"network_edges row 1 steps: BOOLEAN value must be 0 or 1, got 2",
        ),
    ],
)
def test_bad_elevation_or_steps_is_refused(tmp_path: Path, statement: str, message: str) -> None:
    pkg = _copy(tmp_path)
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute(statement)
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=message):
        read_package(pkg)


def test_a_package_without_elevation_or_steps_still_imports(tmp_path: Path) -> None:
    """Both columns are optional: an earlier schema 2.1 package keeps its meaning."""
    pkg = _copy(tmp_path)
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute("UPDATE network_nodes SET elevation_m = NULL")
        db.execute("UPDATE network_edges SET steps = NULL")
    _rechecksum(pkg)
    content = read_package(pkg)
    assert all(p.get("steps") is None for p, _ in content.features["network_edges"].values())


def test_slope_is_read_and_checked_against_the_ends(tmp_path: Path) -> None:
    """Schema 2.1 (#91): slope_pct from → to; never flatter than the two ends allow."""
    content = read_package(_copy(tmp_path))
    e14 = content.features["network_edges"]["E14"][0]
    assert e14["slope_pct"] == 8.0  # 85 m up to 125 m in 500 m
    pkg = _copy(tmp_path / "flat")
    with sqlite3.connect(pkg / "layers.gpkg") as db:
        db.execute("UPDATE network_edges SET slope_pct = 2 WHERE edge_id = 'E14'")
    _rechecksum(pkg)
    with pytest.raises(PackageError, match=r"network_edges/E14: slope_pct 2 is flatter"):
        read_package(pkg)
    steeper = _copy(tmp_path / "steep")
    with sqlite3.connect(steeper / "layers.gpkg") as db:  # measured along the edge (#105)
        db.execute("UPDATE network_edges SET slope_pct = 9.5 WHERE edge_id = 'E14'")
    _rechecksum(steeper)
    assert read_package(steeper).features["network_edges"]["E14"][0]["slope_pct"] == 9.5


def test_import_warns_where_a_group_exceeds_all_residents(tmp_path: Path) -> None:
    """OQ-45 point 6: checked at the most likely values; a warning, never a refusal."""
    demo = read_package(PACKAGES / "demo-1.0.0").warnings
    assert not any("exceeds that of all residents" in w for w in demo)
    pkg = _copy(tmp_path)
    path = pkg / "parameters" / "values.csv"
    text = path.read_text()
    old = "demand_rate,G-OLD,S-HC,,,,,,pert,0.005,0.012,0.02"
    assert old in text
    path.write_text(text.replace(old, "demand_rate,G-OLD,S-HC,,,,,,pert,0.03,0.04,0.05"))
    _rechecksum(pkg)
    warnings = [w for w in read_package(pkg).warnings if "exceeds that of all residents" in w]
    assert warnings
    assert all("group G-OLD, service S-HC" in w for w in warnings)


def test_the_origins_layer_is_read_and_checked(tmp_path: Path) -> None:
    """R13a, OQ-51: every unit has an origin; shares of a unit sum to 1; nodes exist."""
    import sqlite3

    origins = read_package(PACKAGES / "demo-1.0.0").features["origins"]
    assert origins["A5-2"][0]["population_share"] == 0.2
    assert {p["unit_id"] for p, _ in origins.values()} == {
        "A1",
        "A2",
        "A3",
        "A4",
        "A5",
        "A6",
        "B1",
        "B2",
    }

    count = iter(range(10))

    def broken(sql: str) -> str:
        pkg = _copy(tmp_path / f"case{next(count)}")
        with sqlite3.connect(pkg / "layers.gpkg") as db:
            db.execute(sql)
        _rechecksum(pkg)
        with pytest.raises(PackageError) as caught:
            read_package(pkg)
        return str(caught.value)

    assert "missing for B2" in broken("DELETE FROM origins WHERE unit_id = 'B2'")
    assert "do not sum to 1 for A5" in broken(
        "UPDATE origins SET population_share = 0.5 WHERE origin_id = 'A5-1'"
    )
    assert "not in the network" in broken(
        "UPDATE origins SET node_id = 'N-NOWHERE' WHERE origin_id = 'A5-2'"
    )
