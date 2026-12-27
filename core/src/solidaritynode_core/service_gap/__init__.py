"""Service Gap and its explanation (Paper 1 §8–9).

The Service Gap is **unmet expressed need** (OQ-8): requests not fulfilled within the maximum
acceptable waiting time (OQ-26). Need never expressed is hidden need (Paper 2), so the two never
overlap. ``P(SG)`` comes from Monte Carlo on 2SFCA, and the same draws explain it by counting:
Paper 1 uses no Bayesian network (OQ-4, amended; Spec 01 R25, R26). Supply stays explicit as a
computed result, next to every explanation (OQ-50). Implemented: the gap per car-access class and
origin, summed to the unit, and the gap ratio (:func:`service_gap`; Spec 01 R21, R22, R13a); the
states, the explanations per unit and area and the statements about a unit
(:mod:`solidaritynode_core.service_gap.explanation`; R26; #391); the what-if guide of the area
(:mod:`solidaritynode_core.service_gap.what_if`; OQ-61; #322).
"""

from __future__ import annotations

from typing import Protocol

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.service_gap.explanation import (
    STATEMENT_LIMITS,
    CauseDraws,
    StatementLimits,
    explain,
    gap_states,
    named_dependence,
    separation,
    state_causes,
    tercile_states,
)
from solidaritynode_core.service_gap.gap import ServiceGap, service_gap
from solidaritynode_core.service_gap.what_if import LEFT_OUT_LIMIT, what_if

__all__ = [
    "LEFT_OUT_LIMIT",
    "STATEMENT_LIMITS",
    "CauseDraws",
    "ServiceGap",
    "ServiceGapCalculator",
    "ServiceGapDiscretiser",
    "StatementLimits",
    "explain",
    "gap_states",
    "named_dependence",
    "separation",
    "service_gap",
    "state_causes",
    "tercile_states",
    "what_if",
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
