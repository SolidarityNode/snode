# Spec 01: Accessibility and service capacity (Paper 1)

> **Status: DRAFT for review.** Restates Paper 1 as amended by the decisions in [`open-questions.md`](open-questions.md) and [`paper-revisions.md`](paper-revisions.md). Where this spec and a decided `OQ-n` disagree, the decision wins and this file must be corrected; where the spec is silent, the question is open and code must not resolve it (AGENTS.md invariant 11).

## 1. Source

- **Paper 1: Accessibility and service capacity** (text kept outside the repository by the maintainer; [`source/README.md`](source/README.md)). Version read: the text given by the maintainer on **2026-12-01**.
- Decisions applied: OQ-1, OQ-2, OQ-3, OQ-4, OQ-5, OQ-6 (overlap), OQ-8, OQ-24, OQ-25, OQ-26 (approach), OQ-28, OQ-36, OQ-42. Open questions affecting this paper are listed in section 7.
- Notation: OQ-1 (Spec 00 §2). Sections of the paper are cited as `§n`; sections of this spec as `Spec 01 §n`.

## 2. Summary (as amended by the decisions)

Paper 1 asks how much service the existing network of social facilities can actually deliver to each population group, how easily each group can reach it, and which conditions contribute most to the shortfall (§1.1, §1.3). It combines accessibility, capacity and estimated demand in one probabilistic framework (§1.2, §1.4, §2) and produces the **baseline** that Papers 2–4 build on.

