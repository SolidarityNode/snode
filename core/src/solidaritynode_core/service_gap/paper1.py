"""The Paper 1 service gap model ``paper1-service-gap`` (Spec 01, first slice; §8.2).

One run draws the parameter set jointly (R23, R24; ADR 0021) and, on all draws at once:

1. travel times per mode on the directed network (R13; the same for all groups): on foot the
   mean of the way there and the way back, each with the slope of its direction (OQ-36); by car
   unit → facility for services residents travel to, facility → unit for staff-travel services;
   car times with traffic per edge by zone type, before the shortest path, and parking minutes
   by the zone type of the destination, both drawn (R11; OQ-53, OQ-54);
2. ``T₀`` by level and the class weights ``w`` (R9, R11, R12), Gaussian unless the run asks for
   the plain cut-off, the alternative for sensitivity analysis (``w_form``; R10, OQ-3);
3. estimated demand ``Pop × r × k`` for all residents and each group (R5–R7);
4. functional capacity by the bottleneck rule × availability (R15–R18);
5. the 2SFCA allocation with all-residents competition over all package units (R1, R19, R20);
6. the gap per car-access class and the gap ratio of the core units (R21, R22);
7. the demand coverage ``Σ_f R_{f,s} · w_if^{g,m}`` per mode (residents' services) or with the
   staff's fastest mode (staff-travel services), the facility coverage ``R_{f,s}`` and the
   nearest facility per unit, service and mode (R14; OQ-46);
8. for a scenario, why the supply of each unit changes: steps 1, 2 and 4 again for the current
   situation on the same draws, and the change shared between the trip to the facilities and
   hours per person at the facilities by the symmetric rule, with the supply of a facility the
   scenario adds as a cause of its own (Spec 01 §8.4; OQ-60 and its amendment). The allocation,
   the gap and the coverage of the current situation are computed on them too, so every result
   has its value without the scenario in each draw (ADR 0017, "Differences"; #43);
9. why the gap is high, counted in the draws: the explanation per unit and area, and the two
   statements about each unit (R26; OQ-50 and its amendments); and the what-if guide of the area,
   how likely each gap state would be if only one cause were set (OQ-61).

Results are reported for core units only (R1), for all residents (``ALL``) as its own lens and
for each group; groups are never summed (R8). Every value is in service units of its service per
week (``P1W``, R4). Public transport is not used yet: the ``no_car`` class walks (R11).

A group without a row of its own for a parameter it needs is not computed (ADR 0021): its cells
are left out and listed in the diagnostics. All residents must have every row they need, since
they compete for capacity (OQ-6). Buffer units have no group results, so their group cells take
no draws (R1).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import xarray as xr

from solidaritynode_core.accessibility import (
    BASELINE_WEIGHT_FORM,
    BUFFER_MODES,
    COVERAGE_CATEGORIES,
    COVERAGE_THRESHOLDS,
    GAP_RATIO_THRESHOLDS,
    NO_PUBLIC_TRANSPORT,
    WEIGHT_FORMS,
    CarAccessClass,
    CoverageCategory,
    ServiceTravel,
    T0Key,
    TravelDirection,
    WhoTravels,
    access_weights,
    car_travel_times,
    coverage_category,
    demand_coverage,
    directed_graph,
    mean_both_ways,
    mode_weights,
    nearest_facility_draws,
    travel_time_buffer,
    travel_times,
    walking_slope_record,
)
from solidaritynode_core.accessibility.weight import WeightFunction
from solidaritynode_core.capacity import (
    Allocation,
    CapacityComponent,
    FacilityServiceInputs,
    SourceLevel,
    SupplyChangeCauses,
    TwoStepAllocator,
    capacity_from_inputs,
    share_supply_change,
    split_by_car_access,
)
from solidaritynode_core.demand import ALL_RESIDENTS, estimate_demand
from solidaritynode_core.model import (
    STATIC_TIME,
    CapacityInputs,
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
    ServiceId,
    StudyArea,
    TransportMode,
    UnitId,
    parse_opening_hours,
)
from solidaritynode_core.model.messages import InputDataError
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.model.opening_hours import WEEKDAYS
from solidaritynode_core.model.study_area import NodeId
from solidaritynode_core.scenarios import apply_overlay, open_edges, slower_roads
from solidaritynode_core.service_gap.explanation import (
    CAUSES,
    GAP_STATE,
    GAP_STATES,
    STATEMENT_LIMITS,
    CauseDraws,
    explain,
    gap_states,
    state_causes,
)
from solidaritynode_core.service_gap.gap import ServiceGap, service_gap
from solidaritynode_core.service_gap.what_if import LEFT_OUT_LIMIT, what_if
from solidaritynode_core.uncertainty import (
    DEFAULT_INTERVAL,
    MissingParameterError,
    ParameterDraws,
    ParameterSetSampler,
    difference_of_shares,
    expert_sigma,
    summarise,
    summarise_difference,
)

__all__ = [
    "EFFECT_FACILITIES",
    "EFFECT_SHARES",
    "FACILITY_INDICATORS",
    "INDICATORS",
    "PAPER1_MODEL_ID",
    "PAPER1_MODEL_VERSION",
    "PAPER1_SERVICE_GAP",
    "run_paper1_service_gap",
]

PAPER1_MODEL_ID = "paper1-service-gap"
"""Model id recorded on every run (Spec 01 §8.2)."""
PAPER1_MODEL_VERSION = "0.16.0"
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
    IndicatorSpec("estimated_demand", "Estimated demand", _WEEKLY, False, True, additive=True),
    IndicatorSpec("supply", "Supply", _WEEKLY, False, True, better="higher", additive=True),
    IndicatorSpec(
        "service_gap", "Service gap", _WEEKLY, False, True, better="lower", additive=True
    ),
    IndicatorSpec("service_gap_ratio", "Service gap ratio", "share", False, True, better="lower"),
    IndicatorSpec(
        "service_gap_car",
        "Service gap, with a car",
        _WEEKLY,
        False,
        True,
        better="lower",
        additive=True,
    ),
    IndicatorSpec(
        "service_gap_no_car",
        "Service gap, without a car",
        _WEEKLY,
        False,
        True,
        better="lower",
        additive=True,
    ),
    IndicatorSpec(
        "accessibility_walk", "Demand coverage, on foot", "coverage", False, True, better="higher"
    ),
    IndicatorSpec(
        "accessibility_car", "Demand coverage, by car", "coverage", False, True, better="higher"
    ),
    IndicatorSpec(
        "accessibility_staff",
        "Demand coverage, staff travel (fastest mode)",
        "coverage",
        False,
        True,
        better="higher",
    ),
)
"""Indicators per unit, group and service (Spec 01 §8.2, R14); gap states follow with S18.

The unit ``coverage`` is a share of the demand that, unlike ``share``, may exceed 1 (spare
capacity), so screens do not read it on a 0–1 scale.

``accessibility_<mode>`` is the demand coverage of OQ-46 for services residents travel to;
``accessibility_staff`` the coverage of staff-travel services, with the staff's fastest mode
(R12). Public transport joins with #94."""

FACILITY_INDICATORS: tuple[IndicatorSpec, ...] = (
    IndicatorSpec(
        "facility_coverage", "Facility coverage", "coverage", False, False, better="higher"
    ),
)
"""Indicators per facility and service (R14): in the run table ``facility_coverage``, not in
the unit cells, so they are declared by the model but not by its results."""


def _municipality(inputs: Paper1Inputs, unit: Hashable) -> str | None:
    return inputs.unit_municipality.get(UnitId(str(unit)))


_UNITS_NAMED = 10
"""Spatial units named in the message of a missing total; the rest are counted."""


def _check_total_population(area: StudyArea, inputs: Paper1Inputs) -> None:
    """Refuse an area with a unit whose number of all residents is not given (OQ-6).

    All residents of every unit, core and buffer, compete for capacity, so none can be left out.
    """
    missing = [str(u.id) for u in area.units if u.id not in inputs.total_population]
    if missing:
        named = ", ".join(sorted(missing)[:_UNITS_NAMED])
        more = ", …" if len(missing) > _UNITS_NAMED else ""
        raise InputDataError(
            "input.no_total_population", count=len(missing), units=f"{named}{more}"
        )


def _times(
    area: StudyArea,
    direction: TravelDirection,
    points: Mapping[str, NodeId],
    facilities: Sequence[str],
) -> IndexedValues:
    """Shortest times per demand point, facility and mode, ``inf`` where unreachable (R13).

    A demand point is an origin of a unit (R13a), or the unit itself without an origins layer.
    Walking times are those of ``direction`` alone, with its slopes (OQ-36).
    """
    units = list(points)
    values = np.full((len(units), len(facilities), len(_MODES)), np.inf)
    origins = dict(points)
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


TRAFFIC_PARAMETERS = ("traffic_factor", "parking_min")
"""Parameters of car times (OQ-53): a factor per edge and minutes per trip, by zone type."""


def _by_zone(
    draws: ParameterDraws, parameter: str, zones: set[str | None], default: float
) -> tuple[dict[str | None, Any], list[str | None]]:
    """Draws of ``parameter`` per zone type, and the zone types without a row (OQ-53 point 4).

    A row for the zone type applies before the row for the whole area; a zone type with neither
    takes ``default`` (factor 1, parking 0 minutes) and is reported.
    """
    out: dict[str | None, Any] = {}
    missing: list[str | None] = []
    for zone in sorted(zones, key=lambda z: (z is not None, z or "")):
        row = draws.find(parameter, zone=zone)
        if row is None:
            out[zone] = np.full(draws.n, default)
            missing.append(zone)
        else:
            out[zone] = draws.draws[row.label]
    return out, missing


