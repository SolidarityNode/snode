<div align="center" markdown>

![SN Kintsugi logo: a teal bowl repaired with gold seams](assets/brand/logo.svg){ width="280" }

**SN Kintsugi** · version {{ platform_version }}

</div>

# SolidarityNode

**Open-source spatial probabilistic framework for social service accessibility, hidden need (κρυφή ανάγκη), vulnerability (τρωτότητα) and resilience (ανθεκτικότητα).**

!!! warning "Synthetic data only"
    Version **{{ platform_version }}** works end to end on **synthetic data** with placeholder values: **no result describes a real place**. The run of the current situation uses the first part of the Paper 1 method (`paper1-service-gap`): estimated demand, supply and the service gap. Scenarios that change something use the *diagnostic model* `diagnostic-v0`, which only checks the platform's mechanics. What comes next: [roadmap](roadmap.md).

## See it work

A short video of the platform on the synthetic demo data, with subtitles you can turn on or off:

<video controls preload="metadata" width="100%">
  <source src="assets/video/walkthrough-en.webm" type="video/webm">
  <track kind="subtitles" src="assets/video/walkthrough-en.vtt" srclang="en" label="English" default>
  Your browser cannot play the video. <a href="assets/video/walkthrough-en.webm">Download it</a>.
</video>

## Who it is for

| You are | Start with |
| --- | --- |
| **A municipality** considering the platform | [For municipalities](municipalities.md) |
| **Municipal staff** (analysts, viewers, administrators) | [User guide](user-guide/index.md) and [Concepts](concepts.md) |
| **Testers** of a pull request or release | [Testing (UAT)](uat/README.md) |
| **Researchers** reviewing the method | [Domain model](specs/00-domain-model.md), [open questions](specs/open-questions.md), [paper revisions](specs/paper-revisions.md) |
| **Developers** | [Architecture](architecture.md), [components](architecture/components.md), [decisions](adr/README.md), [contributing](../CONTRIBUTING.md) |

## What the platform does

- **Sign-in by e-mail** (link or code, no passwords) and three roles: viewer, analyst, administrator.
- **Study area on a map**: spatial units, facilities and the road network of the municipality and a buffer of neighbours, with a quality flag on every feature and an edge-effect warning where data on neighbours is missing.
- **"What if" scenarios**: change capacity, add a facility, degrade a facility, close a road (also one way only). Every change is a version; scenarios are private or shared.
- **Runs** in the background, reproducible: each records the data version, code, model, parameters and seed.
- **Results** by spatial unit, group and service, with uncertainty, in words as well as numbers; comparison and export (CSV, GeoPackage).
- **Data packages** with a preview of changes, update and rollback.
- **The hub**: national sources, onboarding of a municipality with a coverage matrix, facility imports, packages for each study area, and submissions from municipalities.

## What it does not do

- Only the first part of the Paper 1 method, for the current situation: scenarios that change something use the diagnostic model.
- No real data: everything is synthetic.
- No public transport in travel times, and no separate walking routes for people who cannot climb steps.
- No recording of service requests.

The order in which these come is on the [roadmap](roadmap.md).

## The method in brief

The framework has four connected parts ([domain model](specs/00-domain-model.md)):

```mermaid
flowchart LR
    P1["1. Accessibility, capacity,<br/>demand, service gap"] --> P2["2. Social susceptibility,<br/>hidden need, total need"]
    P1 --> P3
    P2 --> P3["3. Disruption scenarios, exposure,<br/>service loss, vulnerability"]
    P3 --> P4["4. Operations, dynamics,<br/>recovery, resilience"]
    OPS[("Anonymous request<br/>tickets")] --> P4
```

Which steps the platform computes today: [method overview](specs/method-status.md). Five ideas hold throughout ([Concepts](concepts.md#the-method-behind-the-results)):

- The **unit of analysis** is spatial unit × social group × service × time.
- **Vulnerability is not resilience**, and neither is risk.
- A **degraded facility is not lost service**: alternatives in the network count.
- **Observed demand is not need**: hidden need is estimated separately.
- **Results carry uncertainty**, never a single bare number.

## Principles

- **Open source**, with no closed editions.
- **No personal data of residents.** Operational data stays with the municipality.
- **Reproducibility**: every result can be reproduced exactly.
- **Transparency**: every dataset has a source and a processing note; every method decision is recorded.

## Open questions at a glance

The method has open questions; code never resolves them ([how they are handled](../CONTRIBUTING.md#how-open-questions-are-handled)). Counted from [`open-questions.md`](specs/open-questions.md):

<!-- BEGIN GENERATED: oq-counts (scripts/docs_indexes.py) -->
61 questions: **37 decided**, 5 partly decided, 1 proposed, **18 open**.
<!-- END GENERATED: oq-counts -->

Sources behind the decisions: [references](specs/references.md).
