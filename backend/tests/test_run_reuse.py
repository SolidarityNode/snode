"""Run reuse between versions of one scenario with the same content (ADR 0017; #118)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from solidaritynode_backend.worker import Worker
from tests.conftest import import_version


def _scenario(amount: float = 1, **fields: Any) -> dict[str, Any]:
    """A scenario that adds ``amount`` persons to the home-care staff of F1."""
    change = {
        "facility_id": "F1",
        "service_id": "S-HC",
        "capacity_input": "staff",
        "mode": "absolute",
        "amount": amount,
    }
    return {
        "name": "Staff on F1",
        "description": "",
        "visibility": "shared",
        "body": {"capacity_changes": [change]},
        **fields,
    }


@pytest.fixture
def sid(as_admin: TestClient, as_analyst: TestClient, worker: Worker) -> str:
    """Version 1 of the scenario, on demo data 1.0.0 with its baseline runs done."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    created = as_analyst.post("/scenarios", json=_scenario())
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def _save(client: TestClient, sid: str, scenario: dict[str, Any]) -> int:
    saved = client.put(f"/scenarios/{sid}", json=scenario)
    assert saved.status_code == 200, saved.text
    return int(saved.json()["latest_version"])


def _start(client: TestClient, sid: str, status: int, **fields: Any) -> dict[str, Any]:
    response = client.post("/runs", json={"scenario_id": sid, "seed": 1, **fields})
    assert response.status_code == status, response.text
    return dict(response.json())


CUTOFF = {"config": {"w_form": "cutoff"}}


@pytest.mark.parametrize("edit", [{"name": "New name"}, {"description": "New text"}])
def test_a_new_name_or_description_reuses_the_run(
    as_analyst: TestClient, worker: Worker, sid: str, edit: dict[str, str]
) -> None:
    first = _start(as_analyst, sid, 201)
    assert (first["reused"], first["reused_for_version"]) == (False, None)
    worker.run_until_idle()
    assert _start(as_analyst, sid, 200)["reused_for_version"] is None  # the same version

    assert _save(as_analyst, sid, _scenario(**edit)) == 2
    again = _start(as_analyst, sid, 200)
    assert (again["id"], again["reused"]) == (first["id"], True)
    # The run keeps the version it was computed for; the answer names the one asked for.
    assert (again["scenario_version"], again["reused_for_version"]) == (1, 2)
    assert again["scenario_name"] == "Staff on F1"
    assert worker.run_until_idle() == 0  # neither the run nor its companion is computed again
    stored = as_analyst.get(f"/runs/{first['id']}").json()
    assert (stored["reused"], stored["reused_for_version"]) == (False, None)

    # A forced rerun is a new run with the same hash and records the version it started from.
    forced = _start(as_analyst, sid, 201, force=True)
    assert (forced["scenario_version"], forced["reused_for_version"]) == (2, None)
    assert forced["input_hash"] == first["input_hash"]


def test_a_changed_value_computes_and_the_value_taken_back_reuses(
    as_analyst: TestClient, worker: Worker, sid: str
) -> None:
    first = _start(as_analyst, sid, 201)
    worker.run_until_idle()
    _save(as_analyst, sid, _scenario(amount=2))
    changed = _start(as_analyst, sid, 201)
    assert changed["input_hash"] != first["input_hash"]
    assert changed["scenario_version"] == 2
    worker.run_until_idle()

    def listed() -> str:
        item = next(s for s in as_analyst.get("/scenarios").json() if s["id"] == sid)
        return str(item["latest_run"]["id"])

    assert listed() == changed["id"]
    assert _save(as_analyst, sid, _scenario(amount=1)) == 3
    back = _start(as_analyst, sid, 200)
    assert (back["id"], back["scenario_version"], back["reused_for_version"]) == (first["id"], 1, 3)
    # The list links to the run of the present content, although the other one is newer.
    assert listed() == first["id"]


def test_weight_forms_compare_across_versions_with_the_same_content(
    as_analyst: TestClient, worker: Worker, sid: str
) -> None:
    gaussian = _start(as_analyst, sid, 201)
    worker.run_until_idle()
    _save(as_analyst, sid, _scenario(name="New name"))
    same = _start(as_analyst, sid, 201, **CUTOFF)
    assert same["scenario_version"] == 2
    _save(as_analyst, sid, _scenario(amount=2))
    other = _start(as_analyst, sid, 201, **CUTOFF)
    worker.run_until_idle()

    for a, b in ((gaussian, same), (same, gaussian)):
        compared = as_analyst.get(f"/runs/{a['id']}/compare", params={"with": b["id"]})
        assert compared.status_code == 200, compared.text
        assert compared.json()["other_differences"] == []
    refused = as_analyst.get(f"/runs/{other['id']}/compare", params={"with": gaussian["id"]})
    assert refused.status_code == 409
    assert "the same scenario with the same content" in refused.json()["detail"]


def test_the_travel_times_run_of_another_version_is_found(
    as_analyst: TestClient, worker: Worker, sid: str
) -> None:
    first = _start(as_analyst, sid, 201)
    cancelled = first["travel_times_run_id"]
    assert as_analyst.post(f"/runs/{cancelled}/cancel").status_code == 200
    worker.run_until_idle()

    # Version 2 reuses the run, but its companion never finished: that one is computed now.
    _save(as_analyst, sid, _scenario(name="New name"))
    again = _start(as_analyst, sid, 200)
    assert again["id"] == first["id"]
    companion = as_analyst.get(f"/runs/{again['travel_times_run_id']}").json()
    assert (companion["model_id"], companion["scenario_version"]) == ("diagnostic-v0", 2)
    assert companion["id"] != cancelled
    assert worker.run_until_idle() == 1

    # Version 3 needs a new cut-off run only; the companion of version 2 serves it too.
    _save(as_analyst, sid, _scenario(name="Newer name"))
    cutoff = _start(as_analyst, sid, 201, **CUTOFF)
    assert cutoff["scenario_version"] == 3
    assert cutoff["travel_times_run_id"] == companion["id"]
    assert worker.run_until_idle() == 1

    # A version with other content has its own.
    _save(as_analyst, sid, _scenario(amount=2))
    assert _start(as_analyst, sid, 201)["travel_times_run_id"] != companion["id"]


def test_a_duplicated_scenario_is_computed_again(
    as_analyst: TestClient, worker: Worker, sid: str
) -> None:
    first = _start(as_analyst, sid, 201)
    worker.run_until_idle()
    copy = as_analyst.post(f"/scenarios/{sid}/duplicate").json()["id"]
    run = _start(as_analyst, copy, 201)
    assert run["id"] != first["id"]
    assert (run["scenario_id"], run["reused"]) == (copy, False)
    assert run["input_hash"] != first["input_hash"]
    assert run["travel_times_run_id"] != first["travel_times_run_id"]
