"""Local overrides of the parameter set (ADR 0021 "Local overrides in an installation"; #120).

Override sets are immutable and versioned; invalid rows are refused with messages naming them;
the effective set, its version and its hash follow ADR 0021 (a source-only edit keeps the hash,
so the run is reused); after a package change, overrides whose package row changed or whose key
no longer resolves are reported. Demo package 1.1.0 revises the walking T₀ of older people
(most likely 20 → 22 min) for this purpose (DP-002).
"""

from __future__ import annotations

from typing import Any

import pytest

from solidaritynode_backend.orm import ParameterOverrideRow, ParameterOverrideSet
from solidaritynode_backend.services.parameter_overrides import normalise, override_rows
from tests.conftest import import_version

T0_OLD = {
    "parameter": "t0",
    "group_id": "G-OLD",
    "mode": "walk",
    "family": "pert",
    "low": 15,
    "most_likely": 20,
    "high": 25,
    "source": "Local walking survey",
}


def _override(row: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"kind": "values", "row": {**row, **extra}}


def _save(client, *overrides: dict[str, Any], note: str = "") -> Any:  # type: ignore[no-untyped-def]
    return client.post(
        "/parameter-set/overrides", json={"overrides": list(overrides), "note": note}
    )


def _row(state: dict[str, Any], parameter: str, **key: str) -> dict[str, Any]:
    return next(r for r in state["values"] if r["parameter"] == parameter and r["key"] == key)


def test_the_screen_shows_the_package_set_with_medians_and_intervals(
    as_admin,
    as_viewer,
    worker,  # type: ignore[no-untyped-def]
) -> None:
    import_version(as_admin, "1.0.0")
    state = as_viewer.get("/parameter-set").json()
    assert state["version"] == "demo-study-area-a 1.0.0+local.0"
    assert state["override_set"] == 0
    assert state["can_edit"] is False
    t0 = _row(state, "t0", group_id="G-OLD", mode="walk")
    assert t0["overridden"] is False
    assert t0["low"] < t0["median"] < t0["high"]  # PERT 15, 20, 30
    assert as_viewer.post("/parameter-set/overrides", json={"overrides": []}).status_code == 403
    info = {p["code"]: p for p in state["parameters"]}
    assert info["car_access_share"]["share"] is True
    assert "lognormal" not in info["car_access_share"]["families"]
    assert "lognormal" in info["t0"]["families"]


def test_the_api_lists_the_key_columns_of_each_parameter(as_admin, as_viewer, worker) -> None:  # type: ignore[no-untyped-def]
    """The table "Parameters and their keys" of ADR 0021 (#304)."""
    import_version(as_admin, "1.0.0")
    info = {p["code"]: p for p in as_viewer.get("/parameter-set").json()["parameters"]}
    keys = {code: (p["required"], p["optional"]) for code, p in info.items()}
    assert keys["t0"] == (["mode"], ["group_id", "service_id"])
    assert keys["t0_staff"] == (["service_id", "mode"], [])
    assert keys["demand_rate"] == (["group_id", "service_id"], ["area_id"])
    assert keys["availability"] == ([], ["facility_id", "service_id"])
    assert keys["traffic_factor"] == ([], ["zone_type"])
    assert keys["expert_widening"] == ([], [])


T0_DESK = {**T0_OLD, "group_id": "", "service_id": "S-SD", "most_likely": 25, "high": 35}
DESK = {
    "service_id": "S-SD",
    "who_travels": "residents",
    "visit_length_min": 45,
    "uses_places": False,
    "uses_staff_hours": True,
    "uses_opening_hours": True,
}


def test_a_more_specific_row_is_added_next_to_the_general_one(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])
    before = as_analyst.post("/runs", json={"scenario_id": baseline["id"], "seed": 7}).json()
    assert _save(as_analyst, _override(T0_DESK)).status_code == 201
    state = as_analyst.get("/parameter-set").json()
    added = _row(state, "t0", service_id="S-SD", mode="walk")
    assert added["overridden"] is True
    assert added["package"] is None
    assert _row(state, "t0", mode="walk")["overridden"] is False  # the general row stays
    run = as_analyst.post("/runs", json={"scenario_id": baseline["id"], "seed": 7}).json()
    assert run["id"] != before["id"]
    worker.run_until_idle()
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    assert done["parameter_set_version"] == "demo-study-area-a 1.0.0+local.1"