def _car_times(
    area: StudyArea,
    inputs: Paper1Inputs,
    draws: ParameterDraws,
    points: Mapping[str, NodeId],
    point_zone: Mapping[str, str | None],
    facilities: Sequence[str],
    times: Mapping[TravelDirection, IndexedValues],
) -> tuple[
    dict[TravelDirection, IndexedValues], dict[TravelDirection, IndexedValues], list[dict[str, Any]]
]:
    """Travel times per draw: those the access weights take, and those of each direction alone.

    Returns:
        Per direction of travel, the times that become access weights: by car with traffic and
        parking at the destination (``to_facility``: the facility's zone type, a client trip;
        ``from_facility``: the unit's, a staff trip; R11, OQ-53, OQ-54), on foot the mean of
        both ways, the same for residents and staff (R13, OQ-36). Then the times of each
        direction alone: by car without parking (for the way back, where nobody parks at the
        facility), on foot with the slopes of that direction. Last, the traffic and parking
        parameters and zone types that had no value (factor 1, 0 minutes).
    """
    units = list(points)
    unit_zone = dict(point_zone)
    facility_zone = {f: inputs.facility_zone.get(FacilityId(f)) for f in facilities}
    traffic, no_traffic = _by_zone(draws, "traffic_factor", {e.zone_type for e in area.edges}, 1.0)
    parking, no_parking = _by_zone(
        draws, "parking_min", {*unit_zone.values(), *facility_zone.values()}, 0.0
    )
    park_at_facility = np.stack([parking[facility_zone[f]] for f in facilities])
    park_at_unit = np.stack([parking[unit_zone[u]] for u in units])
    origins = dict(points)
    targets = {f: area.facility_nodes[FacilityId(f)] for f in facilities}
    walk_k, car_k = (_MODES.index(TransportMode.WALK), _MODES.index(TransportMode.CAR))
    on_foot = {
        d: np.asarray(
            t.to_dataarray()
            .transpose(Dim.UNIT.value, Dim.FACILITY.value, Dim.MODE.value)
            .values[:, :, walk_k],
            dtype=np.float64,
        )
        for d, t in times.items()
    }
    walk_mean = mean_both_ways(on_foot["to_facility"], on_foot["from_facility"])
    access: dict[TravelDirection, IndexedValues] = {}
    one_way: dict[TravelDirection, IndexedValues] = {}
    for direction in ("to_facility", "from_facility"):
        car = car_travel_times(area.edges, origins, targets, direction, traffic)
        park = (
            park_at_facility[np.newaxis, :, :]
            if direction == "to_facility"
            else park_at_unit[:, np.newaxis, :]
        )
        for out, extra, walk in (
            (one_way, 0.0, on_foot[direction]),
            (access, park, walk_mean),
        ):
            values = np.empty((len(units), len(facilities), len(_MODES), draws.n))
            values[:, :, walk_k, :] = walk[:, :, np.newaxis]
            values[:, :, car_k, :] = car + extra
            out[direction] = IndexedValues(
                values,
                {
                    Dim.UNIT: list(units),
                    Dim.FACILITY: list(facilities),
                    Dim.MODE: [m.value for m in _MODES],
                    Dim.SAMPLE: list(range(draws.n)),
                },
                name="travel_time",
                attrs={"unit": "min"},
            )
    defaults = [
        {"parameter": parameter, "zone_type": zone}
        for parameter, zones in (("traffic_factor", no_traffic), ("parking_min", no_parking))
        for zone in zones
    ]
    return access, one_way, defaults


def _t0(draws: ParameterDraws, lenses: Sequence[str], services: Sequence[str]) -> dict[T0Key, Any]:
    """Residents' ``T₀`` per mode, lens and service, one value per draw (R9)."""
    return {
        T0Key(m, g, s): draws.resolve("t0", mode=m.value, group=g, service=s)
        for g in lenses
        for s in services
        for m in _MODES
    }


def _weights(
    times: Mapping[TravelDirection, IndexedValues],
    draws: ParameterDraws,
    travel: Mapping[str, ServiceTravel],
    lenses: Sequence[str],
    weight: WeightFunction,
) -> IndexedValues:
    """Class weights per unit, facility, lens, class and service (R9–R12)."""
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
        t0 = _t0(draws, lenses, services) if who is WhoTravels.RESIDENTS else {}
        t0_staff = {
            T0Key(m, None, s): draws.resolve("t0_staff", mode=m.value, service=s)
            for s in services
            for m in _MODES
            if who is WhoTravels.STAFF
        }
        parts.append(
            access_weights(
                times[direction],
                groups=lenses,
                services={s: travel[s] for s in services},
                t0=t0,
                t0_staff=t0_staff,
                weight=weight,
            ).to_dataarray()
        )
    joined = xr.concat(parts, dim=Dim.SERVICE.value) if len(parts) > 1 else parts[0]
    joined.attrs["public_transport"] = NO_PUBLIC_TRANSPORT
    return IndexedValues.from_dataarray(joined.sel({Dim.SERVICE.value: list(travel)}))


def _scenario_inputs(row: FacilityServiceInputs, changed: CapacityInputs) -> FacilityServiceInputs:
    """A package facility's inputs after a scenario's capacity changes (R28, R29; #78).

    Only the components the package gives can change (a scenario cannot set an input that is not
    set, ADR 0016); their source levels stay those of the package.
    """
    values = {
        CapacityComponent.PLACES: changed.places,
        CapacityComponent.STAFF_HOURS: changed.staff_hours,
        CapacityComponent.OPENING_HOURS: changed.opening_hours,
    }
    return dataclasses.replace(
        row,
        inputs={c: float(values[c] or 0.0) for c in row.inputs},
        throughput_week=changed.throughput,
    )


def _new_facility_inputs(
    facility: str, service: str, given: CapacityInputs
) -> FacilityServiceInputs:
    """Inputs of a facility a scenario adds, with the source levels the user chose (#78)."""
    values = {
        CapacityComponent.PLACES: given.places,
        CapacityComponent.STAFF_HOURS: given.staff_hours,
        CapacityComponent.OPENING_HOURS: given.opening_hours,
    }
    inputs = {c: float(v) for c, v in values.items() if v is not None}
    levels = {}
    for component in inputs:
        level = given.sources.get(component.value)
        if level is None:
            raise ValueError(
                f"new facility {facility}, {service}: {component.value} needs a source level"
            )
        levels[component] = SourceLevel(level)
    return FacilityServiceInputs(
        facility=facility,
        service=service,
        inputs=inputs,
        levels=levels,
        throughput_week=given.throughput,
    )


