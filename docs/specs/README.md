# Specifications

The specification is the **source of truth for the science** (AGENTS.md). If code and spec disagree, stop and flag it; do not silently pick one.

## State of the specification

<!-- BEGIN GENERATED: specs-index (scripts/docs_indexes.py) -->
| File | Title | State |
| --- | --- | --- |
| [`00-domain-model.md`](00-domain-model.md) | Domain model (v0 draft) | DRAFT for human review |
| [`01-accessibility-capacity.md`](01-accessibility-capacity.md) | Spec 01: Accessibility and service capacity (Paper 1) | DRAFT for review |
| [`method-status.md`](method-status.md) | Method overview: specified and implemented | living document, platform version 0.2 |
| [`open-questions.md`](open-questions.md) | Open questions | 51 questions: **22 decided**, 4 partly decided, 1 proposed, **24 open**. |
| [`paper-revisions.md`](paper-revisions.md) | Paper revision notes | living document |
| [`references.md`](references.md) | References | living document |
| [`source/README.md`](source/README.md) | Original paper texts | living document |
<!-- END GENERATED: specs-index -->

Open questions ([`open-questions.md`](open-questions.md), its summary table is the single source):
<!-- BEGIN GENERATED: oq-counts (scripts/docs_indexes.py) -->
51 questions: **22 decided**, 4 partly decided, 1 proposed, **24 open**.
<!-- END GENERATED: oq-counts -->

Per-paper specs: [`01-accessibility-capacity.md`](01-accessibility-capacity.md) (Paper 1, draft); not yet written: `02-hidden-need.md` (Paper 2), `03-vulnerability.md` (Paper 3), `04-resilience.md` (Paper 4). Paper 1 is tracked in the milestones [v0.3 Paper 1 Accessibility](https://github.com/SolidarityNode/snode/milestone/3) (method on synthetic data) and [v0.4 Paper 1 Application](https://github.com/SolidarityNode/snode/milestone/8) (first municipality); later papers get their milestones when they are planned ([roadmap](../roadmap.md)).

## Files

| File | Role |
| --- | --- |
| [`00-domain-model.md`](00-domain-model.md) | **The current model.** A digest of Papers 1–4: pipeline, notation (OQ-1), entities, the variable catalogue with each variable's kind (input, parameter, computed, evidence, BN node, output) and dimensions, and the module map for `core/`. Where it and a paper disagree, the paper wins and this file is corrected. |
| [`method-status.md`](method-status.md) | **Which steps are specified and which are implemented**: the single overview, with diagrams of the four papers and of the Paper 1 chain. |
| [`open-questions.md`](open-questions.md) | **Decisions and open questions, with full reasoning.** Every point the papers leave open is an `OQ-n` with status `open`, `partly decided` or `decided`. Decided entries keep the rationale, the rejected options and the spec impact. Code never resolves an open question. |
| [`paper-revisions.md`](paper-revisions.md) | **What changes in the method of each paper**, one line per change: section, what changes, why in one line, `OQ-n`. **Add a line whenever a decision changes the method**, so the papers and the implementation stay consistent. The full reasoning is in the OQ or ADR; draft wording for the papers stays outside the repository. |
| `NN-name.md` | Per-paper specs, written from the originals: `01-accessibility-capacity.md` (Paper 1), `02-hidden-need.md` (Paper 2), `03-vulnerability.md` (Paper 3), `04-resilience.md` (Paper 4). Paper 1 is drafted; Papers 2–4 are not yet written. |
| [`source/`](source/README.md) | Where the paper texts would be: they are **kept outside the repository** by the maintainer; only the README is here. |

## How a paper becomes a spec

1. The paper text stays outside the repository (see [`source/README.md`](source/README.md)); the spec states which version it was written from.
2. A per-paper spec `docs/specs/NN-name.md` restates the paper section by section, **in its own words** and in implementable form, without quoting it: definitions, inputs and outputs with units and dimensions, formulas **as decided**, and the paper section each item comes from (for example `Paper 1 §7`). It uses the OQ-1 notation.
3. Every per-paper spec ends with an **"Open questions"** section listing the `OQ-n` that affect it and what remains undefined.
4. When a decision is taken: update `open-questions.md` (status and reasoning), `paper-revisions.md` (one line per change), `00-domain-model.md` (model), the per-paper spec, and, if behaviour changes, the code and its docstrings.

## How code refers to the spec

- Every public type and function in `core` cites its source (for example `Paper 3 §15`, or `Spec 00 §4.4` where no paper section exists) in its docstring.
- Where code touches an open question, the docstring names it (`OQ-n`) and the behaviour stays undefined (an abstract interface or `NotImplementedError`).
- The variable catalogue in `core/src/solidaritynode_core/model/catalogue.py` mirrors Spec 00 §4; tests check that BN nodes, computed variables and scenario parameters stay distinct.
- Technical decisions go to ADRs in [`docs/adr/`](../adr/README.md).
