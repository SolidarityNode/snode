"""Corrections of network edges through the hub's form (ADR 0024; DP-003 step 5c; #188)."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import SOURCES, hub_login, onboard
from tests.hub.test_direction import _props
from tests.hub.test_publish import _import_facilities, _package_dir, _publish

CAR_AS_DRAWN = {"modes": {"car": {"direction": "forward", "from_to_min": 10}}}
"""E13 (A4 → A5, 10 min by car both ways) becomes one-way for cars, as drawn."""


@pytest.fixture
def onboarded(
    hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any, demo_sources: None
) -> None:
    onboard(hub_db, hub_settings, hub_worker, "M-A")


@pytest.fixture
def analyst(hub_app: Any, hub_users: Any) -> TestClient:
    return hub_login(hub_app, "analyst")


def _propose(client: TestClient, edge: str, body: dict[str, Any], comment: str = "") -> Any:
    response = client.post("/hub/edges/edits", json={"edge_id": edge, "comment": comment, **body})
    assert response.status_code == 201, response.text
    return response.json()


def _approve(client: TestClient, changeset: Any) -> Any:
    response = client.post(f"/hub/changesets/{changeset['id']}/approve", json={"comment": "ok"})
    assert response.status_code == 200, response.text
    return response.json()


def _correct(analyst: TestClient, admin: TestClient, edge: str, body: dict[str, Any]) -> Any:
    return _approve(admin, _propose(analyst, edge, body))


@pytest.mark.usefixtures("onboarded")
def test_an_edge_is_corrected_through_a_changeset(
    hub_db: Session, analyst: TestClient, hub_admin: TestClient, hub_worker: Any
) -> None:
    listed = {e["edge_id"]: e for e in analyst.get("/hub/edges?municipality=M-A").json()}
    e13 = listed["E13"]
    assert (e13["from_node_id"], e13["to_node_id"]) == ("N-A4", "N-A5")
    assert (e13["travel_time_car_min"], e13["travel_time_car_tf_min"]) == (10.0, 10.0)
    assert (e13["closable"], e13["corrected_fields"]) == (False, [])
    assert e13["geometry"]["type"] == "LineString"
    assert 19 < e13["geometry"]["coordinates"][0][0] < 30  # degrees of longitude, Greece

    cs = _propose(analyst, "E13", {**CAR_AS_DRAWN, "closable": True}, "one-way sign, seen")
    assert (cs["kind"], cs["status"], cs["municipality_id"]) == ("edge", "pending", "M-A")
    assert cs["is_correction"] is True
    assert cs["summary"] == {"add": 0, "update": 1, "close": 0}
    item = cs["items"][0]
    assert (item["edge_id"], item["facility_id"], item["label"]) == ("E13", None, "N-A4 → N-A5")
    assert item["fields"] == ["travel_time_car_tf_min", "closable"]
    assert item["before"]["travel_time_car_tf_min"] == 10.0
    assert item["after"]["travel_time_car_tf_min"] is None
    assert _props(hub_db, "E13")["travel_time_car_tf_min"] == 10.0  # nothing applied yet
    hub_db.rollback()

    refused = analyst.post(f"/hub/changesets/{cs['id']}/approve", json={})
    assert refused.status_code == 403
    done = _approve(hub_admin, cs)
    assert (done["status"], done["decided_by_name"]) == ("approved", "admin")
    props = _props(hub_db, "E13")
    assert (props["travel_time_car_min"], props["travel_time_car_tf_min"]) == (10.0, None)
    assert props["closable"] is True
    assert (props["travel_time_walk_min"], props["travel_time_walk_tf_min"]) == (60.0, 60.0)
    hub_db.rollback()

    history = analyst.get("/hub/edges/E13/history").json()
    assert [(h["changeset_id"], h["created_by_name"], h["decided_by_name"]) for h in history] == [
        (cs["id"], "analyst", "admin")
    ]
    assert (history[0]["comment"], history[0]["fields"]) == ("one-way sign, seen", item["fields"])
    again = {e["edge_id"]: e for e in analyst.get("/hub/edges?municipality=M-A").json()}
    assert again["E13"]["corrected_fields"] == ["closable", "travel_time_car_tf_min"]
    # A changeset is decided once.
    assert hub_admin.post(f"/hub/changesets/{cs['id']}/approve", json={}).status_code == 409


@pytest.mark.usefixtures("onboarded")
def test_approval_runs_the_connectivity_check_again(
    analyst: TestClient, hub_admin: TestClient, hub_worker: Any
) -> None:
    """E13 one-way for cars, as drawn: A4, C1 and C2 (behind A4) can leave but not come back."""
    done = _correct(analyst, hub_admin, "E13", CAR_AS_DRAWN)
    assert done["network_check"]["status"] == "running"  # queued for the worker
    assert done["network_check"]["job"]["status"] == "queued"
    hub_worker.run_until_idle()
    check = analyst.get(f"/hub/changesets/{done['id']}").json()["network_check"]
    assert (check["status"], check["kind"]) == ("succeeded", "network_check")
    assert check["outputs"]["area_municipalities"] == ["M-A", "M-B", "M-C"]
    assert [
        (c["code"], c["params"]["id"], c["params"]["mode"])
        for c in check["checks"]
        if c["severity"] == "warning"
    ] == [("hub.base.unit_no_return", unit, "car") for unit in ("A4", "C1", "C2")]
    assert check["summary"] == "connectivity check of M-A after a correction: 3 warning(s)"
    page = analyst.get("/hub/onboarding/M-A").json()  # the municipality page lists it too
    assert [r["kind"] for r in page["records"]] == [
        "network_check",
        "network_changeset",
        "onboarding_base",
    ]
    # Opened again: no warning is left.
    both = {"modes": {"car": {"direction": "both", "from_to_min": 10, "to_from_min": 10}}}
    fixed = _correct(analyst, hub_admin, "E13", both)
    hub_worker.run_until_idle()
    check = analyst.get(f"/hub/changesets/{fixed['id']}").json()["network_check"]
    assert {c["severity"] for c in check["checks"]} == {"info"}


@pytest.mark.usefixtures("onboarded")
@pytest.mark.parametrize(
    ("body", "codes"),
    [
        ({"car": {"direction": "forward"}}, ["hub.edge.minutes_from_to"]),
        ({"car": {"direction": "backward", "to_from_min": 0}}, ["hub.edge.minutes_to_from"]),
        (
            {"walk": {"direction": "both", "from_to_min": -1}},
            ["hub.edge.minutes_from_to", "hub.edge.minutes_to_from"],
        ),
        (
            {"car": {"direction": "forward", "from_to_min": 5, "to_from_min": 5}},
            ["hub.edge.minutes_closed"],
        ),
        ({"car": {"direction": "none"}, "walk": {"direction": "none"}}, ["hub.edge.no_mode"]),
    ],
)
def test_a_wrong_correction_is_reported_and_cannot_be_approved(
    analyst: TestClient, hub_admin: TestClient, body: dict[str, Any], codes: list[str]
) -> None:
    cs = _propose(analyst, "E13", {"modes": body})
    assert [e["code"] for e in cs["report"]["entries"]] == codes
    assert cs["errors"] == len(codes)
    refused = hub_admin.post(f"/hub/changesets/{cs['id']}/approve", json={})
    assert refused.status_code == 409
    assert "has errors" in refused.json()["detail"]
    assert hub_admin.post(f"/hub/changesets/{cs['id']}/reject", json={}).status_code == 200
    assert analyst.get("/hub/edges/E13/history").json() == []


@pytest.mark.usefixtures("onboarded")
def test_unknown_unchanged_and_changed_edges_are_refused(
    analyst: TestClient, hub_admin: TestClient, hub_engine: Any
) -> None:
    from solidaritynode_backend.services.hub.edges import lock_corrections

    unknown = analyst.post("/hub/edges/edits", json={"edge_id": "E99", "closable": True})
    assert unknown.status_code == 404
    assert analyst.get("/hub/edges/E99/history").status_code == 404
    # E14, a flight of steps, has no car time: "not usable" and the same minutes change nothing.
    same = {
        "walk": {"direction": "both", "from_to_min": 6, "to_from_min": 6},
        "car": {"direction": "none"},
    }
    nothing = analyst.post(
        "/hub/edges/edits", json={"edge_id": "E14", "modes": same, "closable": False}
    )
    assert nothing.status_code == 422
    assert nothing.json()["detail"] == "nothing changes on edge E14"
    # Two corrections prepared on the same state: the second one is stale.
    first, second = (_propose(analyst, "E13", {**CAR_AS_DRAWN}) for _ in range(2))
    # While a base step rewrites the network, no correction is approved.
    with Session(hub_engine) as base:
        lock_corrections(base, exclusive=False)
        busy = hub_admin.post(f"/hub/changesets/{first['id']}/approve", json={})
        assert busy.status_code == 409
        assert "base step" in busy.json()["detail"]
    _approve(hub_admin, first)
    stale = hub_admin.post(f"/hub/changesets/{second['id']}/approve", json={})
    assert stale.status_code == 409
    assert "changed after this preview" in stale.json()["detail"]


def test_the_study_area_is_updated_and_the_next_package_has_the_correction(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    onboarded: None,
    analyst: TestClient,
    hub_admin: TestClient,
) -> None:
    from solidaritynode_backend.services.hub.publish import create_study_area
    from solidaritynode_backend.services.packages import read_package

    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    for area, core in (("study-area-a", "M-A"), ("study-area-d", "M-D")):
        if core == "M-D":
            onboard(hub_db, hub_settings, hub_worker, "M-D")
        create_study_area(hub_db, hub_settings, area, area, [core], None, None, 1)
        hub_db.commit()
        _publish(hub_db, hub_settings, hub_worker, area)

    def areas() -> dict[str, Any]:
        return {a["id"]: a for a in analyst.get("/hub/study-areas").json()}

    assert not any(a["update_available"] for a in areas().values())
    cs = _correct(analyst, hub_admin, "E13", CAR_AS_DRAWN)
    hub_worker.run_until_idle()
    after = areas()
    assert after["study-area-a"]["update_available"] is True
    assert after["study-area-d"]["update_available"] is False  # does not hold E13
    pending = after["study-area-a"]["pending"]
    assert pending["features"] == {"network_edges": {"added": [], "changed": ["E13"], "closed": []}}
    assert pending["next_version"] == "1.0.1"  # a correction only: patch
    assert f"changeset {cs['id']} (M-A): edge E13 corrected" in pending["changelog"]

    row = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    content = read_package(_package_dir(hub_settings, row))
    e13 = content.features["network_edges"]["E13"][0]
    assert (e13["travel_time_car_min"], e13["travel_time_car_tf_min"]) == (10.0, None)
    assert "_corrected" not in e13
    # Every step behind the package, oldest first; the connectivity check changed nothing.
    kinds = [p["kind"] for p in content.manifest["provenance"]]
    assert kinds[-1] == "network_changeset"
    assert "network_check" not in kinds
    names = [s["name"] for s in content.manifest["sources"]]
    assert "Facility changesets (Manual edit in the hub)" not in names
    assert areas()["study-area-a"]["update_available"] is False


def _new_network(tmp_path: Path, version: str, *statements: str) -> Path:
    target = tmp_path / version
    shutil.copytree(SOURCES, target)
    with sqlite3.connect(target / "network.gpkg") as db:
        for statement in statements:
            db.execute(statement)
    entries = json.loads((target / "sources.json").read_text())
    for entry in entries:
        if entry["layer_type"] == "network":
            entry["version"] = version
    (target / "sources.json").write_text(json.dumps(entries))
    return target


def test_a_correction_outlives_the_base_step(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    onboarded: None,
    analyst: TestClient,
    hub_admin: TestClient,
    tmp_path: Path,
) -> None:
    from solidaritynode_backend.services.hub.sources import register_from_metadata

    def rerun(version: str | None = None, *statements: str) -> dict[str, dict[str, Any]]:
        if version:
            directory = _new_network(tmp_path, version, *statements)
            register_from_metadata(hub_db, hub_settings, directory, None)
            hub_db.commit()
        record = onboard(hub_db, hub_settings, hub_worker, "M-A")
        assert record["status"] == "succeeded", record["checks"]
        rerun.layers = record["outputs"]["layers"]  # type: ignore[attr-defined]
        return {c["code"]: c for c in record["checks"] if "correction" in c["code"]} | {
            f"{c['code']}:{c['params'].get('id')}": c
            for c in record["checks"]
            if c["code"] == "hub.base.unit_no_return"
        }

    def times() -> tuple[Any, Any]:
        props = _props(hub_db, "E13")
        hub_db.rollback()
        return props["travel_time_car_min"], props["travel_time_car_tf_min"]

    _correct(analyst, hub_admin, "E13", CAR_AS_DRAWN)
    hub_worker.run_until_idle()

    # 1. The same source: the correction stays, nothing changes, and the report counts it. The
    # connectivity check of the base step sees the corrected edge.
    found = rerun()
    assert times() == (10.0, None)
    assert rerun.layers["network_edges"]["changed"] == []  # type: ignore[attr-defined]
    assert found["hub.base.corrections_kept"]["params"] == {"count": 1}
    assert "hub.base.unit_no_return:A4" in found
    assert "hub.base.correction_source_changed" not in found

    # 2. A new source with another walking time: taken over; the corrected direction stays.
    rerun("v2", "UPDATE edges SET travel_time_walk_min = 55 WHERE edge_code = 'E13'")
    assert times() == (10.0, None)
    assert _props(hub_db, "E13")["travel_time_walk_min"] == 55.0
    hub_db.rollback()

    # 3. The source changes the corrected value: kept, with a warning in every base step.
    slower = "UPDATE edges SET travel_time_car_min = 12 WHERE edge_code = 'E13'"
    assert "hub.base.correction_source_changed" in rerun("v3", slower)
    assert times() == (12.0, None)
    assert "hub.base.correction_source_changed" in rerun()

    # 4. The source agrees with the correction: it carries it from now on.
    oneway = "UPDATE edges SET oneway_car = 'yes' WHERE edge_code = 'E13'"
    assert not {c for c in rerun("v4", oneway) if "correction" in c}
    assert times() == (10.0, None)
    assert "_corrected" not in _props(hub_db, "E13")
    hub_db.rollback()

    # 5. Drawn the other way round: "as drawn" no longer means the same, so it is not kept.
    _correct(analyst, hub_admin, "E13", {"closable": True})
    turned = "UPDATE edges SET from_node = 'N-A5', to_node = 'N-A4' WHERE edge_code = 'E13'"
    found = rerun("v5", turned)
    assert found["hub.base.correction_dropped"]["severity"] == "warning"
    props = _props(hub_db, "E13")
    assert (props["closable"], props["from_node_id"]) == (False, "N-A5")
    assert "_corrected" not in props


@pytest.mark.usefixtures("onboarded")
def test_a_value_set_back_to_the_source_is_no_correction(
    hub_db: Session, analyst: TestClient, hub_admin: TestClient
) -> None:
    _correct(analyst, hub_admin, "E13", CAR_AS_DRAWN)
    back = {"modes": {"car": {"direction": "both", "from_to_min": 10, "to_from_min": 10}}}
    _correct(analyst, hub_admin, "E13", back)
    assert "_corrected" not in _props(hub_db, "E13")
    assert len(analyst.get("/hub/edges/E13/history").json()) == 2


@pytest.mark.usefixtures("onboarded")
def test_coverage_and_facilities_do_not_count_edge_changesets(
    hub_db: Session, analyst: TestClient, hub_admin: TestClient
) -> None:
    _correct(analyst, hub_admin, "E13", CAR_AS_DRAWN)
    page = analyst.get("/hub/onboarding/M-A").json()
    assert page["status"] == "base_ready"
    assert page["layers"]["facilities"]["status"] == "missing"
    assert page["layers"]["facilities"]["version"] != "changeset 1"
    licence = hub_db.execute(text("SELECT licence FROM hub_changesets")).scalar_one()
    network = hub_db.execute(
        text("SELECT licence FROM hub_sources WHERE layer_type = 'network'")
    ).scalar_one()
    assert licence == network
