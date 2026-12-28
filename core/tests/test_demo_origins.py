"""Several origins per spatial unit on the demo (OQ-51, R13a; DP-001, #193).

``scripts/origins_known_answers.py`` computes by hand (standard library, independent of
``core``) the demand, supply and gap of every origin of the demo at the central values of the
parameter set, and each unit's gap as the sum over its origins. This test runs the same chain
with the ``core`` functions (travel times, class weights, demand, capacity, 2SFCA, gap with
``unit_of``) and requires the same table. Unit A5 has a central village (80 %) and a hamlet
(20 %) that reaches no desk on foot: its residents without a car are all unmet, so the unit's gap
is larger than with one point for the whole unit (the OQ-51 decision example).
"""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import xarray as xr

from solidaritynode_core.accessibility import (
    ServiceTravel,
    T0Key,
    TravelDirection,
    WhoTravels,
    access_weights,
    directed_graph,
    travel_times,
)
from solidaritynode_core.capacity import (
    CapacityComponent,
    FacilityServiceInputs,
    SourceLevel,
    TwoStepAllocator,
    capacity_from_inputs,
    split_by_car_access,
)
from solidaritynode_core.demand import estimate_demand
from solidaritynode_core.model import (
    IndexedValues,
    NetworkEdge,
    TransportMode,
    parse_opening_hours,
)
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.model.opening_hours import WEEKDAYS
from solidaritynode_core.service_gap import service_gap
from solidaritynode_core.uncertainty import ParameterSetSampler
from tests.fixtures import demo

ROOT = Path(__file__).resolve().parents[2]
TABLE = Path(__file__).parent / "fixtures" / "origins_known_answers.csv"
ALL = "ALL"
MODES = (TransportMode.WALK, TransportMode.CAR)
SOURCE = {
    CapacityComponent.PLACES: "places_source",
    CapacityComponent.STAFF_HOURS: "staff_source",
    CapacityComponent.OPENING_HOURS: "hours_source",
}


def _central(row: dict[str, str]) -> dict[str, str]:
    family = row["family"]
    if family in ("pert", "triangular"):
        value = float(row["most_likely"])
    elif family == "beta":
        value = float(row["alpha"]) / (float(row["alpha"]) + float(row["beta"]))
    elif family == "lognormal":
        value = float(row["median"])
    else:
        value = float(row["value"])
    return {**row, "family": "fixed", "value": repr(value)}


def _edges() -> list[NetworkEdge]:
    by_id: dict[str, dict[str, dict[str, str]]] = {}
    for e in demo.read_csv("network_edges.csv"):
        by_id.setdefault(e["edge_id"], {})[e["mode"]] = e
    out = []
    for eid, per_mode in sorted(by_id.items()):
        first = next(iter(per_mode.values()))
        there = {
            TransportMode(m): float(e["travel_time_min"])
            for m, e in per_mode.items()
            if e["travel_time_min"]
        }
        back = {
            TransportMode(m): float(e["travel_time_tf_min"]) if e["travel_time_tf_min"] else None
            for m, e in per_mode.items()
        }
        out.append(
            NetworkEdge(
                eid,
                first["from_node_id"],
                first["to_node_id"],
                there,
                False,
                back,
                slope_pct=float(first["slope_pct"]),
            )
        )
    return out


