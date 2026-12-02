"""Accessibility: travel times, access weights, group- and mode-specific accessibility.

Implements (later) Paper 1 §5 and the disrupted network of Paper 3 §7–10 (Spec 01 §4.3).
Interfaces only. Decided: Gaussian access weight with cut-off ``T₀`` (OQ-3), car-access classes
and "who travels" (OQ-5), group travel time (OQ-36). Open: the accessibility indicator mapped
(OQ-46), network data sources (ADR 0009).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from solidaritynode_core.model import (
    Facility,
    IndexedValues,
    PopulationGroup,
    Scenario,
    SpatialUnit,
    TransportMode,
)

__all__ = ["AccessWeight", "AccessibilityModel", "TravelTimeModel"]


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
    cut-off is an alternative for sensitivity analysis only (Spec 01 R10).
    """

    def weight(self, travel_times: IndexedValues) -> IndexedValues:
        """Return weights with the same dimensions as ``travel_times`` (dimensionless)."""
        ...


class AccessibilityModel(Protocol):
    """Group- and mode-specific accessibility ``Accessibility_i^{g,m}`` (Paper 1 §5).

    Modes combine through car-access classes (OQ-5 decided; Spec 01 R11): with a car, the
    better of car and walking; without, the better of walking and public transport. The
    indicator itself is **OQ-46 (open)**.
    """

    def accessibility(self, weights: IndexedValues) -> IndexedValues:
        """Return accessibility per unit, group and mode.

        Args:
            weights: ``w(T_if^{g,m})``, dims ``(unit, facility, group, mode)``.

        Returns:
            Dims ``(unit, group, mode)``; units of measure depend on OQ-46.
        """
        ...
