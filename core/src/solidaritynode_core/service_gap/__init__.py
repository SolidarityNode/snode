"""Service Gap and its BBN (Paper 1 §8–9).

The Service Gap is **unmet expressed need** (OQ-8): requests not fulfilled within the maximum
acceptable waiting time (OQ-26). Need never expressed is hidden need (Paper 2), so the two never
overlap. ``P(SG)`` comes from Monte Carlo on 2SFCA; the BBN's CPTs are learned from the same
draws and the BBN explains the gap (OQ-4 decided; Spec 01 R25, R26). Supply-related nodes stay
explicit as a computed result, next to every explanation (OQ-50). Implemented: the gap per
car-access class and origin, summed to the unit, and the gap ratio (:func:`service_gap`; Spec 01
R21, R22, R13a); the BBN of §4.4 with its states, CPTs learned from the draws, queries,
explanations and the what-if guide (:mod:`solidaritynode_core.service_gap.bbn`; R26, OQ-61;
#89, #322).
"""

from __future__ import annotations

from typing import Protocol

from solidaritynode_core.bayes import NetworkStructure
from solidaritynode_core.model import IndexedValues
from solidaritynode_core.service_gap.bbn import (
    LearnedNetwork,
    NetworkDraws,
    WhatIf,
    explain_units,
    gap_states,
    learn_network,
    tercile_states,
    what_if_rows,
)
from solidaritynode_core.service_gap.gap import ServiceGap, service_gap

__all__ = [
    "LearnedNetwork",
    "NetworkDraws",
    "ServiceGap",
    "ServiceGapCalculator",
    "ServiceGapDiscretiser",
    "ServiceGapNetworkBuilder",
    "WhatIf",
    "explain_units",
    "gap_states",
    "learn_network",
    "service_gap",
    "tercile_states",
    "what_if_rows",
]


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
    """Build the Paper 1 BBN (Spec 01 §4.4).

    Structure (OQ-50, provisional): Demand, Access without a car, Access with a car and Capacity
    in reach → Service gap state; Access without a car → Access with a car; both → Capacity in
    reach. CPTs are learned from the Monte Carlo draws and checked by experts; the BBN explains
    (OQ-4). Implemented by :func:`learn_network` (pgmpy, ADR 0004; states, ADR 0005).
    """

    def build(self) -> NetworkStructure:
        """Return the network structure with its CPTs."""
        ...
