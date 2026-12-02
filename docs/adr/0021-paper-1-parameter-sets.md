# 0021. Parameter sets for Paper 1 (uncertain inputs and service configuration)

- Status: Accepted (principle, 2026-12-02); schema to be specified with the first Paper 1 slice
- Date: 2026-12-02
- Deciders: maintainer
- Related: OQ-3, OQ-4, OQ-5, OQ-6, OQ-24, OQ-25, OQ-42, OQ-45; ADR 0013, ADR 0017; Spec 01 §4.2, §8.3, R24

## Context

The Paper 1 model (Spec 01) needs uncertain parameters with a distribution and a source: demand rates for all residents and per group, intensity `k`, cut-offs `T₀` per mode (optionally per group and service), car access share `a`, productivity per capacity component, availability. It also needs service configuration: "who travels" (with the staff's mode and `T₀`) and the capacity components that apply to each service (OQ-5, OQ-42). A run must record which values it used (ADR 0017, "model and parameter version"). Values come from national or regional sources and expert judgement (usually prepared in the hub), but a municipality may have better local figures (for example its own activity reports).

## Options

1. **Data package and installation**: the hub ships defaults in the package, each with its source and source-ladder level; an installation may override any value locally, as a new version of its parameter set.
2. **Data package only**: values change only with a new package from the hub. Simple, but a municipality cannot use local knowledge without the hub.
3. **Installation only**: each municipality sets every value. No shared defaults; the same national source would be entered many times, with no common provenance.

## Decision

Option 1: **parameter sets live in the data package (hub defaults) and in the installation (local overrides).**

- Every value records its distribution (family and parameters, OQ-45), source and source-ladder level (OQ-3, OQ-5, OQ-42).
- The effective parameter set of an installation (package defaults plus local overrides) is versioned; every run records its version and it enters the run's input hash (ADR 0017).
- Local overrides are shown as such and never change the package; a new package version keeps the overrides and reports those whose package default changed.
- The demo packages ship a synthetic parameter set, labelled as placeholders (DP-001, DP-002).

## Consequences

- Needs a package layer or table for parameters (ADR 0013 format change, with DP-002 and DP-006), storage and a screen or import for overrides in the installation, and an extension of the run record.
- The schema (file layout, how a value is keyed by group, service, mode and area, allowed distribution families) is specified in the first Paper 1 story; until then no real values are entered.
- Revisit if hub defaults and local overrides diverge so much that runs of different municipalities are not comparable.
