"""Parameter set per study area in the hub and the ``parameters/`` layer of packages (#121).

ADR 0021 (schema), ADR 0013 (schema 2.1), DP-006. The demo files are the installation demo's
``data/synthetic/demo/parameters/``: its availability row names facility ``F2`` of the demo
package, which a hub package calls ``HF-…``, so the upload lists it for the administrator.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import REPO
from tests.hub.conftest import hub_login, onboard
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

DEMO = REPO / "data" / "synthetic" / "demo" / "parameters"
VALUES = (DEMO / "values.csv").read_text(encoding="utf-8")
SERVICES = (DEMO / "services.csv").read_text(encoding="utf-8")
SOURCE = {
    "name": "SolidarityNode synthetic demo dataset",
    "version": "1.0",
    "licence": "AGPL-3.0-or-later",
    "attribution": "SolidarityNode contributors (synthetic placeholders)",
}
AREA = "study-area-a"
BASE = f"/hub/study-areas/{AREA}/parameter-sets"


def _f2_line() -> int:
    lines = VALUES.splitlines()
    return next(n for n, line in enumerate(lines, start=1) if ",F2," in line)


def _body(values: str = VALUES, **extra: Any) -> dict[str, Any]:
    return {"values_csv": values, "services_csv": SERVICES, "source": SOURCE, **extra}


@pytest.fixture
def area_a(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    _area(hub_db, hub_settings, AREA, "M-A")


def test_the_demo_set_passes_and_lists_the_facility_the_package_lacks(
    area_a: None, hub_admin: TestClient
) -> None:
    r = hub_admin.post(f"{BASE}/check", json=_body())
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["summary"]["values"] == len(VALUES.splitlines()) - 1
    assert out["latest_version"] is None
    assert out["changes"] is None
    # M-A is the study area's municipality; F2 is the demo package's id, not the hub's.
    assert out["unmatched"] == [
        {
            "line": _f2_line(),
            "row": "availability facility_id=F2",
            "missing": [{"column": "facility_id", "id": "F2"}],
        }
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("6,994", "6,abc"), r"values.csv line 2, beta: 'abc' is not a number"),
        (("demand_rate,ALL", "demand_ratio,ALL"), r"line 2: unknown parameter 'demand_ratio'"),
        (("demand_rate,ALL,S-HC", "demand_rate,ALL,S-XX"), r"line 2: unknown service_id 'S-XX'"),
    ],
)
def test_an_invalid_row_is_refused_with_its_line(
    area_a: None, hub_admin: TestClient, change: tuple[str, str], message: str
) -> None:
    values = VALUES.replace(*change, 1)
    r = hub_admin.post(f"{BASE}/check", json=_body(values))
    assert r.status_code == 422
    assert r.json()["detail"].startswith("the parameter set is refused: ")
    assert re.search(message, r.json()["detail"])


def test_a_source_not_cited_by_the_package_is_refused(area_a: None, hub_admin: TestClient) -> None:
    r = hub_admin.post(f"{BASE}/check", json=_body(source={**SOURCE, "name": "Other report"}))
    assert r.status_code == 422
    assert "is not a name in the manifest's sources" in r.json()["detail"]


def test_rows_may_cite_a_registered_hub_source(area_a: None, hub_admin: TestClient) -> None:
    values = VALUES.replace(SOURCE["name"], "Synthetic national population", 1)
    assert hub_admin.post(f"{BASE}/check", json=_body(values)).status_code == 200


@pytest.mark.parametrize(
    "change",
    [
        ("0.005,0.012,0.02", "0,005,0.012,0.02"),  # comma as decimal separator (CSV reader)
        ("demand_rate,G-OLD", "demand_rate,G-XX"),  # unknown group (ADR 0021 check)
    ],
)
def test_the_hub_and_the_installation_refuse_the_same_file(
    area_a: None, hub_admin: TestClient, tmp_path: Path, change: tuple[str, str]
) -> None:
    """Validation is shared: the same broken row gives the same message on both sides."""
    from solidaritynode_backend.services.packages import PackageError, read_package

    broken = VALUES.replace(*change, 1)
    hub = hub_admin.post(f"{BASE}/check", json=_body(broken)).json()["detail"]
    pkg = tmp_path / "pkg"
    shutil.copytree(REPO / "data" / "synthetic" / "packages" / "demo-1.0.0", pkg)
    target = pkg / "parameters" / "values.csv"
    target.write_text(broken, encoding="utf-8")
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        if entry["path"] == "parameters/values.csv":
            entry["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    (pkg / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PackageError) as installation:
        read_package(pkg)
    assert hub == f"the parameter set is refused: {installation.value}"


def test_saving_keeps_only_the_chosen_rows_and_versions_never_change(
    area_a: None, hub_admin: TestClient, hub_db: Session
) -> None:
    line = _f2_line()
    r = hub_admin.post(BASE, json=_body(keep_lines=[line], comment="demo values"))
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["version"] == 1
    assert first["comment"] == "demo values"
    assert [u["line"] for u in first["kept_unmatched"]] == [line]
    assert first["summary"]["values"] == len(VALUES.splitlines()) - 1

    # The same set again changes nothing.
    again = hub_admin.post(BASE, json=_body(keep_lines=[line]))
    assert again.status_code == 409
    assert again.json()["detail"].startswith("the parameter set is the same as version 1")

    # Without keeping it, the F2 row is dropped: a new version, one row fewer.
    r = hub_admin.post(BASE, json=_body())
    second = r.json()
    assert second["version"] == 2
    assert second["summary"]["values"] == first["summary"]["values"] - 1
    assert second["changes"]["removed"] == ["availability facility_id=F2"]

    listed = hub_admin.get(BASE).json()
    assert [p["version"] for p in listed] == [2, 1]
    with pytest.raises(Exception, match="immutable"):
        hub_db.execute(text("UPDATE hub_parameter_sets SET comment = 'x'"))
    hub_db.rollback()


def test_only_administrators_upload(area_a: None, hub_app: Any, hub_users: dict[str, int]) -> None:
    analyst = hub_login(hub_app, "analyst")
    assert analyst.post(f"{BASE}/check", json=_body()).status_code == 403
    assert analyst.post(BASE, json=_body()).status_code == 403
    assert analyst.get(BASE).status_code == 200


def test_package_carries_the_layer_and_preview_lists_rows_left_out(
    area_a: None,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
) -> None:
    from solidaritynode_backend.services.packages import read_package

    hub_admin.post(BASE, json=_body(keep_lines=[_f2_line()])).raise_for_status()
    area = next(a for a in hub_admin.get("/hub/study-areas").json() if a["id"] == AREA)
    pending = area["pending"]
    assert pending["parameters_version"] == 1
    assert pending["parameters"]["version"] == 1
    assert pending["parameters"]["previous_version"] is None
    assert pending["parameters_left_out"] == [
        {"row": "availability facility_id=F2", "missing": [{"column": "facility_id", "id": "F2"}]}
    ]

    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    directory = _package_dir(hub_settings, row)
    content = read_package(directory)
    m = content.manifest
    assert m["schema_version"] == "2.1"
    paths = {f["path"] for f in m["files"]}
    assert {"parameters/values.csv", "parameters/services.csv"} <= paths
    assert content.parameter_set is not None
    assert content.parameter_set.values == len(VALUES.splitlines()) - 2  # F2 row left out
    cited = {s["name"]: s for s in m["sources"]}
    assert cited[SOURCE["name"]]["layer_type"] == "parameters"
    assert cited[SOURCE["name"]]["licence"] == SOURCE["licence"]
    assert "F2" not in (directory / "parameters" / "values.csv").read_text()
    packages = next(a for a in hub_admin.get("/hub/study-areas").json() if a["id"] == AREA)
    assert packages["packages"][0]["parameter_set_version"] == 1
    assert packages["update_available"] is False


def test_a_new_parameter_set_version_makes_a_minor_package(
    area_a: None,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
) -> None:
    hub_admin.post(BASE, json=_body()).raise_for_status()
    _publish(hub_db, hub_settings, hub_worker, AREA)
    changed = VALUES.replace("0.005,0.012,0.02", "0.006,0.012,0.02", 1)
    hub_admin.post(BASE, json=_body(changed)).raise_for_status()

    area = next(a for a in hub_admin.get("/hub/study-areas").json() if a["id"] == AREA)
    assert area["update_available"] is True
    pending = area["pending"]
    assert pending["bump"] == "minor"
    assert pending["next_version"] == "1.1.0"
    assert pending["parameters"]["previous_version"] == 1
    assert pending["parameters"]["changed"] == ["demand_rate group_id=G-OLD service_id=S-HC"]
    assert "parameter set version 2" in pending["changelog"]

    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    assert row["version"] == "1.1.0"
    text_ = (_package_dir(hub_settings, row) / "parameters" / "values.csv").read_text()
    assert "0.006,0.012,0.02" in text_


def test_the_assembled_package_is_reproducible_byte_for_byte(
    area_a: None,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
) -> None:
    """Assembling the same version again, on the same day, gives the same archive."""
    hub_admin.post(BASE, json=_body()).raise_for_status()
    first = _publish(hub_db, hub_settings, hub_worker, AREA)
    archive = hub_settings.hub_storage_dir / first["archive_path"]
    before = hashlib.sha256(archive.read_bytes()).hexdigest()
    layer = (_package_dir(hub_settings, first) / "parameters" / "values.csv").read_bytes()
    # Free the version number: mark the first build failed (the trigger keeps it otherwise).
    hub_db.execute(text("ALTER TABLE hub_packages DISABLE TRIGGER hub_packages_immutable"))
    hub_db.execute(
        text("UPDATE hub_packages SET status = 'failed' WHERE id = :i"), {"i": first["id"]}
    )
    hub_db.execute(text("ALTER TABLE hub_packages ENABLE TRIGGER hub_packages_immutable"))
    hub_db.commit()

    second = _publish(hub_db, hub_settings, hub_worker, AREA)
    assert second["version"] == first["version"] == "1.0.0"
    assert second["archive_sha256"] == before
    assert (_package_dir(hub_settings, second) / "parameters" / "values.csv").read_bytes() == layer


def test_a_municipal_installation_imports_the_package_with_its_parameter_set(
    area_a: None,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    db: Session,
    settings: Any,
) -> None:
    """UAT step 3: the import succeeds and its preview shows the parameter set."""
    from solidaritynode_backend.services.packages import import_package, read_package

    hub_admin.post(BASE, json=_body(keep_lines=[_f2_line()])).raise_for_status()
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    outcome = import_package(db, settings, read_package(_package_dir(hub_settings, row)), None)
    db.commit()
    parameters = outcome.preview["parameter_set"]
    assert parameters["values"] == len(VALUES.splitlines()) - 2
    assert parameters["services"] == 2
    assert parameters["placeholders"] == parameters["values"]
