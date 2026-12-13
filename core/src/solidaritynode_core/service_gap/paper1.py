"""The Paper 1 service gap model ``paper1-service-gap`` (Spec 01, first slice; §8.2).

One run draws the parameter set jointly (R23, R24; ADR 0021) and, on all draws at once:

1. travel times per mode on the directed network (R13, first slice: the same for all groups):
   unit → facility for services residents travel to, facility → unit for staff-travel services;
2. ``T₀`` by level and the class weights ``w`` (R9, R11, R12);
3. estimated demand ``Pop × r × k`` for all residents and each group (R5–R7);
4. functional capacity by the bottleneck rule × availability (R15–R18);
5. the 2SFCA allocation with all-residents competition over all package units (R1, R19, R20);
6. the gap per car-access class and the gap ratio of the core units (R21, R22).

Results are reported for core units only (R1), for all residents (``ALL``) as its own lens and
for each group; groups are never summed (R8). Every value is in service units of its service per
week (``P1W``, R4). Public transport is not used yet: the ``no_car`` class walks (R11).

A group without a row of its own for a parameter it needs is not computed (ADR 0021): its cells
are left out and listed in the diagnostics. All residents must have every row they need, since
they compete for capacity (OQ-6). Buffer units have no group results, so their group cells take
no draws (R1).
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from typing import Any

import numpy as np
import xarray as xr

from solidaritynode_core.accessibility import (
    NO_PUBLIC_TRANSPORT,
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
from solidaritynode_core.demand import ALL_RESIDENTS, estimate_demand
from solidaritynode_core.model import (
    STATIC_TIME,
    CellSamples,
    FacilityId,
    GroupId,
    IndexedValues,
    IndicatorSpec,
    InputDraws,
    ModelResult,
    ModelSpec,
    Paper1Inputs,
    ProgressFn,
    ResultCell,
    Scenario,
    StudyArea,
    TransportMode,
    UnitId,
    parse_opening_hours,
)
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.model.opening_hours import WEEKDAYS
from solidaritynode_core.scenarios import apply_overlay
from solidaritynode_core.service_gap.gap import service_gap
from solidaritynode_core.uncertainty import (
    DEFAULT_INTERVAL,
    MissingParameterError,
    ParameterDraws,
    ParameterSetSampler,
)

__all__ = [
    "INDICATORS",
    "PAPER1_MODEL_ID",
    "PAPER1_MODEL_VERSION",
    "PAPER1_SERVICE_GAP",
    "run_paper1_service_gap",
]

PAPER1_MODEL_ID = "paper1-service-gap"
"""Model id recorded on every run (Spec 01 §8.2)."""
PAPER1_MODEL_VERSION = "0.1.0"
"""Model version: bump whenever outputs can change (Spec 01 §8.2)."""

_MAX_SAMPLES = 10_000
_MODES = (TransportMode.WALK, TransportMode.CAR)
_WEEKLY = "service units per week"
_SOURCE_COLUMN = {
    CapacityComponent.PLACES: "places_source",
    CapacityComponent.STAFF_HOURS: "staff_source",
    CapacityComponent.OPENING_HOURS: "hours_source",
}

INDICATORS: tuple[IndicatorSpec, ...] = (
    IndicatorSpec("estimated_demand", "Estimated demand", _WEEKLY, False, True),
    IndicatorSpec("supply", "Supply", _WEEKLY, False, True, better="higher"),
    IndicatorSpec("service_gap", "Service gap", _WEEKLY, False, True, better="lower"),
    IndicatorSpec("service_gap_ratio", "Service gap ratio", "share", False, True, better="lower"),
    IndicatorSpec(
        "service_gap_car", "Service gap, with a car", _WEEKLY, False, True, better="lower"
    ),
    IndicatorSpec(
        "service_gap_no_car", "Service gap, without a car", _WEEKLY, False, True, better="lower"
    ),
)
"""Indicators of the first slice (Spec 01 §8.2); gap states follow with S18."""


def _municipality(inputs: Paper1Inputs, unit: Hashable) -> str | None:
    return inputs.unit_municipality.get(UnitId(str(unit)))


def _times(
    area: StudyArea, direction: TravelDirection, units: Sequence[str], facilities: Sequence[str]
) -> IndexedValues:
    """Shortest times per unit, facility and mode, ``inf`` where unreachable (R13)."""
    values = np.full((len(units), len(facilities), len(_MODES)), np.inf)
    origins = {u: area.unit_nodes[UnitId(u)] for u in units}
    targets = {f: area.facility_nodes[FacilityId(f)] for f in facilities}
    for k, mode in enumerate(_MODES):
        found = travel_times(directed_graph(area.edges, mode), origins, targets, direction)
        for (u, f), minutes in found.items():
            values[units.index(u), facilities.index(f), k] = minutes
    return IndexedValues(
        values,
        {
            Dim.UNIT: list(units),
            Dim.FACILITY: list(facilities),
            Dim.MODE: [m.value for m in _MODES],
        },
        name="travel_time",
        attrs={"unit": "min"},
    )


def _weights(
    area: StudyArea,
    draws: ParameterDraws,
    travel: Mapping[str, ServiceTravel],
    units: Sequence[str],
    facilities: Sequence[str],
    lenses: Sequence[str],
) -> IndexedValues:
    """Class weights per unit, facility, lens, class and service (R9, R11, R12)."""
    parts = []
    # Residents travel to the facility; staff travel from it (Spec 01 §4.3, R12).
    ways: tuple[tuple[WhoTravels, TravelDirection], ...] = (
        (WhoTravels.RESIDENTS, "to_facility"),
        (WhoTravels.STAFF, "from_facility"),
    )
    for who, direction in ways:
        services = [s for s, t in travel.items() if t.who_travels is who]
        if not services:
            continue
        t0 = {
            T0Key(m, g, s): draws.resolve("t0", mode=m.value, group=g, service=s)
            for g in lenses
            for s in services
            for m in _MODES
            if who is WhoTravels.RESIDENTS
        }
        t0_staff = {
            T0Key(m, None, s): draws.resolve("t0_staff", mode=m.value, service=s)
            for s in services
            for m in _MODES
            if who is WhoTravels.STAFF
        }
        parts.append(
            access_weights(
                _times(area, direction, units, facilities),
                groups=lenses,
                services={s: travel[s] for s in services},
                t0=t0,
                t0_staff=t0_staff,
            ).to_dataarray()
        )
    joined = xr.concat(parts, dim=Dim.SERVICE.value) if len(parts) > 1 else parts[0]
    joined.attrs["public_transport"] = NO_PUBLIC_TRANSPORT
    return IndexedValues.from_dataarray(joined.sel({Dim.SERVICE.value: list(travel)}))


def _capacity(
    area: StudyArea,
    inputs: Paper1Inputs,
    draws: ParameterDraws,
    services: Mapping[str, Mapping[str, str]],
    facilities: Sequence[str],
) -> tuple[IndexedValues, list[dict[str, Any]], list[dict[str, Any]]]:
    """Functional capacity per facility and service, its explanations and warnings (R15–R18)."""
    offered = {(str(f.id), str(s)) for f in area.facilities for s in f.services}
    components = {
        s: [c for c in CapacityComponent if row.get(f"uses_{c.value}", "") == "true"]
        for s, row in services.items()
    }
    rows = []
    for r in inputs.facility_service_rows:
        key = (r["facility_id"], r["service_id"])
        if key not in offered or r["service_id"] not in services:
            continue
        pattern = parse_opening_hours(r["opening_hours"]) if r.get("opening_hours") else None
        values = {
            CapacityComponent.PLACES: float(r["places"]) if r.get("places") else None,
            CapacityComponent.STAFF_HOURS: float(r["staff_hours_week"])
            if r.get("staff_hours_week")
            else None,
            CapacityComponent.OPENING_HOURS: sum(pattern.minutes_open(d) for d in WEEKDAYS) / 60
            if pattern
            else None,
        }
        given = {c: v for c, v in values.items() if v is not None}
        declared = (r.get("declared_max_week") or "").strip()
        rows.append(
            FacilityServiceInputs(
                facility=key[0],
                service=key[1],
                inputs=given,
                levels={c: SourceLevel(r[_SOURCE_COLUMN[c]]) for c in given},
                declared_max_week=float(declared) if declared else None,
                declared_level=SourceLevel(r["declared_source"]) if declared else None,
                throughput_week=float(r["throughput"]) if r.get("throughput") else None,
            )
        )
    result = capacity_from_inputs(
        rows,
        components={s: c for s, c in components.items() if c},
        productivity={
            (s, c): draws.resolve("productivity", service=s, component=c.value)
            for s, used in components.items()
            for c in used
        },
        availability={
            (str(r.facility), str(r.service)): draws.resolve(
                "availability",
                facility=str(r.facility),
                service=str(r.service),
                unit=str(area.facility_units.get(FacilityId(str(r.facility)), "")),
                municipality=_municipality(
                    inputs, area.facility_units.get(FacilityId(str(r.facility)), "")
                ),
            )
            for r in rows
        },
    )
    functional = result.functional.to_dataarray().reindex(
        {Dim.FACILITY.value: list(facilities), Dim.SERVICE.value: list(services)},
        fill_value=0.0,
    )
    explanations = [
        {
            "facility_id": e.facility,
            "service_id": e.service,
            "source": e.source,
            "level": e.level.value,
            "bottleneck": e.bottleneck.value if e.bottleneck else None,
            "bottleneck_share": e.bottleneck_share,
        }
        for e in result.explanations
    ]
    warnings = [
        {
            "facility_id": w.facility,
            "service_id": w.service,
            "throughput_week": w.throughput_week,
            "share_of_draws": w.share_of_draws,
        }
        for w in result.warnings
    ]
    return IndexedValues.from_dataarray(functional), explanations, warnings


def _cells(
    name: str,
    values: xr.DataArray,
    skipped: set[tuple[str, str, str]],
    cells: list[ResultCell],
    samples: list[CellSamples],
) -> None:
    """Summaries (mean, 5th–95th percentile) and draws of one indicator (R23)."""
    for unit in values.coords[Dim.UNIT.value].values.tolist():
        for group in values.coords[Dim.GROUP.value].values.tolist():
            for service in values.coords[Dim.SERVICE.value].values.tolist():
                if (unit, group, service) in skipped:
                    continue
                draws = np.asarray(
                    values.sel(
                        {Dim.UNIT.value: unit, Dim.GROUP.value: group, Dim.SERVICE.value: service}
                    ).values,
                    dtype=np.float64,
                )
                samples.append(CellSamples(unit, group, service, STATIC_TIME, name, draws))
                if np.isfinite(draws).all():
                    low, high = np.quantile(draws, DEFAULT_INTERVAL)
                    value: float | None = float(draws.mean())
                    bounds: tuple[float | None, float | None] = (float(low), float(high))
                else:  # gap ratio with D = 0 in some draw: not computable (R21)
                    value, bounds = None, (None, None)
                cells.append(ResultCell(unit, group, service, STATIC_TIME, name, value, *bounds))


def run_paper1_service_gap(
    area: StudyArea,
    scenario: Scenario | None,
    config: Mapping[str, Any],
    seed: int,
    progress: ProgressFn,
) -> ModelResult:
    """Run ``paper1-service-gap`` on one study area (Spec 01 R1–R23, first slice).

    Args:
        area: Study area of one package version, with :attr:`StudyArea.paper1` (the parameter
            set, all-residents population and capacity fields).
        scenario: ``None`` or a scenario without changes (the baseline): changes take effect in
            the Paper 1 model with #78 (capacity) and #79 (network).
        config: ``n_samples`` (int, 1–10000, default 1000): joint draws (R23).
        seed: The run's seed; the only source of randomness (ADR 0008).
        progress: Called with the completed fraction; may raise to cancel.

    Returns:
        Cells for core units, ``ALL`` and each group, every service: ``estimated_demand``,
        ``supply``, ``service_gap``, ``service_gap_ratio``, ``service_gap_car``,
        ``service_gap_no_car`` (mean and 5th–95th percentile; service units per week, the ratio
        a share), with their draws. Table ``capacity`` (source, level and bottleneck per
        facility and service); diagnostics with the parameter-set version, ``P1W``, the weight
        form, cells not computed, groups above all residents (R7), unreached facilities (R20),
        throughput warnings (R18) and the public transport note.

    Raises:
        ValueError: Without Paper 1 inputs, with a scenario that changes anything, or with
            ``n_samples`` out of range.
        MissingParameterError: When all residents lack a parameter row they need (OQ-6).

    Spec: Spec 01 R1, R4–R9, R11–R12, R15–R23, §8.2; ADR 0021; OQ-2, OQ-3, OQ-5, OQ-6, OQ-28,
    OQ-42, OQ-49.
    """
    inputs = area.paper1
    if inputs is None:
        raise ValueError(
            f"{PAPER1_MODEL_ID} needs the parameter set of the package (parameters/ layer)"
        )
    if scenario is not None:
        overlay = apply_overlay(area, scenario)
        if overlay.changes or overlay.closed_edges or overlay.recorded:
            raise ValueError(
                f"{PAPER1_MODEL_ID} {PAPER1_MODEL_VERSION} runs the baseline only: "
                "a scenario with changes runs with diagnostic-v0 until #78 and #79"
            )
    n = int(config.get("n_samples", 1000))
    if not 1 <= n <= _MAX_SAMPLES:
        raise ValueError(f"n_samples must be in [1, {_MAX_SAMPLES}]")
    progress(0.0)

    draws = ParameterSetSampler.from_csv(inputs.parameter_rows).sample(n, seed)
    services_cfg = {r["service_id"]: r for r in inputs.service_rows}
    services = [str(s.id) for s in sorted(area.services, key=lambda s: s.id)]
    if missing := [s for s in services if s not in services_cfg]:
        raise ValueError(f"services without a row in parameters/services.csv: {missing}")
    travel = {
        s: ServiceTravel(
            WhoTravels(services_cfg[s]["who_travels"]), float(services_cfg[s]["visit_length_min"])
        )
        for s in services
    }
    units = [str(u.id) for u in sorted(area.units, key=lambda u: u.id)]
    core = [str(u.id) for u in sorted(area.core_units, key=lambda u: u.id)]
    facilities = [str(f.id) for f in sorted(area.facilities, key=lambda f: f.id)]
    groups = [str(g.id) for g in sorted(area.groups, key=lambda g: g.id)]
    lenses = [ALL_RESIDENTS, *groups]
    sample_labels = list(range(n))
    population_by_group = {str(u.id): u.population_by_group for u in area.units}
    progress(0.1)

    weights = _weights(area, draws, travel, units, facilities, lenses)
    progress(0.4)

    # Demand inputs per unit, lens and service; car-access share per unit and lens. A group cell
    # whose parameter row is missing is not computed (ADR 0021); buffer group cells take no draws.
    skipped: dict[tuple[str, str, str], str] = {}
    pop = np.zeros((len(units), len(lenses)))
    rate = np.zeros((len(units), len(lenses), len(services), n))
    intensity = np.zeros((len(lenses), len(services), n))
    share = np.zeros((len(units), len(lenses), n))
    for j, g in enumerate(lenses):
        for k, s in enumerate(services):
            try:
                intensity[j, k] = draws.resolve("intensity", group=g, service=s)
            except MissingParameterError:
                if g == ALL_RESIDENTS:
                    raise
                for u in core:
                    skipped.setdefault((u, g, s), "intensity")
    for i, u in enumerate(units):
        where = {"unit": u, "municipality": _municipality(inputs, u)}
        for j, g in enumerate(lenses):
            if g != ALL_RESIDENTS and u not in core:
                continue
            pop[i, j] = (
                inputs.total_population[UnitId(u)]
                if g == ALL_RESIDENTS
                else population_by_group[u].get(GroupId(g), 0.0)
            )
            try:
                share[i, j] = draws.resolve("car_access_share", group=g, **where)
            except MissingParameterError:
                if g == ALL_RESIDENTS:
                    raise
                for s in services:
                    skipped.setdefault((u, g, s), "car_access_share")
            for k, s in enumerate(services):
                try:
                    rate[i, j, k] = draws.resolve("demand_rate", group=g, service=s, **where)
                except MissingParameterError:
                    if g == ALL_RESIDENTS:
                        raise
                    skipped.setdefault((u, g, s), "demand_rate")
    for u, g, s in skipped:  # zero demand: the cell takes no capacity and has no result row
        rate[units.index(u), lenses.index(g), services.index(s)] = 0.0

    unit_group = {Dim.UNIT: units, Dim.GROUP: lenses}
    estimate = estimate_demand(
        IndexedValues(pop, unit_group, name="population"),
        IndexedValues(
            rate, {**unit_group, Dim.SERVICE: services, Dim.SAMPLE: sample_labels}, name="rate"
        ),
        IndexedValues(
            intensity,
            {Dim.GROUP: lenses, Dim.SERVICE: services, Dim.SAMPLE: sample_labels},
            name="intensity",
        ),
    )
    by_class = split_by_car_access(
        estimate.demand,
        IndexedValues(share, {**unit_group, Dim.SAMPLE: sample_labels}, name="car_access_share"),
    )
    progress(0.6)

    functional, explanations, warnings = _capacity(area, inputs, draws, services_cfg, facilities)
    allocation = TwoStepAllocator().allocate(functional, by_class, weights)
    gap = service_gap(by_class, allocation.supply, core_units=core)
    progress(0.8)

    skipped_cells = set(skipped)
    cells: list[ResultCell] = []
    samples: list[CellSamples] = []
    for name, values in (
        ("estimated_demand", gap.demand_by_class.to_dataarray().sum(Dim.CAR_ACCESS_CLASS.value)),
        ("supply", gap.supply_by_class.to_dataarray().sum(Dim.CAR_ACCESS_CLASS.value)),
        ("service_gap", gap.gap.to_dataarray()),
        ("service_gap_ratio", gap.gap_ratio.to_dataarray()),
        (
            "service_gap_car",
            gap.gap_by_class.to_dataarray().sel({Dim.CAR_ACCESS_CLASS.value: "car"}),
        ),
        (
            "service_gap_no_car",
            gap.gap_by_class.to_dataarray().sel({Dim.CAR_ACCESS_CLASS.value: "no_car"}),
        ),
    ):
        _cells(name, values, skipped_cells, cells, samples)

    above = [
        {
            "unit_id": a.unit,
            "group_id": a.group,
            "service_id": a.service,
            "draws": a.draws,
            "largest_excess": a.largest_excess,
        }
        for a in estimate.above_total
        if a.unit in core and (a.unit, a.group, a.service) not in skipped_cells
    ]
    progress(1.0)
    return ModelResult(
        model_id=PAPER1_MODEL_ID,
        model_version=PAPER1_MODEL_VERSION,
        indicators=INDICATORS,
        cells=tuple(cells),
        samples=tuple(samples),
        tables={"capacity": tuple(explanations)},
        input_draws=tuple(
            InputDraws(row.parameter, dict(row.key), draws.draws[row.label]) for row in draws.rows
        ),
        diagnostics={
            "parameter_set_version": inputs.parameter_set_version,
            "reference_period": "P1W",
            "weight_form": "gaussian",
            "n_samples": n,
            "public_transport": NO_PUBLIC_TRANSPORT,
            "not_computed": [
                {"unit_id": u, "group_id": g, "service_id": s, "parameter": p}
                for (u, g, s), p in sorted(skipped.items())
            ],
            "group_above_all_residents": above,
            "unreached_facilities": [
                {"facility_id": f, "service_id": s} for f, s in allocation.unreached
            ],
            "throughput_warnings": warnings,
        },
    )


PAPER1_SERVICE_GAP = ModelSpec(
    id=PAPER1_MODEL_ID,
    version=PAPER1_MODEL_VERSION,
    description="Paper 1 service gap: 2SFCA with all-residents competition, Monte Carlo",
    diagnostic=False,
    default_config={"n_samples": 1000},
    run=run_paper1_service_gap,
    indicators=INDICATORS,
    reads_parameter_set=True,
)
"""The registered Paper 1 model (Spec 01 §8.2)."""
