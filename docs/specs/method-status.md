# Method overview: specified and implemented

> **Status: living document, platform version 0.2.** The single overview of which steps of the method are specified and which are implemented. Other pages link here and do not repeat it. The method itself is in the [domain model](00-domain-model.md) and the per-paper specs; plans are on the [roadmap](../roadmap.md).

Each step has one of four states:

| State | Meaning |
| --- | --- |
| **implemented** | the platform computes it, with tests; it may still be unused by results |
| **partly implemented** | some of it is computed; the table says which part |
| **specified** | a spec states it; no code computes it yet |
| **not specified** | no per-paper spec exists yet |

A step may also depend on an **open question** (`OQ-n`, [open questions](open-questions.md)); the code does not resolve it.

## The four papers

```mermaid
flowchart LR
    P1["Paper 1<br/>accessibility, capacity,<br/>demand, service gap<br/><i>specified (Spec 01),<br/>partly implemented</i>"] --> P2["Paper 2<br/>hidden need<br/><i>not specified</i>"]
    P1 --> P3
    P2 --> P3["Paper 3<br/>vulnerability<br/><i>not specified</i>"]
    P3 --> P4["Paper 4<br/>operations, resilience<br/><i>not specified</i>"]
    class P1 partly
    class P2,P3,P4 notspec
    classDef partly fill:#fff4cc,stroke:#8a6d00
    classDef notspec fill:#f2f2f2,stroke:#999,stroke-dasharray: 4 3
```

Papers 2 to 4 are summarised in the [domain model](00-domain-model.md) (§1, §4.2 to §4.4); their own specs are not written. Their order of work is on the [roadmap](../roadmap.md).

## Paper 1, step by step

