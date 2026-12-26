# 0004. BN/DBN library

- Status: Accepted (2026-12-10, #51)
- Date: 2026-11-24 (proposed); 2026-12-10 (accepted)
- Related: OQ-4, OQ-7, OQ-17, OQ-27, OQ-50; ADR 0005, ADR 0008; Spec 01 R26; AGENTS.md stack (pgmpy, "evaluate limits via ADR before committing")

## Context

Papers 1–3 need discrete Bayesian networks with posterior queries; Paper 1 learns the CPTs of its BBN from the Monte Carlo draws and uses the network to explain the gap (OQ-4, Spec 01 R26). Papers 2 and 4 need **parameter learning with an expert CPT as prior** (OQ-8, OQ-16, OQ-27); Paper 4 needs a **dynamic** BN (OQ-17). `core.bayes` defines the interfaces; this ADR picks the engine behind them.

## Options

1. **pgmpy** (MIT): Python; discrete BNs, variable elimination, Bayesian parameter estimation with BDeu or explicit Dirichlet pseudo-counts, two-slice dynamic BNs.
2. **pyAgrum** (LGPL-3.0 or MIT, at the user's choice): C++ core; BNs, two-slice dynamic BNs, learning with BDeu or a Dirichlet prior given as a network.
3. **pomegranate** (MIT): PyTorch-based Bayesian networks.
4. **Own implementation**: counts and exact enumeration with NumPy behind `core.bayes`.
5. Probabilistic programming (PyMC, NumPyro) for learning only, with one of the above for inference. Not benchmarked: Paper 1 learns from complete data, where counting is exact and a sampler adds nothing.

## Benchmark (2026-12-10)

Synthetic draws only; an **illustrative** network of five nodes with three states each (demand → gap; access and capacity → supply → gap), since the structure is OQ-50. Inputs and supply in terciles of their draws, the gap by the 10 % / 30 % thresholds (OQ-7). Joint draws as in R23. Versions: pgmpy 1.1.2, pyAgrum 3.5.0, pomegranate 1.1.2 (with PyTorch 2.15 CPU), NumPy 2.5; median of three runs in one process.

| | pgmpy | pyAgrum | pomegranate | Own (NumPy) |
| --- | --- | --- | --- | --- |
| Licence | MIT | LGPL-3.0 or MIT | MIT; needs PyTorch (Apache-2.0, BSD) | — |
| CPT learning with BDeu (ESS 10), 2 million rows | 0.39 s | 1.76 s | no prior available | 0.49 s |
| Time per explanation query | 0.31 ms | 0.12 ms | 2.85 ms | 0.005 ms |
| Answers against exact enumeration | exact (difference 1e-16) | exact (1e-16) | approximate (6e-8, loopy belief propagation) | exact |
| Expert CPT as Dirichlet prior (OQ-27) | yes (checked) | yes (checked; prior given as a network) | one pseudo-count for all cells | to write |
| Soft (virtual) evidence | yes | yes | no | to write |
| Dynamic BN (Paper 4, OQ-17) | yes, two slices (checked: learning from a weekly series, forward inference equal to the exact forward algorithm) | yes, two slices | no (hidden Markov models and Markov chains only) | to write |
| Heavy dependencies | none (PyTorch is optional) | none (binary wheel) | PyTorch | none |

**Scale.** In one fresh process per run, pgmpy learned the BDeu CPTs of the five-node network from 2, 5 and 10 million rows in 2.9, 4.0 and 6.1 s, with a peak memory of 0.6, 0.8 and 1.3 GB (most of it the synthetic data generator). That is a fixed start-up cost of about 2 s per process, then about 2.5 million rows per second; within one process (as in the table) 2 million rows take 0.4 s. A network has one row per core cell and draw (Spec 01 R26: unit × group per service):

| Case (assumptions) | Rows per network | Learning, one network |
| --- | --- | --- |
| Demo: 6 core units × 5 lenses (4 groups and all residents) × 2,000 draws | 60,000 | under 0.1 s after start-up |
| A municipality: 50 core ΤΚ × 5 lenses × 2,000 draws | 500,000 | about 0.2 s |
| A large study area: 500 core ΤΚ × 5 × 10,000 draws | 25 million | about 10 s, 2–3 GB |

With one network per service, a run learns as many networks as services. Explanation queries are few per network (every combination of a few evidence states, a few hundred at most) and take well under a second in total. The BBN is therefore not the bottleneck of a run; the Monte Carlo computation of the 2SFCA is.

## Decision

**pgmpy, behind the `core.bayes` interfaces, at a pinned version.**

- It covers what the four papers need: exact inference, CPT learning from complete data with BDeu or an expert CPT as Dirichlet prior, soft evidence, and two-slice dynamic BNs.
- MIT licence, no heavy dependency (PyTorch is an optional extra and is not installed).
- It was already the stack's initial choice.

The own NumPy implementation of the benchmark stays in the tests as an exact reference for the CPTs and the queries.

## Consequences

- `core` gains `pgmpy` (MIT) as a dependency with the story that implements the interfaces (#89); the version is pinned in `core/uv.lock`, because pgmpy's API changes between versions (in 1.1 `fit` no longer takes `state_names`). In 1.1.2 it brings about 40 packages, all under permissive licences (MIT, BSD, Apache-2.0, PSF) except `tqdm` (MPL-2.0 and MIT), which is compatible with AGPL-3.0; `make licenses` checks them. Among them are scikit-learn, statsmodels and `huggingface_hub` (with an HTTP client), used by pgmpy for features we do not call; #89 checks that `core` still imports no web framework or database driver (`core/tests/test_package.py`) and that nothing in `core.bayes` opens a network connection.
- Nothing outside `core.bayes` imports pgmpy, so pyAgrum (the second choice: faster queries, mature dynamic BNs, C++ core) can replace it in one place.
- **Dynamic BNs are two-slice** (first-order: a week depends on the previous week only). A longer memory in Paper 4 (for example accumulated unmet need) needs an extra node that carries the earlier value; the two time scales of Paper 4 (week, hour) are two separate networks.
- Structure (OQ-50), discretisation (ADR 0005, OQ-7) and the elicitation protocol (OQ-45) are decided elsewhere; this ADR only picks the engine.

## Amendment (2026-12-26): the engine serves Papers 2 to 4

Paper 1 explains the service gap by counting in the Monte Carlo draws and uses no Bayesian network (OQ-4, amended 2026-12-26). The choice of pgmpy stands for Papers 2 to 4, whose needs (parameter learning with a prior, a dynamic network) are those compared above. `core.bayes` and its interfaces stay.
