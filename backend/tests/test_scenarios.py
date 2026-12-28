"""Scenarios: validation, versioning, duplicate, delete and the JSON Schema (ADR 0016)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from solidaritynode_backend.schemas.scenario import ScenarioBody, export_json_schema
from tests.conftest import CLOSE_E02, REPO, import_version, travel_times_run

SCHEMA_FILE = REPO / "docs" / "schemas" / "scenario.schema.json"


def test_json_schema_export_is_current(tmp_path: Path) -> None:
    export_json_schema(tmp_path / "s.json")
    assert SCHEMA_FILE.read_text() == (tmp_path / "s.json").read_text(), "run `make schemas`"
    schema = json.loads(SCHEMA_FILE.read_text())
    assert schema["properties"]["schema_version"]["const"] == "1.0"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"severities": [{"facility_id": "F1", "severity": 1.5}]}, "less than or equal to 1"),
        ({"severities": [{"facility_id": "F1", "severity": 0.5}]}, "rationing case"),
        ({"reference_level": "minor"}, "reference scenarios"),
        ({"schema_version": "9.9"}, "schema_version"),
        ({"unknown": 1}, "Extra inputs"),
        (
            {
                "capacity_changes": [
                    {
                        "facility_id": "F1",
                        "service_id": "S-HC",
                        "capacity_input": "beds",
                        "mode": "relative",
                        "amount": 1,
                    }
                ]
            },
            "capacity_input",
        ),
    ],
)
def test_schema_rules(body: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        ScenarioBody.model_validate(body)


def test_validate_returns_errors_without_saving(as_admin, as_analyst) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    bad = as_analyst.post(
        "/scenarios/validate",
        json={"name": "", "body": {"severities": [{"facility_id": "F1", "severity": 2}]}},
    ).json()
    assert bad["valid"] is False
    assert {tuple(e["loc"]) for e in bad["errors"]} >= {
        ("name",),
        ("body", "severities", "0", "severity"),
    }
    missing = as_analyst.post(
        "/scenarios/validate",
        json={
            "name": "x",
            "body": {"severities": [{"facility_id": "F4", "severity": 1}], "rationing": "uniform"},
        },
    ).json()
    assert missing["problems"] == ["facility F4: closed or missing in data 1.0.0"]
    assert as_analyst.post("/scenarios/validate", json=CLOSE_E02).json()["valid"] is True
    assert as_analyst.get("/scenarios").json() == [
        s for s in as_analyst.get("/scenarios").json() if s["is_baseline"]
    ]


def test_create_refuses_unresolved_references(as_admin, as_analyst) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    body = {
        **CLOSE_E02,
        "body": {"closed_edges": {"edge_ids": ["E01"], "modes": ["walk"]}, "rationing": "uniform"},
    }
    response = as_analyst.post("/scenarios", json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["problems"] == [
        "edge E01: cannot be closed (closable = false)"
    ]


def test_versioning_duplicate_and_delete(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    created = as_analyst.post("/scenarios", json=CLOSE_E02).json()
    sid = created["id"]
    assert created["latest_version"] == 1
    assert created["data_version"]["version"] == "1.0.0"
    edited = {
        **CLOSE_E02,
        "name": "Close E02 and F1 half",
        "body": {**CLOSE_E02["body"], "severities": [{"facility_id": "F1", "severity": 0.5}]},
    }
    updated = as_analyst.put(f"/scenarios/{sid}", json=edited).json()
    assert updated["latest_version"] == 2
    assert updated["versions"] == [1, 2]
    v1 = as_analyst.get(f"/scenarios/{sid}/versions/1").json()
    assert v1["name"] == "Close E02"
    assert v1["body"]["severities"] == []
    copy = as_analyst.post(f"/scenarios/{sid}/duplicate").json()
    assert copy["name"] == "Copy of Close E02 and F1 half"
    assert copy["visibility"] == "private"
    assert copy["latest_version"] == 1
    # Hard delete is refused once runs exist; soft delete hides the scenario.
    assert as_analyst.post("/runs", json={"scenario_id": sid}).status_code == 201
    refused = as_analyst.delete(f"/scenarios/{sid}", params={"hard": True})
    assert refused.status_code == 409
    assert as_analyst.delete(f"/scenarios/{copy['id']}", params={"hard": True}).status_code == 204
    assert as_analyst.delete(f"/scenarios/{sid}").status_code == 204
    assert as_analyst.get(f"/scenarios/{sid}").status_code == 404
    ids = {s["id"] for s in as_analyst.get("/scenarios").json()}
    assert sid not in ids


def test_list_filters_by_owner_and_visibility(as_admin, as_analyst) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    mine = as_analyst.post("/scenarios", json={**CLOSE_E02, "visibility": "private"}).json()
    as_admin.post("/scenarios", json=CLOSE_E02)
    own = as_analyst.get("/scenarios", params={"owner": "me"}).json()
    assert [s["id"] for s in own] == [mine["id"]]
    shared = as_analyst.get("/scenarios", params={"visibility": "shared"}).json()
    assert mine["id"] not in {s["id"] for s in shared}
    assert any(s["is_baseline"] for s in shared)


# --- Network and population placeholders (ADR 0016) -------------------------------------------

PLACEHOLDERS = {
    "name": "Placeholders",
    "visibility": "shared",
    "body": {
        "network_changes": {
            "edge_changes": [
                {
                    "edge_id": "E01",
                    "mode": "walk",
                    "quantity": "travel_time",
                    "change": "relative",
                    "amount": -20,
                }
            ],
            "new_edges": [
                {
                    "edge_id": "E-NEW",
                    "from_node_id": "N-A1",
                    "to_node_id": "N-A5",
                    "travel_time_min": {"walk": 34},
                }
            ],
        },
        "population_changes": [
            {"unit_id": "A1", "group_id": "G-OLD", "change": "absolute", "amount": 10}
        ],
    },
}


def _net(**fields: object) -> dict[str, object]:
    return {"network_changes": fields}


EDGE_CHANGE = {"edge_id": "E01", "mode": "walk", "quantity": "speed", "change": "relative"}


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (_net(edge_changes=[{**EDGE_CHANGE, "amount": -100}]), "to close a road use closed edges"),
        (
            _net(edge_changes=[{**EDGE_CHANGE, "quantity": "travel_time", "amount": -120}]),
            "above -100 % so the travel_time stays positive",
        ),
        (_net(edge_changes=[{**EDGE_CHANGE, "quantity": "width", "amount": 1}]), "quantity"),
        (_net(edge_changes=[{**EDGE_CHANGE, "amount": 1}, {**EDGE_CHANGE, "amount": 2}]), "twice"),
        (
            _net(
                new_edges=[
                    {
                        "edge_id": "X",
                        "from_node_id": "N-A1",
                        "to_node_id": "N-A1",
                        "travel_time_min": {"walk": 1},
                    }
                ]
            ),
            "must differ",
        ),
        (
            _net(
                new_edges=[
                    {
                        "edge_id": "X",
                        "from_node_id": "N-A1",
                        "to_node_id": "N-A2",
                        "travel_time_min": {},
                    }
                ]
            ),
            "travel_time_min",
        ),
        (
            _net(
                new_edges=[
                    {
                        "edge_id": "X",
                        "from_node_id": "N-A1",
                        "to_node_id": "N-A2",
                        "travel_time_min": {"walk": 0},
                    }
                ]
            ),
            "greater than 0",
        ),
        (
            {
                "population_changes": [
                    {
                        "unit_id": "A1",
                        "group_id": "G-OLD",
                        "change": "relative",
                        "amount": float("inf"),
                    }
                ]
            },
            "finite",
        ),
        (
            {
                "population_changes": [
                    {"unit_id": "A1", "group_id": "G-OLD", "change": "absolute", "amount": 1},
                    {"unit_id": "A1", "group_id": "G-OLD", "change": "relative", "amount": 5},
                ]
            },
            "changed twice",
        ),
    ],
)
def test_placeholder_schema_rules(body: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        ScenarioBody.model_validate(body)


def test_placeholders_map_to_core_and_stay_schema_1_0() -> None:
    body = ScenarioBody.model_validate(PLACEHOLDERS["body"])
    assert body.schema_version == "1.0"
    assert body.is_disruption is False  # interventions only
    core = body.to_core("s", "s")
    kinds = [type(i).__name__ for i in core.interventions]
    assert kinds == ["EdgeChange", "NewEdge", "PopulationChange"]
    assert ScenarioBody().model_dump()["network_changes"] == {"edge_changes": [], "new_edges": []}
    schema = json.loads(SCHEMA_FILE.read_text())
    assert {"network_changes", "population_changes"} <= set(schema["properties"])


def test_placeholder_references_are_checked_and_recorded_on_runs(
    as_admin, as_analyst, worker
) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    bad = {
        **PLACEHOLDERS,
        "body": {
            "population_changes": [
                {"unit_id": "Z9", "group_id": "G-OLD", "change": "absolute", "amount": 1}
            ]
        },
    }
    assert as_analyst.post("/scenarios/validate", json=bad).json()["problems"] == [
        "spatial unit Z9: missing in data 1.0.0"
    ]
    created = as_analyst.post("/scenarios", json=PLACEHOLDERS)
    assert created.status_code == 201, created.text
    run = travel_times_run(as_analyst, {"scenario_id": created.json()["id"]})
    worker.run_until_idle()
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    assert done["diagnostics"]["recorded_only"] == [
        "spatial unit A1 group G-OLD population +10 persons (recorded only)",
    ]
    # Network changes are applied (#79) and listed per spatial unit they touch.
    changes = {
        r["unit_id"]: r["details"]
        for r in as_analyst.get(f"/runs/{run['id']}/tables/unit_changes").json()
    }
    assert changes["A1"] == [  # new edges first, then edge changes (ADR 0016)
        "new edge E-NEW N-A1-N-A5 (walk 34 min)",
        "edge E01 walk: 24 -> 19.2 min",
    ]
    times = {
        (r["unit_id"], r["facility_id"], r["mode"]): r["after_min"]
        for r in as_analyst.get(f"/runs/{run['id']}/tables/travel_times").json()
    }
    assert times[("A1", "F1", "walk")] == pytest.approx(
        19.2 * math.exp(3.5 * 0.0075) + 6 * math.exp(3.5 * 0.04)
    )  # E01 24 -> 19.2 at 0.75 % uphill, then E07 6 at 4 % (OQ-36)


def test_an_edge_added_and_closed_by_the_same_scenario_is_reported(
    as_admin, as_analyst, worker
) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    body = {
        "network_changes": PLACEHOLDERS["body"]["network_changes"],  # type: ignore[index]
        "closed_edges": {"edge_ids": ["E-NEW"], "modes": ["walk"]},
        "rationing": "uniform",
    }
    created = as_analyst.post("/scenarios", json={**PLACEHOLDERS, "body": body})
    assert created.status_code == 201, created.text
    run = travel_times_run(as_analyst, {"scenario_id": created.json()["id"]})
    worker.run_until_idle()
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    changes = {
        r["unit_id"]: r["details"]
        for r in as_analyst.get(f"/runs/{run['id']}/tables/unit_changes").json()
    }
    assert (
        "new edge E-NEW is closed by the same scenario: added, then closed, so no net effect "
        "(OQ-30)"
    ) in changes["A1"]


def test_private_means_hidden_from_other_analysts_and_viewers_not_admins(  # type: ignore[no-untyped-def]
    app, as_admin, as_analyst, as_viewer
) -> None:
    """ADR 0015: admins see every scenario, with its owner, so the UI can label it."""
    from tests.conftest import login

    import_version(as_admin, "1.0.0")
    sid = as_analyst.post("/scenarios", json={**CLOSE_E02, "visibility": "private"}).json()["id"]

    def listed(client):  # type: ignore[no-untyped-def]
        return {s["id"]: s for s in client.get("/scenarios").json()}

    seen = listed(as_admin)[sid]
    assert (seen["visibility"], seen["owner"], seen["can_edit"]) == ("private", "analyst", True)
    assert as_admin.get(f"/scenarios/{sid}").status_code == 200
    assert sid in listed(as_analyst)
    for other in (login(app, "analyst2"), as_viewer):
        assert sid not in listed(other)
        assert other.get(f"/scenarios/{sid}").status_code == 404
