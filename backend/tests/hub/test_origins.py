"""Origins of the spatial units, from the hub's source to a run (R13a, OQ-51; #194).

DP-003 step 6a (base step), DP-005 step 3b (synthetic source), DP-006 step 2a (package). In the
source every unit has one origin with all its residents, except A5: a village on N-A5 (0.8) and a
hamlet on N-A5-H (0.2), as in the installation demo (DP-001).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.services.hub.origins import read_origins
from tests.hub.conftest import HUB_DEMO, SOURCES, onboard
from tests.hub.test_parameters import AREA, BASE, _body, _f2_line
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

ORIGINS = HUB_DEMO / "origins"
MISSING = "hub.publish.origins_missing"

type Register = Callable[..., None]


@pytest.fixture
def register(
    demo_sources: None, hub_db: Session, hub_settings: Any, hub_users: Any, tmp_path: Path
) -> Register:
    """Register the origins source as ``version``, after ``statements`` on its table."""
    from solidaritynode_backend.services.hub.sources import SourceMeta, register_source

    def run(version: str, *statements: str, file: str = "origins.gpkg") -> None:
        path = tmp_path / f"{version}.gpkg"
        path.write_bytes((ORIGINS / file).read_bytes())
        db = sqlite3.connect(path)
        for statement in statements:
            db.execute(statement)
        db.commit()
        db.close()
        meta = SourceMeta(
            "Origins", "origins", "national", version, "CC-BY-4.0", "Synthetic", "DP-005",
            quality="estimated", synthetic=True,
        )  # fmt: skip
        with path.open("rb") as handle:
            register_source(hub_db, hub_settings, handle, "origins.gpkg", meta, None)
        hub_db.commit()

    return run


def _of(record: dict[str, Any], code: str) -> list[dict[str, Any]]:
    return [c["params"] for c in record["checks"] if c["code"] == code]


def _codes(record: dict[str, Any], *severities: str) -> set[str]:
    return {c["code"] for c in record["checks"] if c["severity"] in severities}


def _stored(db: Session, where: str = "valid_to IS NULL") -> dict[str, tuple[str, str, str, float]]:
    """Origin → (municipality, unit, node, share)."""
    rows = db.execute(
        text(
            "SELECT feature_id, municipality_id, properties FROM hub_features "
            f"WHERE layer = 'origins' AND {where} ORDER BY 1"
        )
    )
    return {str(i): (str(m), p["unit_id"], p["node_id"], p["population_share"]) for i, m, p in rows}


def _pending(db: Session, settings: Any) -> dict[str, Any]:
    from solidaritynode_backend.services.hub.publish import pending_changes

    return pending_changes(db, settings, AREA)


# --- The checks, without a database ---------------------------------------------------------


def _row(origin: object, unit: str, share: object, node: str = "N") -> tuple[dict[str, Any], bytes]:
    return (
        {"origin_id": origin, "unit_id": unit, "node_id": node, "population_share": share},
        b"point",
    )


def test_rows_of_other_units_are_skipped_and_a_unit_without_origin_is_named() -> None:
    rows = [_row("a", "U1", 0.25), _row("b", "U1", 0.75), _row("z", "ELSEWHERE", 7)]
    origins, checks = read_origins(rows, ["U1", "U2"], {})
    assert [(o.id, o.unit, o.share) for o in origins] == [("a", "U1", 0.25), ("b", "U1", 0.75)]
    assert [(c["code"], c["severity"], c["params"]) for c in checks] == [
        ("hub.base.origins_missing", "warning", {"count": 1, "units": "U2"})
    ]


def test_a_source_of_another_area_leaves_one_node_per_unit() -> None:
    origins, checks = read_origins([_row("z", "ELSEWHERE", 1)], ["U1"], {})
    assert origins == []
    assert [(c["code"], c["severity"]) for c in checks] == [("hub.base.no_origins", "info")]


@pytest.mark.parametrize(
    ("rows", "code", "params"),
    [
        (
            [_row("a", "U", 0.5), _row("b", "U", 0.4)],
            "hub.base.origin_shares",
            {"unit": "U", "total": "0.9"},
        ),
        (
            [_row("a", "U", 1), _row("a", "ELSEWHERE", 1)],
            "hub.base.duplicate_code",
            {"layer": "origins", "id": "a", "count": 2},
        ),
        ([_row(" ", "U", 1)], "hub.base.origin_incomplete", {"unit": "U"}),
        ([(_row("a", "U", 1)[0], None)], "hub.base.origin_incomplete", {"unit": "U"}),
        *(
            (
                [_row("a", "U", v)],
                "hub.base.origin_share_value",
                {"id": "a", "unit": "U", "value": v},
            )
            for v in (0, -0.2, 1.5, None, "most", float("inf"))
        ),
    ],
)
def test_values_that_cannot_be_used_are_errors(
    rows: list[Any], code: str, params: dict[str, Any]
) -> None:
    _, checks = read_origins(rows, ["U"], {})
    assert [(c["code"], c["severity"], c["params"]) for c in checks] == [(code, "error", params)]


def test_the_shares_of_a_whole_unit_are_not_given_to_its_parts() -> None:
    origins, checks = read_origins(
        [_row("a", "90002", 1), _row("b", "U", 1)],
        ["90002-M-E", "90002-M-F", "U"],
        {"90002": ["90002-M-E", "90002-M-F"]},
    )
    assert [o.id for o in origins] == ["b"]
    assert [(c["code"], c["severity"]) for c in checks] == [
        ("hub.base.origin_unit_split", "warning"),
        ("hub.base.origins_missing", "warning"),
    ]
    assert checks[0]["params"] == {"id": "90002", "parts": "90002-M-E, 90002-M-F"}


# --- The base step --------------------------------------------------------------------------


def test_the_base_step_stores_the_origins_as_the_source_gives_them(
    register: Register, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    register("1")
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    assert not [c for c in record["checks"] if "origin" in c["code"]]
    stored = _stored(hub_db)
    assert sorted(stored) == [
        "A1-1", "A2-1", "A3-1", "A4-1", "A5-1", "A5-2", "A6-1", "B1-1", "B2-1", "C1-1", "C2-1",
    ]  # fmt: skip
    assert stored["A5-1"] == ("M-A", "A5", "N-A5", 0.8)
    assert stored["A5-2"] == ("M-A", "A5", "N-A5-H", 0.2)
    assert stored["B2-1"][0] == "M-B"
    assert [i["layer_type"] for i in record["inputs"]].count("origins") == 1
    # The same sources again change nothing.
    again = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert again["changed"] is False
    assert again["outputs"]["layers"]["origins"]["unchanged"] == 11


def test_a_new_version_updates_and_closes_origins(
    register: Register, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    register("1")
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    register(
        "2",
        "DELETE FROM origins WHERE origin_id = 'A5-2'",
        "UPDATE origins SET population_share = 1 WHERE origin_id = 'A5-1'",
    )
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    layer = record["outputs"]["layers"]["origins"]
    assert (layer["changed"], layer["closed"]) == (["A5-1"], ["A5-2"])
    assert record["affected_municipalities"] == ["M-A"]
    assert _stored(hub_db, "valid_to IS NOT NULL") == {"A5-2": ("M-A", "A5", "N-A5-H", 0.2)}


@pytest.mark.parametrize(
    ("statement", "code", "params"),
    [
        (
            "UPDATE origins SET population_share = 0.3 WHERE origin_id = 'A5-2'",
            "hub.base.origin_shares",
            {"unit": "A5", "total": "1.1"},
        ),
        (
            "UPDATE origins SET node_id = 'N-NOWHERE' WHERE origin_id = 'A5-2'",
            "hub.base.origin_node_unknown",
            {"id": "A5-2", "unit": "A5", "node": "N-NOWHERE"},
        ),
        (
            "UPDATE origins SET node_id = NULL WHERE origin_id = 'A5-2'",
            "hub.base.origin_node_unknown",
            {"id": "A5-2", "unit": "A5", "node": "-"},
        ),
    ],
)
def test_wrong_origins_stop_the_step_and_nothing_is_stored(
    register: Register,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    statement: str,
    code: str,
    params: dict[str, Any],
) -> None:
    register("1", statement)
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "failed"
    assert _codes(record, "error") == {code}
    assert _of(record, code) == [params]
    assert _stored(hub_db) == {}


def test_an_origin_whose_node_is_cut_off_is_named(
    register: Register, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    """ADR 0024: E16 is the only road of the hamlet of A5 (DP-001)."""
    network = hub_settings.hub_storage_dir
    register("1")
    path = next(network.glob("sources/*/network.gpkg"))
    db = sqlite3.connect(path)
    db.execute("DELETE FROM edges WHERE 'N-A5-H' IN (from_node, to_node)")
    db.commit()
    db.close()
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    assert [(p["id"], p["node"], p["mode"]) for p in _of(record, "hub.base.unit_disconnected")] == [
        ("A5/A5-2", "N-A5-H", "walk"),
        ("A5/A5-2", "N-A5-H", "car"),
    ]


def test_a_node_beyond_the_area_is_a_warning_until_its_own_base_step(
    register: Register, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    """The step of M-A does not read M-D (rule of whole neighbours); N-D1 is in the source."""
    register("1", "UPDATE origins SET node_id = 'N-D1' WHERE origin_id = 'B1-1'")
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    assert _of(record, "hub.base.origin_node_outside") == [{"count": 1, "origins": "B1-1"}]
    _area(hub_db, hub_settings, AREA, "M-A")
    assert [c["code"] for c in _pending(hub_db, hub_settings)["checks"]] == [
        "hub.publish.origin_nodes"
    ]
    onboard(hub_db, hub_settings, hub_worker, "M-B")  # reads M-D too
    assert _pending(hub_db, hub_settings)["checks"] == []
    again = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert _of(again, "hub.base.origin_node_outside") == []


def test_the_parts_of_a_split_postal_code_have_their_own_origins(
    register: Register, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    """OQ-58: origins name the part, by the id the hub gives it."""
    register("1")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    assert not [c for c in record["checks"] if "origin" in c["code"]]
    stored = _stored(hub_db)
    assert len(stored) == 8
    assert stored["90003-M-F-1"] == ("M-F", "90003-M-F", "N-OIK-4F", 1.0)

    register("2", "UPDATE origins SET unit_id = '90002' WHERE origin_id = '90002-M-E-1'")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _of(record, "hub.base.origin_unit_split") == [
        {"id": "90002", "parts": "90002-M-E, 90002-M-F"}
    ]
    assert _of(record, "hub.base.origins_missing") == [{"count": 1, "units": "90002-M-E"}]


# --- The package ----------------------------------------------------------------------------


def _with_facilities(db: Session, settings: Any, worker: Any) -> None:
    record = onboard(db, settings, worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    _import_facilities(db, settings, "M-A", "facilities-M-A.csv")
    _area(db, settings, AREA, "M-A")


def test_a_package_with_origins_runs_in_the_installation(
    register: Register,
    hub_admin: TestClient,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    db: Session,
    settings: Any,
    worker: Any,
    as_analyst: Any,
) -> None:
    """The gap of A5 is split between its village and its hamlet, as in the demo (#330)."""
    from solidaritynode_backend.services.packages import import_package, read_package

    register("1")
    _with_facilities(hub_db, hub_settings, hub_worker)
    hub_admin.post(BASE, json=_body(keep_lines=[_f2_line()])).raise_for_status()
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    content = read_package(_package_dir(hub_settings, row))
    hamlet = content.features["origins"]["A5-2"][0]
    assert (hamlet["unit_id"], hamlet["node_id"], hamlet["population_share"]) == (
        "A5", "N-A5-H", 0.2,
    )  # fmt: skip
    assert (hamlet["role"], hamlet["quality"], hamlet["name"]) == (
        "core", "estimated", "Hamlet A5 (fictional)",
    )  # fmt: skip
    layer = content.manifest["layers"]["origins"]
    assert (layer["geometry_type"], layer["licence"]) == ("POINT", "CC-BY-4.0")
    assert "Origins" in {s["name"] for s in content.manifest["sources"]}

    outcome = import_package(db, settings, content, None)
    db.commit()
    worker.run_until_idle()
    rows = as_analyst.get(f"/runs/{outcome.baseline_run_id}/tables/origin_gaps").json()
    a5 = {r["origin_id"]: r for r in rows if (r["group_id"], r["service_id"]) == ("ALL", "S-SD")}
    assert {o: r["population_share"] for o, r in a5.items()} == {"A5-1": 0.8, "A5-2": 0.2}
    assert a5["A5-2"]["gap_share_median"] > 0.2  # more of the gap than of the residents


def test_a_package_without_an_origins_source_has_no_layer(
    demo_sources: None, hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any
) -> None:
    from solidaritynode_backend.services.packages import read_package

    _with_facilities(hub_db, hub_settings, hub_worker)
    row = _publish(hub_db, hub_settings, hub_worker, AREA)
    content = read_package(_package_dir(hub_settings, row))
    assert "origins" not in content.manifest["layers"]
    assert content.features["origins"] == {}


def test_a_package_with_origins_for_some_units_is_not_published(
    register: Register, hub_admin: TestClient, hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    register("1", file="origins-incomplete.gpkg")
    _with_facilities(hub_db, hub_settings, hub_worker)
    [record] = hub_db.execute(
        text("SELECT checks FROM hub_processing_records WHERE kind = 'onboarding_base'")
    ).scalars()
    assert _of({"checks": record}, "hub.base.origins_missing") == [{"count": 1, "units": "B2"}]
    [shown] = hub_admin.get("/hub/study-areas").json()[0]["pending"]["checks"]
    assert (shown["code"], shown["severity"], shown["params"]) == (
        MISSING, "error", {"count": 1, "units": "B2"},
    )  # fmt: skip
    answer = hub_admin.post(f"/hub/study-areas/{AREA}/publish", json={"comment": ""})
    assert answer.status_code == 409
    assert "B2" in answer.json()["detail"]
    assert hub_db.execute(text("SELECT count(*) FROM hub_packages")).scalar_one() == 0
    hub_db.rollback()

    register("2")  # with B2
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert _pending(hub_db, hub_settings)["checks"] == []
    assert _publish(hub_db, hub_settings, hub_worker, AREA)["version"] == "1.0.0"


def test_a_removed_origin_stays_closed_in_the_next_package(
    register: Register,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    db: Session,
    settings: Any,
) -> None:
    """A package never drops a feature, and a closed origin counts no residents."""
    from solidaritynode_backend.orm import DataVersion
    from solidaritynode_backend.services.packages import import_package, read_package
    from solidaritynode_backend.services.study_area import load_study_area

    def installed(row: dict[str, Any]) -> dict[str, float]:
        outcome = import_package(db, settings, read_package(_package_dir(hub_settings, row)), None)
        db.commit()
        version = db.get(DataVersion, outcome.data_version_id)
        assert version is not None
        return {o.id: o.share for o in load_study_area(db, version.id).origins if o.unit == "A5"}

    register("1")
    _with_facilities(hub_db, hub_settings, hub_worker)
    assert installed(_publish(hub_db, hub_settings, hub_worker, AREA)) == {"A5-1": 0.8, "A5-2": 0.2}
    register(
        "2",
        "DELETE FROM origins WHERE origin_id = 'A5-2'",
        "UPDATE origins SET population_share = 1 WHERE origin_id = 'A5-1'",
    )
    onboard(hub_db, hub_settings, hub_worker, "M-A")
    pending = _pending(hub_db, hub_settings)
    assert pending["features"] == {
        "origins": {"added": [], "changed": ["A5-1"], "closed": ["A5-2"]}
    }
    assert installed(_publish(hub_db, hub_settings, hub_worker, AREA)) == {"A5-1": 1.0}

    # Back to one node per unit: a version without any origin closes them all.
    register("3", "DELETE FROM origins")
    record = onboard(hub_db, hub_settings, hub_worker, "M-A")
    assert "hub.base.no_origins" in _codes(record, "info")
    assert _pending(hub_db, hub_settings)["checks"] == []
    assert installed(_publish(hub_db, hub_settings, hub_worker, AREA)) == {}


@pytest.mark.parametrize(
    ("limit", "origin", "kept"),
    [
        # B2 is 5 car minutes from F4 and N-B1 is 1: with residents there, B2 competes for F4.
        (3, "('B2-2', 'B2', 'N-B1')", {"B1", "B2"}),
        # A3 is 3 car minutes from F4 and N-B1 is 1: the residents of A3 there reach F4.
        (2, "('A3-2', 'A3', 'N-B1')", {"B1"}),
    ],
)
def test_the_travel_time_buffer_starts_from_the_origins_too(
    register: Register,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    limit: float,
    origin: str,
    kept: set[str],
) -> None:
    """R2, OQ-28 decision 1: what the residents reach, by hand on the roads of test_buffer.py."""
    from solidaritynode_backend.services.hub.publish import create_study_area, package_selection
    from solidaritynode_backend.services.hub.publish import study_area as find

    travel = hub_settings.model_copy(update={"hub_buffer_rule": "travel_time"})
    register("1")
    for municipality in ("M-A", "M-B"):
        onboard(hub_db, travel, hub_worker, municipality)
        _import_facilities(hub_db, travel, municipality, f"facilities-{municipality}.csv")
    create_study_area(hub_db, travel, AREA, "Study area A", ["M-A"], None, None, 1, limit)
    hub_db.commit()

    def buffer_units() -> set[str]:
        selection = package_selection(hub_db, find(hub_db, travel, AREA), {})
        units = {str(u["feature_id"]) for u in selection.features["spatial_units"]}
        return {u for u in units if not u.startswith("A")}

    before = buffer_units()
    assert before == {3: {"B1"}, 2: set()}[int(limit)]
    unit = origin.split("'")[3]
    register(
        "2",
        f"UPDATE origins SET population_share = 0.5 WHERE unit_id = '{unit}'",
        "INSERT INTO origins (geom, origin_id, unit_id, node_id, name, population_share) "
        "SELECT geom, o.column1, o.column2, o.column3, name, 0.5 "
        f"FROM origins, (VALUES {origin}) o "
        "WHERE origin_id = 'B1-1'",
    )
    record = onboard(hub_db, travel, hub_worker, "M-A")
    assert record["status"] == "succeeded", record["checks"]
    assert buffer_units() == kept


# --- The files ------------------------------------------------------------------------------


def test_the_source_needs_the_columns_of_the_package_layer(
    hub_admin: TestClient, tmp_path: Path
) -> None:
    path = tmp_path / "o.gpkg"
    path.write_bytes((ORIGINS / "origins.gpkg").read_bytes())
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE origins DROP COLUMN population_share")
    db.commit()
    db.close()
    params = {
        "file_name": "o.gpkg", "name": "Origins", "layer_type": "origins", "version": "1",
        "coverage": "national", "licence": "CC-BY-4.0", "attribution": "Synthetic",
        "processing_note": "DP-005", "quality": "estimated",
    }  # fmt: skip
    answer = hub_admin.post("/hub/sources", params=params, content=path.read_bytes())
    assert answer.status_code == 422
    assert "POINT" in answer.json()["detail"]
    assert "population_share" in answer.json()["detail"]
    good = (ORIGINS / "origins.gpkg").read_bytes()
    assert hub_admin.post("/hub/sources", params=params, content=good).status_code == 201


def test_the_committed_origins_are_those_the_script_writes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from tests.conftest import REPO

    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    import generate_hub_sources

    generate_hub_sources.write_origins(tmp_path)
    for path in sorted(ORIGINS.iterdir()):
        assert (tmp_path / path.name).read_bytes() == path.read_bytes(), path.name
    listed = json.loads((SOURCES / "sources.json").read_text(encoding="utf-8"))
    assert "origins" not in {e["layer_type"] for e in listed}  # optional: registered by hand
