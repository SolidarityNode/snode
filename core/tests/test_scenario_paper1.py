"""Scenario changes in the Paper 1 model (Spec 01 R28, R29, KA-5; #78).

Capacity changes (a change of staff changes the staff hours in proportion), new facilities,
network changes and closed edges take effect on the same draws as the baseline; disruption
severities and population changes are recorded only. Demo data only (DP-001, DP-002).
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from solidaritynode_core.model import (
    CapacityChange,
    CapacityChangeMode,
    CapacityInputs,
    Facility,
    FacilityId,
    GroupId,
    ModelResult,
    NetworkDisruption,
    NewFacility,
    PopulationChange,
    Rationing,
    Scenario,
    ScenarioId,
    ScenarioKind,
    ServiceId,
    StudyArea,
    TransportMode,
    UnitId,
)
from solidaritynode_core.scenarios import apply_overlay, open_edges
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from tests.fixtures import packages

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
HC, SD = ServiceId("S-HC"), ServiceId("S-SD")
STAFF_PLUS_ONE = CapacityChange(FacilityId("F1"), HC, "staff", CapacityChangeMode.ABSOLUTE, 1)


def _scenario(*interventions: object, **extra: object) -> Scenario:
    fields: dict[str, object] = {"kind": ScenarioKind.COUNTERFACTUAL, **extra}
    return Scenario(
        id=ScenarioId("s"),
        name="s",
        interventions=tuple(interventions),  # type: ignore[arg-type]
        **fields,  # type: ignore[arg-type]
    )


def _run(area: StudyArea, scenario: Scenario | None, n: int = 40) -> ModelResult:
    return run_paper1_service_gap(area, scenario, {"n_samples": n}, 7, lambda _: None)


def _draws(result: ModelResult, indicator: str, service: str) -> dict[tuple[str, str], object]:
    return {
        (str(s.unit), str(s.group)): np.asarray(s.values)
        for s in result.samples
        if s.indicator == indicator and str(s.service) == service
    }


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


@pytest.fixture(scope="module")
def baseline(area: StudyArea) -> ModelResult:
    return _run(area, None)


def test_ka5_staff_plus_one_changes_the_staff_hours_in_proportion(area: StudyArea) -> None:
    """KA-5: 4 workers × 30 hours = 120 hours a week; "Staff +1" gives 150 (+25 %)."""
    f1 = next(f for f in area.facilities if f.id == "F1")
    ka5 = dataclasses.replace(
        f1, capacity={**f1.capacity, HC: dataclasses.replace(f1.capacity[HC], staff_hours=120.0)}
    )
    ka5_area = dataclasses.replace(
        area, facilities=tuple(ka5 if f.id == "F1" else f for f in area.facilities)
    )
    after = apply_overlay(ka5_area, _scenario(STAFF_PLUS_ONE))
    changed = next(f for f in after.area.facilities if f.id == "F1").capacity[HC]
    assert (changed.staff, changed.staff_hours) == (5.0, 150.0)
    assert [c.detail for c in after.changes] == [
        "S-HC staff 4 -> 5",
        "S-HC staff_hours 120 -> 150",
    ]
    # On the demo: 130 hours for 4 persons, so 32.5 hours each; +1 person gives 162.5.
    demo = apply_overlay(area, _scenario(STAFF_PLUS_ONE))
    assert next(f for f in demo.area.facilities if f.id == "F1").capacity[HC].staff_hours == 162.5


def test_staff_plus_one_lowers_the_home_care_gap_and_keeps_the_draws(
    area: StudyArea, baseline: ModelResult
) -> None:
    """Staff is the bottleneck of home care (R29): more capacity, never a larger gap."""
    result = _run(area, _scenario(STAFF_PLUS_ONE))
    assert result.model_version == "0.12.0"
    # Same seed, same parameter draws as the baseline (R28).
    assert [d.values.tolist() for d in result.input_draws] == [
        d.values.tolist() for d in baseline.input_draws
    ]
    before, after = _draws(baseline, "service_gap", "S-HC"), _draws(result, "service_gap", "S-HC")
    assert all(np.all(after[k] <= before[k] + 1e-9) for k in before)
    assert any(np.any(after[k] < before[k] - 1e-9) for k in before)
    same_before, same_after = (
        _draws(baseline, "service_gap", "S-SD"),
        _draws(result, "service_gap", "S-SD"),
    )
    assert all(np.array_equal(same_after[k], same_before[k]) for k in same_before)
    assert result.diagnostics["scenario_changes"] == [
        "F1: S-HC staff 4 -> 5",
        "F1: S-HC staff_hours 130 -> 162.5",
    ]


def test_staff_plus_one_is_all_hours_per_person_through_capacity(area: StudyArea) -> None:
    """OQ-60 (#313): the trip does not change, nor the demand competing; all is capacity."""
    rows = _run(area, _scenario(STAFF_PLUS_ONE)).tables["change_causes"]
    home_care = [r for r in rows if r["service_id"] == "S-HC"]
    assert any(r["change_median"] > 1e-6 for r in home_care)
    assert all(r["new_facilities"] == [] for r in rows)
    for row in home_care:
        for bound in ("low", "median", "high"):
            assert row[f"trip_{bound}"] == pytest.approx(0.0, abs=1e-9)
            assert row[f"competition_{bound}"] == pytest.approx(0.0, abs=1e-9)
            assert row[f"new_facility_{bound}"] == 0.0
            assert row[f"capacity_{bound}"] == pytest.approx(row[f"change_{bound}"], abs=1e-9)
    desk = [r for r in rows if r["service_id"] == "S-SD"]
    assert all(r["change_median"] == 0.0 for r in desk)


def test_a_change_of_an_input_that_is_not_the_bottleneck_changes_nothing(
    area: StudyArea, baseline: ModelResult
) -> None:
    """Home care is limited by staff only: places do not count (R29, OQ-42)."""
    places = CapacityChange(FacilityId("F1"), HC, "places", CapacityChangeMode.RELATIVE, 50)
    result = _run(area, _scenario(places))
    before, after = _draws(baseline, "service_gap", "S-HC"), _draws(result, "service_gap", "S-HC")
    assert all(np.array_equal(after[k], before[k]) for k in before)


def test_a_new_facility_adds_supply_with_the_chosen_source_levels(
    area: StudyArea, baseline: ModelResult
) -> None:
    desk = NewFacility(
        Facility(
            FacilityId("F-NEW"),
            "New desk",
            "service_desk",
            frozenset({SD}),
            capacity={
                SD: CapacityInputs(
                    places=5,
                    staff=2,
                    staff_hours=60,
                    opening_hours=40,
                    sources={
                        "places": "expert",
                        "staff_hours": "expert",
                        "opening_hours": "regulatory",
                    },
                )
            },
        ),
        node_id="N-A5",
    )
    result = _run(area, _scenario(desk))
    capacity = {(r["facility_id"], r["service_id"]): r for r in result.tables["capacity"]}
    assert capacity[("F-NEW", "S-SD")]["level"] == "expert"
    before = sum(float(np.mean(v)) for v in _draws(baseline, "supply", "S-SD").values())
    after = sum(float(np.mean(v)) for v in _draws(result, "supply", "S-SD").values())
    assert after > before
    assert any("F-NEW" in line for line in result.diagnostics["scenario_changes"])
    # OQ-60 amendment (#317): the desk is a cause of its own, not half "the trip".
    rows = [r for r in result.tables["change_causes"] if r["service_id"] == "S-SD"]
    a5 = next(
        r
        for r in rows
        if (r["unit_id"], r["group_id"], r["car_access_class"]) == ("A5", "ALL", "total")
    )
    assert a5["new_facility_low"] > 0
    assert [f["facility_id"] for f in a5["new_facilities"]] == ["F-NEW"]
    for row in rows:
        for bound in ("low", "median", "high"):
            assert row[f"trip_{bound}"] == pytest.approx(0.0, abs=1e-9)  # no road changed
            assert row["new_facilities"][0][bound] == row[f"new_facility_{bound}"]
    home_care = [r for r in result.tables["change_causes"] if r["service_id"] == "S-HC"]
    assert all(r["new_facility_high"] == 0.0 for r in home_care)


def test_a_new_facility_input_without_a_source_level_is_refused(area: StudyArea) -> None:
    desk = NewFacility(
        Facility(
            FacilityId("F-NEW"),
            "New desk",
            "service_desk",
            frozenset({SD}),
            capacity={SD: CapacityInputs(places=5)},
        ),
        node_id="N-A5",
    )
    with pytest.raises(ValueError, match="places needs a source level"):
        _run(area, _scenario(desk), n=3)


def test_closed_edges_change_the_paper1_travel_times(area: StudyArea) -> None:
    """A closed road is closed for its modes and directions only (ADR 0024)."""
    walk = TransportMode.WALK
    closure = _scenario(
        network_disruption=NetworkDisruption(frozenset({walk}), frozenset({"E02"})),
        rationing=Rationing.UNIFORM,
        kind=ScenarioKind.DISRUPTION,
    )
    overlay = apply_overlay(area, closure)
    e02 = next(e for e in open_edges(overlay) if e.id == "E02")
    assert e02.minutes(walk) is None
    assert e02.minutes(walk, forward=False) is None
    assert e02.minutes(TransportMode.CAR) is not None
    base = _run(area, None, n=3)
    closed = _run(area, closure, n=3)

    def walking(result: ModelResult) -> dict[tuple[str, str], object]:
        return {
            (r["unit_id"], r["service_id"]): r["outward_min"]
            for r in result.tables["nearest_facility"]
            if r["mode"] == "walk"
        }

    assert walking(closed) != walking(base)
    assert closed.diagnostics["closed_edges"] == ["E02"]


def test_population_changes_and_severities_are_recorded_only(
    area: StudyArea, baseline: ModelResult
) -> None:
    change = PopulationChange(UnitId("A1"), GroupId("G-OLD"), CapacityChangeMode.ABSOLUTE, 10)
    scenario = _scenario(change, facility_severities={FacilityId("F1"): 0.5})
    result = _run(area, scenario)
    assert len(result.diagnostics["recorded_only"]) == 2
    before, after = _draws(baseline, "service_gap", "S-HC"), _draws(result, "service_gap", "S-HC")
    assert all(np.array_equal(after[k], before[k]) for k in before)
