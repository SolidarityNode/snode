"""Estimated demand at two levels and the group ≤ all-residents check (Spec 01 R5–R7).

Known answers on the demo (DP-001): the population of unit A1 and the central values of the
demo parameter set (PERT most likely, Beta mean, fixed value), computed by hand.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence

import numpy as np
import pytest

from solidaritynode_core.demand import (
    ALL_RESIDENTS,
    ESTIMATED,
    PopulationDemandEstimator,
    estimate_demand,
)
from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim
from tests.fixtures import demo


def _central(row: dict[str, str]) -> float:
    """A central value of a demo distribution, for hand checks only."""
    family = row["family"]
    if family in ("pert", "triangular"):
        return float(row["most_likely"])
    if family == "beta":
        return float(row["alpha"]) / (float(row["alpha"]) + float(row["beta"]))
    if family == "lognormal":
        return float(row["median"])
    return float(row["value"])


def _demo_inputs() -> tuple[IndexedValues, IndexedValues, IndexedValues]:
    totals = {r["unit_id"]: float(r["population"]) for r in demo.read_csv("total_population.csv")}
    groups_pop = {
        (r["unit_id"], r["group_id"]): float(r["population"])
        for r in demo.read_csv("population.csv")
    }
    units = list(totals)
    groups = [ALL_RESIDENTS, *dict.fromkeys(g for _, g in groups_pop)]
    services = [r["service_id"] for r in demo.read_csv("services.csv")]
    population = IndexedValues(
        [[totals[u] if g == ALL_RESIDENTS else groups_pop[(u, g)] for g in groups] for u in units],
        {Dim.UNIT: units, Dim.GROUP: groups},
        name="population",
    )
    values = demo.read_csv("parameters/values.csv")

    def table(parameter: str) -> IndexedValues:
        cells = {
            (r["group_id"], r["service_id"]): _central(r)
            for r in values
            if r["parameter"] == parameter
        }
        return IndexedValues(
            [[cells[(g, s)] for s in services] for g in groups],
            {Dim.GROUP: groups, Dim.SERVICE: services},
            name=parameter,
        )

    return population, table("demand_rate"), table("intensity")


def _value(values: IndexedValues, **labels: Hashable) -> float:
    return float(values.sel(**labels).to_numpy())


@pytest.mark.parametrize(
    ("group", "service", "expected"),
    [
        # All residents of A1: 1450 people.
        (ALL_RESIDENTS, "S-SD", 1450 * 0.015 * 1),  # 21.75 appointments per week
        (ALL_RESIDENTS, "S-HC", 1450 * 0.006 * 3),  # 26.1 hours per week
        # Groups of A1: 310 older, 95 mobility-limited, 220 low income.
        ("G-OLD", "S-SD", 310 * 0.02 * 1),  # 6.2
        ("G-OLD", "S-HC", 310 * 0.012 * 4),  # 14.88
        ("G-MOB", "S-HC", 95 * 0.02 * 5),  # 9.5
        ("G-LOW", "S-SD", 220 * 0.025 * 1),  # 5.5
    ],
)
def test_demo_known_answers(group: str, service: str, expected: float) -> None:
    result = estimate_demand(*_demo_inputs())
    assert _value(result.demand, unit="A1", group=group, service=service) == pytest.approx(expected)


def test_demo_has_no_group_above_the_total_at_central_values() -> None:
    result = estimate_demand(*_demo_inputs())
    assert result.above_total == ()


def test_demand_is_labelled_estimated_per_week() -> None:
    demand = estimate_demand(*_demo_inputs()).demand
    assert demand.dims == (Dim.UNIT, Dim.GROUP, Dim.SERVICE)
    assert demand.attrs["label"] == ESTIMATED
    assert demand.attrs["period"] == "P1W"
    assert demand.name == "estimated_demand"


# --- R7: a group above the total is reported, not clipped --------------------------------------


def _small(
    total: float, group: float, rate_all: float, rate_group: float, k: Sequence[float] | float = 1.0
) -> tuple[IndexedValues, IndexedValues, IndexedValues]:
    population = IndexedValues(
        [[total, group]], {Dim.UNIT: ["U"], Dim.GROUP: [ALL_RESIDENTS, "G"]}, name="p"
    )
    rate = IndexedValues(
        [[rate_all], [rate_group]], {Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]}, name="r"
    )
    k_array = np.asarray(k, dtype=float)
    if k_array.ndim == 0:
        intensity = IndexedValues(
            [[1.0], [float(k_array)]],
            {Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
            name="k",
        )
    else:
        intensity = IndexedValues(
            np.stack([np.ones_like(k_array), k_array])[:, np.newaxis, :],
            {
                Dim.GROUP: [ALL_RESIDENTS, "G"],
                Dim.SERVICE: ["S"],
                Dim.SAMPLE: list(range(len(k_array))),
            },
            name="k",
        )
    return population, rate, intensity


def test_group_above_total_is_reported_not_clipped() -> None:
    # 1000 residents at 1 %: 10; 200 group members at 8 %: 16 > 10.
    result = estimate_demand(*_small(1000, 200, 0.01, 0.08))
    assert len(result.above_total) == 1
    report = result.above_total[0]
    assert (report.unit, report.group, report.service, report.draws) == ("U", "G", "S", 1)
    assert report.largest_excess == pytest.approx(6.0)
    assert _value(result.demand, unit="U", group="G", service="S") == pytest.approx(16.0)


def test_group_check_runs_on_every_draw() -> None:
    # Group intensity 0.5, 1.0, 2.0 against all residents' 10: group demand 4, 8, 16.
    result = estimate_demand(*_small(1000, 200, 0.01, 0.04, k=[0.5, 1.0, 2.0]))
    assert result.demand.dims[-1] is Dim.SAMPLE
    np.testing.assert_allclose(
        result.demand.sel(unit="U", group="G", service="S").to_numpy(), [4.0, 8.0, 16.0]
    )
    (report,) = result.above_total
    assert report.draws == 1
    assert report.largest_excess == pytest.approx(6.0)


def test_area_specific_rate_and_people_making_requests() -> None:
    population, _, _ = _small(1000, 200, 0.01, 0.04)
    area_rate = IndexedValues(
        [[[0.01], [0.04]]],
        {Dim.UNIT: ["U"], Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
        name="r",
    )
    people = PopulationDemandEstimator().people_making_requests(population, area_rate)
    assert _value(people, unit="U", group="G", service="S") == pytest.approx(8.0)
    assert people.attrs["unit"] == "persons"
    other_units = IndexedValues(
        [[[0.01], [0.04]]],
        {Dim.UNIT: ["V"], Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
        name="r",
    )
    with pytest.raises(ValueError, match="differ in their unit or group labels"):
        PopulationDemandEstimator().people_making_requests(population, other_units)


def test_inputs_are_checked() -> None:
    _, rate, intensity = _small(1000, 200, 0.01, 0.04)
    with pytest.raises(ValueError, match=r"in \[0, 1\]"):
        estimate_demand(*_small(1000, 200, 0.01, 1.5))
    with pytest.raises(ValueError, match="must not be negative"):
        estimate_demand(*_small(-1, 200, 0.01, 0.04))
    only_group = IndexedValues([[200.0]], {Dim.UNIT: ["U"], Dim.GROUP: ["G"]}, name="p")
    with pytest.raises(ValueError, match="all-residents group"):
        estimate_demand(only_group, rate, intensity)
