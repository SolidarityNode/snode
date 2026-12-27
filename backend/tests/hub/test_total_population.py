"""All residents per spatial unit from the hub's source to a run (#309; ADR 0013; OQ-6).

DP-003 (base step), DP-005 (synthetic sources), DP-006 (package). The totals of the units of M-A
and M-B are those of the installation demo (DP-001); those of M-C and M-D are of DP-005.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import REPO
from tests.hub.conftest import SOURCES, onboard
from tests.hub.test_parameters import AREA, BASE, _body, _f2_line
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

TABLE = "tables/total_population.csv"
MISSING = "hub.publish.no_total_population"
NO_COLUMN = "hub.source.no_total_population"


def _demo_totals() -> dict[str, int]:
    path = REPO / "data" / "synthetic" / "demo" / "total_population.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["unit_id"]: int(r["population"]) for r in csv.DictReader(handle)}


def _sources(target: Path, *statements: str) -> Path:
    """The demo sources with ``statements`` applied to the spatial units."""
    target.mkdir()
    for path in SOURCES.iterdir():
        (target / path.name).write_bytes(path.read_bytes())
    db = sqlite3.connect(target / "spatial_units.gpkg")
    for statement in statements:
        db.execute(statement)
    db.commit()
    db.close()
    return target


def _register(db: Session, settings: Any, directory: Path) -> None:
    from solidaritynode_backend.services.hub.sources import register_from_metadata

    register_from_metadata(db, settings, directory, None)
    db.commit()


def _pending_checks(db: Session, settings: Any) -> list[dict[str, Any]]:
    from solidaritynode_backend.services.hub.publish import pending_changes

    return list(pending_changes(db, settings, AREA)["checks"])


def _report(db: Session, row: dict[str, Any]) -> list[dict[str, Any]]:
    return list(
        db.execute(
            text("SELECT checks FROM hub_processing_records WHERE id = :i"),
            {"i": row["record_id"]},
        ).scalar_one()
    )


def _of(checks: list[dict[str, Any]], code: str) -> list[dict[str, Any]]:
    return [c["params"] for c in checks if c["code"] == code]


def _area_with_facilities(db: Session, settings: Any, worker: Any) -> dict[str, Any]:
    record = onboard(db, settings, worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    _import_facilities(db, settings, "M-A", "facilities-M-A.csv")
    _area(db, settings, AREA, "M-A")
    return record


def test_the_package_has_the_totals_of_the_demo(
    demo_sources: None, hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any
) -> None:
    record = _area_with_facilities(hub_db, hub_settings, hub_worker)
    assert not [c for c in record["checks"] if "total_population" in c["code"]]
    assert _pending_checks(hub_db, hub_settings) == []
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    assert _of(_report(hub_db, row), MISSING) == []
    package = _package_dir(hub_settings, row)
    with (package / TABLE).open(encoding="utf-8", newline="") as handle:
        rows = {r["unit_id"]: int(r["population"]) for r in csv.DictReader(handle)}
    # Every unit of the core (M-A) and the buffer (M-B, M-C).
    assert rows == {**_demo_totals(), "C1": 690, "C2": 540}
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    assert TABLE in {f["path"] for f in manifest["files"]}


def test_a_paper1_run_on_a_hub_package_succeeds(
    demo_sources: None,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    db: Session,
    settings: Any,
    worker: Any,
) -> None:
    """The baseline of a package with a parameter set (UAT 02, step 59)."""
    from solidaritynode_backend.services.packages import import_package, read_package

    _area_with_facilities(hub_db, hub_settings, hub_worker)
    hub_admin.post(BASE, json=_body(keep_lines=[_f2_line()])).raise_for_status()
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    outcome = import_package(db, settings, read_package(_package_dir(hub_settings, row)), None)
    db.commit()
    worker.run_until_idle()
    run = db.execute(
        text(
            "SELECT r.model_id, j.status, j.error FROM runs r JOIN jobs j ON j.id = r.job_id "
            "WHERE r.id = :i"
        ),
        {"i": outcome.baseline_run_id},
    ).one()
    assert (run.model_id, run.status, run.error) == ("paper1-service-gap", "succeeded", None)


def test_a_source_without_the_column_is_accepted_with_a_warning(
    hub_admin: TestClient, hub_db: Session, hub_settings: Any, hub_worker: Any, tmp_path: Path
) -> None:
    directory = _sources(tmp_path / "s", "ALTER TABLE spatial_units DROP COLUMN total_population")
    entry = next(
        e
        for e in json.loads((directory / "sources.json").read_text())
        if e["layer_type"] == "spatial_units"
    )
    answer = hub_admin.post(
        "/hub/sources",
        params={k: v for k, v in entry.items() if k != "file"} | {"file_name": entry["file"]},
        content=(directory / entry["file"]).read_bytes(),
    )
    assert answer.status_code == 201, answer.text
    assert [(c["code"], c["severity"]) for c in answer.json()["checks"]] == [(NO_COLUMN, "warning")]
    _register(hub_db, hub_settings, directory)
    listed = {s["layer_type"]: s["checks"] for s in hub_admin.get("/hub/sources").json()}
    assert [t for t, checks in listed.items() if checks] == ["spatial_units"]

    record = _area_with_facilities(hub_db, hub_settings, hub_worker)
    assert _of(record["checks"], NO_COLUMN) == [{}]
    [shown] = _pending_checks(hub_db, hub_settings)
    assert (shown["code"], shown["params"]["count"]) == (MISSING, 10)
    areas = hub_admin.get("/hub/study-areas").json()
    assert areas[0]["pending"]["checks"] == [shown]  # the preview of the page
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    assert _of(_report(hub_db, row), MISSING)[0]["count"] == 10
    assert not (_package_dir(hub_settings, row) / TABLE).exists()


def test_a_unit_without_a_value_is_reported_and_left_out(
    hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any, tmp_path: Path
) -> None:
    from solidaritynode_backend.services.hub.publish import pending_changes

    _register(
        hub_db,
        hub_settings,
        _sources(
            tmp_path / "s",
            "UPDATE spatial_units SET total_population = NULL WHERE unit_code IN ('A2', 'C1')",
        ),
    )
    record = _area_with_facilities(hub_db, hub_settings, hub_worker)
    lacking = {"count": 2, "units": "A2, C1"}
    assert _of(record["checks"], "hub.base.total_population_missing") == [lacking]
    assert _of(_pending_checks(hub_db, hub_settings), MISSING) == [lacking]
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    assert _of(_report(hub_db, row), MISSING) == [lacking]
    lines = (_package_dir(hub_settings, row) / TABLE).read_text().splitlines()
    assert [line.split(",")[0] for line in lines[1:]] == [
        "A1", "A3", "A4", "A5", "A6", "B1", "B2", "C2",
    ]  # fmt: skip

    # A later source that has them makes a new version with the table complete.
    later = _sources(tmp_path / "later")
    entries = json.loads((later / "sources.json").read_text())
    for entry in entries:
        entry["version"] = "later"
    (later / "sources.json").write_text(json.dumps(entries))
    _register(hub_db, hub_settings, later)
    again = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert again["outputs"]["layers"]["spatial_units"]["changed"] == ["A2", "C1"]
    pending = pending_changes(hub_db, hub_settings, AREA)
    assert (pending["changed"], pending["checks"]) == (True, [])


@pytest.mark.parametrize(
    ("column", "value", "code", "params"),
    [
        ("INTEGER", "300", "hub.base.total_population_small", {"total": 300, "groups": "G-OLD"}),
        ("INTEGER", "-1", "hub.base.total_population_value", {"value": -1}),
        ("REAL", "12.5", "hub.base.total_population_value", {"value": 12.5}),
        ("TEXT", "'many'", "hub.base.total_population_value", {"value": "many"}),
    ],
)
def test_a_wrong_total_stops_the_base_step(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    tmp_path: Path,
    column: str,
    value: str,
    code: str,
    params: dict[str, Any],
) -> None:
    """Spec 01 R5: all residents are a whole number, never fewer than a group (A1 has 310)."""
    directory = _sources(
        tmp_path / "s",
        "ALTER TABLE spatial_units DROP COLUMN total_population",
        f"ALTER TABLE spatial_units ADD COLUMN total_population {column}",
        f"UPDATE spatial_units SET total_population = {value} WHERE unit_code = 'A1'",
    )
    _register(hub_db, hub_settings, directory)
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "failed"
    assert _of(record["checks"], code) == [{"id": "A1", **params}]


def test_a_file_registered_in_the_terminal_shows_the_warning(
    hub_db: Session,
    hub_settings: Any,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import argparse
    from contextlib import nullcontext

    from solidaritynode_backend import cli

    directory = _sources(tmp_path / "s", "ALTER TABLE spatial_units DROP COLUMN total_population")
    monkeypatch.setattr(cli, "_session", lambda _: nullcontext(hub_db))
    args = argparse.Namespace(
        path=str(directory / "spatial_units.gpkg"),
        file_name=None,
        name="Units",
        layer_type="spatial_units",
        coverage="national",
        version="1",
        licence="CC-BY-4.0",
        attribution="Synthetic",
        processing_note="DP-005",
        quality="open_data",
        synthetic=True,
    )
    assert cli.hub_register_source(hub_settings, args) == 0
    assert "warning: the spatial units have no column total_population" in capsys.readouterr().out