def _capacity(
    area: StudyArea,
    inputs: Paper1Inputs,
    draws: ParameterDraws,
    services: Mapping[str, Mapping[str, str]],
    facilities: Sequence[str],
    changed: Mapping[tuple[str, str], CapacityInputs] | None = None,
    added: Mapping[tuple[str, str], CapacityInputs] | None = None,
) -> tuple[IndexedValues, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Functional capacity per facility and service, explanations, warnings, estimated inputs.

    R15–R18; inputs from a source are exact, expert inputs are drawn (OQ-45 amended).

    ``changed`` holds the inputs of package facilities after a scenario's capacity changes, and
    ``added`` those of the facilities a scenario adds, by facility and service (#78); the
    bottleneck rule then decides whether a change matters (R29).
    """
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
        row = FacilityServiceInputs(
            facility=key[0],
            service=key[1],
            inputs=given,
            levels={c: SourceLevel(r[_SOURCE_COLUMN[c]]) for c in given},
            declared_max_week=float(declared) if declared else None,
            declared_level=SourceLevel(r["declared_source"]) if declared else None,
            throughput_week=float(r["throughput"]) if r.get("throughput") else None,
        )
        rows.append(_scenario_inputs(row, changed[key]) if changed and key in changed else row)
    for (facility, service), planned in sorted((added or {}).items()):
        if service in services:
            rows.append(_new_facility_inputs(facility, service, planned))
    # Facility data from a source are exact; an expert's value is drawn as value × a lognormal
    # factor, 90 % within the expert width (OQ-45 amended 2026-12-16), one stream per input.
    width_row = draws.find("width_expert")
    sigma = expert_sigma(width_row.numbers["value"]) if width_row is not None else None
    factors: dict[tuple[Hashable, Hashable, CapacityComponent | None], Any] = {}
    estimated: list[dict[str, Any]] = []
    for fi in rows:
        used = components.get(str(fi.service), [])
        expert_inputs: list[CapacityComponent | None] = [
            c for c in used if fi.levels.get(c) is SourceLevel.EXPERT
        ]
        if fi.declared_level is SourceLevel.EXPERT:
            expert_inputs.append(None)
        for c in expert_inputs:
            estimated.append(
                {
                    "facility_id": str(fi.facility),
                    "service_id": str(fi.service),
                    "input": c.value if c is not None else "declared_max_week",
                    "drawn": sigma is not None,
                }
            )
            if sigma is None:
                continue
            label = f"expert_input|{fi.facility}|{fi.service}|{c.value if c else 'declared'}"
            factors[(str(fi.facility), str(fi.service), c)] = draws.generator(label).lognormal(
                0.0, sigma, draws.n
            )
    result = capacity_from_inputs(
        rows,
        input_factors=factors,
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
    return IndexedValues.from_dataarray(functional), explanations, warnings, estimated


type NamedValues = Sequence[tuple[str, xr.DataArray]]
"""Values of several indicators, by indicator id: unit × group × service × sample."""


def _reported(gap: ServiceGap, coverage: NamedValues) -> NamedValues:
    """The values of every indicator of the run, for one situation (Spec 01 §8.2)."""
    klass = Dim.CAR_ACCESS_CLASS.value
    by_class = gap.gap_by_class.to_dataarray()
    return (
        ("estimated_demand", gap.demand_by_class.to_dataarray().sum(klass)),
        ("supply", gap.supply_by_class.to_dataarray().sum(klass)),
        ("service_gap", gap.gap.to_dataarray()),
        ("service_gap_ratio", gap.gap_ratio.to_dataarray()),
        ("service_gap_car", by_class.sel({klass: "car"})),
        ("service_gap_no_car", by_class.sel({klass: "no_car"})),
        *coverage,
    )


def _samples(
    reported: NamedValues, skipped: Collection[tuple[str, str, str]]
) -> tuple[CellSamples, ...]:
    """The draws of every reported cell (R23)."""
    dims = (Dim.UNIT.value, Dim.GROUP.value, Dim.SERVICE.value)
    out = []
    for name, values in reported:
        ordered = values.transpose(*dims, Dim.SAMPLE.value)
        draws = np.asarray(ordered.values, dtype=np.float64)
        units, groups, services = (ordered.coords[d].values.tolist() for d in dims)
        for i, unit in enumerate(units):
            for j, group in enumerate(groups):
                for k, service in enumerate(services):
                    if (unit, group, service) not in skipped:
                        out.append(
                            CellSamples(unit, group, service, STATIC_TIME, name, draws[i, j, k])
                        )
    return tuple(out)


def _cell(s: CellSamples) -> ResultCell:
    """Summary of one cell from its draws: mean and 5th–95th percentile (R23)."""
    value: float | None = None  # gap ratio with D = 0 in some draw: not computable (R21)
    bounds: tuple[float | None, float | None] = (None, None)
    if np.isfinite(s.values).all():
        low, high = np.quantile(s.values, DEFAULT_INTERVAL)
        value, bounds = float(s.values.mean()), (float(low), float(high))
    return ResultCell(s.unit, s.group, s.service, s.time, s.indicator, value, *bounds)


EFFECT_SHARES = "effect_shares"
"""Run table of a scenario: shares of draws with and without it, per core unit (#43)."""
EFFECT_FACILITIES = "effect_facilities"
"""Run table of a scenario: the coverage of each facility with and without it (#43)."""
GAP_STATE_INDICATOR = "service_gap_state"
"""Name of the gap states in the table ``effect_shares``."""


@dataclass(frozen=True)
class _Situation:
    """What a run compares between the scenario and the current situation (#43)."""

    gap: ServiceGap
    coverage: NamedValues
    ratio: IndexedValues
    offered: Sequence[tuple[str, str]]
    unreached: Collection[tuple[str, str]]


def _share_of_states(
    situation: _Situation,
) -> dict[tuple[str, str, str, str], dict[str, float] | None]:
    """Share of draws in each gap state and coverage category, per cell and indicator."""
    out: dict[tuple[str, str, str, str], dict[str, float] | None] = {}
    values = (
        (GAP_STATE_INDICATOR, situation.gap.gap_ratio.to_dataarray()),
        *situation.coverage,
    )
    for s in _samples(values, ()):
        shares: dict[str, float] | None = None
        if s.indicator == GAP_STATE_INDICATOR:
            states = gap_states(s.values)
            if (n := int((states >= 0).sum())) > 0:  # draws without demand have no state (R25)
                shares = {g: float((states == i).sum() / n) for i, g in enumerate(GAP_STATES)}
        elif (category := coverage_category(s.values)) is not None:
            shares = dict(zip(COVERAGE_CATEGORIES, category.shares, strict=True))
        out[(s.unit, s.group, s.service, s.indicator)] = shares
    return out


def _effect_shares(
    after: _Situation, before: _Situation, skipped: Collection[tuple[str, str, str]]
) -> list[dict[str, Any]]:
    """Rows of ``effect_shares``: how likely each gap state and coverage category is (#43).

    Per core unit, lens, service, indicator (``service_gap_state`` or an ``accessibility_*``) and
    state: the share of draws with the scenario, without it, and the difference of the two
    shares, which has no interval (ADR 0017, "Differences").
    """
    without = _share_of_states(before)
    rows: list[dict[str, Any]] = []
    for (unit, group, service, indicator), shares in _share_of_states(after).items():
        other = without.get((unit, group, service, indicator))
        if (unit, group, service) in skipped or shares is None or other is None:
            continue
        rows.extend(
            {
                "unit_id": unit,
                "group_id": group,
                "service_id": service,
                "indicator": indicator,
                "state": state,
                "share": share,
                "without": other[state],
                "difference": difference_of_shares(share, other[state]),
            }
            for state, share in shares.items()
        )
    return rows


def _effect_facilities(after: _Situation, before: _Situation) -> list[dict[str, Any]]:
    """Rows of ``effect_facilities``: the coverage ``R_{f,s}`` with and without the scenario (#43).

    Per facility and service: the median and 5th–95th percentile without the scenario and of the
    draw-by-draw differences, the share of draws in which it changes, and the share of draws in
    each coverage category without the scenario with the difference of the shares. A facility the
    scenario adds, and one without demand on a side, has no difference.
    """

    def draws(situation: _Situation, key: tuple[str, str]) -> npt.NDArray[np.float64] | None:
        if key not in situation.offered or key in situation.unreached:
            return None
        at = {Dim.FACILITY.value: key[0], Dim.SERVICE.value: key[1]}
        values = situation.ratio.to_dataarray().sel(at).values
        return np.atleast_1d(np.asarray(values, dtype=np.float64))

    rows = []
    for facility, service in after.offered:
        a, b = draws(after, (facility, service)), draws(before, (facility, service))
        without = summarise(b) if b is not None else None
        difference = summarise_difference(a, b) if a is not None and b is not None else None
        categories_a = _category_columns(coverage_category(a) if a is not None else None)
        categories_b = _category_columns(coverage_category(b) if b is not None else None)
        row: dict[str, Any] = {"facility_id": facility, "service_id": service}
        for name, s in (("without", without), ("difference", difference)):
            row[f"{name}_median"] = s.median if s else None
            row[f"{name}_low"] = s.low if s else None
            row[f"{name}_high"] = s.high if s else None
        row["changed_share"] = difference.changed_share if difference else None
        for name in COVERAGE_CATEGORIES:
            p = f"p_{name}"
            row[f"{p}_without"] = categories_b[p]
            row[f"{p}_difference"] = difference_of_shares(categories_a[p], categories_b[p])
        rows.append({**row, "unit": "coverage"})
    return rows


CHANGE_CAUSES = ("change", "trip", "hours", "capacity", "competition", "new_facility")
"""Columns of the run table ``change_causes`` (OQ-60): the change of supply and its parts."""


def _spread(draws: np.ndarray) -> tuple[float, float, float]:
    """Median, 5th and 95th percentile over the draws."""
    low, median, high = np.quantile(draws, [DEFAULT_INTERVAL[0], 0.5, DEFAULT_INTERVAL[1]])
    return float(median), float(low), float(high)


def _change_causes(
    causes: SupplyChangeCauses,
    core: Sequence[str],
    skipped: set[tuple[str, str, str]],
    travel: Mapping[str, ServiceTravel],
) -> list[dict[str, Any]]:
    """Rows of ``change_causes``: per core unit, lens, service and class (and ``total``).

    ``who_travels`` names whose trip the trip part is: the residents' to the facilities, or
    the staff's to the unit (R12; OQ-60 decision 4).

    Each part has its median and 5th–95th percentile over the draws; in every draw
    ``change = trip + hours + new_facility`` and ``hours = capacity + competition`` (OQ-60).
    ``new_facilities`` lists the facilities the scenario adds, each with what it gives the cell.
    """
    data = {name: getattr(causes, name).to_dataarray() for name in CHANGE_CAUSES}
    klass = Dim.CAR_ACCESS_CLASS.value
    fac = Dim.FACILITY.value
    added = None if causes.new_facilities is None else causes.new_facilities.to_dataarray()
    new_ids = [] if added is None else added.coords[fac].values.tolist()

    def spread(values: xr.DataArray, at: Mapping[str, str], car_class: str) -> tuple[float, ...]:
        cell = values.sel(at)
        cell = cell.sum(klass) if car_class == "total" else cell.sel({klass: car_class})
        return _spread(np.atleast_1d(np.asarray(cell.values, dtype=np.float64)))

    lenses = data["change"].coords[Dim.GROUP.value].values.tolist()
    services = data["change"].coords[Dim.SERVICE.value].values.tolist()
    classes = data["change"].coords[klass].values.tolist()
    rows = []
    for unit in core:
        for group in lenses:
            for service in services:
                if (unit, group, service) in skipped:
                    continue
                at = {Dim.UNIT.value: unit, Dim.GROUP.value: group, Dim.SERVICE.value: service}
                for car_class in [*classes, "total"]:
                    row: dict[str, Any] = {
                        "unit_id": unit,
                        "group_id": group,
                        "service_id": service,
                        "car_access_class": car_class,
                        "who_travels": travel[service].who_travels.value,
                    }
                    for name, values in data.items():
                        median, low, high = spread(values, at, car_class)
                        row[f"{name}_median"] = median
                        row[f"{name}_low"] = low
                        row[f"{name}_high"] = high
                    row["new_facilities"] = []
                    for facility in new_ids:
                        assert added is not None
                        median, low, high = spread(added, {**at, fac: facility}, car_class)
                        row["new_facilities"].append(
                            {"facility_id": facility, "median": median, "low": low, "high": high}
                        )
                    row["unit"] = "service units per week"
                    rows.append(row)
    return rows


CAUSE_SAMPLES = {
    "access_no_car": "cause_access_no_car",
    "access_car": "cause_access_car",
    "capacity_in_reach": "cause_capacity_in_reach",
}
"""Names of the causes' per-draw values stored next to the samples (R26); demand is
``estimated_demand``."""
GAP_STATE_SAMPLES = "gap_state"
"""Per-draw gap state next to the samples (R26): 0 Low, 1 Medium, 2 High, ``nan`` without one."""


def _explanations(
    area: StudyArea,
    demand: xr.DataArray,
    gap_ratio: xr.DataArray,
    weights: IndexedValues,
    functional: IndexedValues,
    share: xr.DataArray,
    core: Sequence[str],
    skipped: set[tuple[str, str, str]],
    point_unit: Mapping[str, str],
    point_share: Mapping[str, float],
    travel: Mapping[str, ServiceTravel],
) -> tuple[dict[str, tuple[dict[str, Any], ...]], list[CellSamples], dict[str, Any]]:
    """Why the gap is high, for every lens and service: counts in the draws (§4.4, R26; OQ-50).

    The what-if guide of the area comes from the same draws and states (OQ-61).

    Access and capacity in reach are computed per demand point and averaged over each unit's
    origins with their population shares (OQ-51 amended 2026-12-16), one case per unit and draw.

    Values of the causes per core unit and draw (OQ-50): demand; access without and with a car,
    the sums of the class weights over the facilities offering the service (staff weight for
    staff-travel services, R12); capacity in reach, ``Σ_f C_f · (a · w^car + (1 − a) · w^no_car)``.
    A skipped cell has no state. Returns the run tables ``gap_explanations``, ``gap_statements``
    and ``gap_what_if``, the per-draw values of the causes and the diagnostics (limits, terciles,
    draws used, lenses not explained).
    """
    unit, fac, group, klass, service, sample = (
        Dim.UNIT.value,
        Dim.FACILITY.value,
        Dim.GROUP.value,
        Dim.CAR_ACCESS_CLASS.value,
        Dim.SERVICE.value,
        Dim.SAMPLE.value,
    )
    wanted = set(core)
    core_points = [p for p in weights.labels(Dim.UNIT) if point_unit[str(p)] in wanted]
    w = weights.to_dataarray().sel({unit: core_points})
    offered = xr.DataArray(
        [
            [s in {str(x) for x in f.services} for s in w.coords[service].values.tolist()]
            for f in sorted(area.facilities, key=lambda f: f.id)
        ],
        dims=(fac, service),
        coords={
            fac: [str(f.id) for f in sorted(area.facilities, key=lambda f: f.id)],
            service: w.coords[service].values.tolist(),
        },
    ).reindex({fac: w.coords[fac].values.tolist()}, fill_value=False)
    w = w.where(offered, 0.0)
    a = share.sel({unit: core_points})
    mixed = a * w.sel({klass: "car"}) + (1 - a) * w.sel({klass: "no_car"})

    def per_unit(values: xr.DataArray) -> xr.DataArray:
        return _mean_by_unit(values, point_unit, point_share, core)

    values_of = {
        "demand": demand.sel({unit: list(core)}),
        "access_no_car": per_unit(w.sel({klass: "no_car"}).sum(fac)),
        "access_car": per_unit(w.sel({klass: "car"}).sum(fac)),
        "capacity_in_reach": per_unit((functional.to_dataarray() * mixed).sum(fac)),
    }
    ratio = gap_ratio.sel({unit: list(core)})
    explanation_rows: list[dict[str, Any]] = []
    statement_rows: list[dict[str, Any]] = []
    what_if_rows: list[dict[str, Any]] = []
    cause_samples: list[CellSamples] = []
    explained: list[dict[str, Any]] = []
    not_explained: list[dict[str, str]] = []
    for g in ratio.coords[group].values.tolist():
        for s in ratio.coords[service].values.tolist():
            at = {group: g, service: s}

            def table(values: xr.DataArray, at: Mapping[str, str] = at) -> np.ndarray:
                return np.asarray(values.sel(at).transpose(unit, sample).values, dtype=np.float64)

            r = table(ratio)
            for i, u in enumerate(core):
                if (u, g, s) in skipped:
                    r[i, :] = np.nan
            draws = CauseDraws(tuple(core), {c: table(values_of[c]) for c in CAUSES}, r)
            states, cuts = draws.states()
            for i, u in enumerate(core):
                if (u, g, s) in skipped:
                    continue
                gap_state = states[GAP_STATE][i].astype(np.float64)
                gap_state[gap_state < 0] = np.nan
                for name, values in (
                    *((name, draws.values[c][i]) for c, name in CAUSE_SAMPLES.items()),
                    (GAP_STATE_SAMPLES, gap_state),
                ):
                    cause_samples.append(
                        CellSamples(UnitId(u), GroupId(g), ServiceId(s), STATIC_TIME, name, values)
                    )
            lens = {"group_id": g, "service_id": s}
            n_draws = int((states[GAP_STATE] >= 0).sum())
            if n_draws == 0:
                not_explained.append(lens)
                continue
            explained.append(
                {
                    **lens,
                    "draws": n_draws,
                    "terciles": {c: [round(q, 6) for q in cuts[c]] for c in CAUSES},
                }
            )
            explanation_rows.extend({**lens, **row} for row in explain(draws.units, states))
            statement_rows.extend({**lens, **row} for row in state_causes(draws, states))
            staff = travel[s].who_travels is WhoTravels.STAFF
            what_if_rows.extend({**lens, **row} for row in what_if(states, staff_travel=staff))
    diagnostics = {
        "basis": "counts in the draws; relations between the causes provisional (OQ-50)",
        "gap_thresholds": list(GAP_RATIO_THRESHOLDS),
        "statement_limits": dataclasses.asdict(STATEMENT_LIMITS),
        "what_if_left_out_limit": LEFT_OUT_LIMIT,
        "explained": explained,
        "not_explained": not_explained,
    }
    tables = {
        "gap_explanations": tuple(explanation_rows),
        "gap_statements": tuple(statement_rows),
        "gap_what_if": tuple(what_if_rows),
    }
    return tables, cause_samples, diagnostics


EDGE_EFFECT_SHARE = 0.75
"""The smaller buffer limit of the edge-effect test, as a share of the hub's (OQ-28 decision 3)."""
EDGE_EFFECT_TOLERANCE = 0.1
"""The buffer is sufficient when the medians differ by less than this share of the width of the
90 % interval at the full limit (OQ-28 decision 3; definition decided 2026-12-16, #198)."""


def _municipality_ratio(
    samples: Sequence[CellSamples], core: Sequence[str]
) -> dict[str, npt.NDArray[np.float64]]:
    """Gap ratio of the municipality per service, draw by draw: Σ gap / Σ demand, all residents.

    Draws where the municipality has no demand are ``nan`` (no ratio; R21).
    """
    wanted = set(core)
    gaps: dict[str, list[npt.NDArray[np.float64]]] = {}
    demands: dict[str, list[npt.NDArray[np.float64]]] = {}
    for s in samples:
        if s.group != ALL_RESIDENTS or s.unit not in wanted:
            continue
        if s.indicator == "service_gap":
            gaps.setdefault(str(s.service), []).append(np.asarray(s.values, dtype=np.float64))
        elif s.indicator == "estimated_demand":
            demands.setdefault(str(s.service), []).append(np.asarray(s.values, dtype=np.float64))
    out = {}
    for service, parts in gaps.items():
        total = np.sum(demands[service], axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[service] = np.where(total > 0, np.sum(parts, axis=0) / total, np.nan)
    return out


def _smaller_buffer(area: StudyArea, limit_min: float) -> StudyArea:
    """The study area with its buffer chosen again at ``limit_min`` (OQ-28 decision 1).

    Core units and the facilities in core units are always kept; buffer units and facilities
    are kept when the travel-time rule selects them at the smaller limit. The network is kept
    whole, so travel times between the kept features do not change.
    """
    core = {u.id for u in area.core_units}
    chosen = travel_time_buffer(
        area.edges,
        {u: area.unit_nodes[u] for u in core},
        dict(area.unit_nodes),
        dict(area.facility_nodes),
        limit_min,
    )
    units = tuple(u for u in area.units if u.id in core or u.id in chosen.origins)
    kept_units = {u.id for u in units}
    facilities = tuple(
        f
        for f in area.facilities
        if area.facility_units.get(f.id) in core or f.id in chosen.facilities
    )
    kept_facilities = {f.id for f in facilities}
    return dataclasses.replace(
        area,
        units=units,
        unit_roles={u: r for u, r in area.unit_roles.items() if u in kept_units},
        unit_nodes={u: n for u, n in area.unit_nodes.items() if u in kept_units},
        facilities=facilities,
        facility_nodes={f: n for f, n in area.facility_nodes.items() if f in kept_facilities},
        facility_units={f: u for f, u in area.facility_units.items() if f in kept_facilities},
        origins=tuple(o for o in area.origins if o.unit in kept_units),
    )


def _edge_effect_test(
    area: StudyArea,
    full: Sequence[CellSamples],
    config: Mapping[str, Any],
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Is the buffer enough? The current situation again with 3/4 of the buffer limit (R3a).

    Same seed and draws (R23). Per service, the municipality's gap ratio for all residents:
    the buffer is sufficient when ``|median_full − median_smaller|`` is below 1/10 of the
    width of the 90 % interval at the full limit (OQ-28 decision 3; #198).
    """
    inputs = area.paper1
    if inputs is None or inputs.buffer_limit_min is None:
        raise ValueError("the edge-effect test needs the package's buffer limit")
    limit = inputs.buffer_limit_min
    smaller_limit = EDGE_EFFECT_SHARE * limit
    smaller = _smaller_buffer(area, smaller_limit)
    smaller = dataclasses.replace(
        smaller, paper1=dataclasses.replace(inputs, buffer_limit_min=None)
    )
    rerun = run_paper1_service_gap(smaller, None, config, seed, lambda _: None)
    core = [str(u.id) for u in area.core_units]
    ratio_full = _municipality_ratio(full, core)
    ratio_smaller = _municipality_ratio(rerun.samples, core)
    rows = []
    for service in sorted(ratio_full):
        a = ratio_full[service][np.isfinite(ratio_full[service])]
        b = ratio_smaller.get(service, np.array([]))
        b = b[np.isfinite(b)]
        if a.size == 0 or b.size == 0:
            continue
        low, median, high = np.quantile(a, [DEFAULT_INTERVAL[0], 0.5, DEFAULT_INTERVAL[1]])
        median_smaller = float(np.median(b))
        difference = float(median) - median_smaller
        threshold = EDGE_EFFECT_TOLERANCE * float(high - low)
        rows.append(
            {
                "service_id": service,
                "limit_min": limit,
                "smaller_limit_min": smaller_limit,
                "median": float(median),
                "low": float(low),
                "high": float(high),
                "median_smaller": median_smaller,
                "difference": difference,
                "threshold": threshold,
                "sufficient": abs(difference) < threshold,
                "units": len(area.units),
                "units_smaller": len(smaller.units),
                "facilities": len(area.facilities),
                "facilities_smaller": len(smaller.facilities),
            }
        )
    summary = {
        "limit_min": limit,
        "smaller_limit_min": smaller_limit,
        "sufficient": all(r["sufficient"] for r in rows),
        "services_not_sufficient": [r["service_id"] for r in rows if not r["sufficient"]],
        "modes": [m.value for m in BUFFER_MODES],
    }
    return rows, summary


@dataclass(frozen=True)
class _Point:
    """A demand point: an origin of a unit, or the unit itself (R13a; OQ-51)."""

    unit: str
    node: NodeId
    share: float
    zone: str | None


def _points(area: StudyArea, inputs: Paper1Inputs) -> dict[str, _Point]:
    """The demand points of the area, in a stable order (R13a; OQ-51 decision 6).

    Without an origins layer each unit is its own point, with its id and node, so results are
    the same as before origins existed.
    """
    if not area.origins:
        return {
            str(u.id): _Point(str(u.id), area.unit_nodes[u.id], 1.0, inputs.unit_zone.get(u.id))
            for u in sorted(area.units, key=lambda u: u.id)
        }
    # Origins of a unit on the same node have the same travel times: they merge into one point
    # with their shares added, named after the first (OQ-51 amended).
    merged: dict[tuple[str, NodeId], _Point] = {}
    names: dict[tuple[str, NodeId], str] = {}
    for o in sorted(area.origins, key=lambda o: (o.unit, o.id)):
        key = (str(o.unit), o.node)
        if key in merged:
            merged[key] = dataclasses.replace(merged[key], share=merged[key].share + o.share)
        else:
            zone = o.zone_type or inputs.unit_zone.get(o.unit)
            merged[key] = _Point(str(o.unit), o.node, o.share, zone)
            names[key] = o.id
    return {names[k]: point for k, point in merged.items()}


def _mean_by_unit(
    values: xr.DataArray,
    point_unit: Mapping[str, str],
    point_share: Mapping[str, float],
    units: Sequence[str],
) -> xr.DataArray:
    """Population-weighted mean over each unit's origins (OQ-46 decision 4; OQ-51 amended).

    ``values`` has a ``unit`` dimension of demand points; the result has one row per unit of
    ``units`` that has points, in that order.
    """
    dim = Dim.UNIT.value
    wanted = set(units)
    present = [p for p in values.coords[dim].values.tolist() if point_unit[p] in wanted]
    order = [u for u in units if u in {point_unit[p] for p in present}]
    if all(p == point_unit[p] for p in present):
        return values.sel({dim: order})
    w = xr.DataArray([point_share[p] for p in present], dims=dim, coords={dim: present})
    owner = xr.DataArray(
        [point_unit[p] for p in present], dims=dim, coords={dim: present}, name="owner"
    )
    weighted = (values.sel({dim: present}) * w).groupby(owner).sum(dim)
    total = w.groupby(owner).sum(dim)
    return (weighted / total).rename({"owner": dim}).sel({dim: order})


DISPROPORTION_FACTOR = 2.0
"""A part is named when its share of the unit's gap is at least this many times its share of
residents (OQ-51 amended 2026-12-16; a display threshold with this default)."""
DISPROPORTION_MIN_SHARE = 0.10
"""…and it holds at least this share of the unit's residents (same amendment)."""


def _origin_gaps(
    by_class: IndexedValues,
    supply: IndexedValues,
    points: Mapping[str, _Point],
    core: Sequence[str],
    skipped: set[tuple[str, str, str]],
) -> list[dict[str, Any]]:
    """Gap per origin of the core units with several origins, and its share of the unit's gap.

    Per origin, lens and service: demand, supply and gap (median and 5th–95th percentile), and
    the share of the unit's gap that falls on the origin, draw by draw (draws where the unit has
    no gap left out). ``disproportionate`` marks an origin whose median share of the gap is at
    least :data:`DISPROPORTION_FACTOR` times its share of residents, with at least
    :data:`DISPROPORTION_MIN_SHARE` of them (OQ-51 amended 2026-12-16).
    """
    wanted = set(core)
    several = {u for u in wanted if sum(1 for o in points.values() if o.unit == u) > 1}
    own = [p for p, o in points.items() if o.unit in several]
    if not own:
        return []
    per_point = service_gap(by_class, supply, core_units=own)
    unit_gap = service_gap(by_class, supply, unit_of={p: o.unit for p, o in points.items()})
    q = (DEFAULT_INTERVAL[0], 0.5, DEFAULT_INTERVAL[1])
    rows = []
    g_point = per_point.gap.to_dataarray()
    g_unit = unit_gap.gap.to_dataarray()
    d_point = per_point.demand_by_class.to_dataarray().sum(Dim.CAR_ACCESS_CLASS.value)
    s_point = per_point.supply_by_class.to_dataarray().sum(Dim.CAR_ACCESS_CLASS.value)
    for p in own:
        unit = points[p].unit
        for group in g_point.coords[Dim.GROUP.value].values.tolist():
            for service in g_point.coords[Dim.SERVICE.value].values.tolist():
                if (unit, group, service) in skipped:
                    continue
                at = {Dim.GROUP.value: group, Dim.SERVICE.value: service}
                gap = np.atleast_1d(g_point.sel({Dim.UNIT.value: p, **at}).values).astype(float)
                total = np.atleast_1d(g_unit.sel({Dim.UNIT.value: unit, **at}).values).astype(float)
                has = total > 0
                share_of_gap = (gap[has] / total[has]) if has.any() else np.array([])
                row: dict[str, Any] = {
                    "unit_id": unit,
                    "origin_id": p,
                    "group_id": group,
                    "service_id": service,
                    "population_share": points[p].share,
                }
                for name, values in (
                    ("demand", np.atleast_1d(d_point.sel({Dim.UNIT.value: p, **at}).values)),
                    ("supply", np.atleast_1d(s_point.sel({Dim.UNIT.value: p, **at}).values)),
                    ("gap", gap),
                ):
                    low, median, high = np.quantile(np.asarray(values, dtype=float), q)
                    row[f"{name}_median"] = float(median)
                    row[f"{name}_low"] = float(low)
                    row[f"{name}_high"] = float(high)
                if share_of_gap.size:
                    low, median, high = np.quantile(share_of_gap, q)
                    row.update(
                        gap_share_median=float(median),
                        gap_share_low=float(low),
                        gap_share_high=float(high),
                        disproportionate=bool(
                            points[p].share >= DISPROPORTION_MIN_SHARE
                            and median >= DISPROPORTION_FACTOR * points[p].share
                        ),
                    )
                else:
                    row.update(
                        gap_share_median=None,
                        gap_share_low=None,
                        gap_share_high=None,
                        disproportionate=False,
                    )
                rows.append(row)
    return rows


def _sum_by_unit(values: xr.DataArray, point_unit: Mapping[str, str]) -> xr.DataArray:
    """Sum over each unit's origins (supply and gap are sums, OQ-51 decision 3)."""
    dim = Dim.UNIT.value
    points = values.coords[dim].values.tolist()
    if all(p == point_unit[p] for p in points):
        return values
    owner = xr.DataArray([point_unit[p] for p in points], dims=dim, coords={dim: points})
    summed = values.groupby(owner.rename("owner")).sum(dim)
    return summed.rename({"owner": dim})


def _sum_causes_by_unit(
    causes: SupplyChangeCauses, point_unit: Mapping[str, str]
) -> SupplyChangeCauses:
    """The causes of a change of supply per unit: sums over its origins (OQ-60; OQ-51)."""
    out = {}
    for name in (*CHANGE_CAUSES, "new_facilities"):
        values = getattr(causes, name)
        if values is not None:  # no new facility
            data = _sum_by_unit(values.to_dataarray(), point_unit)
            out[name] = IndexedValues.from_dataarray(data)
    return SupplyChangeCauses(**out)


def _sel(values: IndexedValues, **labels: object) -> IndexedValues:
    """A subset of ``values`` by label, keeping the dims given as lists."""
    return IndexedValues.from_dataarray(values.to_dataarray().sel(labels))


def _coverage(
    ratio: IndexedValues,
    weights: IndexedValues,
    times: IndexedValues,
    draws: ParameterDraws,
    travel: Mapping[str, ServiceTravel],
    lenses: Sequence[str],
    core: Sequence[str],
    weight: WeightFunction,
) -> list[tuple[str, xr.DataArray]]:
    """Demand coverage of the core units per indicator (R14; OQ-46).

    Services residents travel to: one coverage per mode, with the mode's own weight. Staff-travel
    services: one coverage with the staff weight, the same in both classes (R12).
    """
    unit = Dim.UNIT.value
    out: list[tuple[str, xr.DataArray]] = []
    residents = [s for s, t in travel.items() if t.who_travels is WhoTravels.RESIDENTS]
    staff = [s for s, t in travel.items() if t.who_travels is WhoTravels.STAFF]
    if residents:
        per_mode = mode_weights(
            times,
            groups=lenses,
            services=residents,
            t0=_t0(draws, lenses, residents),
            weight=weight,
        )
        covered = demand_coverage(
            _sel(ratio, **{Dim.SERVICE.value: residents}), per_mode
        ).to_dataarray()
        for mode in _MODES:
            out.append(
                (
                    f"accessibility_{mode.value}",
                    covered.sel({Dim.MODE.value: mode.value, unit: list(core)}),
                )
            )
    if staff:
        staff_weights = _sel(
            weights,
            **{Dim.SERVICE.value: staff, Dim.CAR_ACCESS_CLASS.value: CarAccessClass.CAR.value},
        )
        covered = demand_coverage(
            _sel(ratio, **{Dim.SERVICE.value: staff}), staff_weights
        ).to_dataarray()
        out.append(("accessibility_staff", covered.sel({unit: list(core)})))
    return out


def _category_columns(category: CoverageCategory | None) -> dict[str, Any]:
    """The most likely coverage category and the share of draws in each (R14; OQ-46)."""
    shares = category.shares if category else (None, None, None)
    return {
        "category": category.category if category else None,
        **{f"p_{name}": share for name, share in zip(COVERAGE_CATEGORIES, shares, strict=True)},
    }


def _coverage_categories(
    coverage: Sequence[tuple[str, xr.DataArray]], skipped: set[tuple[str, str, str]]
) -> list[dict[str, Any]]:
    """Category of the demand coverage of each reported cell, from its draws (R14; OQ-46).

    The map colours a spatial unit by its most likely category (OQ-46 decision 5).
    """
    rows = []
    for name, values in coverage:
        for unit in values.coords[Dim.UNIT.value].values.tolist():
            for group in values.coords[Dim.GROUP.value].values.tolist():
                for service in values.coords[Dim.SERVICE.value].values.tolist():
                    if (unit, group, service) in skipped:
                        continue
                    draws = values.sel(
                        {Dim.UNIT.value: unit, Dim.GROUP.value: group, Dim.SERVICE.value: service}
                    ).values
                    rows.append(
                        {
                            "unit_id": unit,
                            "group_id": group,
                            "service_id": service,
                            "indicator": name,
                            **_category_columns(coverage_category(draws)),
                        }
                    )
    return rows


def _facility_coverage(
    ratio: IndexedValues,
    offered: Sequence[tuple[str, str]],
    unreached: Collection[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Facility coverage ``R_{f,s}`` per facility and service, summarised over draws (R14, R20).

    A facility that no demand reaches in some draw has no coverage (``None``) and is flagged,
    as R20 reports it.
    """
    data = ratio.to_dataarray()
    rows = []
    for facility, service in offered:
        values = np.atleast_1d(
            np.asarray(
                data.sel({Dim.FACILITY.value: facility, Dim.SERVICE.value: service}).values,
                dtype=np.float64,
            )
        )
        reached = (facility, service) not in unreached
        low, high = np.quantile(values, DEFAULT_INTERVAL) if reached else (None, None)
        category = coverage_category(values) if reached else None
        rows.append(
            {
                "facility_id": facility,
                "service_id": service,
                "reached": reached,
                **_category_columns(category),
                "mean": float(values.mean()) if reached else None,
                "median": float(np.median(values)) if reached else None,
                "low": float(low) if low is not None else None,
                "high": float(high) if high is not None else None,
                "unit": "coverage",
            }
        )
    return rows


def _by_facility(
    data: xr.DataArray, at: Mapping[str, str], facilities: Sequence[str]
) -> dict[Hashable, Any]:
    """Minutes per draw of each facility, for one unit and mode."""
    return {
        f: np.asarray(data.sel({**at, Dim.FACILITY.value: f}).values, dtype=np.float64)
        for f in facilities
    }


def _weighted_quantiles(
    values: npt.NDArray[np.float64], weights: npt.NDArray[np.float64], qs: Sequence[float]
) -> list[float]:
    """Return the quantiles ``qs`` of ``values`` weighted by ``weights``.

    Linear interpolation on the cumulative weights (centred on each value); equal weights give
    the usual quantiles up to interpolation.
    """
    order = np.argsort(values)
    v, w = values[order], weights[order]
    cum = (np.cumsum(w) - w / 2) / w.sum()
    return [float(np.interp(q, cum, v)) for q in qs]


def _pooled_nearest(
    outward: Mapping[str, Mapping[Hashable, Any]],
    back: Mapping[str, Mapping[Hashable, Any]],
    shares: Mapping[str, float],
    facilities: Sequence[str],
) -> dict[str, Any] | None:
    """The facility nearest for the most residents of a unit with several origins (OQ-51).

    Every origin and draw counts with the origin's share of residents. Returns the facility,
    the share of residents (over draws) for whom it is the nearest, its minutes there and back
    (weighted median, 5th and 95th percentile) and the origin whose median minutes are closest
    to the unit's median (the route shown), or ``None`` if nothing is reachable.
    """
    pts = list(outward)
    times = np.stack([np.stack([outward[p][f] for f in facilities]) for p in pts])  # P, F, n
    n = times.shape[2]
    weight = np.repeat(np.array([shares[p] for p in pts])[:, None], n, axis=1)  # P, n
    finite = np.isfinite(times)
    reach = finite.any(axis=1)  # P, n
    if not reach.any():
        return None
    nearest = np.argmin(np.where(finite, times, np.inf), axis=1)  # P, n
    counts = np.array([weight[(nearest == k) & reach].sum() for k in range(len(facilities))])
    k = int(np.argmax(counts))
    at_k = times[:, k, :]
    ok = np.isfinite(at_k)
    there = _weighted_quantiles(
        at_k[ok], weight[ok], (0.5, DEFAULT_INTERVAL[0], DEFAULT_INTERVAL[1])
    )
    way_back = np.stack([back[p][facilities[k]] for p in pts])
    okb = np.isfinite(way_back)
    returned = (
        _weighted_quantiles(
            way_back[okb], weight[okb], (0.5, DEFAULT_INTERVAL[0], DEFAULT_INTERVAL[1])
        )
        if okb.any()
        else [None, None, None]
    )
    medians = [float(np.median(at_k[i][ok[i]])) if ok[i].any() else np.inf for i in range(len(pts))]
    route = pts[int(np.argmin([abs(m - there[0]) for m in medians]))]
    return {
        "facility": facilities[k],
        "share": float(counts[k] / weight[reach].sum()),
        "there": there,
        "back": returned,
        "origin": route,
    }


def _nearest(
    access: Mapping[TravelDirection, IndexedValues],
    one_way: Mapping[TravelDirection, IndexedValues],
    travel: Mapping[str, ServiceTravel],
    offered: Sequence[tuple[str, str]],
    core: Sequence[str],
    points: Mapping[str, _Point],
    draws: ParameterDraws,
) -> list[dict[str, Any]]:
    """Nearest facility offering each service, per core unit and mode, both ways (R14; OQ-46).

    Residents' services: the way there is unit → facility; staff-travel services: facility →
    unit (R12). The way back is the reverse direction (one-way streets, slope; OQ-36). Car
    times vary by draw (traffic and parking, OQ-53): the facility is the nearest in the most
    draws, with the median and 5th–95th percentile of its minutes (maintainer, 2026-12-15). The
    way there includes parking at its destination; the way back does not. On foot each way has the
    slopes of its own direction (OQ-36).

    With several origins (OQ-51 amended 2026-12-16) the facility is the nearest for the most
    residents, each origin weighted by its share, and ``origin_id`` names the origin the route
    starts from. ``beyond_share`` is the share of residents (over draws) who reach no facility
    within the all-residents ``T₀`` of the mode (``t0_staff`` for staff-travel services), by the
    time the access weight takes: on foot the mean of both ways.
    """
    rows = []
    for service, how in travel.items():
        facilities = [f for f, s in offered if s == service]
        out_dir: TravelDirection
        back_dir: TravelDirection
        if how.who_travels is WhoTravels.RESIDENTS:
            out_dir, back_dir = "to_facility", "from_facility"
        else:
            out_dir, back_dir = "from_facility", "to_facility"
        reach = access[out_dir].to_dataarray()
        there, back = one_way[out_dir].to_dataarray(), one_way[back_dir].to_dataarray()
        for unit in core:
            own = [p for p, o in points.items() if o.unit == unit]
            for mode in _MODES:
                if how.who_travels is WhoTravels.RESIDENTS:
                    t0 = draws.find("t0", mode=mode.value, group=ALL_RESIDENTS, service=service)
                else:
                    t0 = draws.find("t0_staff", mode=mode.value, service=service)
                limit = draws.draws[t0.label] if t0 is not None else None
                weighed = {
                    p: _by_facility(
                        reach, {Dim.UNIT.value: p, Dim.MODE.value: mode.value}, facilities
                    )
                    for p in own
                }
                # By car the way there is the time the weight takes, parking included; on foot
                # the weight takes the mean of both ways and the way there is shown alone.
                outward = (
                    {
                        p: _by_facility(
                            there, {Dim.UNIT.value: p, Dim.MODE.value: mode.value}, facilities
                        )
                        for p in own
                    }
                    if mode is TransportMode.WALK
                    else weighed
                )
                returns = {
                    p: _by_facility(
                        back, {Dim.UNIT.value: p, Dim.MODE.value: mode.value}, facilities
                    )
                    for p in own
                }
                beyond = None
                if limit is not None and facilities:
                    total = 0.0
                    for p in own:
                        best = np.min(np.stack([weighed[p][f] for f in facilities]), axis=0)
                        total += points[p].share * float(np.mean(~(best <= limit)))
                    beyond = round(total, 6)
                row: dict[str, Any] = {
                    "unit_id": unit,
                    "service_id": service,
                    "mode": mode.value,
                    "who_travels": how.who_travels.value,
                    "beyond_share": beyond,
                }
                if own == [unit]:
                    best_one = nearest_facility_draws(outward[unit], returns[unit])
                    there_min = best_one.outward_min if best_one else (None, None, None)
                    back_min = (
                        best_one.return_min
                        if best_one and best_one.return_min
                        else (None, None, None)
                    )
                    row.update(
                        facility_id=str(best_one.facility) if best_one else None,
                        nearest_share=round(best_one.share, 6) if best_one else None,
                        origin_id=None,
                    )
                else:
                    pooled = _pooled_nearest(
                        outward, returns, {p: points[p].share for p in own}, facilities
                    )
                    there_min = tuple(pooled["there"]) if pooled else (None, None, None)
                    back_min = tuple(pooled["back"]) if pooled else (None, None, None)
                    row.update(
                        facility_id=pooled["facility"] if pooled else None,
                        nearest_share=round(pooled["share"], 6) if pooled else None,
                        origin_id=pooled["origin"] if pooled else None,
                    )
                row.update(
                    outward_min=there_min[0],
                    outward_low_min=there_min[1],
                    outward_high_min=there_min[2],
                    return_min=back_min[0],
                    return_low_min=back_min[1],
                    return_high_min=back_min[2],
                )
                rows.append(row)
    return rows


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
        scenario: ``None`` (the baseline) or a scenario (R28; #78): new facilities, capacity
            changes (a change of staff changes the staff hours in proportion), network changes
            and closed edges take effect, on the same draws as the baseline for the same seed;
            disruption severities (Paper 3) and population changes (#80) are recorded only.
        config: ``n_samples`` (int, 1–10000, default 1000): joint draws (R23); ``w_form``
            (``gaussian``, the default, or ``cutoff``): the form of the access weight in both
            steps of the allocation and in the demand coverage (R9, R10; OQ-3). ``cutoff`` is
            for sensitivity analysis only. The draws do not depend on it, so two runs with the
            same seed differ by the form alone (OQ-43).
        seed: The run's seed; the only source of randomness (ADR 0008).
        progress: Called with the completed fraction; may raise to cancel.

    Returns:
        Cells for core units, ``ALL`` and each group, every service: ``estimated_demand``,
        ``supply``, ``service_gap``, ``service_gap_ratio``, ``service_gap_car``,
        ``service_gap_no_car`` (mean and 5th–95th percentile; service units per week, the ratio
        a share), with their draws; the demand coverage ``accessibility_walk`` and
        ``accessibility_car`` (services residents travel to) or ``accessibility_staff``
        (staff-travel services), a share (R14). Tables ``capacity`` (source, level and
        bottleneck per facility and service), ``facility_coverage`` (``R_{f,s}`` per facility
        and service: mean, median, 5th–95th percentile; ``None`` and ``reached`` false when no
        demand reaches it, R20) and ``nearest_facility`` (per core unit, service and mode: the
        facility nearest in the most draws, that share, and the median and 5th–95th percentile
        of the minutes there and back, ``None`` when unreachable; OQ-53) and
        ``coverage_categories`` (per reported cell of each ``accessibility_*`` indicator: the
        most likely category and the share of draws in each, OQ-46); facility rows carry the
        same category columns; for a scenario, ``change_causes`` (per core unit, lens, service
        and car-access class or ``total``: the change of supply against the current situation
        on the same draws, shared by the symmetric rule into the trip to the facilities and
        hours per person at the facilities, these split into capacity and competition, and the
        supply of the facilities the scenario adds, together and one by one, each with its
        median and 5th–95th percentile; OQ-60). With a scenario, also one without changes, the
        draws of every cell in the current situation (``without``; ADR 0017, "Differences") and
        the tables ``effect_shares`` (per cell: the share of draws in each gap state and
        coverage category with and without the scenario, and their difference) and
        ``effect_facilities`` (per facility and service: the coverage without the scenario and
        the draw-by-draw differences);
        diagnostics with the parameter-set version, ``P1W``, the weight
        form, the traffic and parking parameters without a value (``car_time_defaults``),
        the slope function with the number of walking edges and of those without a slope, which
        count as flat (``walking_slope``; OQ-36),
        cells not computed, groups above all residents (R7), unreached facilities (R20),
        throughput warnings (R18) and the public transport note.

    Raises:
        ValueError: Without Paper 1 inputs, with ``n_samples`` out of range, an unknown
            ``w_form``, or with a new facility input without a source level.
        InputDataError: When the number of all residents is missing for a unit (OQ-6).
        ScenarioReferenceError: When the scenario names features that are not in the area.
        MissingParameterError: When all residents lack a parameter row they need (OQ-6).

    Spec: Spec 01 R1, R4–R12, R14–R23, §8.2; ADR 0021; OQ-2, OQ-3, OQ-5, OQ-6, OQ-28,
    OQ-36, OQ-42, OQ-43, OQ-46, OQ-49, OQ-60; ADR 0017 ("Differences").
    """
    given = scenario is not None
    inputs = area.paper1
    if inputs is None:
        raise ValueError(
            f"{PAPER1_MODEL_ID} needs the parameter set of the package (parameters/ layer)"
        )
    _check_total_population(area, inputs)
    if scenario is not None and not (
        scenario.interventions or scenario.facility_severities or scenario.network_disruption
    ):
        scenario = None  # a scenario without changes is the current situation (#198)
    base_area, base_inputs = area, inputs  # the current situation, for OQ-60 (#313)
    overlay = apply_overlay(area, scenario) if scenario is not None else None
    changed: dict[tuple[str, str], CapacityInputs] = {}
    added: dict[tuple[str, str], CapacityInputs] = {}
    if overlay is not None:
        # The scenario's overlay (R28; #78): new facilities, capacity changes, network changes
        # and closures; severities (Paper 3) and population changes (#80) are recorded only.
        after = {str(f.id): f for f in overlay.area.facilities}
        for change in overlay.changes:
            target = added if change.kind == "new" else changed
            if change.kind in ("new", "capacity"):
                for service in change.services:
                    target[(str(change.facility), str(service))] = after[
                        str(change.facility)
                    ].capacity[ServiceId(service)]
        new_zones = {
            FacilityId(fid): zone
            for (fid, _), _ in added.items()
            if (
                zone := inputs.unit_zone.get(
                    UnitId(str(overlay.area.facility_units[FacilityId(fid)]))
                )
            )
        }
        if new_zones:  # a new facility lies in the zone type of its unit (OQ-53)
            inputs = dataclasses.replace(
                inputs, facility_zone={**inputs.facility_zone, **new_zones}
            )
        area = dataclasses.replace(overlay.area, edges=open_edges(overlay))
    n = int(config.get("n_samples", 1000))
    if not 1 <= n <= _MAX_SAMPLES:
        raise ValueError(f"n_samples must be in [1, {_MAX_SAMPLES}]")
    w_form = config.get("w_form", BASELINE_WEIGHT_FORM)
    if w_form not in WEIGHT_FORMS:
        raise ValueError(f"w_form must be one of {sorted(WEIGHT_FORMS)}, not {w_form!r}")
    weight = WEIGHT_FORMS[w_form]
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
    core = [str(u.id) for u in sorted(area.core_units, key=lambda u: u.id)]
    facilities = [str(f.id) for f in sorted(area.facilities, key=lambda f: f.id)]
    groups = [str(g.id) for g in sorted(area.groups, key=lambda g: g.id)]
    lenses = [ALL_RESIDENTS, *groups]
    sample_labels = list(range(n))
    population_by_group = {str(u.id): u.population_by_group for u in area.units}
    # Demand points (R13a; OQ-51): the origins of each unit, or the unit itself with share 1.
    points = _points(area, inputs)
    point_ids = list(points)
    point_unit = {p: o.unit for p, o in points.items()}
    point_share = {p: o.share for p, o in points.items()}
    point_nodes = {p: o.node for p, o in points.items()}
    point_zone = {p: o.zone for p, o in points.items()}
    core_points = [p for p in point_ids if point_unit[p] in set(core)]
    progress(0.1)

    network: dict[TravelDirection, IndexedValues] = {
        d: _times(area, d, point_nodes, facilities) for d in ("to_facility", "from_facility")
    }
    times, one_way, car_defaults = _car_times(
        area, inputs, draws, point_nodes, point_zone, facilities, network
    )
    weights = _weights(times, draws, travel, lenses, weight)
    progress(0.4)

    # Demand inputs per unit, lens and service; car-access share per unit and lens. A group cell
    # whose parameter row is missing is not computed (ADR 0021); buffer group cells take no draws.
    skipped: dict[tuple[str, str, str], str] = {}
    pop = np.zeros((len(point_ids), len(lenses)))
    rate = np.zeros((len(point_ids), len(lenses), len(services), n))
    intensity = np.zeros((len(lenses), len(services), n))
    share = np.zeros((len(point_ids), len(lenses), n))
    for j, g in enumerate(lenses):
        for k, s in enumerate(services):
            try:
                intensity[j, k] = draws.resolve("intensity", group=g, service=s)
            except MissingParameterError:
                if g == ALL_RESIDENTS:
                    raise
                for u in core:
                    skipped.setdefault((u, g, s), "intensity")
    for i, point in enumerate(point_ids):
        # An origin holds its share of every group of its unit (OQ-51 decision 1).
        u = point_unit[point]
        where = {"unit": u, "municipality": _municipality(inputs, u)}
        for j, g in enumerate(lenses):
            if g != ALL_RESIDENTS and u not in core:
                continue
            pop[i, j] = point_share[point] * (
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
        for i, point in enumerate(point_ids):
            if point_unit[point] == u:
                rate[i, lenses.index(g), services.index(s)] = 0.0

    unit_group = {Dim.UNIT: point_ids, Dim.GROUP: lenses}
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

    functional, explanations, warnings, estimated = _capacity(
        area, inputs, draws, services_cfg, facilities, changed, added
    )

    def situation(
        capacity: IndexedValues,
        w: IndexedValues,
        minutes: Mapping[TravelDirection, IndexedValues],
        offers: Sequence[Mapping[str, Any]],
    ) -> tuple[_Situation, Allocation]:
        """Allocation, gap and coverage of one situation on the draws of the run."""
        shared_out = TwoStepAllocator().allocate(capacity, by_class, w)
        # Demand coverage per origin, then the population-weighted mean per unit (OQ-46 dec. 4).
        covered = [
            (name, _mean_by_unit(values, point_unit, point_share, core))
            for name, values in _coverage(
                shared_out.ratio,
                w,
                minutes["to_facility"],
                draws,
                travel,
                lenses,
                core_points,
                weight,
            )
        ]
        found = _Situation(
            gap=service_gap(
                by_class, shared_out.supply, unit_of=dict(point_unit.items()), core_units=core
            ),
            coverage=covered,
            ratio=shared_out.ratio,
            offered=sorted({(e["facility_id"], e["service_id"]) for e in offers}),
            unreached={(str(f), str(s)) for f, s in shared_out.unreached},
        )
        return found, shared_out

    now, allocation = situation(functional, weights, times, explanations)
    gap = now.gap
    before = now  # a scenario without changes is the current situation: differences of 0 (#43)
    causes: list[dict[str, Any]] = []
    if overlay is not None:
        # The current situation on the same draws: why the supply changes (OQ-60), and every
        # result without the scenario (ADR 0017, "Differences"; #43).
        base_facilities = [str(f.id) for f in sorted(base_area.facilities, key=lambda f: f.id)]
        base_network: dict[TravelDirection, IndexedValues] = {
            d: _times(base_area, d, point_nodes, base_facilities)
            for d in ("to_facility", "from_facility")
        }
        base_times, _, _ = _car_times(
            base_area, base_inputs, draws, point_nodes, point_zone, base_facilities, base_network
        )
        base_capacity, base_offers, _, _ = _capacity(
            base_area, base_inputs, draws, services_cfg, base_facilities
        )
        base_weights = _weights(base_times, draws, travel, lenses, weight)
        shared = share_supply_change(by_class, base_capacity, base_weights, functional, weights)
        causes = _change_causes(_sum_causes_by_unit(shared, point_unit), core, set(skipped), travel)
        before, _ = situation(base_capacity, base_weights, base_times, base_offers)
    progress(0.8)

    skipped_cells = set(skipped)
    reported = _samples(_reported(gap, now.coverage), skipped_cells)
    without = _samples(_reported(before.gap, before.coverage), skipped_cells) if given else None

    explanation_tables, cause_samples, explanation_diagnostics = _explanations(
        area,
        gap.demand_by_class.to_dataarray().sum(Dim.CAR_ACCESS_CLASS.value),
        gap.gap_ratio.to_dataarray(),
        weights,
        functional,
        xr.DataArray(
            share,
            dims=(Dim.UNIT.value, Dim.GROUP.value, Dim.SAMPLE.value),
            coords={
                Dim.UNIT.value: point_ids,
                Dim.GROUP.value: lenses,
                Dim.SAMPLE.value: sample_labels,
            },
        ),
        core,
        skipped_cells,
        point_unit,
        point_share,
        travel,
    )
    samples = (*reported, *cause_samples)

    above = [
        {
            "unit_id": a.unit,
            "group_id": a.group,
            "service_id": a.service,
            "draws": a.draws,
            "largest_excess": a.largest_excess,
        }
        for a in {  # per unit: its origins hold the same shares of every group (OQ-51)
            (point_unit[str(x.unit)], x.group, x.service): dataclasses.replace(
                x, unit=point_unit[str(x.unit)]
            )
            for x in estimate.above_total
        }.values()
        if a.unit in core and (a.unit, a.group, a.service) not in skipped_cells
    ]
    progress(1.0)
    scenario_diagnostics: dict[str, Any] = {}
    if overlay is not None:
        # Scenario D in words, one sentence per mode and percent (OQ-44); other network changes
        # edge by edge.
        slower, grouped = slower_roads(scenario) if scenario is not None else ([], frozenset())
        applied = (
            [f"{c.facility}: {c.detail}" for c in overlay.changes if c.kind in ("new", "capacity")]
            + slower
            + [r.detail for r in overlay.network if r.edge not in grouped or "->" not in r.detail]
        )
        if overlay.closed_edges:
            scenario_diagnostics["closed_edges"] = sorted(overlay.closed_edges)
            scenario_diagnostics["closed_modes"] = sorted(m.value for m in overlay.closed_modes)
            scenario_diagnostics["closed_directions"] = dict(
                sorted(overlay.closed_directions.items())
            )
        if applied:
            scenario_diagnostics["scenario_changes"] = applied
        # Placeholders without behaviour in this model: population changes (#80) and disruption
        # severities (a Paper 3 method). Listed so the run shows they were not applied.
        recorded = list(overlay.recorded) + [
            f"{c.facility}: {c.detail}" for c in overlay.changes if c.kind == "severity"
        ]
        if recorded:
            scenario_diagnostics["recorded_only"] = recorded
    edge_rows: list[dict[str, Any]] = []
    edge_summary: dict[str, Any] = {}
    if overlay is None and inputs.buffer_limit_min is not None:
        # Is the buffer enough? The current situation at 3/4 of its limit (OQ-28 decision 3).
        edge_rows, edge_summary = _edge_effect_test(area, samples, config, seed)
    return ModelResult(
        model_id=PAPER1_MODEL_ID,
        model_version=PAPER1_MODEL_VERSION,
        indicators=INDICATORS,
        cells=tuple(_cell(s) for s in reported),
        samples=samples,
        without=without,
        tables={
            "capacity": tuple(explanations),
            "facility_coverage": tuple(_facility_coverage(now.ratio, now.offered, now.unreached)),
            "nearest_facility": tuple(
                _nearest(times, one_way, travel, now.offered, core, points, draws)
            ),
            "coverage_categories": tuple(_coverage_categories(now.coverage, skipped_cells)),
            **explanation_tables,
            **(
                {
                    "origin_gaps": tuple(
                        _origin_gaps(by_class, allocation.supply, points, core, set(skipped))
                    )
                }
                if area.origins
                else {}
            ),
            **({"edge_effect_test": tuple(edge_rows)} if edge_summary else {}),
            **({"change_causes": tuple(causes)} if overlay is not None else {}),
            **(
                {
                    EFFECT_SHARES: tuple(_effect_shares(now, before, skipped_cells)),
                    EFFECT_FACILITIES: tuple(_effect_facilities(now, before)),
                }
                if given
                else {}
            ),
        },
        input_draws=tuple(
            InputDraws(row.parameter, dict(row.key), draws.draws[row.label]) for row in draws.rows
        ),
        diagnostics={
            "parameter_set_version": inputs.parameter_set_version,
            "reference_period": "P1W",
            "weight_form": w_form,
            "n_samples": n,
            "public_transport": NO_PUBLIC_TRANSPORT,
            # Parameters and zone types without a value: factor 1, parking 0 minutes (OQ-53).
            "car_time_defaults": car_defaults,
            # Slope function of walking times and the walking edges that count as flat (OQ-36).
            "walking_slope": walking_slope_record(area.edges),
            "not_computed": [
                {"unit_id": u, "group_id": g, "service_id": s, "parameter": p}
                for (u, g, s), p in sorted(skipped.items())
            ],
            "group_above_all_residents": above,
            "unreached_facilities": [
                {"facility_id": f, "service_id": s} for f, s in allocation.unreached
            ],
            "throughput_warnings": warnings,
            # OQ-45 (amended 2026-12-16): expert inputs and whether they were drawn (not when
            # the set has no width_expert row); the factor of expert ranges, 1 without a row.
            "estimated_inputs": estimated,
            "expert_widening": {"factor": draws.widening, "default": draws.widening_default},
            "coverage_categories": {
                "categories": list(COVERAGE_CATEGORIES),
                "thresholds": [round(t, 6) for t in COVERAGE_THRESHOLDS],
                "gap_ratio_thresholds": list(GAP_RATIO_THRESHOLDS),
                "basis": "OQ-7 provisional gap thresholds, mirrored (OQ-46)",
            },
            "explanation": explanation_diagnostics,
            **({"edge_effect_test": edge_summary} if edge_summary else {}),
            **scenario_diagnostics,
        },
    )


PAPER1_SERVICE_GAP = ModelSpec(
    id=PAPER1_MODEL_ID,
    version=PAPER1_MODEL_VERSION,
    description="Paper 1 service gap: 2SFCA with all-residents competition, Monte Carlo",
    diagnostic=False,
    default_config={"n_samples": 1000, "w_form": BASELINE_WEIGHT_FORM},
    run=run_paper1_service_gap,
    indicators=INDICATORS + FACILITY_INDICATORS,
    reads_parameter_set=True,
)
"""The registered Paper 1 model (Spec 01 §8.2)."""