1. **Study area** (§3, OQ-28). The municipality (or municipalities) of an installation plus a **buffer** of neighbouring spatial units and facilities that interact with it through the allocation: facilities its residents reach within `T₀`, and units that reach those facilities within `T₀`. The buffer is built by the hub with a generous time limit recorded in the package. Everything in the package takes part in the computation; results are **reported for the core units only**. The first application uses the postal code (ΤΚ, ταχυδρομικός κώδικας; #201) as spatial unit, a postal code with residents in two municipalities split into one unit per municipality (OQ-58); the code stays generic (OQ-37 for large municipalities).
2. **Reference period** (OQ-25). One week, the same for all services; the baseline is the **typical week** of the data year. Every quantity of need, capacity, supply and gap is in **service units per week** (visits, appointments or hours, defined per service; OQ-24). Quantities of different services are never added. Seasonality is outside Paper 1.
3. **Groups as lenses** (§4, OQ-6). A group (for example older people, mobility-limited people, unemployed people) is a way of looking at the same population, not a measure of need. Each group has a demographic profile (how many people per unit), a mobility profile (car access share, `T₀`, passability; OQ-5, OQ-36) and a demand profile (how likely its members are to **make requests** for a service under average conditions; OQ-8). Groups overlap and are **never summed**. All residents compete for capacity; each group then receives its own supply; the **overall result** is computed directly for all residents.
4. **Accessibility** (§5, OQ-3, OQ-5, OQ-36). Travel time `T_if^{g,m}` from unit `i` to facility `f` for group `g` and mode `m` (walking, public transport, car) is turned into an access weight by a **Gaussian decay with cut-off `T₀`** (formula in Spec 01 §4.3). `T₀` is set per mode, optionally corrected per group and per service, and is uncertain. Group differences in walking speed act through `T₀`; slope (from a DEM) slows all pedestrians; steps are impassable for the mobility-limited group (after the first slice). Each group is split into two **car-access classes**: with access, using the better of car and walking; without access, using the better of walking and public transport (walking only where no public transport data exist). For services where the **staff travels** (outreach, for example home care), the fastest of the staff's modes with the service's `T₀` applies and group mobility does not (OQ-52). Public transport time comes from timetables: the round trip at every examined opening time, averaged as weights (OQ-52). Per-mode accessibility maps stay (§5, §15.1) and show demand coverage, the 2SFCA accessibility, with facility coverage on the facilities (OQ-46).
5. **Estimated demand** (§6, OQ-8, OQ-24, OQ-6). Demand is **visible use under average conditions**: population × demand rate (the share that makes requests in a typical week) × intensity `k` (service units per person per week). It is labelled **Estimated**, never Observed, and is not need, which Paper 2 estimates. Demand is computed at two levels: **all residents** (for competition) and **per group** (for the group's result). Group demand must not exceed total demand.
6. **Capacity** (§3.2, §7, OQ-42). Physical capacity per facility and service follows a **bottleneck rule**: the smallest of places, staff hours and opening hours, each multiplied by its productivity, over the components that apply to the service. Each facility records which level of a **source ladder** each value comes from (actual facility data, the municipality's declaration, regulatory data, expert estimate per facility type, in that order); lower levels carry wider uncertainty. Functional capacity is physical capacity × **availability**, the share of nominal capacity available in a typical week; availability is not a disruption. Actual throughput is **a check** (it must not exceed capacity), never capacity.
7. **Effective capacity and supply** (§7, OQ-2, OQ-6, OQ-28). A two-step floating catchment area (**2SFCA**) allocation shares each facility's capacity among the units that reach it, so that it is counted once. Step 1: each facility's functional capacity is divided by the access-weighted demand of **all residents** of every unit (core and buffer) that reaches it. Step 2: each unit and group receives that ratio times its own access-weighted demand, summed over facilities. Shares a facility gives out to all residents sum to its capacity. Demand is not redistributed after a capacity change.
8. **Service Gap** (§8, OQ-8, OQ-26). The gap is unmet **expressed** need: `max(0, D − S)` for each car-access class, summed over the two classes for the group (OQ-5, OQ-49), and the gap ratio `SG / D`. Hidden need (never expressed) is Paper 2 and never overlaps with it. States Low / Medium / High need thresholds that are open (OQ-7); until then the continuous gap and its interval are shown.
9. **Uncertainty** (§11, OQ-4, OQ-45). The probability users see comes from **Monte Carlo on the 2SFCA model**: in each joint draw the uncertain inputs (demand rates, `k`, `T₀`, car access share, productivity, availability) are sampled, the gap is computed on the network, classified (once OQ-7 is decided), and the probability is the frequency over draws. The input distributions are open (OQ-45); experts and literature enter through them.
10. **Explanation** (§9–10, OQ-4, OQ-50 provisional). The service gap state is explained by its causes: demand, access without a car, access with a car, and capacity in reach. The explanation is **counted in the Monte Carlo draws**: how often each cause is low, medium or high where the gap is high, per unit and for the whole area. Supply stays explicit as a computed result of the run, shown next to every explanation, and is not one of the causes. A **what-if guide** for the area says how likely each gap state would be if only one cause were set, comparing draws in which the causes that go with it are equal; as probabilities only, pointing to a scenario, with a mark on answers that rest on combinations never drawn (OQ-61). Paper 1 uses no Bayesian network: the gap and its causes are known in every draw. Explanations do not produce a second gap figure.
11. **Sensitivity** (§12, OQ-43). Factors are ranked by their share of the variance of the service gap ratio: first-order shares from every run's own draws, and on request the full variance-based method with interactions. The plain cut-off form of `w(T)` is computed as an alternative in sensitivity analysis, never as the baseline (OQ-3).
12. **What-if scenarios** (§13, §15.7). Controlled interventions (capacity change, staff change, new facility, population change, network change) are applied as an overlay to the baseline and the same Monte Carlo is run again, so the probability of a high gap can be compared with the baseline. "Accessibility −20 %" is a travel-time increase on roads the user selects (OQ-44).
13. **Validation** (§14). With no observed gap data: expert review, plausibility and monotonicity checks, sensitivity, comparison with known spatial patterns. Comparison with observed service records and CPT updating belong to Paper 4 (OQ-16, OQ-27).
14. **Results** (§15). Accessibility maps per group and mode; supply maps; gap maps per group; the overall result for all residents first, then the breakdown per group; uncertainty maps; sensitivity results; scenario results. Maps, tables and totals cover core units only.
15. **Limits** (§16). The model does not claim to know true demand: it gives estimates with their uncertainty, conditional on the input distributions. Further limits named by the decisions: whole-population access weight in step 1 is an approximation (OQ-6); 2SFCA demand inflation (OQ-2); no seasonality (OQ-25); results near a neighbour without facility data are biased (OQ-28); slope enters only as time, with a function not specific to older or disabled people, and OpenStreetMap misses some steps (OQ-36).

A digital twin is a future direction, not part of Paper 1 (AGENTS.md invariant 8; OQ-23).

```mermaid
flowchart LR
    subgraph IN["Inputs (package and parameter set)"]
        POP["Population<br/>all residents; per group"]
        NET["Networks per mode<br/>DEM, steps (later)"]
        FAC["Facilities<br/>places, staff hours,<br/>opening hours, source"]
        PAR["Uncertain parameters<br/>demand rates, k, T₀, a,<br/>productivity, availability"]
    end
    NET --> TT["Travel times<br/>T_if^{g,m}"]
    TT --> W["Access weight w(T)<br/>Gaussian, cut-off T₀"]
    W --> CLS["Car-access classes<br/>best mode per class"]
    POP --> D["Estimated demand<br/>all residents; per group"]
    PAR --> D
    FAC --> CAP["Physical capacity<br/>bottleneck rule"]
    PAR --> CAP
    CAP --> FUN["Functional capacity<br/>× availability"]
    FUN --> A2["2SFCA<br/>step 1: all residents compete<br/>step 2: supply per group"]
    CLS --> A2
    D --> A2
    A2 --> S["Supply S_i,g,s"]
    S --> SG["Service Gap<br/>max(0, D − S), ratio"]
    D --> SG
    SG --> MC["Monte Carlo<br/>joint draws → intervals, P(state)"]
    MC --> EXP["Explanation<br/>causes counted in the draws,<br/>what-if guide"]
    MC --> SEN["Sensitivity<br/>(OQ-43)"]
    MC --> RES["Results<br/>core units only"]
```

## 3. Definitions

Only terms defined by the paper or by a decision. Greek terms in parentheses where the first application uses them.

| Term | Definition | Source |
| --- | --- | --- |
| Spatial unit `i` | The unit demand, supply and gap belong to. First application: the postal code (ΤΚ, #201), split at a municipal boundary where it has residents on both sides | §3.1; OQ-1; OQ-37; OQ-58 |
| Core unit, buffer unit | A unit of the installation's municipality (`role = core`), or a neighbouring unit included because it interacts with the municipality through 2SFCA (`role = buffer`) | OQ-28 |
| Study area | Core municipalities plus the buffer, as carried by a data package | OQ-28; ADR 0013 |
| Facility `f` | A social infrastructure with location, type, services offered, capacity inputs, opening hours and operational status | §3.2; Spec 00 §3 |
| Service `s` | A type of social service with its own service unit and maximum acceptable waiting time; attribute "who travels" (client or staff) | OQ-24; OQ-26; OQ-5 |
| Service unit | The unit in which a service is counted (visit, appointment, hour) | OQ-24 |
| Reference period | One week (`P1W`), the typical week of the data year | OQ-25 |
| Population group `g` | A lens on the population defined by a rule (for example age 65 or over); has demographic, mobility and demand profiles; not a measure of need | §4; OQ-6 |
| All residents | Every resident of a unit, counted once; the population that competes for capacity and that the overall result describes | OQ-6 |
| Transport mode `m` | Walking, public transport, car | §3.4 |
| Car-access class | The part of a group with access to a car (share `a_g`) and the part without | OQ-5 |
| "Who travels" | Whether the client travels to the facility or the staff travels to the client (outreach) | OQ-5 |
| Travel time `T_if^{g,m}` | Access time from unit `i` to facility `f` for group `g` by mode `m` | §5; OQ-1; OQ-36 |
| Cut-off `T₀` | The travel time beyond which nobody of that group travels by that mode to that service; parameter of `w` | OQ-3 |
| Access weight `w(T)` | The Gaussian decay with cut-off that turns a travel time into a weight in `[0, 1]` | §5; OQ-3 |
| Demand rate | Share of a group (or of all residents) that makes requests for a service in a typical week under average conditions: visible use, not need prevalence | §6; OQ-8; OQ-25 |
| Intensity `k` | Service units one person requests per week | OQ-24; OQ-25 |
| Estimated demand `D` | People making requests × `k`, in service units per week; labelled Estimated, never Observed | §6; OQ-8; OQ-24 |
| Physical capacity | Service units per week a facility can deliver for a service, by the bottleneck rule | §7; OQ-42 |
| Availability | Share of nominal capacity available in a typical week (leave, vacancies, sickness); not a disruption | §7; OQ-42 |
| Functional capacity | Physical capacity × availability | §7; OQ-42 |
| Source ladder | Ordered sources for a value (actual facility data, the municipality's declaration, regulatory, expert estimate), uncertainty widening as quality falls | OQ-42; OQ-3; OQ-5 |
| Actual throughput | Service units actually delivered in a typical week; a check against capacity | OQ-42 |
| Effective capacity (2SFCA share) | The part of a facility's functional capacity allocated to a unit (and group) | §7; OQ-2 |
| Supply `S` | Sum of the shares a unit and group receive from all facilities | §7; OQ-2 |
| Service Gap `SG` | `max(0, D − S)`: unmet expressed need in service units per week | §8; OQ-8 |
| Gap ratio | `SG / D` | §8 |
| Gap state | Low (< 10 %), Medium (10–30 %), High (> 30 %) of the gap ratio; provisional, versioned | §8; OQ-7 |
| `P(SG)` | Frequency of each gap state over Monte Carlo draws of the 2SFCA model | §11; OQ-4 |
| Edge-effect warning | Marker on core units next to a buffer municipality without facility data | OQ-28; ADR 0013 |

## 4. Variables

Kinds as in Spec 00 §4. Dimensions: `i` unit, `f` facility, `g` group (including the all-residents lens `ALL`), `s` service, `m` mode, `κ` car-access class (`car`, `no_car`), `n` Monte Carlo draw. Time is static in Paper 1 (`time = static`, reference period `P1W`). All capacities, demands, supplies and gaps are **service units of `s` per week**.

### 4.1 Inputs

| Variable | Kind | Dimensions | Unit | Notes | Spec 00 §4.1 row |
| --- | --- | --- | --- | --- | --- |
| Population, all residents `Pop_i` | INPUT | `i` | persons | new input (OQ-6) | Population |
| Population per group `Pop_{i,g}` | INPUT | `i × g` | persons | groups overlap, never summed; `Pop_{i,g} ≤ Pop_i` | Population |
| Network per mode, with node and edge ids | INPUT | edges × `m` | minutes per edge | walk and car in the hub today; public transport only where GTFS exists (OQ-5) | Travel time |
| Slope per edge, steps flag | INPUT | edges | percent; yes/no | slope from → to, used by every walking time (#93); steps after the first slice (OQ-36, #92). The walking minutes per edge are for flat ground | Travel time |
| Facility location, services, status | INPUT | `f`, `f × s` | — | closed facilities (`valid_to`) take no part | (Spec 00 §3 Facility) |
| Places, staff, staff hours per week, opening hours per week, declared maximum capacity, actual throughput | INPUT | `f × s` | places; persons; hours per week; service units per week | each with its source-ladder level (OQ-42); opening hours from the weekly pattern (OQ-39 weekly part) | Physical capacity |
| Service attributes: service unit, "who travels" (and for staff: mode, `T₀`), capacity components that apply | INPUT (configuration) | `s` | — | OQ-5, OQ-42, OQ-24 | (Spec 00 §3 Service) |

### 4.2 Uncertain parameters (sampled in Monte Carlo; distributions OQ-45)

| Parameter | Kind | Dimensions | Unit | Source ladder / notes | Spec 00 §4.1 row |
| --- | --- | --- | --- | --- | --- |
| Demand rate, all residents `r_s^{all}` | PARAMETER | `s` (optionally `i × s`) | share per week | sources open (OQ-6 open part) | Demand rate |
| Demand rate per group `r_{g,s}` | PARAMETER | `g × s` | share per week | visible use (OQ-8); sources open (OQ-6) | Demand rate |
| Intensity `k_s^{all}`, `k_{g,s}` | PARAMETER | `s`; `g × s` | service units per person per week | OQ-24; converting from other periods needs mean duration of service (OQ-25) | Intensity `k` |
| Traffic factor, parking minutes | PARAMETER | zone type (urban, peri-urban, rural; one value without a zone layer) | factor; minutes per car trip | experts, ranges (OQ-53, OQ-45); none known: factor 1, 0 min | Travel time |
| Cut-off `T₀` | PARAMETER | `m` (required), `m × g`, `m × s`, `m × g × s` (optional) | minutes | missing level falls back to the level above with a wider range (OQ-3) | Access weight |
| Car access share `a_g` (`a_{i,g}` where local data exist), and `ā` for all residents | PARAMETER | `g` (`i × g`) | share | national, then per area (OQ-5) | Car access share |
| Productivity per capacity component | PARAMETER | `s × component` | service units per place, per staff hour, per opening hour | regulatory ratios, else experts (OQ-42) | Physical capacity |
| Availability | PARAMETER | `f` | share | typical week (OQ-42) | Availability |
| Mean duration of service | PARAMETER | `g × s` | weeks | only where a source of shares of people over another period is converted (OQ-25) | — |

### 4.3 Computed values

| Variable | Kind | Dimensions | Unit | Definition | Spec 00 §4.1 row |
| --- | --- | --- | --- | --- | --- |
| Travel time `T_if^{g,m}` | COMPUTED | `i × f × g × m` | minutes | shortest path; on foot with the slope of each edge and the mean of both ways (R13); the same for all groups until the steps of the mobility-limited group (OQ-36, #92); for staff-travel services the facility-to-unit time by the service's mode | Travel time |
| Access weight `w_if^{g,m}` | COMPUTED | `i × f × g × m (× s)` | [0, 1] | `w(T) = [exp(−½ (T/T₀)²) − exp(−½)] / [1 − exp(−½)]` for `T ≤ T₀`, else 0 (OQ-3); plain cut-off (`1` up to `T₀`) only as sensitivity alternative | Access weight |
| Class weight `w_if^{g,κ}` | COMPUTED | `i × f × g × κ × s` | [0, 1] | `car`: max of car and walking weights; `no_car`: mean over examined times of the best of walking, public transport both ways and mixed (walking only without GTFS) (OQ-5, OQ-36). Staff-travel services: the service's weight for both classes | Accessibility |
| Demand coverage `Accessibility_i^{g,m}` | COMPUTED | `i × g × m × s` | share (above 1: spare capacity) | `Σ_f R_{f,s} · w_if^{g,m}`, R from the all-residents competition step (OQ-46) | Accessibility |
| People making requests | COMPUTED | `i × g × s`; `i × s` (all) | persons per week | `Pop × r`; not people with need (OQ-8) | People making requests |
| Estimated demand `D_{i,g,s}`, `D_{i,s}^{all}` | COMPUTED | `i × g × s`; `i × s` | service units per week | `Pop × r × k`; per class: `D × a` and `D × (1 − a)` | Estimated demand |
| Physical capacity `C_{f,s}^{phys}` | COMPUTED | `f × s` | service units per week | `min` over applicable components of (input × productivity); declared maximum used where it is the best source level (OQ-42) | Physical capacity |
| Functional capacity `C_{f,s}^{fun}` | COMPUTED | `f × s` | service units per week | `C^{phys} × Availability_f` | Functional capacity |
| Competition ratio `R_{f,s}` | COMPUTED | `f × s` | service units per unit of demand | `C_{f,s}^{fun} / Σ_i Σ_κ D_{i,s}^{all,κ} · w_if^{all,κ}` over **all package units** (core and buffer); classes of all residents use `ā` | Effective capacity |
| Effective capacity (share) | COMPUTED | `f × i × g × s` | service units per week | `R_{f,s} · Σ_κ D_{i,g,s}^{κ} · w_if^{g,κ}`; all-residents shares of a facility sum to `C^{fun}` when any demand reaches it | Effective capacity |
| Supply `S_{i,g,s}` | COMPUTED | `i × g × s` (and `× κ`) | service units per week | sum of shares over `f` (OQ-2) | Supply |
| Service Gap `SG_{i,g,s}` | COMPUTED | `i × g × s` (and `× κ`) | service units per week | per class `max(0, D^κ − S^κ)`; group gap = sum over classes (OQ-49) | Service Gap |
| Gap ratio | COMPUTED | `i × g × s` | [0, 1] | `SG / D`; not computable when `D = 0` | Service Gap |
| Gap state | COMPUTED (discretised) | `i × g × s × n` | Low / Medium / High | 10 % and 30 %, provisional (OQ-7) | Service Gap |
| Capacity check | COMPUTED | `f × s` | flag | warning when actual throughput > `C^{phys}` (OQ-42) | Physical capacity |

### 4.4 Causes of the service gap (OQ-4, OQ-50; states OQ-7)

The gap has fixed states (OQ-7); every cause has three states, the terciles of its draws over all core units of the run. Causes are taken per group (and for the all-residents lens) and per service; the group is not a cause (OQ-6). Values per core unit and draw:

| Quantity | Kind | Value before discretisation | Held equal in the what-if guide (OQ-61) | Notes |
| --- | --- | --- | --- | --- |
| Demand | COMPUTED | estimated demand of the group, service units per week (R6) | Access without a car; Access with a car | §9 |
| Access without a car | COMPUTED | sum of the `no_car` class weights over the facilities offering the service (R11, R12) | — | OQ-5; not the map indicator (OQ-46) |
| Access with a car | COMPUTED | sum of the `car` class weights over those facilities | Access without a car | OQ-5 |
| Capacity in reach | COMPUTED | sum over facilities of functional capacity × class weights averaged by the car-access share | Access without a car; Access with a car | §7 |
| Service gap state | COMPUTED | Low / Medium / High (R25) | — | |

The relations between the causes are a stated assumption, provisional (OQ-50); the diagram is in OQ-50. Only the what-if guide uses them. Supply (R19) is not a cause: it is computed exactly in every run and shown next to every explanation. For staff-travel services both accesses carry the staff weight (R12).

### 4.5 Outputs

| Output | Kind | Dimensions | Unit | Reported for |
| --- | --- | --- | --- | --- |
| Demand coverage per group and mode | OUTPUT | `i × g × m × s` | share, interval | core units (§15.1); with the travel time to the nearest facility in the details |
| Facility coverage | OUTPUT | `f × s` | share `R_{f,s}`, interval | facilities of the study area (OQ-46) |
| Supply | OUTPUT | `i × g × s` | service units per week, interval | core units (§15.2) |
| Estimated demand | OUTPUT | `i × g × s` | service units per week, interval, labelled Estimated | core units |
| Service Gap and gap ratio | OUTPUT | `i × g × s`, with `× κ` breakdown | service units per week; share; interval | core units (§15.3) |
| `P(SG = Low / Medium / High)` | OUTPUT | `i × g × s` | probability | core units, after OQ-7 (§15.3, §15.5) |
| Overall result (all residents) | OUTPUT | `i × s` (`g = all`) | as above | computed directly, never a sum of groups (§15.4, OQ-6) |
| Municipality totals | OUTPUT | `s` (× `g`) | service units per week, interval | draw-by-draw sums over core units (ADR 0017 `summarise_total`), of the indicators in service units per week only; not computable when a core unit has no value (#82) |
| Sensitivity ranking | OUTPUT | factors and groups × `s` (× group) | share of variance, interval; remainder due to interactions; total and pair indices on request (OQ-43) | §15.6 |
| Effect of a scenario | OUTPUT | `i × g × s` | median and interval of the draw-by-draw differences from the current situation, computed in the same run on the same draws | §15.7; ADR 0017 (amended 2026-12-26, #43) |
| Comparison of two runs | OUTPUT | `i × g × s` | the same for runs on the same draws, against the current situation or between two scenarios (while the samples of both exist); otherwise the difference of medians without an interval, naming what else differs; both runs' intervals | §15.7; ADR 0017 (amended 2026-12-26, #43) |
| Explanation | OUTPUT | per cell and per area | frequencies of each cause's states among the draws in a gap state: per core unit in its own draws, per area in the draws of all core units (OQ-50 amendments) | §9 |
| What-if guide | OUTPUT | per area, `g × s` | probability of each gap state if one cause were set, next to today's, with the share of combinations never drawn (OQ-61) | §9, §10 |

## 5. Requirements

Each requirement cites its source. "First slice" marks what the first vertical slice must do (Spec 01 §8.4).

**Study area and units**

- **R1** (OQ-28, decision 2). All units and facilities of the active data package (core and buffer) take part in the computation; results, maps, tables and totals include `role = core` units only. *First slice.*
- **R2** (OQ-28, decision 1; ADR 0013). The hub builds the buffer with the rule `travel_time`. Its time limit is the largest upper value of the walking and car `T₀`, of residents and staff, over every group and service of the parameter set; when one of them has no upper value (lognormal), the larger of the hub setting and the upper values of the others. The hub records it in `manifest.json`; an installation warns when any `T₀` in use exceeds it.
- **R3** (OQ-28 decision 4; ADR 0013). A buffer municipality without facility data has its facilities placed from open data with quality `estimated`, capacity inputs the median of known facilities of the same type and a lognormal factor on capacity whose width blends a starting range with their spread, both the starting range and its weight being parameters (OQ-28, amendment of 2026-12-26); a type with no known facility is reported and not estimated; core units next to it keep their edge-effect warning on every Paper 1 output, saying that the neighbour's facilities are estimated.
- **R3a** (OQ-28 decision 3). With every new data version, the municipality's service gap ratio per service is computed with the buffer limit and with 3/4 of it; a difference of the medians, on the same draws, below 1/10 of the width of the 90 % interval at the full limit means the buffer is sufficient, otherwise the run page warns (OQ-28 clarification, #198).

**Periods and units of measure**

- **R4** (OQ-24, OQ-25). Every demand, capacity, supply and gap value carries its service and the reference period `P1W`; the run configuration records `P1W`. Values of different services are never added. *First slice.*

**Population, groups and demand**

- **R5** (OQ-6). Population for all residents per unit is an input; group populations are inputs per unit and group; the platform refuses or flags `Pop_{i,g} > Pop_i`.
- **R6** (§6, OQ-8, OQ-24). Estimated demand is `Pop × r × k` at two levels: all residents per service and each group per service. It is labelled Estimated. *First slice.*
- **R7** (OQ-6). Group demand ≤ total demand per unit and service is checked on every draw; a violation is reported, not silently clipped.
- **R8** (OQ-6, §15.4). Groups are never summed. The overall result is computed directly for all residents and reported as its own lens, with a note that group results do not add up to it.

**Accessibility**

- **R9** (OQ-3). `w(T)` is the Gaussian decay with cut-off `T₀`; `T₀` is resolved per mode, then per group, then per service, falling back to the level above with the wider range of that level. *First slice (per mode).*
- **R10** (OQ-3, OQ-43). The plain cut-off is available as an alternative form for sensitivity analysis only; runs record which form they used. It is the run option `w_form` (`gaussian`, the default, or `cutoff`), on the same draws for the same parameter set, seed and number of draws, so two such runs differ by the form alone.
- **R11** (OQ-5). Each group is split into car-access classes by `a_g`; the `car` class uses the larger of the car and walking weights, the `no_car` class the best of walking and public transport at each examined opening time (walking only without GTFS, recorded in the package and shown). At an examined time the trip may be both ways by timetable, or mixed: walked in one direction (within the walking `T₀`) and by public transport in the other; the sum of both directions is weighted with the public transport `T₀`, 0 if neither is possible. The public transport weight is the mean over the examined times of the larger of the two; the `no_car` weight is the mean of the larger of those and the walking weight (OQ-52, OQ-36). Stops sit on the walking network (the nearest walking edge is split at the stop); a trip may use every stop within a walking limit at each end and up to three changes of vehicle per direction, walking between stops at a change; the walking limit and the minimum change time are uncertain parameters (OQ-59). Both classes compete for the same capacity. Car times include traffic, a factor per road edge by its zone type, and parking, minutes by the zone type of the destination; both are uncertain (OQ-53). Zone types come from a polygon layer of the data package (default source GHS-SMOD, one class mapping for every area) that covers every network edge, facility and origin (OQ-54).
- **R12** (OQ-5, OQ-52). Services carry "who travels" and a visit length; for staff-travel services the weight is the largest over walking, car and public transport, each with the service's `T₀` for that mode, for every group and class.
- **R13** (OQ-36). Slope counts for all pedestrians, as a factor `exp(3.5·(|S + 0.05| − 0.05))` on the walking time of each edge in each direction ([Tobler 1993](references.md#tobler1993)), with `S` the rise over the horizontal distance in the direction walked, before the shortest path is found; the walking time of a round trip, also of staff who walk, is the mean of the two directions, except in a mixed trip (R11), where the walked direction keeps its own time; the walking times of the data are for flat ground, so the slope is added once. Where no route exists in one of the two directions, there is no walking time, since a visit needs both; a road closed one way only makes that direction take another route. A new edge of a scenario takes its slope from the elevation of its two nodes over the straight line between them, and is flat when an elevation is unknown. Without elevation data roads are flat, recorded and shown. Until the steps, the travel times are the same for all groups. An alternative function ([Campbell et al. 2019](references.md#campbell2019)) is to be offered in the run settings, to compare runs (OQ-36, #373). Later: steps impassable for the mobility-limited group, through a separate walking travel-time matrix; OpenStreetMap completeness of steps recorded and shown.
- **R13a** (OQ-51). A unit may have several origins, each a network node with a population share (shares sum to 1). Travel times and `w(T)` are computed per origin; origins are the demand points of the 2SFCA allocation, and the unit's supply and gap are the sums over its origins. Maps and totals are per unit; the unit's details summarise its origins by part, and the explanation names a part with a disproportionate share of the gap; the causes of the gap (§4.4) are population-weighted means over origins; in the urban zone origins are grid cells (OQ-51 amendment). Without an origins layer, one node per unit; with one, every unit has at least one origin, or the import refuses the package.
- **R14** (§5, §15.1; OQ-46). Accessibility maps per service, group and mode show the **demand coverage** of each unit (`Σ_f R_{f,s} · w_if^{g,m}`; for staff-travel services the staff's fastest mode), with the travel time to the nearest facility in the unit's details (when car times vary with traffic and parking, the facility nearest in the most draws, with the median and 5th–95th percentile of its minutes there and back; maintainer, 2026-12-15), and the **facility coverage** `R_{f,s}` of each facility. Categories 90 % and above, 70–90 %, below 70 % (mirroring OQ-7), coloured by the most likely category, with the interval in the details; facilities as white circles with a ring in the category colour, a dark outline and a symbol.

**Capacity**

- **R15** (OQ-42). Physical capacity per facility and service is the minimum over the applicable components (configured per service) of input × productivity, in service units per week. The rule takes the source level of its weakest input; a declared maximum replaces it when the declared maximum's level is at least as good (OQ-42, amendment of 2026-12-10). The component that gives the minimum is the bottleneck shown in explanations.
- **R16** (OQ-42, OQ-45). The source-ladder level is recorded per facility and component and shown in the platform. A facility input from a data source is exact; an estimated input (an expert value, a neighbour without data) has a range (OQ-45 amendment, R34).
- **R17** (OQ-42). Functional capacity is physical capacity × availability; availability is a typical-week share, separate from Paper 3 disruption severities.
- **R18** (OQ-42). Actual throughput is never used as capacity; when it exceeds physical capacity, a warning names the facility and service.

**Allocation, supply and gap**

- **R19** (OQ-2, OQ-6). 2SFCA: step 1 divides functional capacity by the access-weighted demand of all residents of all package units; step 2 gives each unit and group the ratio times its own access-weighted demand, summed over facilities. The same `w` is used in both steps (OQ-3). The allocation sits behind `CapacityAllocator` so that N-2a and N-2b can be added later. *First slice.*
- **R20** (OQ-2). Conservation: for every facility reached by any demand, the all-residents shares sum to its functional capacity (to floating-point tolerance). A facility no demand reaches allocates nothing and is reported.
- **R21** (§8, OQ-8). Service Gap `max(0, D − S)` per class (R22) and gap ratio `SG / D` per unit, group and service; a ratio with `D = 0` is reported as not computable. *First slice.*
- **R22** (OQ-5, OQ-49). The gap is computed per car-access class and the group gap is the sum of the class gaps (a surplus of one class never offsets the other); the breakdown is shown. *First slice.*
- **R33** (§8, OQ-47, OQ-26). Waiting time and random variation of requests: within each draw, requests per step for each unit, group, service and class are Poisson with the typical week's mean times the step's share; the draw's supply (R19), times the step's share, serves them first in, first out, and requests not served within the service's maximum acceptable waiting time are unmet. Step of a **day** (default): waiting time in calendar days, a day's supply in proportion to the facility's opening hours that day, requests on the opening days in equal shares unless the package gives shares by weekday. Step of a **week** (run setting): waiting time `W = max(1, ⌊days / 7⌋)` weeks. The step is recorded with the run. The draw's gap (R21, R22) is the mean weekly unmet demand over simulated weeks after a warm-up; the interval over draws stays input uncertainty. Seasonality waits for weekly request data.

**Uncertainty, explanation, sensitivity**

- **R23** (OQ-4; ADR 0008). Monte Carlo with joint draws: draw `n` uses the same value of every shared parameter across all units, groups and services; randomness only from the run's seed. Every output keeps its draws (Parquet) and a summary (mean, median, interval). *First slice: continuous gap with its interval.*
- **R34** (OQ-45, amended 2026-12-16). Uncertainty and dependences: facility inputs from a data source are used as given; a facility input given by an expert is drawn as the value times a lognormal factor (median 1, 90 % within ±50 %), or from its widened range; the facilities of a neighbour without data keep the range of OQ-28; productivity and availability are drawn from the parameter set. Expert low and high values are moved from the most likely by a factor 2.4 (recorded with its source). `demand_rate` and `intensity` rows of a group and of `ALL` for the same service share their quantile; the import warns where a group exceeds all residents at the most likely values. The general availability row is one draw for all facilities.
- **R24** (OQ-4, OQ-45; ADR 0021). Input distributions are read from a versioned parameter set (family, parameters, source and source-ladder level per input), never hard-coded; the run records the parameter-set version. The demo parameter set is synthetic.
- **R25** (OQ-4, OQ-7). Each draw's gap ratio is classified with the thresholds 10 % and 30 % (provisional, versioned, recorded in the run) and `P(SG = state)` is the frequency over draws; zero demand gives no state. The sensitivity analysis also moves the thresholds by ±5 points. A state is shown with the gap in service units per week.
- **R26** (OQ-4, OQ-50, OQ-61). The run stores, per draw and core cell, the values of the causes of §4.4 and the gap state. Explanations are counts in these draws, per unit and per area; the what-if guide of the area is computed from them by the rule of OQ-61. Causes are discretised in terciles of their draws over all core units, per group and service (OQ-7). The unit's details name a standing difficulty and what a high gap depends on, by the rules and limits of OQ-50 (last two amendments).
- **R27** (§12, OQ-43). Every run reports first-order variance-based indices of the municipality's service gap ratio per service (all residents and each group), estimated from its own draws, per parameter and per group (demand, access, capacity), with the remainder due to interactions. On request, a background job runs the full variance-based method (first-order and total, optionally pairs; SALib) and stores only the indices with intervals. The plain cut-off (R10) and the thresholds ±5 points (R25) are shown as comparisons of runs.

**Scenarios**

- **R28** (§13, §15.7; ADR 0016). What-if interventions (capacity change, staff change, new facility, population change, network change) are applied as an overlay and the run repeats the same Monte Carlo; comparison with the baseline is allowed on the same data version. Scenario D (accessibility −20 %) is a relative travel-time increase on edges the user selects, per mode (OQ-44); a population change states whether it adds new residents, changes the same residents or gives the change of all residents explicitly, and all-residents demand changes by the demand of the people who changed (OQ-48).
- **R29** (OQ-42). A change to staff or opening hours changes capacity only when that component is the bottleneck.

**Results and presentation**

- **R30** (§15; frontend AGENTS.md). Every displayed value shows its uncertainty (interval or probability); Estimated demand is labelled as such; Paper 1 results are labelled with the model id and version.
- **R31** (§15.5). Uncertainty maps show, per core unit, the width of the gap-ratio interval; after OQ-7, also the spread of `P(SG)`.
- **R32** (ADR 0017). A run is reproducible from its record: scenario version, package version, code commit, model id and version, parameter-set version, seed, number of draws, `w` form, reference period.

## 6. Data needed

| Dataset | In the synthetic demo | Public source named in the decisions | Processing note |
| --- | --- | --- | --- |
| Spatial units (ΤΚ, postal codes) with `role` | yes (A1–A6 core, B1–B2 buffer) | a postal-code polygon layer (provider, date and licence to be recorded, #201), split at municipal boundaries by OQ-58 (hub base step) | DP-001 (demo), DP-003 (hub) |
| Settlements: residential parts, their origins and the share of residents of each (R13a, OQ-51) | yes in the demo dataset (#193: A5 has a central village, 80 %, and a hamlet, 20 %, that reaches no desk on foot; every other unit one origin); in the packages since #194 | building blocks, else the residential classes of a land-cover layer (#164) | DP-001; DP-003 (hub, #194) |
| Population per unit, **all residents** | yes (placeholder totals, each at least every group of the unit; needed for R5, R6, R19, OQ-6) | ELSTAT census per building block or settlement, aggregated to the postal codes (the census is not published per postal code; #201, OQ-58) | DP-001, DP-002 (demo, `total_population.csv`, #60), DP-003, DP-006 (hub, #309); new note for the real dataset |
| Population per unit and group | yes (3 placeholder groups) | ELSTAT categories (group definitions: OQ-6 open part) | DP-001; new note for the real dataset |
| Walking and car networks | yes (17 nodes, 19 edges, edges split at zone boundaries, #208) | OpenStreetMap (ODbL) | DP-001; DP-003 (hub); new note for the real network |
| Public transport (GTFS) | demo: two synthetic bus lines, a GTFS subset, each stop given by its position (#64, #292); the model reads them in #94 | open GTFS feeds where they exist (for example OASA) | DP-001, DP-002 (demo); DP-007 (hub conversion of a feed, #195); a real feed: #107 |
| Elevation (DEM) and slope per edge | elevation per node yes (placeholders, #63); slope per edge computed by the hub from them (DP-003) and used by the walking times (R13) | Copernicus DEM; possibly Hellenic Cadastre DEM, to check | DP-001 (demo gains elevation, OQ-36); new note for the real DEM |
| Steps (`highway=steps`) and their completeness | yes: E14, a stairway next to the road E10 (#63; `steps`, schema 2.1) | OpenStreetMap | DP-001 (demo); new note for the real data |
| Facilities, services offered, status | yes (F1–F4) | municipal registers, EETAA programme lists, municipal websites | DP-001, DP-004 (hub imports), DP-005 (synthetic hub sources) |
| Places, staff (persons) | yes | operating licences; Diavgeia hiring decisions and approved posts (counts only, never names); Government Gazette; ESPA calls | DP-001; DP-004; one new note per scraped source (OQ-42) |
| Staff hours per week, declared maximum capacity, source per component | demo yes (placeholders, #62); hub template and packages have them (#76) | as above | DP-001, DP-004, DP-005, `facility-import.md` |
| Opening hours (weekly pattern) | yes (`opening_hours` per facility and service, #62; hub template has it) | municipal websites; OpenStreetMap `opening_hours` (ODbL) | DP-004; DP-001 to extend |
| Actual throughput, as a check (units per week) | yes (`throughput`, labelled "services delivered per week", #62; F2 / S-SD delivers more than the rule allows) | municipal activity reports (rarely) | DP-001, `facility-import.md` (OQ-25, OQ-42) |
| Services: unit, max waiting time | yes (S-HC hour, S-SD appointment) | — | DP-001 |
| Services: "who travels" (staff mode and `T₀`), capacity components that apply, productivity | yes (placeholders, `parameters/services.csv` and productivity rows, #61) | programme specifications, licence specifications (productivity) | DP-001 (demo); parameter set (Spec 01 §8.3) |
| Demand rates (all residents; per group) and `k` | yes (placeholders, parameter set, #61) | municipal activity reports (people served), administrative statistics, literature, experts (OQ-6 open part, OQ-45) | new note per real source |
| `T₀` per mode (group, service) | yes (placeholders, one group correction, #61) | Greek urban planning standards; walking-speed and 2SFCA literature; experts (OQ-3, OQ-36) | parameter set; new note per source |
| Car access share `a_g` | yes (placeholders, national and one area row, #61) | ELSTAT census car availability (if per area); Eurostat EU-SILC | new note |
| Availability | yes (placeholders, one facility row, #61) | experts; staffing records where they exist | parameter set |
| Zone types for traffic and parking (urban, peri-urban, rural) per edge, facility and origin, and traffic and parking per zone type | yes (#208: three zones, placeholder values, hand-checked car times) | GHS-SMOD with one class mapping (OQ-54); values from people who know the area (OQ-53, OQ-45) | DP-001, DP-002; a new note for the real layer |
| Buffer rule `travel_time` and its limit in the manifest | **no** (demo buffer is the whole neighbour) | — | DP-003, DP-006, DP-002 |

All demo values stay synthetic and labelled as placeholders (DP-001). Each real source is added to `docs/data-sources.md` with its licence.

## 7. Open items

### 7.1 Open questions that affect Paper 1

| OQ | What stays open | Blocks |
| --- | --- | --- |
| OQ-6 (open part) | group definitions and thresholds; demand rates per group and their sources | real-data runs; not the demo |
| OQ-50 | relations between the causes of the gap: decided provisionally (2026-12-10, amended 2026-12-26); to check with the domain expert and on the first real study area | what-if guide (R26) |
| OQ-51 (data) | which origins a real study area uses | real origins (#164, v0.4) |
| OQ-55 | population of the analysis year: projecting the census by age (cohorts) | population per group in the baseline (R5) |
| OQ-56 | all-residents demand composed from age groups | all-residents demand and competition (R6, R19) |
| OQ-22, OQ-23 | terminology; "digital twin" wording in §17 | wording only |
| OQ-26 (values) | maximum acceptable waiting time per service; see OQ-47 for its role in Paper 1 | — |
| OQ-28 (open parts) | decided 2026-12-11: edge-effect test by shrinking the buffer (R3a); a neighbour without facility data estimated with a wide range (R3) | validation of the buffer |
| OQ-35 | spatial dependence; mechanism 1 (shared facilities) is covered by 2SFCA | nothing in Paper 1 |
| OQ-37 | spatial unit for large municipalities | applications to large municipalities |
| OQ-42 (open part) | how much wider the uncertainty is at each source-ladder level | real-data distributions |
| OQ-43 | sensitivity method: decided 2026-12-11 | R27 |
| OQ-44 | "accessibility −20 %": decided 2026-12-11, a travel-time increase on selected roads | scenario D |
| OQ-45 | distribution and source of each uncertain input; dependences; elicitation protocol | mechanism: uncertainty by source level and dependent draws (#197); values: real-data runs |

### 7.2 New open questions raised with this spec

Recorded in [`open-questions.md`](open-questions.md) with options and a recommendation.

- **OQ-46**: accessibility indicator. **Decided 2026-12-11**: demand coverage per service, group and mode, with the nearest travel time next to it; facility coverage on the facilities.
- **OQ-47**: role of the maximum acceptable waiting time. **Decided 2026-12-11**: requests vary at random (Poisson) within each draw and a queue serves them within the waiting time, in steps of a day (default) or a week (R33).
- **OQ-48**: population change in a scenario. **Decided 2026-12-11**: the user states new residents, same residents or the change of all residents; all-residents demand changes by the demand of the people who changed.
- **OQ-49**: how the gaps of the two car-access classes combine into the group gap. **Decided 2026-12-02: sum of class gaps.**
- **OQ-50**: causes of the service gap. **Decided provisionally 2026-12-10, amended 2026-12-26**: demand, access without and with a car, and capacity in reach explain the service gap state, by counting in the draws; supply explicit as a computed result, not a cause; the relations between the causes are a stated assumption.
- **OQ-51**: several origins per unit with population shares; weight and gap per origin, summed per unit (R13a); decided. Which origins a real study area uses: #164 (v0.4).

### 7.3 Notes

- **OQ-36 worked example (corrected).** The example gave a weight of 0.39 for 37.5 min with `T₀` = 45 min and for 30 min with `T₀` = 36 min; the OQ-3 formula gives **0.254** for both. The equivalence and the decision are unaffected; the number is corrected in `open-questions.md`.
- **Relations between the causes.** An assumption, provisional (OQ-50): checked again on the first real study area. An explanation says what goes together with a high gap, not what causes it.
- **Scenarios and Monte Carlo.** Scenarios run the same Monte Carlo as the baseline (R28), since `P(High SG)` comes from Monte Carlo (OQ-4); recorded in `paper-revisions.md`.
- **Code docstrings** described OQ-3, OQ-4, OQ-5 and OQ-25 as open; updated with this spec (interfaces only, no behaviour change).

## 8. Integration

### 8.1 Core modules

| Module | Implements | Public API (indicative; existing protocols kept) |
| --- | --- | --- |
| `accessibility` | travel times per mode and group (R13), Gaussian and plain-cut-off `w` (R9, R10), `T₀` resolution by level, car-access classes and staff-travel services (R11, R12), accessibility indicator (R14, OQ-46) | `TravelTimeModel`, `AccessWeight`, `AccessibilityModel` |
| `demand` | people making requests and estimated demand for all residents and per group, group ≤ total check (R5–R7) | `DemandEstimator` |
| `capacity` | bottleneck rule, source ladder, availability, throughput check (R15–R18); 2SFCA allocation and supply (R19, R20) | `FunctionalCapacityModel`, `CapacityAllocator` |
| `service_gap` | gap, ratio, class breakdown (R21, R22); discretiser, explanations and what-if guide from the draws (R25, R26) | `ServiceGapCalculator`, `ServiceGapDiscretiser` |
| `uncertainty` | joint-draw sampler reading the parameter set; Monte Carlo runner; summaries (R23, R24) | `ParameterSampler`, `ParameterSetSampler`, `run_monte_carlo`, `summarise_*` |
| `sensitivity` | ranking per OQ-43 (R27) | `SensitivityAnalyser` |
| `scenarios` | applying interventions to capacity, facilities, network and population (R28, R29; ADR 0016 placeholders become effective) | `apply_overlay` |
| `validation` | known-answer and monotonicity helpers (Spec 01 §9) | — |
| `model` | catalogue rows (Spec 00 §4.1) kept in sync; registry entry | `catalogue`, `registry` |

### 8.2 Model registry

- A new model **`paper1-service-gap`** (version `0.1.0` with the first slice; bumped whenever outputs can change) **joins** `diagnostic-v0`, which stays for checking platform mechanics and keeps its label. Once the first slice is merged, the baseline run queued at package import uses the Paper 1 model (maintainer decision, 2026-12-02).
- Indicators (`IndicatorSpec`): `estimated_demand`, `supply`, `service_gap`, `service_gap_ratio` (first slice); `service_gap_car`, `service_gap_no_car`; `accessibility_<mode>` and `accessibility_staff` (OQ-46; unit `coverage`: a share of the demand that may exceed 1, spare capacity); `facility_coverage` (per facility, in the run table of the same name); `p_gap_low`, `p_gap_medium`, `p_gap_high` (unit `probability`, after OQ-7). The all-residents lens is reported as the reserved group id `ALL` ("All residents"), as in the parameter set (ADR 0021).
- Implementation: `service_gap.paper1` (`paper1-service-gap` 0.1.0, #71): the first-slice indicators and `service_gap_car`, `service_gap_no_car`, for core units, `ALL` and each group, with their draws; known answers on demo package 1.0.0 at the central values of the parameter set (`scripts/paper1_known_answers.py`, §9). The model declares that it reads the parameter set; the backend passes it (#72).
- Accessibility (`paper1-service-gap` 0.2.0, #84; R14, OQ-46): the demand coverage `Σ_f R_{f,s} · w_if^{g,m}` of each core unit, `ALL` and each group, with its draws, as `accessibility_walk` and `accessibility_car` for services residents travel to and `accessibility_staff` for staff-travel services (the staff weight, R12); `R_{f,s}` from the run's competition step (R19). Run tables: `facility_coverage` (`R_{f,s}` per facility and service: mean, median and 5th–95th percentile, empty and `reached` false when no demand reaches the facility, R20) and `nearest_facility` (per core unit, service and mode: the nearest facility offering the service by the outward time, and the minutes there and back; staff-travel services from the facility). Known answers on the demo in `scripts/paper1_known_answers.py`. One origin per unit until #194 (the population-weighted mean over origins, OQ-51); public transport with #94. Since 0.3.0 (#85), the run table `coverage_categories` gives for every reported cell of an `accessibility_*` indicator the share of draws below 70 %, from 70 % to 90 %, and 90 % or above, and the most likely category (the one with the most draws; on a tie the one holding the median, or else the lower); facility rows carry the same columns. The limits are the mirror of the provisional OQ-7 gap thresholds and are recorded in the run's diagnostics. The accessibility maps draw them with the colours of ADR 0026.
- Traffic and parking (`paper1-service-gap` 0.4.0, #204; R11, OQ-53, OQ-54): car times of every draw multiply each edge's car minutes by the traffic factor of its zone type before the shortest path, then add the parking minutes of the destination's zone type once (the facility for services residents travel to, the unit for staff-travel services). A row for the zone type applies before the row for the whole area; without either, the factor is 1 and parking 0 minutes, and the run lists them in `car_time_defaults` (shown on the run page). When every edge has the same factor the routes do not change and the network times are scaled; otherwise one search per draw (a cost to watch on real networks, #113). The `nearest_facility` table gives the facility nearest in the most draws (`nearest_share`) with the median and 5th–95th percentile of its minutes there (with parking) and back (without). Known answers in `scripts/paper1_known_answers.py` (car times searched on the package's edges with traffic and parking) and the hand-checked car times of the demo (`hand_check_car_zones.csv`, #208). A new edge of a scenario has no zone type, so the row for the whole area applies to it.
- Scenarios (`paper1-service-gap` 0.5.0, #78; R28, R29, KA-5; ADR 0016 amendment 2026-12-15): a scenario's capacity changes, new facilities, network changes and closed edges take effect on the same draws as the baseline for the same seed; a change of staff changes the staff hours in proportion (KA-5), and a change of an input that is not the bottleneck changes nothing (R29). A new facility's inputs carry the source levels the user chose, and it lies in the zone type of its spatial unit. Disruption severities and population changes (#80) are recorded only (`recorded_only`); the run lists the changes it applied (`scenario_changes`). A companion `diagnostic-v0` run gives the travel times that explain the result.
- Scenario D (#199; R28, OQ-44): the editor makes the roads the user ticks slower by a percent for one mode, as relative travel-time `edge_changes` (no schema change); the run describes them in one sentence per mode and percent (`slower_roads`). Known answer: with every car road +20 %, every car trip without parking takes 1.2 times as long (`core/tests/test_scenario_d.py`).
- Plain cut-off (`paper1-service-gap` 0.12.0, #81; R10, R27, OQ-3, OQ-43): the run configuration has `w_form` (`gaussian` by default, `cutoff`), recorded on the run and part of its input hash. The form applies in both steps of the allocation, the demand coverage and the access causes (§4.4); demand and capacity do not depend on it. A cut-off run is never the baseline of a Gaussian run: a scenario run is compared with the current situation of its own form, a cut-off run of the current situation with a Gaussian one (the latest with the same parameter set, seed and number of draws, or else the latest), and two forms only for the same scenario version on the same data version. A new run uses the parameter set in force, so the comparison names what else differs (`other_differences`: parameter set, seed, number of draws, model version, interval) and attributes the difference to the form only when nothing does. Known answers on demo package 1.0.0 at the central values: `core/tests/fixtures/paper1_known_answers_cutoff.csv` (for example unit A5 at the social services desk: the gap of residents without a car is 4.65 appointments a week with the Gaussian form and 3.11 with the plain cut-off).
- Explanation (`paper1-service-gap` 0.13.0, #391; §4.4, R26, OQ-4, OQ-50): counted in the draws by `service_gap.explanation`; no network is learned. Run tables: `gap_explanations` (per core unit and gap state that occurs in its draws, the share of each cause state among the unit's draws in that gap state (`unit`) and among all its draws (`unit_all`), and the same over the draws of all core units (`area`, `area_all`)) and `gap_statements` (per core unit and cause: the share of its adverse state in all draws and whether it is a standing difficulty; its separation of the High draws from the others, in points, and whether a high gap depends on it). A unit without demand has no rows. The limits are recorded with their version in the run's diagnostics (`explanation.statement_limits`); the per-draw values of the causes and the gap state are stored with the samples as `cause_access_no_car`, `cause_access_car`, `cause_capacity_in_reach` and `gap_state` (demand is `estimated_demand`). Runs of earlier versions keep their tables `bbn_cpts` and `bbn_explanations`. Known answers on the demo (all residents, 10,000 draws, seed 1): `core/tests/test_explanation.py`, for example access without a car low in 65.2 % of the High draws at the social services desk.
- What-if guide (`paper1-service-gap` 0.14.0, #322; §4.4, R26, OQ-61): computed from the draws by `service_gap.what_if`. Run table `gap_what_if`, per lens, service, cause, cause state seen in the draws and gap state: the probability with the cause set (`probability_set`) and in the run as it is (`probability_as_is`); the share of the draws left out because their combination never occurs with that cause state (`left_out_share`); the mark above 5 % (`not_accurate`; the limit is recorded in the diagnostics as `explanation.what_if_left_out_limit`); and the reason why a cause cannot be set alone (`cannot_be_set`: `staff_travel` for access with a car where the staff travel; `probability_set` is then empty). Known answers on the demo (all residents, social services desk, 10,000 draws, seed 1): `core/tests/test_what_if.py`, a High gap in 34.4 % of the draws, 15.9 % with capacity in reach set high, 49.8 % set low and 18.6 % with demand set low.
- On screen (#90; R26, OQ-50, OQ-61): the run page reads the three tables as stored. The details of a core unit give its two statements, its supply (R19) and the shares of the causes in its High draws, next to all its draws and to the area. The guide is a panel of the area, apart from the units: one cause and one state at a time, probabilities only, a marked answer in a closed section.
- Slope (`paper1-service-gap` 0.15.0, `diagnostic-v0` 0.5.0, #93; R13, OQ-36): `accessibility.slope` has the factor and the mean of both ways. The directed graph multiplies the walking minutes of each edge by the factor of its direction, so the Paper 1 model, the diagnostic companion run, the routes, Find a service and the study-area buffer count the slope the same way. The access weight on foot takes the mean of both ways, for residents and for staff. Where the platform shows one way (Find a service, the diagnostic run and their routes), the minutes are those of that way; `nearest_facility` keeps both, picks the facility by the way there, and its `beyond_share` compares the mean with `T₀`. The diagnostics record the function, the number of walking edges and of those without a slope (`walking_slope`), shown on the run page. Known answers: `core/tests/test_walking_slope.py` (6 min at 10 %: 8.51 up, 6.00 down, mean 7.26) and `scripts/paper1_known_answers.py`; a package without slope gives the results of 0.14.0 (`paper1_known_answers_flat.csv`), except where its walking times differ by direction or a road is closed one way only, since the mean of both ways then differs from the way there.
- Effect of a scenario (`paper1-service-gap` 0.16.0, #43; R28, §4.5; ADR 0017 "Differences"): a scenario run computes the allocation, the gap and the coverage of the current situation too, on its own draws. `uncertainty.difference` takes the difference in each draw and gives its median, its interval and the share of draws that change (tolerance 1e-9); totals are summed in each draw first. Stored per value and per municipality total. The run table `effect_shares` gives, per core unit, the share of draws in each gap state and coverage category with and without the scenario, with the difference of the two shares; `effect_facilities` gives the facility coverage `R_{f,s}` without the scenario and its draw-by-draw differences. The nearest facility, the explanation and the what-if guide are given with the scenario only. The other results are those of 0.15.0. Known answers: `core/tests/test_difference.py` (differences 3, 5, 0 give 3, while the medians differ by 5).
- Runs (#72, maintainer decision 2026-12-13): a run without scenario changes on a package with a parameter set uses `paper1-service-gap` and records `parameter_set_version`, `parameter_set_sha256` and `reference_period` (R32); a run whose scenario changes something uses `diagnostic-v0` until scenario changes take effect in the Paper 1 model (#78, #79). Network changes (new edges, edge changes) are applied by the scenario overlay since #79; scenarios that contain any change keep `diagnostic-v0` until #78, so the model choice does not depend on the kind of change (maintainer decision, 2026-12-14). The import queues both baseline runs; only runs of the same model are compared.
- Uncertainty map and totals on screen (#83; R31, §4.5): the run page and the scenario preview map the width of the interval of `service_gap_ratio` per core unit; the run page lists the stored municipality totals (`GET /runs/{id}/totals`). The spread of `P(SG)` (R31) is not on the map yet.
- Local overrides (#120; ADR 0021 "Local overrides in an installation"): an installation saves immutable override sets `N` per package id; the effective set is the package rows with the rows of the newest set, recorded as `<package_id> <version>+local.<N>`, and its SHA-256 (what is drawn, not source, level, note or unit) enters the run's input hash, not its version, so a source-only correction reuses the earlier run. Overrides whose key names an id the data version lacks do not apply and are reported, as are overrides whose package row changed or disappeared.

### 8.3 Parameter set

Uncertain parameters (Spec 01 §4.2) and service configuration (who travels, components, productivity) come from a **versioned parameter set** recorded on each run (ADR 0017, "model and parameter version"). It lives in **both** the data package (defaults from the hub, with source and source-ladder level) and the installation (local overrides), as decided in [ADR 0021](../adr/0021-paper-1-parameter-sets.md); its schema (one row per uncertain quantity, keyed by parameter, group, service, mode, component, area and facility, with exact distribution parameters; the most specific row applies; package layer `parameters/`, schema 2.1) is in [ADR 0021, Schema](../adr/0021-paper-1-parameter-sets.md#schema). Every local override is also sent to the hub (ADR 0014 A10). The demo ships a synthetic parameter set (#61).

### 8.4 Platform

- **Map and table**: supply, estimated demand, gap and gap ratio per core unit, group and service, with intervals; the overall (all residents) result first, then groups (§15.4); class breakdown in the unit's details; edge-effect and source-quality markers (frontend AGENTS.md).
- **Explanations**: capacity bottleneck per facility ("limited by staff"), source-ladder level, throughput warnings, buffer `T₀` warning, "no public transport data" note, causes of a high gap and the what-if guide (R26); for a scenario, the change of supply per unit shared between the trip to the facilities and hours per person at the facilities (capacity and competition), by the symmetric rule, draw by draw, in words (OQ-60); a facility the scenario adds is a cause of its own, the new facility (OQ-60 amendment).
- **First slice**: walking and car with the same travel times for all groups (OQ-36), Gaussian `w` with `T₀` per mode, car-access classes, all-residents competition, continuous gap with its interval on the demo data. No Low / Medium / High until OQ-7.
- **Reproduction**: R32; totals draw by draw (ADR 0017); per-draw input states stored next to the samples (R26): the draws of every parameter row in `inputs.parquet` (ADR 0008, #75); the per-draw values of the causes are stored next to the samples (#89).

## 9. Validation

Known-answer cases use invented numbers, for tests only. `w(30; 45) = 0.49358`, `w(5; 20) = 0.92181`.

**KA-1, access weight (OQ-3).** `w(0) = 1`; `w(T₀) = 0`; `w(T) = 0` for `T > T₀`; `w(0.66 · T₀) ≈ 0.50`; `w(30; T₀ = 45) = 0.49358`; `w(37.5; 45) = w(30; 36) = 0.25445` (speed–`T₀` equivalence, OQ-36). Plain cut-off: `1, 1, 1, 0` at `T = 0, 30, 45, 60` with `T₀ = 45`.

**KA-2, 2SFCA with all-residents competition (OQ-2, OQ-6).** One facility, functional capacity 100 units per week. Walking only, `T₀ = 45` for everyone. Unit U1 at 0 min, U2 at 30 min. All-residents demand 100 and 100; group demand 20 and 20.

| | U1 | U2 |
| --- | --- | --- |
| `R` | 100 / (100 + 49.358) = 0.669534 | same |
| All-residents share | 66.953 | 33.047 (sum 100) |
| Group supply | 13.391 | 6.609 |
| Group gap; ratio | 6.609; 0.3305 | 13.391; 0.6695 |

**KA-3, car-access classes (OQ-5).** As KA-2, plus car times 0 and 5 min with car `T₀ = 20`; no public transport. `ā = 0.5` for all residents, `a_g = 0.3` for the group. Class weights: U1 `car` 1, `no_car` 1; U2 `car` max(0.92181, 0.49358) = 0.92181, `no_car` 0.49358. Step 1 denominator 100 + 100 × 0.70769 = 170.769, `R = 0.585586`.

| | U1 | U2 |
| --- | --- | --- |
| All-residents share | 58.559 | 41.441 (sum 100) |
| Supply `car` / `no_car` | 3.514 / 8.198 | 3.239 / 4.046 |
| Gap `car` / `no_car` (demand 6 / 14) | 2.486 / 5.802 | 2.761 / 9.954 |
| Group gap; ratio | 8.288; 0.4144 | 12.715; 0.6357 |

**KA-3b, sum of class gaps (OQ-49).** KA-3 with functional capacity 200: `R = 1.171172`. U2: supply `car` 6.478 (demand 6, surplus 0.478), `no_car` 8.093 (demand 14, gap 5.907). Group gap = 0 + 5.907 = **5.907**, not the 5.430 of the group totals.

**KA-4, staff travels (OQ-5, OQ-52).** Same times as KA-3 for a service with "who travels = staff" and staff `T₀` 45 min on foot and 20 min by car. The staff use the fastest mode, the larger weight: U1 1; U2 max(0.49358, 0.92181) = 0.92181, for every group and class, so `a_g` has no effect. With no road to U2 (car time unreachable) the staff walk: U2 0.49358.

**KA-5, bottleneck capacity (OQ-42, decision example).** Home care, staff component only: 4 workers × 30 hours × 1 hour per staff hour = 120 hours per week; "Staff +1" gives 150 (+25 %). Declared actual throughput 160 > 120 raises the throughput warning. Availability 0.8 gives functional capacity 96.

**KA-6, buffer (OQ-28).** KA-2 with U2 marked `buffer`: U1's values are unchanged (U2 still competes) and no result row exists for U2.

**KA-7, Monte Carlo against a closed form (OQ-4).** KA-2 with availability drawn uniform on [0.5, 1.0] (test distribution only): U1 gap ratio `= 1 − 0.669534 · A`, so mean 0.49785, 5th percentile 0.34720, 95th percentile 0.64849; with a fixed seed and enough draws the sample statistics match within a stated tolerance, and the same seed gives identical draws.

**KA-8, waiting time with random variation (OQ-47).** One unit, one facility, supply 100 service units per week, `k = 1`, week step, waiting time 7 days (`W = 1`), weekly requests Poisson: mean demand 100 gives a gap of 3.986 per week (ratio 0.0399), 90 gives 0.750, 110 gives 10.911 (`E[max(0, N − 100)]`); with enough simulated weeks the sample mean matches within a stated tolerance. A day step with the facility open on Mondays only, all requests on Mondays and a waiting time of 6 days gives the same values. Properties: for the same requests, a longer waiting time never gives a larger gap; with fixed requests, the gap equals the weekly balance `max(0, D − S)` when the waiting time is at least a week.

**Demo known answers.** The first slice adds hand-computed values on the demo (DP-001, once it has all-residents population and a synthetic parameter set), in the style of the hand-check travel-time table, recomputed by a test.

**Monotonicity and invariants** (property tests on random synthetic inputs):

- raising one facility's capacity or availability never lowers any unit's supply nor raises any gap;
- adding a facility never lowers any unit's supply (other facilities' ratios are unchanged in 2SFCA);
- raising a group's demand with all-residents demand fixed never lowers its gap; its ratio is unchanged;
- conservation (R20); `0 ≤ SG ≤ D`; `0 ≤ ratio ≤ 1`;
- group demand ≤ all-residents demand (R7);
- a unit beyond `T₀` of every facility for a class gets zero supply for that class (demo A4 on foot);
- results do not depend on the order of units, facilities or groups;
- buffer units change core results only through competition and facilities (KA-6).

**Sensitivity and plausibility.** Plain cut-off against Gaussian (R10); OQ-43 ranking once decided; edge-effect test when OQ-28 is decided; expert review of results and of the learned CPTs (OQ-4).