The chain of [Spec 01 §2](01-accessibility-capacity.md#2-summary-as-amended-by-the-decisions), with the state of each step. Green: implemented; yellow: partly implemented; white: specified; a dashed border: depends on an open question.

```mermaid
flowchart LR
    subgraph IN["Inputs: data package and parameter set"]
        POP["Population<br/>all residents; per group<br/><i>implemented</i>"]
        NET["Directed network per mode<br/><i>implemented</i>"]
        FAC["Facilities and capacity inputs<br/><i>implemented</i>"]
        PAR["Uncertain parameters<br/><i>implemented (placeholders);<br/>distributions OQ-45</i>"]
    end
    NET --> TT["Travel times per mode<br/><i>partly implemented</i>"]
    TT --> W["Access weight w(T)<br/><i>implemented</i>"]
    W --> CLS["Car-access classes<br/><i>partly implemented</i>"]
    A2 --> ACC["Accessibility: demand and facility coverage<br/><i>partly implemented</i>"]
    W --> ACC
    POP --> D["Estimated demand<br/><i>partly implemented</i>"]
    PAR --> D
    FAC --> CAP["Physical and functional capacity<br/><i>partly implemented</i>"]
    PAR --> CAP
    CAP --> A2["2SFCA allocation<br/><i>partly implemented</i>"]
    CLS --> A2
    D --> A2
    A2 --> S["Supply<br/><i>partly implemented</i>"]
    S --> SG["Service gap<br/><i>partly implemented</i>"]
    D --> SG
    SG --> MC["Monte Carlo<br/><i>partly implemented</i>"]
    MC --> EXP["Explanation from the draws<br/><i>partly implemented; OQ-50</i>"]
    MC --> SEN["Sensitivity<br/><i>specified</i>"]
    MC --> RES["Results with intervals<br/><i>implemented</i>"]
    class POP,NET,FAC,W,RES done
    class TT,MC,PAR,CLS,A2,S,SG,D,CAP,ACC,EXP partly
    class SEN open
    classDef done fill:#d9f2d9,stroke:#2e7d32
    classDef partly fill:#fff4cc,stroke:#8a6d00
    classDef open fill:#ffffff,stroke:#555,stroke-dasharray: 4 3
```

| Step | State | What exists | Spec | Open questions |
| --- | --- | --- | --- | --- |
| Study area and buffer | implemented | data packages with core and buffer units; the hub selects the buffer by travel time and records its limit, and a run warns when a `T₀` exceeds it (R2, #74); results for core units only; edge-effect warning. Not yet: the edge-effect test and estimated facilities of a neighbour without data (OQ-28, #198); the edge-effect test reruns the current situation with 3/4 of the buffer limit and says whether the buffer is enough (R3a, #198); a neighbour without facility data is #326 | §2.1 | — |
| Population | implemented | all residents and per group, per unit, from the package | §4.1 | OQ-6 (groups) |
| Network | implemented | a directed network per mode (walking, car), a time per direction, one-way edges; connectivity checks at import ([ADR 0024](../adr/0024-directed-network.md)) | §4.1 | — |
| Facilities and capacity inputs | implemented | places, staff hours, opening hours, declared maximum and source level per facility and service | §4.1, R15 | — |
| Uncertain parameters | implemented | the parameter set of the package is checked and stored ([ADR 0021](../adr/0021-paper-1-parameter-sets.md)); all values are placeholders | §4.2 | OQ-45 (distributions) |
| Travel times | partly implemented | shortest times on the directed network per mode, from a unit's node to facilities, after a scenario's closures. Several origins per unit (#194; R13a, OQ-51 amended): times and weights per origin, origins as the demand points of 2SFCA, supply and gap summed per unit, coverage and the causes of the gap as share-weighted means, the nearest facility of most residents with the share beyond reach, the gap of each origin (`origin_gaps`); origins of a unit on one node merge. On foot with the slope of each edge, uphill and downhill, and the mean of both ways for access (`accessibility.slope`, #93; OQ-36). Not yet: steps for the mobility-limited group (#92); the model in chunks of draws for thousands of origins (#329) | §4.3, R11, R13, R13a | OQ-54 (zone layer) |
| Access weight `w(T)` | implemented | Gaussian decay with cut-off `T₀` (`accessibility.weight`), used by the Paper 1 model; the plain cut-off as the run option `w_form` (#81), for comparison only | §4.3, R9, R10 | — |
| `T₀` levels, car-access classes, staff-travel services | partly implemented | `T₀` by level (mode, group, service), class weights and the fastest staff mode for walking and car (`accessibility.classes`); not yet used by results. Not yet: public transport (#94) | R9, R11, R12 | — |
| Accessibility indicator | partly implemented | demand coverage per service, group and mode on foot and by car, or with the staff's fastest mode, with draws; facility coverage per facility; the nearest facility per unit, service and mode, there and back (`accessibility.coverage`, `paper1-service-gap` 0.2.0, #84). categories from the draws and the accessibility maps (#85). Not yet: public transport (#94), several origins (#194) | R14 | — |
| Estimated demand | partly implemented | `Pop × r × k` for all residents and per group, with draws; a group above all residents is reported, not clipped (`demand.estimate`); not yet used by results | R5–R7 | — |
| Physical and functional capacity | partly implemented | bottleneck rule, source ladder (facility data, declaration, regulatory, expert), declared maximum, availability, bottleneck component and throughput warnings, with draws (`capacity.physical`); not yet used by results | R15–R18 | OQ-45 (widths per level) |
| 2SFCA allocation and supply | partly implemented | all-residents competition over all package units, demand per car-access class, facilities no demand reaches reported (`capacity.allocation`); not yet used by results | R19, R20 | — |
| Service gap and ratio | partly implemented | gap per class and origin summed to the unit, ratio (not computable when demand is 0), core units only (`service_gap.gap`); the run page maps how wide the range of the ratio is and lists the municipality totals (R31, §4.5, #83) | R13a, R21, R22 | — |
| `paper1-service-gap` model | partly implemented | the steps above joined into one registered model, 0.2.0 (`service_gap.paper1`, #71, #84): demand, capacity, class weights, 2SFCA, gap and ratio per class, and demand coverage, for core units, `ALL` and each group, with joint draws; facility coverage and the nearest facility; demo known answers. Runs of the current situation use it, with the parameter set of the package and the run record of R32 (#72). Not yet: scenarios (#78, #79) | §8.2, R1–R23 | — |
| Monte Carlo | partly implemented | every run keeps its draws; median and 90 % interval per cell; totals draw by draw (municipality totals of a Paper 1 run per service and group, stored with the run, `GET /runs/{id}/totals`, #82); joint draws of the parameter set, one random stream per row, the most specific row per cell (`uncertainty.sampling`); a Paper 1 run stores the draws of every input next to its samples (`inputs.parquet`, #75); OQ-45 (amended): facility data from a source exact, expert facility inputs drawn ±50 %, expert ranges widened at the draw (`expert_widening`), group and `ALL` demand rows sharing a quantile (#234) | R23, R24 | OQ-45 |
| Low / Medium / High states, explanation | partly implemented | gap states by the thresholds of OQ-7 and the causes in terciles of their draws; explanations per core unit and for the area, counted in the draws; per core unit, its standing difficulties and what a high gap depends on, with their measures and limits (`service_gap.explanation`, run tables `gap_explanations` and `gap_statements`); per-draw values of the causes next to the samples (`paper1-service-gap` 0.13.0, #391); the what-if guide of the area, `P(gap state \| do(cause = state))`, with the share left out and the mark (`service_gap.what_if`, run table `gap_what_if`; 0.14.0, #322); both on the run page (#90). Not yet: `P(SG)` on the maps (#86) | R25, R26 | OQ-50 (provisional) |
| Sensitivity | specified | only the comparison of two runs with different forms of the access weight (#81) | R27 | — |
| What-if scenarios | partly implemented | closures of edges (both ways or one way), capacity changes, new facilities, new edges and edge changes (travel time or speed, #79) are applied by the diagnostic model; population changes and severities are recorded only; the Paper 1 model runs the current situation only until #78; why a scenario changes the supply, shared between the trip to the facilities and hours per person at the facilities by the symmetric rule (`capacity.share_supply_change`, run table `change_causes`, #313), with a facility the scenario adds as a cause of its own (#317); the effect of a scenario on every value and total, as the median and interval of the draw-by-draw differences, computed in the same run (`uncertainty.difference`, 0.16.0, #43) | R28, R29 | OQ-30 (order), OQ-44 |
| Reproducible runs | implemented | every run records scenario, data, code, model, seed and settings ([ADR 0017](../adr/0017-run-reproducibility-and-result-storage.md)) | R32 | — |

## What results show today

Runs of the current situation use `paper1-service-gap`: estimated demand, supply and the service gap with their intervals, on synthetic data with placeholder values. Runs of scenarios that change something use the diagnostic model `diagnostic-v0`. It applies the scenario, computes the shortest walking and car times to the nearest facility of each service, and adds random noise so that intervals can be shown. It checks the platform; **its numbers are not accessibility, demand, supply, a service gap, need, vulnerability or resilience**, and every result page says so. Both models are listed in [Spec 01 §8.2](01-accessibility-capacity.md#82-model-registry).
