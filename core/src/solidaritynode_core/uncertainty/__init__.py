"""Monte Carlo propagation of uncertainty (Paper 1 §11, Paper 2 §14, Paper 3 §22).

Joint draws from the parameter set and the Monte Carlo runner are implemented in
:mod:`solidaritynode_core.uncertainty.sampling` (Spec 01 R23, R24; ADR 0021). Summaries of
samples (mean, median, interval quantiles, totals from samples; ADR 0017) are implemented in
:mod:`solidaritynode_core.uncertainty.summary`.

Sample uncertain inputs and CPT parameters, run the model, collect ``P(·)`` or a distribution
(Spec 00 §5). Randomness always goes through an explicit :class:`numpy.random.Generator`
(AGENTS.md conventions). Outputs carry a ``sample`` dimension; uncertainty is never collapsed
silently (AGENTS.md invariant 6).
"""

from __future__ import annotations

from solidaritynode_core.uncertainty.sampling import (
    COMMON_QUANTILE_PARAMETERS,
    EXPERT_WIDENING,
    FAMILIES,
    ROW_SUMMARY_DRAWS,
    SHARE_PARAMETERS,
    MissingParameterError,
    MonteCarloResult,
    ParameterDraws,
    ParameterRow,
    ParameterSampler,
    ParameterSetSampler,
    describe_row,
    draw_row,
    expert_sigma,
    quantile_row,
    run_monte_carlo,
    widen_expert_row,
)
from solidaritynode_core.uncertainty.summary import (
    DEFAULT_INTERVAL,
    CellSummary,
    SampleSummary,
    TotalSummary,
    check_interval,
    summarise,
    summarise_result,
    summarise_total,
    summarise_totals,
)

__all__ = [
    "COMMON_QUANTILE_PARAMETERS",
    "DEFAULT_INTERVAL",
    "EXPERT_WIDENING",
    "FAMILIES",
    "ROW_SUMMARY_DRAWS",
    "SHARE_PARAMETERS",
    "CellSummary",
    "MissingParameterError",
    "MonteCarloResult",
    "ParameterDraws",
    "ParameterRow",
    "ParameterSampler",
    "ParameterSetSampler",
    "SampleSummary",
    "TotalSummary",
    "check_interval",
    "describe_row",
    "draw_row",
    "expert_sigma",
    "quantile_row",
    "run_monte_carlo",
    "summarise",
    "summarise_result",
    "summarise_total",
    "summarise_totals",
    "widen_expert_row",
]