@pytest.fixture(scope="module")
def chain() -> dict[str, xr.DataArray]:
    draws = ParameterSetSampler.from_csv(
        [_central(r) for r in demo.read_csv("parameters/values.csv")]
    ).sample(1, 1)
    config = {r["service_id"]: r for r in demo.read_csv("parameters/services.csv")}
    services = sorted(config)
    groups = sorted(r["group_id"] for r in demo.read_csv("groups.csv"))
    lenses = [ALL, *groups]
    units = {str(u["unit_id"]): u for u in demo.read_layer("spatial_units")}
    core = sorted(u for u, p in units.items() if p["role"] == "core")
    origins = sorted(demo.read_layer("origins"), key=lambda o: (o["unit_id"], o["origin_id"]))
    points = [str(o["origin_id"]) for o in origins]
    unit_of = {str(o["origin_id"]): str(o["unit_id"]) for o in origins}
    share = {str(o["origin_id"]): float(o["population_share"]) for o in origins}
    nodes = {str(o["origin_id"]): str(o["node_id"]) for o in origins}
    facility_nodes = {
        str(f["facility_id"]): str(f["node_id"]) for f in demo.read_layer("facilities")
    }
    facilities = sorted(facility_nodes)

    edges = _edges()

    def times(direction: TravelDirection) -> IndexedValues:
        values = np.full((len(points), len(facilities), len(MODES)), np.inf)
        for k, mode in enumerate(MODES):
            graph = directed_graph(edges, mode)
            found = travel_times(graph, nodes, facility_nodes, direction)
            if mode is TransportMode.WALK:  # the mean of both ways (R13, OQ-36)
                other: TravelDirection = (
                    "from_facility" if direction == "to_facility" else "to_facility"
                )
                back = travel_times(graph, nodes, facility_nodes, other)
                found = {pair: (minutes + back[pair]) / 2 for pair, minutes in found.items()}
            for (p, f), minutes in found.items():
                values[points.index(p), facilities.index(f), k] = minutes
        return IndexedValues(
            values,
            {Dim.UNIT: points, Dim.FACILITY: facilities, Dim.MODE: [m.value for m in MODES]},
            name="travel_time",
        )

    parts = []
    for who, direction in (
        (WhoTravels.RESIDENTS, "to_facility"),
        (WhoTravels.STAFF, "from_facility"),
    ):
        mine = [s for s in services if config[s]["who_travels"] == who.value]
        parts.append(
            access_weights(
                times(direction),  # type: ignore[arg-type]
                groups=lenses,
                services={
                    s: ServiceTravel(who, float(config[s]["visit_length_min"])) for s in mine
                },
                t0={
                    T0Key(m, g, s): draws.resolve("t0", mode=m.value, group=g, service=s)
                    for g in lenses
                    for s in mine
                    for m in MODES
                    if who is WhoTravels.RESIDENTS
                },
                t0_staff={
                    T0Key(m, None, s): draws.resolve("t0_staff", mode=m.value, service=s)
                    for s in mine
                    for m in MODES
                    if who is WhoTravels.STAFF
                },
            ).to_dataarray()
        )
    weights = IndexedValues.from_dataarray(
        xr.concat(parts, dim=Dim.SERVICE.value).sel({Dim.SERVICE.value: services})
    )

    total = {r["unit_id"]: float(r["population"]) for r in demo.read_csv("total_population.csv")}
    by_group = {
        (r["unit_id"], r["group_id"]): float(r["population"])
        for r in demo.read_csv("population.csv")
    }
    pop = np.zeros((len(points), len(lenses)))
    rate = np.zeros((len(points), len(lenses), len(services), 1))
    car = np.zeros((len(points), len(lenses), 1))
    for i, p in enumerate(points):
        u = unit_of[p]
        where = {"unit": u, "municipality": str(units[u]["municipality_id"])}
        for j, g in enumerate(lenses):
            if g != ALL and u not in core:
                continue  # buffer units: no group results; only all residents compete (R1)
            pop[i, j] = share[p] * (total[u] if g == ALL else by_group[(u, g)])
            car[i, j] = draws.resolve("car_access_share", group=g, **where)
            for k, s in enumerate(services):
                rate[i, j, k] = draws.resolve("demand_rate", group=g, service=s, **where)
    intensity = np.array(
        [[draws.resolve("intensity", group=g, service=s) for s in services] for g in lenses]
    )
    estimate = estimate_demand(
        IndexedValues(pop, {Dim.UNIT: points, Dim.GROUP: lenses}, name="population"),
        IndexedValues(
            rate,
            {Dim.UNIT: points, Dim.GROUP: lenses, Dim.SERVICE: services, Dim.SAMPLE: [0]},
            name="rate",
        ),
        IndexedValues(
            intensity, {Dim.GROUP: lenses, Dim.SERVICE: services, Dim.SAMPLE: [0]}, name="k"
        ),
    )
    by_class = split_by_car_access(
        estimate.demand,
        IndexedValues(car, {Dim.UNIT: points, Dim.GROUP: lenses, Dim.SAMPLE: [0]}, name="a"),
    )

    rows = []
    for r in demo.read_csv("facility_services.csv"):
        pattern = parse_opening_hours(r["opening_hours"])
        values = {
            CapacityComponent.PLACES: float(r["places"]),
            CapacityComponent.STAFF_HOURS: float(r["staff_hours_week"]),
            CapacityComponent.OPENING_HOURS: sum(pattern.minutes_open(d) for d in WEEKDAYS) / 60,
        }
        declared = r["declared_max_week"].strip()
        rows.append(
            FacilityServiceInputs(
                r["facility_id"],
                r["service_id"],
                values,
                {c: SourceLevel(r[SOURCE[c]]) for c in values},
                float(declared) if declared else None,
                SourceLevel(r["declared_source"]) if declared else None,
            )
        )
    components = {
        s: [c for c in CapacityComponent if config[s][f"uses_{c.value}"] == "true"]
        for s in services
    }
    capacity = capacity_from_inputs(
        rows,
        components=components,
        productivity={
            (s, c): draws.resolve("productivity", service=s, component=c.value)
            for s in services
            for c in components[s]
        },
        availability={
            (str(r.facility), str(r.service)): draws.resolve(
                "availability", facility=str(r.facility), service=str(r.service)
            )
            for r in rows
        },
    )
    functional = capacity.functional.to_dataarray().reindex(
        {Dim.FACILITY.value: facilities, Dim.SERVICE.value: services}, fill_value=0.0
    )
    allocation = TwoStepAllocator().allocate(
        IndexedValues.from_dataarray(functional), by_class, weights
    )
    gap = service_gap(by_class, allocation.supply, unit_of=unit_of, core_units=core)
    d = by_class.to_dataarray()
    s = allocation.supply.to_dataarray()
    return {
        "demand": d.sum(Dim.CAR_ACCESS_CLASS.value).isel({Dim.SAMPLE.value: 0}),
        "supply": s.sum(Dim.CAR_ACCESS_CLASS.value).isel({Dim.SAMPLE.value: 0}),
        "gap": (d - s).clip(min=0).sum(Dim.CAR_ACCESS_CLASS.value).isel({Dim.SAMPLE.value: 0}),
        "unit_gap": gap.gap.to_dataarray().isel({Dim.SAMPLE.value: 0}),
    }


