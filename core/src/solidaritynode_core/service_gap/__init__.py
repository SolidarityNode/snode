"""Service Gap and its BBN (Paper 1 §8–9). Interfaces only.

The Service Gap is **unmet expressed need** (OQ-8): requests not fulfilled within the maximum
acceptable waiting time (OQ-26). Need never expressed is hidden need (Paper 2), so the two never
overlap. ``P(SG)`` comes from Monte Carlo on 2SFCA; the BBN's CPTs are learned from the same
draws and the BBN explains the gap (OQ-4 decided; Spec 01 R25, R26). Thresholds are **open
(OQ-7)**. Supply-related nodes stay explicit in the BBN (Paper 1 §9).
"""

from __future__ import annotations

from typing import Protocol

from solidaritynode_core.bayes import NetworkStructure
from solidaritynode_core.model import IndexedValues

__all__ = ["ServiceGapCalculator", "ServiceGapDiscretiser", "ServiceGapNetworkBuilder"]


class ServiceGapCalculator(Protocol):
    """Deterministic Service Gap ``SG_{i,g,s}`` (Paper 1 §8)."""

    def gap(self, demand: IndexedValues, supply: IndexedValues) -> IndexedValues:
        """Return the gap in service units per week, dims ``(unit, group, service[, sample])``."""
        ...

    def gap_ratio(self, gap: IndexedValues, demand: IndexedValues) -> IndexedValues:
        """Return ``SG / D`` (dimensionless), same dimensions as ``gap``."""
        ...


class ServiceGapDiscretiser(Protocol):
    """Map the gap ratio to Low / Medium / High (Paper 1 §8; thresholds **OQ-7 open**)."""

    def discretise(self, gap_ratio: IndexedValues) -> IndexedValues:
        """Return states as :class:`~solidaritynode_core.model.LevelLMH` values, same dims."""
        ...


class ServiceGapNetworkBuilder(Protocol):
    """Build the Paper 1 §9 BBN.

    Structure: Population group → Demand; Accessibility; Infrastructure → Physical capacity →
    Functional capacity → Effective supply → Service Gap. CPTs are learned from the Monte Carlo
    draws of the 2SFCA model and checked by experts; the BBN explains (OQ-4 decided). Engine and
    discretisation: **OQ-7 (open)**.
    """

    def build(self) -> NetworkStructure:
        """Return the network structure with its CPTs."""
        ...