def test_a_service_configuration_is_changed_and_checked(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    desk = {"kind": "services", "row": DESK}
    assert _save(as_analyst, desk).status_code == 201
    state = as_analyst.get("/parameter-set").json()
    row = next(s for s in state["services"] if s["service_id"] == "S-SD")
    assert row["overridden"] is True
    assert (row["effective"]["visit_length_min"], row["package"]["visit_length_min"]) == (
        "45",
        "30",
    )

    def problems(*overrides: dict[str, Any]) -> list[str]:
        answer = as_analyst.post("/parameter-set/validate", json={"overrides": list(overrides)})
        return answer.json()["problems"]

    staff = {"kind": "services", "row": {**DESK, "who_travels": "staff"}}
    limits = [
        _override(T0_DESK, parameter="t0_staff", mode=mode, most_likely=20)
        for mode in ("walk", "car")
    ]
    # Staff travel needs both time limits of the staff's trip, saved together with it.
    assert problems(staff, limits[1])[0].startswith(
        "override row 1: staff travel needs a t0_staff row for S-SD and mode walk "
    )
    assert problems(limits[0], desk) == [
        "override row 2: t0_staff rows only for staff-travel services, but S-SD has one"
    ]
    assert problems(staff, *limits) == []
    places = {"kind": "services", "row": {**DESK, "uses_places": True}}
    assert problems(places) == ["override row 1: S-SD uses places, but no productivity row has it"]
    productivity = _override(
        {
            "parameter": "productivity",
            "service_id": "S-SD",
            "component": "places",
            "family": "fixed",
            "value": 5,
            "source": "Desk diary",
        }
    )
    assert problems(places, productivity) == []


def test_override_sets_are_immutable_versions(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    first = _save(as_analyst, _override(T0_OLD), note="survey")
    assert first.status_code == 201, first.text
    assert (first.json()["override_set"], first.json()["version"]) == (
        1,
        "demo-study-area-a 1.0.0+local.1",
    )
    state = as_analyst.get("/parameter-set").json()
    t0 = _row(state, "t0", group_id="G-OLD", mode="walk")
    assert t0["overridden"] is True
    assert (t0["effective"]["most_likely"], t0["package"]["most_likely"]) == ("20", "20")
    assert (t0["effective"]["high"], t0["package"]["high"]) == ("25", "30")
    assert t0["effective"]["unit"] == "minutes"  # filled from the schema
    second = _save(as_analyst, _override(T0_OLD, high=28))
    assert second.json()["override_set"] == 2
    sets = as_analyst.get("/parameter-set").json()["sets"]
    assert [(s["version"], s["rows"], s["note"]) for s in sets] == [(2, 1, ""), (1, 1, "survey")]
    assert sets[1]["created_by"] == "analyst"


def test_invalid_rows_are_refused_with_their_row(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    cases = [
        (_override(T0_OLD, low=26), "override row 1: needs low <= most_likely <= high"),
        (_override(T0_OLD, group_id="G-NONE"), "override row 1: a key column names an id"),
        (_override(T0_OLD, source=""), "override row 1: source is required"),
        (
            _override(
                {
                    "parameter": "car_access_share",
                    "group_id": "G-OLD",
                    "family": "lognormal",
                    "median": 0.5,
                    "gsd": 1.2,
                    "source": "x",
                }
            ),
            "override row 1: family lognormal is not allowed for car_access_share",
        ),
    ]
    for override, problem in cases:
        problems = as_analyst.post(
            "/parameter-set/validate", json={"overrides": [override]}
        ).json()["problems"]
        assert any(p.startswith(problem) for p in problems), (problem, problems)
        assert _save(as_analyst, override).status_code == 422
    duplicate = as_analyst.post(
        "/parameter-set/validate", json={"overrides": [_override(T0_OLD), _override(T0_OLD)]}
    ).json()["problems"]
    assert duplicate == ["override row 2: the same key as override row 1"]
    assert as_analyst.get("/parameter-set").json()["override_set"] == 0


def test_runs_use_the_effective_set_and_a_source_edit_reuses_the_run(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])
    _save(as_analyst, _override(T0_OLD))
    run = as_analyst.post("/runs", json={"scenario_id": baseline["id"], "seed": 7}).json()
    assert run["reused"] is False
    worker.run_until_idle()
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    assert done["parameter_set_version"] == "demo-study-area-a 1.0.0+local.1"
    _save(as_analyst, _override(T0_OLD, source="Local walking survey, corrected name"))
    assert as_analyst.get("/parameter-set").json()["version"].endswith("+local.2")
    again = as_analyst.post("/runs", json={"scenario_id": baseline["id"], "seed": 7}).json()
    assert again["reused"] is True
    assert again["id"] == run["id"]
    _save(as_analyst, _override(T0_OLD, high=28))
    changed = as_analyst.post("/runs", json={"scenario_id": baseline["id"], "seed": 7}).json()
    assert changed["reused"] is False


def test_a_package_change_reports_changed_and_unresolved_overrides(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    import_version(as_admin, "1.0.0")
    v1 = as_admin.get("/data-versions/active").json()["id"]
    import_version(as_admin, "1.1.0")
    assert as_admin.get("/data-versions/active").json()["version"] == "1.1.0"
    f4 = _override(
        {
            "parameter": "availability",
            "facility_id": "F4",
            "service_id": "S-SD",
            "family": "fixed",
            "value": 0.9,
            "source": "F4 records",
        }
    )
    # In 1.1.0 the T₀ row of older people is 15, 22, 30: the override replaces that row.
    assert _save(as_analyst, _override(T0_OLD), f4).status_code == 201
    assert as_analyst.get("/parameter-set").json()["reconcile"] == []
    assert as_admin.post(f"/data-versions/{v1}/activate").status_code == 200
    worker.run_until_idle()
    state = as_analyst.get("/parameter-set").json()
    assert state["version"] == "demo-study-area-a 1.0.0+local.1"  # the overrides are kept
    found = {(r["row_no"], r["status"]) for r in state["reconcile"]}
    assert found == {(1, "changed"), (2, "unresolved")}  # 22 -> 20; F4 is not in 1.0.0
    changed = next(r for r in state["reconcile"] if r["status"] == "changed")
    assert changed["package_row"]["most_likely"] == "20"
    # An unresolved override does not apply; the other one does.
    assert _row(state, "t0", group_id="G-OLD", mode="walk")["overridden"] is True
    assert not any(r["key"].get("facility_id") == "F4" for r in state["values"])


def test_changes_the_data_no_longer_have_are_removed_one_at_a_time(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    """ADR 0021: an override whose key no longer resolves is kept, reported and does not apply,
    so it never blocks another change; a new row naming an unknown id is still refused."""
    import_version(as_admin, "1.0.0")
    v1 = as_admin.get("/data-versions/active").json()["id"]
    import_version(as_admin, "1.1.0")
    v11 = as_admin.get("/data-versions/active").json()["id"]
    f4 = {
        "parameter": "availability",
        "facility_id": "F4",
        "family": "fixed",
        "value": 0.9,
        "source": "F4 records",
    }
    every, desk = _override(f4), _override(f4, service_id="S-SD")
    old = _override(T0_OLD)
    assert _save(as_analyst, every, desk, old).status_code == 201
    assert as_admin.post(f"/data-versions/{v1}/activate").status_code == 200

    def statuses() -> list[str]:
        return [r["status"] for r in as_analyst.get("/parameter-set").json()["reconcile"]]

    assert statuses() == ["unresolved", "unresolved", "changed"]
    # As the page sends them: the rows of the newest set, without the one that is removed.
    kept = as_analyst.get("/parameter-set").json()["overrides"]
    for body in (kept, kept[:2], kept[1:2]):  # keep all; undo another row; remove one of the two
        saved = as_analyst.post("/parameter-set/overrides", json={"overrides": body})
        assert saved.status_code == 201, saved.text
    assert statuses() == ["unresolved"]
    # Changing such a row, or adding another one, names an id the data do not have.
    for wrong in (_override(f4, service_id="S-SD", value=0.8), _override(f4, service_id="S-HC")):
        refused = _save(as_analyst, wrong)
        assert refused.status_code == 422
        assert refused.json()["detail"]["problems"] == [
            "override row 1: a key column names an id not in data 1.0.0"
        ]
    # Kept until the facility is back in the data, the change applies again.
    assert as_admin.post(f"/data-versions/{v11}/activate").status_code == 200
    state = as_analyst.get("/parameter-set").json()
    assert _row(state, "availability", facility_id="F4", service_id="S-SD")["overridden"] is True
    assert state["reconcile"] == []


def test_a_kept_change_remembers_the_package_row_it_replaced(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, db
) -> None:
    """A row that does not resolve keeps its recorded hash when the set is saved again."""
    import_version(as_admin, "1.0.0")
    gone = ParameterOverrideSet(package_id="demo-study-area-a", version=1, note="")
    db.add(gone)
    db.flush()
    row = normalise("values", {**T0_OLD, "group_id": "G-GONE"})
    db.add(
        ParameterOverrideRow(
            set_id=gone.id,
            row_no=1,
            kind="values",
            properties=row,
            replaces_sha256="a" * 64,
            from_operation_data=False,
        )
    )
    db.commit()
    assert _save(as_analyst, {"kind": "values", "row": row}, _override(T0_OLD)).status_code == 201
    rows = override_rows(db, "demo-study-area-a", 2)
    assert rows[0].replaces_sha256 == "a" * 64
    assert rows[1].replaces_sha256 not in (None, "a" * 64)


@pytest.mark.parametrize("bad", ["NaN", "inf", "1e999", "1,200", "1_200", "many"])
def test_a_value_that_is_not_a_finite_number_is_refused(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, bad: str
) -> None:
    import_version(as_admin, "1.0.0")
    counted = {
        "parameter": "demand_rate",
        "group_id": "G-OLD",
        "service_id": "S-SD",
        "area_id": "M-A",
        "family": "beta",
        "alpha": bad,
        "beta": "28800",
        "source": "Municipal register",
    }
    measured = {**T0_OLD, "family": "lognormal", "low": "", "most_likely": "", "high": ""}
    problem = (
        f"override row 1: '{bad}' is not a number (write digits only, with a point for decimals)"
    )
    for override in (
        _override(counted),
        _override(measured, median="20", gsd=bad),
        _override(T0_OLD, high=bad),
        _override(T0_OLD, family="fixed", low="", most_likely="", high="", value=bad),
    ):
        refused = _save(as_analyst, override)
        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["problems"] == [problem]
        described = as_analyst.post("/parameter-set/describe", json={"row": override["row"]})
        assert described.status_code == 422
    assert (
        _save(as_analyst, {"kind": "services", "row": {**DESK, "visit_length_min": bad}})
        .json()["detail"]["problems"][0]
        .startswith("override row 1: visit_length_min must be a number")
    )
    assert as_analyst.get("/parameter-set").json()["override_set"] == 0


def test_describe_says_a_row_in_numbers(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    out = as_analyst.post("/parameter-set/describe", json={"row": T0_OLD}).json()
    assert 16 < out["low"] < out["median"] < out["high"] < 24
    assert (
        out["median"]
        == as_analyst.post("/parameter-set/describe", json={"row": T0_OLD}).json()["median"]
    )
    bad = as_analyst.post("/parameter-set/describe", json={"row": {**T0_OLD, "low": 30}})
    assert bad.status_code == 422


def test_an_expert_row_is_described_as_it_is_drawn(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """OQ-45 point 4: the general availability 0.8 / 0.9 / 0.95 is an expert's range."""
    import_version(as_admin, "1.0.0")
    state = as_analyst.get("/parameter-set").json()
    row = next(r for r in state["values"] if r["parameter"] == "availability" and not r["key"])
    assert row["effective"]["low"] == "0.8"  # stored as the expert said
    # Described as drawn, widened by 2.4 (0.66 / 0.9 / 1.0): the 90 % range now starts below
    # the expert's own low value, while the expert's range alone would start at about 0.83.
    assert row["low"] < 0.8
    assert row["high"] > 0.95


def test_an_expert_row_says_its_widening(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    rows = as_analyst.get("/parameter-set").json()["values"]
    general = next(r for r in rows if r["parameter"] == "availability" and not r["key"])
    own = next(r for r in rows if r["parameter"] == "availability" and r["key"])
    assert general["widened_by"] == 2.4  # an expert's range
    assert own["widened_by"] is None  # F2's row is from the facility's data