def _table() -> list[dict[str, str]]:
    with TABLE.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_known_answer_table_is_current() -> None:
    check = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "origins_known_answers.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stdout


def test_demo_origins_cover_every_unit_with_shares_summing_to_one() -> None:
    """OQ-51 decision 6: a package with origins lists every unit; shares of a unit sum to 1."""
    origins = demo.read_layer("origins")
    units = {str(u["unit_id"]) for u in demo.read_layer("spatial_units")}
    assert {str(o["unit_id"]) for o in origins} == units
    for unit in units:
        assert sum(float(o["population_share"]) for o in origins if o["unit_id"] == unit) == 1
    areas = {str(a["area_id"]) for a in demo.read_layer("residential_areas")}
    assert areas == {str(o["origin_id"]) for o in origins}  # one residential part per origin


def test_per_origin_values_match_the_hand_computed_table(chain: dict[str, xr.DataArray]) -> None:
    unit, group, service = Dim.UNIT.value, Dim.GROUP.value, Dim.SERVICE.value
    for r in _table():
        cell = {group: r["group_id"], service: r["service_id"]}
        if r["origin_id"]:
            at = {**cell, unit: r["origin_id"]}
            for name in ("demand", "supply", "gap"):
                assert float(chain[name].sel(at)) == pytest.approx(float(r[name]), abs=1e-6), r
        else:
            got = float(chain["unit_gap"].sel({**cell, unit: r["unit_id"]}))
            assert got == pytest.approx(float(r["gap"]), abs=1e-6), r


def test_the_hamlet_makes_the_unit_gap_larger_than_one_point_would() -> None:
    """A5: the hamlet's residents without a car reach no desk on foot (32.4 min > T0 30 min)."""
    rows = {(r["unit_id"], r["origin_id"], r["group_id"], r["service_id"]): r for r in _table()}
    hamlet = rows["A5", "A5-2", "ALL", "S-SD"]
    no_car = float(hamlet["demand"]) * (1 - 0.7)  # all residents' car-access share 0.7
    assert float(hamlet["gap"]) == pytest.approx(no_car)  # all of them unmet
    unit = rows["A5", "", "ALL", "S-SD"]
    assert float(unit["gap"]) > float(unit["gap_one_point"])
