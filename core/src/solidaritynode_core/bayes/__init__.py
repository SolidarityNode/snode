"""Discrete Bayesian modelling interfaces (Papers 2–4; Spec 00 §5; OQ-7, OQ-16, OQ-27).

Interfaces only; Paper 1 uses no network (OQ-4, amended 2026-12-26). The engine is pgmpy, behind
these interfaces (ADR 0004, accepted 2026-12-10); discretisation, CPT size and the elicitation
protocol are open (OQ-7, ADR 0005). No CPT values, thresholds or inference algorithms live here.

Public API: :class:`DiscreteVariable`, :class:`ConditionalProbabilityTable`,
:class:`ElicitationJudgement`, :class:`CptElicitor`, :class:`NetworkStructure`,
:class:`InferenceEngine`, :class:`ParameterLearner`, :data:`Evidence`.
"""

from solidaritynode_core.bayes.interfaces import (
    ConditionalProbabilityTable,
    CptElicitor,
    DiscreteVariable,
    ElicitationJudgement,
    Evidence,
    InferenceEngine,
    NetworkStructure,
    ObservationTable,
    ParameterLearner,
    PriorStrength,
)

__all__ = [
    "ConditionalProbabilityTable",
    "CptElicitor",
    "DiscreteVariable",
    "ElicitationJudgement",
    "Evidence",
    "InferenceEngine",
    "NetworkStructure",
    "ObservationTable",
    "ParameterLearner",
    "PriorStrength",
]
