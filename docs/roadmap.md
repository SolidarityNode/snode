# Roadmap

> The order of work and what each step gives users. The **live** state (issues, who works on what, what is done) is on GitHub, never copied here: the [Kintsugi board](https://github.com/orgs/SolidarityNode/projects/6) and the [milestones](https://github.com/SolidarityNode/snode/milestones).

```mermaid
flowchart LR
    F["1. Platform foundation<br/>v0.1"] --> H["2. Hub onboarding<br/>v0.2"]
    H --> P1["3. Paper 1, v0.3<br/>method on synthetic data"]
    P1 --> P1A["4. Paper 1, v0.4<br/>application in a municipality"]
    P1A --> P2["5. Paper 2<br/>hidden need"]
    P2 --> P3["6. Paper 3<br/>vulnerability"]
    P3 --> P4["7. Paper 4<br/>operations, resilience,<br/>forecasting"]
```

Each paper step starts only when its open questions are decided ([open questions](specs/open-questions.md)) and its per-paper spec is written ([specifications](specs/README.md)). Steps that are planned have a minor version and a milestone with the same name (v0.1 to v0.4). Later steps get their version and milestone when they are planned, and a paper may need more than one step, as Paper 1 does.

| Step | What it delivers for users | Milestone | Issues |
| --- | --- | --- | --- |
| **1. Platform foundation** (0.1.0) | Sign-in and roles; the study area on a map with data quality and edge-effect warnings; versioned "what if" scenarios; background runs with progress, cancel and full reproducibility; results with uncertainty, comparison and export; data packages with preview, update and rollback. Results come from the diagnostic model only. | [v0.1 Platform foundation](https://github.com/SolidarityNode/snode/milestone/1) | [board](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=milestone%3A%22v0.1+Platform+foundation%22) |
| **2. Hub onboarding** (v0.2) | The hub role: national sources, step-by-step onboarding of a municipality with a coverage matrix, facility imports from Excel, CSV or GeoPackage with an error report, publication of packages, and a notice to neighbours whose data improves. | [v0.2 Hub onboarding](https://github.com/SolidarityNode/snode/milestone/2) | [board](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=milestone%3A%22v0.2+Hub+onboarding%22) |
| **3. Paper 1: accessibility and capacity, method** (v0.3) | The whole Paper 1 functionality on the synthetic demo data: travel times by group and mode; supply per area with shared facilities (2SFCA); the **service gap** by group and by car access, with its interval and its reason (capacity, access or demand); what-if scenarios; uncertainty, sensitivity, and the **Bayesian network** that explains the gap (its structure, learned from the simulation). Not yet research results. | [v0.3 Paper 1 Accessibility](https://github.com/SolidarityNode/snode/milestone/3) | [board](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=milestone%3A%22v0.3+Paper+1+Accessibility%22) · [label `paper:1`](https://github.com/SolidarityNode/snode/issues?q=label%3Apaper%3A1) |
| **4. Paper 1: application in a municipality** (v0.4) | Real open data for a first study area (population, network, elevation, facilities and capacities, parameters with their sources), each with its processing note; the decisions that need real data (group definitions and demand rates, input distributions, spatial unit, neighbours without data); expert review of the Bayesian network; the **first research results**. | [v0.4 Paper 1 Application](https://github.com/SolidarityNode/snode/milestone/8) | [board](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=milestone%3A%22v0.4+Paper+1+Application%22) · [label `paper:1`](https://github.com/SolidarityNode/snode/issues?q=label%3Apaper%3A1) |
| **5. Paper 2: hidden need** (version set when planned) | The share of each group with need that is never expressed, with an interval; maps of where recorded demand underestimates need. | created when the step is planned | [label `paper:2`](https://github.com/SolidarityNode/snode/issues?q=label%3Apaper%3A2) |
| **6. Paper 3: vulnerability** (version set when planned) | What each group loses when facilities degrade or roads close, given the alternatives; maps at standard reference scenarios; how many people are affected and how deeply. | created when the step is planned | [label `paper:3`](https://github.com/SolidarityNode/snode/issues?q=label%3Apaper%3A3) |
| **7. Paper 4: operations, resilience and forecasting** (version set when planned) | Anonymous request logging (after the privacy rules, ADR 0010); operational indicators and facility states; monitoring of recovery and **resilience** by area, group and service; estimates that learn from real operation; **forecasting**: the current picture, an estimate of the present and forecasts (weekly for daily operations, up to a month ahead; hourly in a crisis), **risk maps** from hazard forecasts and conditional forecasts ("if a heatwave comes"), always with uncertainty and as decision support, never automatic action (OQ-31 to OQ-34). | created when the step is planned | [label `paper:4`](https://github.com/SolidarityNode/snode/issues?q=label%3Apaper%3A4) |

What each step means for the method: [domain model](specs/00-domain-model.md) and [paper revisions](specs/paper-revisions.md). What changed in each release: [changelog](../CHANGELOG.md).
