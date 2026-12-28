"""Accessibility: travel times, access weights, group- and mode-specific accessibility.

Implements Paper 1 §5 and (later) the disrupted network of Paper 3 §7–10 (Spec 01 §4.3).
Implemented: the access weight ``w(T)``, Gaussian with cut-off ``T₀`` and the plain cut-off for
sensitivity analysis (:func:`gaussian_weight`, :func:`cutoff_weight`; OQ-3, Spec 01 R9, R10),
and the directed network with travel times in a stated direction and its connectivity check
(:func:`directed_graph`, :func:`travel_times`, :func:`shortest_route`, :func:`nearest_times`,
:func:`reach_problems`;
ADR 0024, Spec 01 R13), ``T₀`` by level, car-access classes and staff-travel services
(:func:`resolve_t0`, :func:`class_weights`, :func:`staff_weight`, :func:`access_weights`; OQ-3,
OQ-5, OQ-52, Spec 01 R9, R11, R12), and the study-area buffer by travel time
(:func:`travel_time_buffer`; OQ-28, Spec 01 R2), and the accessibility indicator, demand
coverage per mode with the nearest facility (:func:`mode_weights`, :func:`demand_coverage`,
:func:`nearest_facility`; OQ-46, Spec 01 R14), and slope in walking times
(:func:`slope_factor`, :func:`mean_both_ways`; OQ-36, Spec 01 R13). Interfaces only for the rest.
Decided: steps for the mobility-limited group (OQ-36, #92), public transport from timetables
(OQ-52, #94). Open: network data sources (ADR 0009).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from solidaritynode_core.accessibility.buffer import (
    BUFFER_MODES,
    TravelTimeBuffer,
    travel_time_buffer,
)
from solidaritynode_core.accessibility.classes import (
    NO_PUBLIC_TRANSPORT,
    CarAccessClass,
    MissingT0Error,
    ServiceTravel,
    T0Key,
    WhoTravels,
    access_weights,
    class_weights,
    resolve_t0,
    staff_weight,
)
from solidaritynode_core.accessibility.coverage import (
    COVERAGE_CATEGORIES,
    COVERAGE_THRESHOLDS,
    GAP_RATIO_THRESHOLDS,
    CoverageCategory,
    NearestFacility,
    NearestFacilityDraws,
    coverage_category,
    demand_coverage,
    mode_weights,
    nearest_facility,
    nearest_facility_draws,
)
from solidaritynode_core.accessibility.find_service import (
    ServiceOption,
    Suggestion,
    coverage_burden,
    suggest_facility,
)
from solidaritynode_core.accessibility.network import (
    ClosureDirection,
    ReachProblem,
    TravelDirection,
    directed_graph,
    nearest_times,
    reach_problems,
    shortest_route,
    strong_components,
    travel_times,
)
from solidaritynode_core.accessibility.slope import (
    SLOPE_FUNCTION,
    mean_both_ways,
    slope_factor,
    slope_may_count_twice,
    walking_slope_record,
)
from solidaritynode_core.accessibility.traffic import car_travel_times
from solidaritynode_core.accessibility.weight import (
    BASELINE_WEIGHT_FORM,
    WEIGHT_FORMS,
    cutoff_weight,
    gaussian_weight,
)
from solidaritynode_core.model import (
    Facility,
    IndexedValues,
    PopulationGroup,
    Scenario,
    SpatialUnit,
    TransportMode,
)

__all__ = [
    "BASELINE_WEIGHT_FORM",
    "BUFFER_MODES",
    "COVERAGE_CATEGORIES",
    "COVERAGE_THRESHOLDS",
    "GAP_RATIO_THRESHOLDS",
    "NO_PUBLIC_TRANSPORT",
    "SLOPE_FUNCTION",
    "WEIGHT_FORMS",
    "AccessWeight",
    "AccessibilityModel",
    "CarAccessClass",
    "ClosureDirection",
    "CoverageCategory",
    "MissingT0Error",
    "NearestFacility",
    "NearestFacilityDraws",
    "ReachProblem",
    "ServiceOption",
    "ServiceTravel",
    "Suggestion",
    "T0Key",
    "TravelDirection",
    "TravelTimeBuffer",
    "TravelTimeModel",
    "WhoTravels",
    "access_weights",
    "car_travel_times",
    "class_weights",
    "coverage_burden",
    "coverage_category",
    "cutoff_weight",
    "demand_coverage",
    "directed_graph",
    "gaussian_weight",
    "mean_both_ways",
    "mode_weights",
    "nearest_facility",
    "nearest_facility_draws",
    "nearest_times",
    "reach_problems",
    "resolve_t0",
    "shortest_route",
    "slope_factor",
    "slope_may_count_twice",
    "staff_weight",
    "strong_components",
    "suggest_facility",
    "travel_time_buffer",
    "travel_times",
    "walking_slope_record",
]


class TravelTimeModel(Protocol):
    """Compute travel times ``T_if^{g,m}`` (Paper 1 §5; OQ-1 notation).

    Implementations hold the per-mode networks (road, pedestrian, public transport) and the
    DEM (Spec 00 §3).
    """

    def travel_times(
        self,
        units: Sequence[SpatialUnit],
        facilities: Sequence[Facility],
        groups: Sequence[PopulationGroup],
        modes: Sequence[TransportMode],
        scenario: Scenario | None = None,
    ) -> IndexedValues:
        """Return travel times from each unit to each facility.

        Args:
            units: Origins ``i``.
            facilities: Destinations ``f``.
            groups: Groups ``g`` (travel speed may depend on the mobility profile).
            modes: Modes ``m``.
            scenario: If given, use the disrupted network ``Network^D`` (Paper 3 §7–10).

        Returns:
            Minutes, dims ``(unit, facility, group, mode)``; unreachable pairs as ``inf``.
        """
        ...


class AccessWeight(Protocol):
    """Access weight ``w(T)`` converting time to a weight (Paper 1 §5; OQ-3 decided; Spec 01 R9).

    Gaussian decay with cut-off: ``w(T) = [exp(-T²/(2T₀²)) - exp(-1/2)] / [1 - exp(-1/2)]`` for
    ``T ≤ T₀``, else 0. ``T₀`` per mode, optionally per group and service, uncertain. A plain
    cut-off is an alternative for sensitivity analysis only (Spec 01 R10). The element-wise
    forms are :func:`gaussian_weight` and :func:`cutoff_weight`; ``T₀`` by level is
    :func:`resolve_t0`, and :func:`access_weights` gives the weights per car-access class.
    """

    def weight(self, travel_times: IndexedValues) -> IndexedValues:
        """Return weights with the same dimensions as ``travel_times`` (dimensionless)."""
        ...


class AccessibilityModel(Protocol):
    """Group- and mode-specific accessibility ``Accessibility_i^{g,m}`` (Paper 1 §5).

    Modes combine through car-access classes (OQ-5 decided; Spec 01 R11): with a car, the
    better of car and walking; without, the better of walking and public transport. The
    indicator is the demand coverage per mode (OQ-46 decided; Spec 01 R14), computed by
    :func:`demand_coverage`.
    """

    def accessibility(self, weights: IndexedValues) -> IndexedValues:
        """Return accessibility per unit, group and mode.

        Args:
            weights: ``w(T_if^{g,m})``, dims ``(unit, facility, group, mode)``.

        Returns:
            Dims ``(unit, group, mode)``; a share (demand coverage, OQ-46).
        """
        ...
