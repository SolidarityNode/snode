# 0005. Inference approach, CPT size and discretisation

- Status: Accepted (2026-12-09) for Paper 1; the Papers 2–3 variables stay open (OQ-11, OQ-15)
- Date: 2026-11-24
- Related: OQ-7, OQ-11, OQ-15, OQ-4

## Context

Continuous quantities (service gap ratio, Group Exposure, Service Loss, need-based gap, access deterrence) enter discrete BNs. Thresholds for Group Exposure and Service Loss are open (OQ-15); the relation between the deterministic Service Gap and its BN node is open (OQ-4). The non-take-up node has four three-state parents, giving 81 CPT rows (OQ-11), which is hard to elicit.

## Options to evaluate

1. **Fixed thresholds** per variable, documented in configuration (simple; sensitive to the cut points).
2. **Soft/virtual evidence** from the continuous value (likelihoods over states) instead of hard discretisation.
3. **Quantile-based** thresholds from the baseline distribution (data-driven; not comparable across areas).
4. For large CPTs: **intermediate nodes** (for example combining access deterrence and outside alternatives), **ranked nodes** or other parametric elicitation ([Fenton, Neil & Caballero, 2007](../specs/references.md#fenton2007)), or noisy-OR/MAX style models.
5. Exact inference (enumeration / variable elimination) vs sampling; with networks this small, exact is likely feasible.

## Questions to answer before deciding

- Which variables are discretised, with which states and thresholds, and who sets them (experts, data)?
- Hard vs soft evidence, and how this interacts with Monte Carlo (sample, then discretise?).
- How are implausible parent combinations flagged or skipped during elicitation (OQ-11)?
- Elicitation protocol: frequency format, number of experts, aggregation.

## Decision

For Paper 1 (OQ-7, decided 2026-12-09; details and reasons in [OQ-7](../specs/open-questions.md)):

1. **Order with Monte Carlo:** sample, compute, then classify each draw (OQ-4).
2. **Service gap:** fixed thresholds of the gap ratio, Low < 10 % ≤ Medium ≤ 30 % < High (option 1), provisional and versioned, recorded in each run; the sensitivity analysis moves them by ±5 points.
3. **Other BN nodes:** terciles of their draws over all core units of the run (option 3, applied to the draws rather than to the baseline).
4. **Hard evidence**, one state per node and draw (not option 2).
5. Zero demand: no state, not used for learning.

Not decided here: the inference engine (ADR 0004); CPT size, intermediate or ranked nodes and the elicitation protocol for Papers 2–3 (OQ-11, OQ-15).

## Consequences

- `P(SG)` and the BBN can be computed once the engine is chosen (#86, #89).
- Runs record the threshold version; results with different thresholds are never compared without saying so.
- The sensitivity analysis gains a threshold factor (#87).

## Amendment (2026-12-26): states without a network in Paper 1

Points 1, 2, 3 and 5 of the decision stay for Paper 1: the states now serve the explanations counted in the draws, not a Bayesian network (OQ-4, amended 2026-12-26). Point 4 (hard evidence) applies when a network is learned from draws.
