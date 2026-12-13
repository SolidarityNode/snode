"""Run the Paper 1 chain on the synthetic demo, for tests only (Spec 01 R6–R23; DP-001).

``T₀`` by level and class weights (#66), demand ``Pop × r × k`` (#67), capacity by the
bottleneck rule × availability (#68), 2SFCA and the gap per class (#69), joint draws from the
demo parameter set (#70). Travel times are the baseline hand-check table of the demo (every
unit to every facility, both modes). Values are placeholders, never research parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from solidaritynode_core.accessibility import ServiceTravel, T0Key, WhoTravels, access_weights
from solidaritynode_core.capacity import (
    CapacityComponent,
    FacilityServiceInputs,
    SourceLevel,
    TwoStepAllocator,
    capacity_from_inputs,
    split_by_car_access,
)
from solidaritynode_core.demand import estimate_demand
from solidaritynode_core.model import IndexedValues, TransportMode, parse_opening_hours
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.model.opening_hours import WEEKDAYS
from solidaritynode_core.service_gap import ServiceGap, service_gap
from solidaritynode_core.uncertainty import ParameterDraws, ParameterSetSampler
from tests.fixtures import demo

ALL = "ALL"
GROUPS = ("G-OLD", "G-MOB", "G-LOW")
MODES = (TransportMode.WALK, TransportMode.CAR)
_SOURCE = {
    CapacityComponent.PLACES: "places_source",
    CapacityComponent.STAFF_HOURS: "staff_source",
    CapacityComponent.OPENING_HOURS: "hours_source",
}


@dataclass(frozen=True)
class DemoChain:
    """Outputs of one chain run on the demo."""

    draws: ParameterDraws
    gap: ServiceGap
    core_units: tuple[str, ...]


def _municipality(unit: str) -> str:
    return "M-A" if unit.startswith("A") else "M-B"


def run_demo_chain(n_samples: int, seed: int) -> DemoChain:
    """Run the chain on the demo with ``n_samples`` joint draws from ``seed``."""
    draws = ParameterSetSampler.from_csv(demo.read_csv("parameters/values.csv")).sample(
        n_samples, seed
    )
    services_cfg = {r["service_id"]: r for r in demo.read_csv("parameters/services.csv")}
    services = list(services_cfg)
    lenses = [ALL, *GROUPS]
    samples = list(range(n_samples))

    rows = [
        r
        for r in demo.read_csv("hand_check_travel_times.csv")
        if r["scenario_id"] == "baseline" and r["direction"] == "to_facility"
    ]
    units = sorted({r["unit_id"] for r in rows})
    facilities = sorted({r["facility_id"] for r in rows})
    core = tuple(u for u in units if _municipality(u) == "M-A")
    times = np.full((len(units), len(facilities), len(MODES)), np.inf)
    for r in rows:
        mode = [m.value for m in MODES].index(r["mode"])
        times[units.index(r["unit_id"]), facilities.index(r["facility_id"]), mode] = float(
            r["travel_time_min"]
        )
    travel_times = IndexedValues(
        times,
        {Dim.UNIT: units, Dim.FACILITY: facilities, Dim.MODE: [m.value for m in MODES]},
        name="travel_time",
    )

    travel = {
        s: ServiceTravel(WhoTravels(c["who_travels"]), float(c["visit_length_min"]))
        for s, c in services_cfg.items()
    }
    t0 = {
        T0Key(m, g, s): draws.resolve("t0", mode=m.value, group=g, service=s)
        for g in lenses
        for s in services
        for m in MODES
    }
    t0_staff = {
        T0Key(m, None, s): draws.resolve("t0_staff", mode=m.value, service=s)
        for s, c in services_cfg.items()
        if c["who_travels"] == "staff"
        for m in MODES
    }
    weights = access_weights(travel_times, groups=lenses, services=travel, t0=t0, t0_staff=t0_staff)

    total = {r["unit_id"]: float(r["population"]) for r in demo.read_csv("total_population.csv")}
    by_group = {
        (r["unit_id"], r["group_id"]): float(r["population"])
        for r in demo.read_csv("population.csv")
    }
    population = IndexedValues(
        np.array([[total[u] if g == ALL else by_group[(u, g)] for g in lenses] for u in units]),
        {Dim.UNIT: units, Dim.GROUP: lenses},
        name="population",
    )
    rate = IndexedValues(
        np.array(
            [[draws.resolve("demand_rate", group=g, service=s) for s in services] for g in lenses]
        ),
        {Dim.GROUP: lenses, Dim.SERVICE: services, Dim.SAMPLE: samples},
        name="demand_rate",
    )
    intensity = IndexedValues(
        np.array(
            [[draws.resolve("intensity", group=g, service=s) for s in services] for g in lenses]
        ),
        {Dim.GROUP: lenses, Dim.SERVICE: services, Dim.SAMPLE: samples},
        name="intensity",
    )
    demand = estimate_demand(population, rate, intensity).demand

    # Car-access share per unit and lens. A group without a row in a buffer unit (older people
    # have a share in M-A only) takes the all-residents share there: buffer groups have no result
    # row and only all residents compete (OQ-6, R1), so this never reaches a core result.
    share = np.zeros((len(units), len(lenses), n_samples))
    for i, u in enumerate(units):
        for j, g in enumerate(lenses):
            row = draws.find("car_access_share", group=g, unit=u, municipality=_municipality(u))
            if row is None:
                assert u not in core, f"no car-access share for {g} in core unit {u}"
                row = draws.find("car_access_share", group=ALL)
                assert row is not None
            share[i, j] = draws.draws[row.label]
    shares = IndexedValues(
        share, {Dim.UNIT: units, Dim.GROUP: lenses, Dim.SAMPLE: samples}, name="car_access_share"
    )

    components = {
        s: [k for k in CapacityComponent if c[f"uses_{k.value}"] == "true"]
        for s, c in services_cfg.items()
    }
    inputs = []
    for r in demo.read_csv("facility_services.csv"):
        pattern = parse_opening_hours(r["opening_hours"])
        values = {
            CapacityComponent.PLACES: float(r["places"]),
            CapacityComponent.STAFF_HOURS: float(r["staff_hours_week"]),
            CapacityComponent.OPENING_HOURS: sum(pattern.minutes_open(d) for d in WEEKDAYS) / 60,
        }
        declared = r["declared_max_week"].strip()
        inputs.append(
            FacilityServiceInputs(
                facility=r["facility_id"],
                service=r["service_id"],
                inputs=values,
                levels={k: SourceLevel(r[_SOURCE[k]]) for k in values},
                declared_max_week=float(declared) if declared else None,
                declared_level=SourceLevel(r["declared_source"]) if declared else None,
                throughput_week=float(r["throughput"]),
            )
        )
    capacity = capacity_from_inputs(
        inputs,
        components=components,
        productivity={
            (s, k): draws.resolve("productivity", service=s, component=k.value)
            for s, used in components.items()
            for k in used
        },
        availability={
            (i.facility, i.service): draws.resolve(
                "availability", facility=str(i.facility), service=str(i.service)
            )
            for i in inputs
        },
    )
    functional = capacity.functional.to_dataarray().reindex(
        {Dim.FACILITY.value: facilities, Dim.SERVICE.value: services}, fill_value=0.0
    )

    by_class = split_by_car_access(demand, shares)
    allocation = TwoStepAllocator().allocate(
        IndexedValues.from_dataarray(functional), by_class, weights
    )
    return DemoChain(draws, service_gap(by_class, allocation.supply, core_units=core), core)
