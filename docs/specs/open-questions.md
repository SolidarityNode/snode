# Open questions

> Issues found while turning Papers 1–4 into a model. **None of these may be resolved in code.** Implementation tickets that depend on one are labelled `needs-spec`. Each question becomes a `research-question` or `adr` issue. Reference them in code and docs as `OQ-n`.
>
> Status values: `open`, `proposed` (a default the platform uses until the spec confirms or replaces it), `decided` (with link to ADR or spec update).

## Summary

| OQ | Topic | Status |
| --- | --- | --- |
| OQ-1 | indices, §5–8 | decided (2026-11-23) |
| OQ-2 | capacity allocation, §7 | decided (2026-11-23) |
| OQ-3 | access weight, §5 | decided (2026-12-01) |
| OQ-4 | service gap and its explanation, §8–9 | decided (2026-12-01; amended 2026-12-26) |
| OQ-5 | modes, §3.4–5 | decided (2026-12-01) |
| OQ-6 | groups, §4 | partly decided (2026-12-01) |
| OQ-7 | BN engine and discretisation, §9–10 | partly decided (2026-12-09) |
| OQ-8 | from probability to quantity, §12 | decided (2026-11-23) |
| OQ-9 | susceptibility index, §6–7 vs Paper 3 §12 | decided (2026-11-23) |
| OQ-10 | total need and hidden need, §4, §10 and Paper 3 | decided (2026-11-23) |
| OQ-11 | parents of hidden need, §8–§10 | decided (2026-11-23) |
| OQ-12 | baseline gap inside service loss, §14–15 | decided (2026-11-23) |
| OQ-13 | affected population, §11 | open |
| OQ-14 | disrupted service function, §13 | open |
| OQ-15 | vulnerability states and thresholds, §17, §21 | partly decided (2026-11-23) |
| OQ-16 | definition of vulnerability, Paper 3 §2, §17 vs Paper 4 §2.1, §10 | decided (2026-11-23) |
| OQ-17 | DBN structure, §5, §12 | open |
| OQ-18 | observed consequence, §9 | open |
| OQ-19 | resilience estimation, §13 | open |
| OQ-20 | resource mobilisation, §6 | open |
| OQ-21 | re-identification risk, §4.1 | open |
| OQ-22 | terminology | open |
| OQ-23 | Digital Twin wording | open |
| OQ-24 | unit of need and depth of loss | decided (2026-11-23) |
| OQ-25 | reference period | decided (2026-12-01) |
| OQ-26 | delay versus loss | approach decided (2026-11-23), values open |
| OQ-27 | weight of expert priors against observed data | open |
| OQ-28 | study-area buffer and cross-border demand | decided (2026-12-01; 2026-12-11) |
| OQ-29 | facility on anonymous tickets | decided (2026-11-24) |
| OQ-30 | order of applying interventions and disruptions | proposed (2026-11-25) |
| OQ-31 | forecasting in Paper 4: users, levels, platform | decided (2026-11-26) |
| OQ-32 | risk maps from hazard forecasts | decided (2026-11-26) |
| OQ-33 | DBN time step: two time scales | decided (2026-11-26) |
| OQ-34 | one-month forecast and conditional forecasts | decided (2026-11-26) |
| OQ-35 | spatial dependence and neighbourhood definition | open |
| OQ-36 | group-specific travel time | decided (2026-12-01; function and directions 2026-12-11) |
| OQ-37 | spatial unit for large municipalities | open |
| OQ-38 | sparse hourly observations in crisis mode | open |
| OQ-39 | facility calendars | open |
| OQ-40 | external hazard sources, licences and conversion to disruption probabilities | open |
| OQ-41 | evaluation of forecasts | open |
| OQ-42 | capacity from places, staff and opening hours, §7 | decided (2026-12-01) |
| OQ-43 | method of sensitivity analysis, §12 | decided (2026-12-11) |
| OQ-44 | meaning of an accessibility change in a what-if scenario, §13 | decided (2026-12-11) |
| OQ-45 | distributions of uncertain inputs for Monte Carlo, §11 | mechanism decided (2026-12-11, amended 2026-12-16), values open |
| OQ-46 | accessibility indicator on the maps, §5, §15.1 | decided (2026-12-11) |
| OQ-47 | maximum waiting time in the static weekly gap, §8 | decided (2026-12-11) |
| OQ-48 | population change of a group in a scenario, §13, §15.7 | decided (2026-12-11) |
| OQ-49 | group gap from the two car-access classes, §8 | decided (2026-12-02) |
| OQ-50 | causes of the Paper 1 service gap and how they relate, §2, §9 | decided, provisionally (2026-12-10; amended 2026-12-26) |
| OQ-51 | origin points of a spatial unit for travel times, §5 | decided (2026-12-09) |
| OQ-52 | public transport access: timetables, outward and return, §5 | decided (2026-12-09) |
| OQ-53 | traffic and parking in car travel times, §5 | decided (2026-12-09) |
| OQ-54 | zone type layer (urban, peri-urban, rural): source and rules, §3, §5 | decided (2026-12-11) |
| OQ-55 | population of the analysis year: projecting the census by age | open |
| OQ-56 | all-residents demand composed from age groups | open |
| OQ-57 | rule for the suggested facility: travel time and facility coverage, §5.4a | decided (2026-12-13) |
| OQ-58 | a postal code that spans two municipalities | decided (2026-12-13) |
| OQ-59 | public transport stops: link to the walking network, stops a trip may use, changes, §5 | decided (2026-12-14) |
| OQ-60 | why a scenario changes the service gap, in words: the trip to the facilities and hours per person, §9, §12 | decided (2026-12-15) |
| OQ-61 | what-if guide of the area to scenarios, Paper 1 §9, §10 | decided (2026-12-15; amended 2026-12-26) |
| OQ-63 | what v0.3 fixes and what v0.4 sets; criteria fixed before the results, Paper 1 §14 | proposed (2026-12-29) |

Future-work notes (`N-…`): N-2a 3SFCA, N-2b constrained allocation for sensitivity, N-2c constrained allocation in Paper 4, N-8a intensity of hidden need, N-8b small area estimation, N-8c direct validation of hidden need, N-24a severity weighting, N-24b breadth as BN parent.

## Paper 1 (accessibility, capacity, service gap)

**OQ-1 (indices, §5–8).** One notation for the four papers: one index for each dimension (spatial unit, facility, group, service, mode, scenario, time), and no symbol with two meanings. **Status: decided (2026-11-23).**

- **Indices:** `i` spatial unit, `f` facility, `g` population group, `s` service, `m` transport mode, `c` scenario, `t` time, `l` state of a discrete variable (for example in `Σ_l P(X = l) …`).
- **Placement:** demand, supply and gap belong to the spatial unit `i`; travel time is `T_if^{g,m}`.
- **Symbols fixed by other decisions:** `k` intensity (service units per person per period, OQ-24); `p` need prevalence and `τ` take-up (OQ-8); `P(·)` probability. "k-anonymity" is used only as a term in text, never as a symbol.
- **Rationale.** Each dimension has one index and each symbol one meaning in all four papers, including symbols added by later decisions (`k` as intensity, `l` as state).

**OQ-2 (capacity allocation, §7).** How the functional capacity of a facility is shared among the units and groups that reach it, so that the supply it gives out never exceeds what it can deliver when several areas compete for it. **Status: decided (2026-11-23).**

- **Decision.** Use a two-step floating catchment area (2SFCA) allocation. Each facility's functional capacity is shared among the spatial units (and groups) that can reach it, in proportion to their access-weighted demand. Groups compete for the same facility capacity. The shares a facility gives out sum to its capacity.
- **Rationale.**
  1. Each facility gives out exactly its capacity, so supply is never counted twice and the Service Gap is not underestimated.
  2. Does not redistribute demand to alternative facilities after a capacity loss. This matches Paper 3, which explicitly excludes adaptive redistribution and alternative activation (reserved for Paper 4).
  3. Makes no assumption about how people choose facilities beyond the access weight `w(T)`.
  4. Cheap enough to run inside Monte Carlo and easy to explain.
- **Known limitations.**
  - Demand inflation: a unit inside several catchments has its full demand counted in each one.
  - A unit can be allocated more supply than its demand while surplus capacity could cover another unit.
- **Notes for future work** (tracked as `research-question` issues, not implemented now):
  - **N-2a: 3SFCA.** Evaluate a three-step floating catchment area variant (for example [Wan, Zou & Sternberg, 2012](references.md#wan2012)) that splits each unit's demand among facilities with selection probabilities to correct demand inflation. Compare against 2SFCA on synthetic and real data. Verify references before use.
  - **N-2b: Constrained allocation (option C) for sensitivity analysis.** Implement a capacity-constrained allocation (linear programming or capacity-constrained gravity model) with flows bounded by facility capacity and by unit demand. Use it only as an alternative model in sensitivity analysis ("how much would the Service Gap change under coordinated allocation?"), never as the baseline. It assumes a behaviour rule and perfect coordination, which understates the real gap, and it redistributes demand after disruptions, which Paper 3 excludes.
  - **N-2c: Paper 4.** Constrained allocation is a natural candidate for modelling redistribution and resource mobilisation in Paper 4, where redistribution is part of the resilience mechanism.
- **Spec impact.** Paper 1 §7 states effective capacity and supply in the 2SFCA form. The access weight `w(T)` remains open (OQ-3).

**OQ-3 (access weight, §5).** Functional form and parameters of `w(T)` (decay, cut-offs), and whether they differ by group and mode, are not specified. **Status: decided (2026-12-01).**

- **Criterion stated by the maintainer.** The option that will not make it hard to find data tomorrow.
- **Decision: Gaussian decay with a cut-off `T₀`** (Gaussian 2SFCA).
  1. `w(T) = [exp(−½ (T/T₀)²) − exp(−½)] / [1 − exp(−½)]` for `T ≤ T₀`, and `w(T) = 0` for `T > T₀`. So `w(0) = 1`, `w(T₀) = 0`, and the weight is one half at about `0.66 · T₀` (for `T₀` = 45 min, at about 30 min).
  2. The same `w` is used in both steps of the 2SFCA allocation (OQ-2).
  3. **Three levels of `T₀`:** (a) **per mode**, required; (b) **per group**, an optional correction (for example a shorter walking `T₀` for older people); (c) **per service**, only where a source gives one. Where a value is missing, the value of the level above applies, with a **wider** uncertainty range (the same source-ladder logic as OQ-42).
  4. `T₀` is an uncertain parameter sampled in Monte Carlo.
  5. A plain cut-off (`w = 1` up to `T₀`, then 0) is computed **as an alternative form in sensitivity analysis**, not as the baseline, to show how much the results depend on the shape of the curve.
- **Rationale.**
  1. Needs **the same data as a plain cut-off**: one time limit, "beyond this nobody goes".
  2. **Small change in an assumption, small change in the result.** On the synthetic demo (older people, social services desk, walking; capacities and demand rate invented for the example), moving a plain cut-off from 29 to 31 min changes the gap of unit A1 from 31 to 7 appointments a week, because facility F1 is exactly 30 min away; with the Gaussian form it changes from 31 to 29.
  3. **Honest uncertainty.** With a plain cut-off and `T₀` drawn between 25 and 35 min, the gap of unit A2 takes only two values (0 or 12), about half the time each: artificial uncertainty from the step, not from the data.
  4. **Reliable sensitivity analysis**: without steps, the ranking of factors does not depend on where travel times fall relative to the cut-off.
  5. **Keeps the cut-off**, so units without access stay visible (demo unit A4, 78 min or more on foot from every facility, gets no spurious supply).
- **Rejected.**
  - Plain cut-off (classic 2SFCA): step, artificial uncertainty, distorted sensitivity; kept only as a sensitivity alternative.
  - Stepwise zones (enhanced 2SFCA): a stepped approximation of the Gaussian form, with steps at more points and more values without a source (zone bounds and weights).
  - Continuous decay without a cut-off (exponential or gravity): its parameter must be estimated from observed trips to services, which do not exist in Greece for social services; every unit "reaches" every facility a little; harder to explain.
- **Candidate sources for `T₀`** (to check): Greek urban planning standards (service radii of social facilities); literature on walking distances of older people and on cut-offs used in 2SFCA studies; expert elicitation, one question per value ("up to how many minutes would a person of this group travel by this mode to reach the service?").
- **References:** [Luo & Wang (2003)](references.md#luo2003); [Luo & Qi (2009)](references.md#luo2009); [Dai (2010)](references.md#dai2010); [Wang (2012)](references.md#wang2012).
- **Spec impact.** Paper 1 §5 and §7 (form of `w`, three levels of `T₀`), §11–12 (`T₀` uncertain; plain cut-off as sensitivity alternative). Covers way 4 of OQ-36.

**OQ-4 (service gap vs BBN, §8–9).** The Service Gap is computed by a formula, discretised into states, and is also a BBN node. How do the formula, the thresholds, the CPTs and Monte Carlo fit together, and which of them produces the probability users see? **Status: decided (2026-12-01).**

- **Decision: "simulation computes, the BBN explains"** (Monte Carlo on 2SFCA).
  1. The `P(SG)` users see comes from **Monte Carlo on the 2SFCA model**: in each draw the uncertain inputs are sampled, the gap is computed on the network, classified Low / Medium / High (thresholds: OQ-7), and the probability is the frequency over draws.
  2. The **BBN's CPTs are learned from the same draws**; experts **check** them for plausibility rather than write them from scratch.
  3. **Experts enter through the uncertain inputs** (demand rate, `k`, `T₀`, car access share, productivity, availability) where data are missing.
  4. The BBN is used for **explanation** (diagnostic queries such as "given a high gap, which cause is most likely?", §9) and as the **structure that Paper 4 updates with observations**.
  5. **How the probability arises.** Paper 1 has no observations of the gap (§14), so its probability is not measured directly: it is **propagated** from the uncertainty of the inputs through 2SFCA (forward uncertainty propagation). Each input gets a distribution from its best available source (a measurement with its error; the spread of disagreeing sources; a regulatory value with a range for practice; expert judgement as low, most likely and high values). Values near the most likely are drawn more often, so the result weights the possibilities by their probability. The specific distributions are OQ-45.
- **Rationale.**
  1. **Coverage is computed at network level** (invariant 3). An expert CPT that sees "high demand, low capacity" in a unit would say "high gap" for a unit such as demo A3, which has no facility of its own but two facilities 18 min away; 2SFCA gives it enough supply.
  2. **Consistent with Papers 2 and 3**, where gaps and losses enter the BNs as evidence computed outside them.
  3. **No 81-row expert tables** for the Service Gap node.
  4. **Keeps the explainability of §9** and links to the sensitivity analysis of §12.
- **Example** (demo unit A1, older people, desk, 2,000 draws; demand rate 8–14 %, walking `T₀` 35–55 min, car access 15–45 %, availability 75–100 %, thresholds 20 % and 40 %; all invented). `P(SG)`: Low 10 %, Medium 41 %, High 49 %. A CPT row learned from the draws: "few with a car, short `T₀`" gives High 64 %; "many with a car, long `T₀`" gives High 35 %. Diagnostic query: among draws with High, high demand 82 % (48 % overall), few with a car 63 % (50 %), low availability 55 % (41 %), short `T₀` 52 % (51 %, no effect, since the nearest facility is 30 min away).
- **Rejected.** The BBN computes the gap from expert CPTs (risks invariant 3; 81 rows to elicit); two parallel computations shown to users (two numbers, confusing when they disagree).
- **Limitations.** The BBN adds no information to the computation, only explanation and the basis for Paper 4; discretisation loses detail (maps also show continuous intervals); the probability is **conditional on the input distributions** (hence sensitivity analysis); inputs are drawn independently unless a dependence is known (for example demand rate and `k`); with data (Paper 4) the distributions narrow.
- **Spec impact.** Paper 1 §9–11, §10 (experts give input distributions and check CPTs; CPTs learned from simulation), closing paragraph and final diagram. Platform: Monte Carlo stores, per draw, the states of the inputs so that CPTs can be learned; known-answer test with a fixed seed and a small number of draws.
- **Amendment (2026-12-26, maintainer): Paper 1 explains the gap from the draws, without a Bayesian network.** Replaces points 2 and 4 of the decision; points 1, 3 and 5 stay.
  1. **The simulation computes and the draws explain.** Every explanation is counted in the Monte Carlo draws: how often each cause is low, medium or high where the gap is in a given state (OQ-50 amendment). The what-if guide is computed from the same draws (OQ-61 amendment).
  2. **No CPTs are learned in Paper 1**, so there are none for experts to check. Experts give the input distributions, and check the counted explanations and the assumed relations between the causes.
  3. **How observations enter is not decided here.** It is decided with Paper 4; Paper 1 no longer prepares a network for it.
  4. **Papers 2 to 4 do not change.** They take the computed results of Paper 1 (capacity, accessibility, demand, supply), not its network. Their target quantities (non-take-up, vulnerability, functional state) have no formula and are not observed directly, which is what their Bayesian networks are for.
- **Rationale of the amendment.** The gap and its causes are known in every draw, so counting them is exact for the run, while a network with assumed independences approximates the same counts. On the demo (package 1.0.0, 10,000 draws, seed 1, model 0.12.0), 27 of 86 network answers about a High gap differ from the draws by more than 5 points, the largest by 16. One of the reasons is that the structure takes demand as independent of access, while in an area of few units each unit has its own demand and its own access.
- **Rejected in the amendment.** The network next to the counts (two numbers for one question); another structure, tested again (it would still approximate what can be counted).

**OQ-5 (modes, §3.4–5).** Accessibility is computed per mode, but supply and gap are per group. How modes combine for a group (mode shares, best mode, weighting) is not specified. **Status: decided (2026-12-01).**

- **Decision: two classes per group, with and without access to a car.**
  1. The population of each group (and its demand) is split by the **share with access to a car** `a_g` (`a_{i,g}` where local data exist).
  2. People **with** access use the better of car and walking (the larger `w`); people **without** access use the better of walking and public transport. Where no public transport data (GTFS) exist, the class without a car has walking only; this is recorded in the package and shown in the platform.
  3. Both classes **compete for the same capacity** in the 2SFCA allocation (OQ-2).
  4. `a` is an uncertain parameter in Monte Carlo, with a source ladder (national value, then a value per area), as in OQ-42 and OQ-3.
  5. The **per-mode** accessibility maps of §5 stay; the combination concerns supply and gap.
  6. The gap is **broken down by class** in the platform ("the gap here is mostly a gap of people without a car").
- **Decision: "who travels" per service** (the client or the staff). For services where the **staff** travels (outreach, for example home care), the mode and `T₀` are those **of the service** (for example car, operating radius of the care team); the car classes, speed and passability of the group do not apply. *Amended by OQ-52 (2026-12-09): the staff use the fastest of walking, car and public transport, each with the service's `T₀` for that mode.*
- **Rationale.**
  1. **Constraint, not behaviour:** the model represents what a person *can* use, not what they *choose*. Car access is a measurable constraint; mode choice is behaviour for which there are no data.
  2. **Consistent with 2SFCA (OQ-2):** no assumption about choice beyond `w(T)`.
  3. **One parameter per group**, from public data.
  4. **Explainability (§9):** the gap splits by class. Demo (older people, desk, `T₀` 45 min walking and 20 min by car, `a` = 30 %, all invented): unit A4 has demand 19 and gap 15, almost all from the ~13 appointments of people without a car (nearest facility 78 min on foot), while the ~6 of people with a car (facilities 13–21 min away) are mostly covered. Allows policy scenarios such as demand-responsive transport for people without a car.
  5. **Large effect:** total gap on the demo 35 (walking only), 22 (`a` = 30 %), 10 (everyone with a car), an effect as large as the choice of `w(T)`.
  6. **"Who travels":** in home care the worker travels; using the client's mode would be wrong. Needs almost no data.
- **Rejected.**
  - Best mode for everyone: assumes everyone has a car; hides the gap exactly in the vulnerable groups.
  - Mode shares: need knowledge of choice, which does not exist (travel surveys only for Athens and Thessaloniki, not for trips to social services); shares depend on accessibility itself, so the argument is circular.
  - One reference mode per group: assumes nobody has a car; overstates the gap; the choice of mode is arbitrary.
- **Limitations.** Access is not only ownership (for mobility-limited people, being driven by family also counts); taxis and demand-responsive transport are not modelled; public transport only where GTFS exists.
- **Candidate sources** (to check): car availability of households in the ELSTAT census (if published per area); Eurostat EU-SILC (cannot afford a car, by age or income, national); open GTFS feeds (for example OASA).
- **Reference:** [Lucas (2012)](references.md#lucas2012), *Transport Policy* (transport poverty, transport-related social exclusion).
- **Spec impact.** Paper 1 §3.4, §4 (mobility profile: car access share), §5 (classes; outreach services), §8 and §15 (gap by class). New service attribute "who travels" (client | staff, with mode and `T₀` for staff).

**OQ-6 (groups, §4).** Group definitions and thresholds, demand rates and their sources are not fixed. Groups can overlap (for example an elderly person with low income), so summing groups may double count population and demand. Overlap handling is not specified. **Also (added 2026-11-23):** tickets record a social group; decide whether a ticket can carry several groups or a priority rule applies, consistently with how population and demand handle overlap. **Status: partly decided (2026-12-01): overlap decided; group definitions, demand rates and their sources open.**

- **Problem found (2026-12-01).** Two risks with opposite signs: (a) people in several groups are counted twice, which overstates competition and the gap; (b) residents outside the selected groups also use the services: if only the groups compete, they "take" capacity that others actually take, and the gap is understated, possibly by much. Example (invented): a facility with 100 appointments a week; sum of groups 65 gives ratio 1.54 and no gap; groups without double counting 50 gives 2.00 and no gap; **all residents 140 gives 0.71, a 29 % gap for the groups**. Double counting matters little here; leaving out the other residents removes the gap.
- **Decision: groups as "lenses" on the whole population.**
  1. **Competition** (step 1 of 2SFCA) uses the demand of **all residents** for the service, `Population_i × DemandRate_s^{all} × k_s^{all}`, each person counted once, with a whole-population `w` (general `T₀` per mode, OQ-3; average car access, OQ-5).
  2. **Supply per group** (step 2) uses the group's own demand and its own `w` (`T₀`, car classes, passability: OQ-3, OQ-5, OQ-36).
  3. **Groups are not summed.** The **overall result** (Paper 1 §15.4) is computed directly for the whole population, never as a sum of groups.
  4. **Check:** group demand ≤ total demand, per unit and service.
- **Rationale.** Solves both risks; needs the easiest data (population per ΤΚ, and a **total** demand rate per service, the figure municipal activity reports publish: how many people were served); each group keeps its natural meaning ("all older people"); gives §15.4 a definition; matches §4, where groups are "not need, but characteristics" through which the same system is seen.
- **Rejected.** Cross-classified cells (exact, but needs joint distributions per ΤΚ such as age × income × disability, which ELSTAT does not publish at that resolution); a priority rule (needs the same overlap shares and changes the meaning of groups, for example "older people without mobility limitation"); ignoring overlap with only groups competing (both risks).
- **Limitation.** The whole-population `w` of step 1 is an approximation. Group results do not add up to the total; the platform must say so.
- **Still open here.** Group definitions and thresholds (for example 65+ or 75+, which income threshold) are proposed as configuration per application with ELSTAT categories, not a method decision; demand rates per group and their sources stay open.
- **Tickets (Paper 4).** Only the principle follows from this decision: a ticket may belong to **several** groups (flags, not one value) and counts once in the total. Details and the re-identification risk of several flags (OQ-21) are decided with Paper 4.
- **Spec impact.** Paper 1 §4, §6 (two levels of demand: all residents and per group), §7 (competition with total demand), §15.4 (overall result). Population per unit for all residents is a new input; the synthetic demo needs it (DP-001, DP-002).

**OQ-7 (BN engine and discretisation, §9–10).** Discretisation of continuous inputs, CPT size for nodes with many parents, the elicitation protocol and the choice of inference engine are open. Decide through ADRs. **Status: partly decided (2026-12-09): discretisation for Paper 1 (ADR 0005); BN engine open (ADR 0004, #51).** (#52)

- **Decision (Paper 1).**
  1. **Gap states from fixed thresholds of the gap ratio** `SG / D`: Low below 10 %, Medium from 10 % to 30 %, High above 30 %; the same for every service, group and study area. The values are **provisional**: set by the maintainer, to be reviewed with experts; recorded with a version in each run (ADR 0017), so a change never mixes results.
  2. **Sensitivity of the thresholds:** the sensitivity analysis also moves both thresholds by ±5 points (5 % / 25 % and 15 % / 35 %) and reports whether the map of `P(SG = High)` changes.
  3. **`P(SG = state)`** is the share of Monte Carlo draws whose gap ratio falls in that state (R25). Example (invented): 980 of 2,000 draws above 30 % give `P(SG = High)` = 0.49.
  4. **Other BN nodes in terciles of their draws:** for each node, the draws of all core units in the run (per service, and per group when the network is built per group, OQ-50) are sorted and cut into three equal parts, Low, Medium and High. "High accessibility" therefore means high compared with the other units of the study area.
  5. **Hard evidence:** each draw has exact values, so it enters CPT learning with one state per node; the uncertainty is in the spread of the draws.
  6. **Zero demand:** the ratio is not defined; the unit has no state, is shown as "no demand" and does not enter CPT learning.
  7. **Shown together:** next to a state, the gap in service units per week, so that a High ratio on a demand of 2 appointments is read as such.
- **Rationale.** Fixed thresholds mean the same everywhere, so areas, scenarios and years compare ("the scenario cuts the units with a high gap from 5 to 2"); thresholds by rank would always call a third of the units High. Terciles of the draws need no judgement for each input, keep every state populated for learning and answer the spatial question "why here and not there"; terciles within one unit would call a poorly connected unit's accessibility High in a third of its draws. Hard evidence: soft evidence would count the same uncertainty twice. Three states keep CPTs small.
- **Rejected.** Thresholds by rank of the units (always a third High; no comparison across areas); thresholds per service from the maximum waiting time, kept for later once OQ-47 is decided; fixed thresholds from experts for every input (much judgement, empty states); terciles within each unit; soft evidence.
- **Limitation.** The thresholds 10 % and 30 % are a judgement without a source, hence provisional and tested by sensitivity. A value near a threshold changes state abruptly (29.9 % Medium, 30.1 % High); over many draws this evens out, and the sensitivity run shows whether it matters. Within a state, differences are lost.
- **Still open.** BN engine (ADR 0004, #51); CPT size and elicitation protocol for Papers 2–3 (OQ-11, OQ-15); input distributions and their elicitation (OQ-45).
- **Spec impact.** Spec 01 §4.4, R25, R26, R31; Spec 00 §4.1; ADR 0005 (accepted for Paper 1); Paper 1 §8–10.

**OQ-36 (group-specific travel time, §5; raised 2026-11-26 from the maintainer's notes).** The notation already writes travel time per group, `T_if^{g,m}`, but Paper 1 does not say how a group's travel time differs from the general one. The maintainer's notes list four ways, which **can be combined**:

1. **speed per group** (for example a lower walking speed for older or mobility-limited people);
2. **edge passability per group** (βατότητα: steps, slopes or crossings that a group cannot use, or uses more slowly);
3. **availability of a mode per group** (for example no car), which is OQ-5;
4. **acceptable distance per group** through the access weight `w(T)`, which is OQ-3.

- **Recommendation in the notes:** a new OQ in the Paper 1 spec; no choice between the four ways is made.
- **Interactions.** Options 3 and 4 are already open as OQ-5 and OQ-3; options 1 and 2 need group attributes on network edges or a group speed table, and the data to fill them.
- **Status: decided (2026-12-01).**
- **Decision.**
  1. **Speed per group (way 1) through `T₀`.** A constant speed factor is mathematically the same as a smaller `T₀` (with the Gaussian `w` of OQ-3, `w(T/v; T₀) = w(T; v·T₀)`), so **no parameter is added**. The per-group correction of `T₀` (level b of OQ-3) may come from a **published walking-speed ratio** (for example older people against the general population) instead of an expert question. Demo: A1 to F1 is 30 min; at speed 0.8 the time is 37.5 min with `T₀` = 45 min, or stays 30 min with `T₀` = 36 min; the weight is 0.25 in both cases (corrected 2026-12-02 from 0.39, an arithmetic slip; Spec 01 §9 KA-1).
  2. **Passability (way 2):** (a) **slope for all pedestrians** from a DEM, with a speed–slope function (for example [Tobler 1993](references.md#tobler1993)); (b) **steps impassable for the mobility-limited group**, from OpenStreetMap (`highway=steps`), with its own walking travel-time matrix. OpenStreetMap **completeness** is recorded and shown.
  3. **Ways 3 and 4** are covered by OQ-5 (car access) and OQ-3 (`T₀` per group).
  4. For services where the **staff travels** (OQ-5), the group's speed and passability do not apply.
  5. **Order of implementation:** the first ticket uses the same travel times for all groups (the demo has no elevation); slope and steps follow in later tickets, with a data ticket and a `DP-NNN` note.
- **Rationale.** Public data only (Copernicus DEM, open; possibly the Hellenic Cadastre DEM, to check; OpenStreetMap, ODbL; walking-speed literature); gives the DEM listed in Paper 1 §3.3 a role; captures a real exclusion that no `T₀` can show, because passability varies by edge (it affects only routes through a slope or steps) and cannot be absorbed into a constant factor; does not delay the first result.
- **Rejected.** No network differences as the final answer (understates walking times in hilly towns and on islands, most for those who struggle; leaves the DEM unused), kept only as the first step; slope only (misses the exclusion of mobility-limited people by steps); a full passability profile with pavements, crossings and lighting (no consistent data in Greece).
- **Added 2026-12-11: function, direction and mixed trips** (#59).
  1. **Function.** [Tobler 1993](references.md#tobler1993), `W = 6·exp(−3.5·|S + 0.05|)` km/h with slope `S` = rise over horizontal distance, used as a **factor** on each walking edge in each direction: `k(S) = exp(3.5·(|S + 0.05| − 0.05))`, so flat ground keeps the group's own speed (`T₀`). Example: `S` = +0.10 gives 1.42; `S` = −0.10 gives 1.00.
  2. **Walking both ways** counts the total effort: the time is the **mean of the outward and return times**.
  3. **Mixed trips** (amends OQ-52): at an examined time a person may walk one direction and use public transport in the other. The walked direction keeps its own time (no mean) and stays within the walking `T₀`; the sum of both directions gets the weight with the public transport `T₀`. At least one direction is by public transport.
  4. **Best at each examined time.** The public transport weight is the mean over the examined times of the larger of the both-ways and the mixed weight. The class without a car takes the mean over the examined times of the best of walking, both-ways and mixed. Staff-travel services treat public transport the same way.
  5. **Without elevation data** all roads are flat, recorded in the run and shown.
  6. **Alternative function for comparison.** [Campbell et al. 2019](references.md#campbell2019), a slope–travel-rate function fitted to crowdsourced fitness-tracker records, is offered as an **alternative function**, chosen in the run settings. It is not a Monte Carlo factor: its effect is shown by comparing the run with Tobler's against the run with Campbell's, as with the other method alternatives of the sensitivity analysis (OQ-43). The comparison shows how much the results change, not which function is closer to how people walk; that needs observed walking times (validation). Its coefficients are taken from the paper when it is implemented.
- **Added 2026-12-25: the starting point of walking times, and when the alternative function comes** (maintainer, #93).
  1. **Walking times in the data are for flat ground.** The platform adds the slope itself, uphill and downhill, once per edge and direction. Times that a scenario gives for a walking edge follow the same rule. Example: a 500 m road of 6 minutes with a slope of 10 % takes 8.5 minutes uphill and 6 downhill.
  2. **The alternative function of point 6 is implemented with the real data** (#373), not with the first implementation of slope (#93), which uses Tobler's function only.
  3. **Staff who walk (2026-12-26).** For services where the staff travels on foot, the time is also the mean of the outward and return times: the slope applies to every pedestrian, and the staff return too. The group's speed and passability still do not apply to them (point 4 of the decision).
  4. **A new road of a scenario (2026-12-26)** takes its slope from the elevation of its two nodes; when one is unknown, it is flat.
- **Rationale (2026-12-25).** With one starting point the slope is counted once, whatever the source of the times. The comparison of functions needs real terrain: the slopes of the synthetic demo are invented and mostly gentle.
- **Rejected (2026-12-25).** A mark for data whose walking times already contain the slope: no such source is known; to be reconsidered if a municipality has measured times per direction.
- **Rationale (2026-12-11).** The function is simple and widely used; a factor keeps the differences between groups on slopes; a visit needs the trip out and back, so the total counts; people can walk downhill and ride back, which an average over walking alone does not express.
- **Rejected (2026-12-11).** Campbell et al. (2019) as the default (fitted to records of people who use fitness trackers, not to the residents of a municipality; kept as the alternative of point 6); replacing the group's speed by the function's speed (group differences vanish on slopes); one direction only (misses the climb back or the climb there); the harder direction (does not reflect the total effort).
- **Limitations.** Effort enters only as time: downhill discomfort is not captured; a steep climb in one direction is evened out by the other; the slope function is not specific to older or disabled people; accuracy depends on DEM resolution; OpenStreetMap does not hold all steps (completeness varies by town); pavements and ramps are not modelled.
- **Spec impact.** Paper 1 §3.3 (DEM and OpenStreetMap roles), §4 (mobility profile: car access, `T₀`, passability), §5 (how `T_if^{g,m}` differs per group). Platform: slope per edge and a steps flag computed in the hub at onboarding; one extra walking matrix per group with different passability; the demo gains elevation and one flight of steps in a later data ticket (DP-001).

**OQ-37 (spatial unit for large municipalities; raised 2026-11-25 in UAT 01, recorded in ADR 0013 "Open for later", and 2026-11-26 in the maintainer's notes).** The first application uses the postal code (ΤΚ, #201) as spatial unit; the example below was written when ΤΚ was read as the Local Community. For a large municipality this is too coarse: Athens has 7 municipal communities (δημοτικές κοινότητες) for about 640,000 residents, so differences in access within it are hidden.

- **Options in the notes:** building blocks (οικοδομικά τετράγωνα) or groups of them; a regular grid (κάνναβος); hexagons.
- **Already in place.** The platform carries whatever unit a source holds (ADR 0013; the hub's base step, DP-003), so this is a method choice for the Paper 1 spec, not a format question. The choice affects population disaggregation, small-number uncertainty (OQ-35, OQ-21) and computation time.
- **Recommendation in the notes:** a new OQ in the Paper 1 spec; no option is chosen.
- Status: open.

**OQ-42 (capacity from places, staff and opening hours, §7; raised 2026-12-01).** Paper 1 §7 derives physical capacity "from places, staff, throughput, etc." without a rule, while §12, §13 and §15.7 treat staff and opening hours as separate factors ("Staff +1", "Operating hours"). How do these become service units per week (OQ-25), and what is `Availability`? **Status: decided (2026-12-01).**

- **Criterion stated by the maintainer.** The rule must work with data that can be found publicly, even by scraping.
- **Decision: bottleneck (Leontief) rule with a source ladder.**
  1. `C_physical = min(places × units per place, staff hours × units per staff hour, opening hours × units per opening hour)`, using only the components that apply to the service (configured per service; for example home care is not limited by places or office hours, a day centre is limited by places).
  2. `C_functional = C_physical × Availability`, with `Availability ∈ [0, 1]` the share of nominal capacity available in a typical week (leave, vacancies, sickness); an uncertain parameter. It is **not** a disruption: the severities `DS` of Paper 3 apply on top.
  3. **Source ladder per facility**, using the best available, with uncertainty growing as quality falls: (1) maximum capacity declared by the municipality; (2) the rule with the facility's actual data; (3) the rule with regulatory data (operating licence, approved posts, programme specifications); (4) an expert estimate per facility type. The source is recorded per facility and component and shown in the platform.
  4. **Actual throughput (what was delivered) is a check, not capacity:** actual ≤ capacity must hold; otherwise a warning (the assumed productivity is too low). In Paper 4 it becomes an observation of use.
  5. Productivity parameters per service and component are uncertain, from **regulatory ratios** where they exist (for example beneficiaries per worker in programme specifications), otherwise from experts.
- **Rationale.**
  1. **Always computable**, even from public data only; throughput is rarely published, while places, staff and opening hours can be found.
  2. **Scenarios and sensitivity have an effect** (§12, §13, §15.7): "Staff +1" changes capacity when staff is the bottleneck, as in practice. Demo (F1, home care; 30 direct care hours per worker per week, assumed): declared throughput 160 gives 160 with or without "Staff +1"; the rule gives 4 × 30 = 120, and 5 × 30 = 150 (+25 %). The declared 160 does not match 4 × 30: the rule makes such mismatches visible.
  3. **Explainability** (§9): "capacity is limited by staff".
  4. **Uncertainty shows data quality** (invariant 6).
  5. **Use does not enter supply** (invariant 4). Throughput has two meanings: maximum (= capacity) and actual (= use = min(demand, capacity)). Taken as capacity, actual throughput would make the gap small where people do not come, the opposite of what the method should show, and would lose in 2SFCA the spare capacity that serves neighbours.
- **Rejected.** Declared throughput as capacity (rarely available, usually use, and staff and hours scenarios would have no effect); throughput as baseline with the rule only for changes (correct only if throughput is the maximum, while in practice it is actual use); staff only, as is common in 2SFCA literature (physicians per population; [Luo & Wang 2003](references.md#luo2003)), which ignores places and opening hours.
- **Candidate public sources** (to check): places from operating licences, lists of facilities in EETAA programmes and municipal websites; staff from Diavgeia (hiring decisions, approved posts for home care and community centres), Government Gazette (organisational charts: posts, not filled posts) and ESPA calls; regulatory ratios from programme and licence specifications; opening hours from municipal websites and OpenStreetMap (`opening_hours`, ODbL); throughput from municipal activity reports (rarely).
- **Scraping constraints.** Diavgeia hiring decisions contain names: **only counts are kept**, never names, not even temporarily. Each source's terms apply (Google Maps forbids scraping). Every source is recorded in `docs/data-sources.md` and a `DP-NNN` note. Scraping runs in the hub, never in `core`.
- **Amendment (2026-12-10, maintainer, #68): order of the ladder and the declared maximum.**
  1. **Order**, from the most to the least reliable: (1) the facility's actual data; (2) the municipality's declaration; (3) regulatory data; (4) an expert estimate. Actual data come before a declaration, because a declaration is a figure given without its basis.
  2. **The rule takes the level of its weakest input** among the components that apply to the service (for example staff hours from facility data and opening hours from an expert: expert). Productivity does not count: its uncertainty enters through its own distribution.
  3. **A declared maximum replaces the rule** when its level is at least as good as the rule's; on a tie it is kept, because it states the maximum directly while the rule also rests on an assumed productivity. Example (demo F4, home care): declared 140 hours from regulatory data, rule 165 × 0.8 = 132 hours from facility data: the rule is used.
  4. The platform shows which value was used and why.
- **Rationale of the amendment.** A municipality's figure can be checked against the facility's own data, not the other way round. The rule as weak as its weakest input follows the idea of the ladder: use the best available source.
- **Future (N-42a).** The municipality could approve facility data. An approval is a mark on the value (who approved it and when), **not a new level of the ladder**: the ladder says who gave a figure, the approval says that someone checked it. Whether an approved value gets a narrower range is part of OQ-45.
- **Still open.** How much wider the uncertainty is at each level of the source ladder (with the Monte Carlo inputs of §11).
- **Spec impact.** Paper 1 §3.2 (facility data and the source ladder), §7 (the bottleneck rule; `Availability` as typical-week availability, distinct from disruption), §11 (capacity uncertainty by source quality), §14 (actual throughput as a check). Platform: hub facility template explains `throughput` as units delivered in a typical week (a check) and gains staff hours per week, optional maximum capacity per week and the source per component; per-service configuration of components and productivity; a warning when actual throughput exceeds capacity; one data ticket per scraped source with its `DP-NNN` note.

**OQ-43 (method of sensitivity analysis, §12; raised 2026-12-01 from reading the text).** §12 reports shares of influence per factor (for example demand 38 %, accessibility 27 %, capacity 21 %, staff 9 %, operating hours 5 %), which presupposes a method that apportions output variance (for example variance-based Sobol indices). The text does not name one. To decide before the sensitivity ticket: the method, the output it is applied to (gap, `P(High SG)`), and whether factors are grouped (for example staff and opening hours inside capacity, OQ-42). **Status: decided (2026-12-11).** (#57)

- **Options.** One factor at a time (simple; misses interactions and depends on the step); Morris screening ([Morris 1991](references.md#morris1991): a ranking without shares); full variance-based Sobol indices ([Sobol 2001](references.md#sobol2001), [Saltelli et al. 2010](references.md#saltelli2010)): first-order and total shares, at the cost of N(k + 2) model evaluations; first-order indices estimated from a run's own draws ([Plischke 2010](references.md#plischke2010)): no extra evaluations, interactions only as the remainder.
- **Test (2026-12-11, synthetic data only).** First-order indices from the 4,000 draws of one run on a synthetic area of 50 units: home care, demand rate 71 %, staff car `T₀` 18 %, intensity 5 % (sum 96 %); social services desk, car-access share 34 %, demand rate 29 %, car `T₀` 12 % (sum 84 %). Factors that cannot act on an output came out below 0.5 %. One run of 2,000 draws took 0.2 s on the demo and 3.5 s on the synthetic area, so the full method costs seconds to minutes.
- **Decision.**
  1. **In every run:** first-order indices from the run's own draws, per parameter and per group of parameters, with the remainder (1 − their sum) shown as the part due to interactions. No extra evaluations.
  2. **On request, in the platform and for the paper's results:** the full variance-based method (Saltelli design; first-order and total indices, optionally second-order for pairs), as a background job like a run; only the indices and their intervals are stored, not the design's draws. Implementation with SALib (MIT, [Herman & Usher 2017](references.md#herman2017)).
  3. **Output:** the municipality's service gap ratio per service, for all residents and for each group; not the gap states, which lose information.
  4. **Groups:** demand (demand rate, intensity), access (`T₀` levels, car-access share), capacity (productivity, availability; staff and opening hours inside capacity, §12); each parameter row is also shown on its own.
  5. **Method alternatives are comparisons, not factors:** the plain cut-off (R10) and the service gap thresholds ±5 points (OQ-7) are shown as the difference between two runs.
- **Rationale.** Variance-based indices give the shares §12 reports and do not depend on an arbitrary step ([Saltelli et al. 2007](references.md#saltelli2007)). The first-order estimate from the run's draws costs nothing and ranks the factors in every run; the full method adds the interactions at a cost of minutes, small enough to offer to municipalities, not only to the research.
- **Limitation.** The indices depend on the ranges of the inputs: a factor with a narrow placeholder range looks unimportant (capacity in the test). The ranges come from OQ-45. When traffic varies by draw (OQ-53), travel times are recomputed per draw and the full method may take tens of minutes.
- **Spec impact.** Spec 01 §2 (point 11), §4.5, R27; Paper 1 §12, §15.6.

**OQ-45 (distributions of uncertain inputs for Monte Carlo, §11; raised 2026-12-01 with OQ-4).** §11 lists uncertain inputs (demand, capacity, accessibility, availability, demand rate) without their distributions. Principle decided in OQ-4 (each input's distribution from its best available source; Beta for shares, triangular or PERT for three-point judgements, lognormal for measured positive quantities; independent draws unless a dependence is known). To decide per input: the distribution and its source, how much wider each lower level of the source ladders is (OQ-3, OQ-5, OQ-42), the elicitation protocol (for example SHELF, [O'Hagan et al. 2006](references.md#ohagan2006)), and which dependences between inputs are modelled. **Status: mechanism decided (2026-12-11, #196; amended 2026-12-16: facility data from a source are exact); values and the elicitation protocol open (#98).**

- **Decision (mechanism).**
  1. **Width by source level, multiplicative.** A value with a source level is drawn as the given value times a lognormal factor with median 1, so that 90 % of draws fall within the level's width (in the manner of data-quality pedigree factors, [Weidema & Wesnæs 1996](references.md#weidema1996)). Facility inputs (places, staff hours, opening hours, declared maximum, R16) are drawn this way, independently per facility and component, since an error in one facility's figures is its own. When a group or service has no value of its own and the general value applies (ADR 0021), its width is combined with an extra width for the general value (`σ = √(σ_level² + σ_general²)` on the log scale).
  2. **Widths estimated from pairs of sources.** Where the same facility input is known from two levels (for example the licence and the facility's own data), the log ratio of the lower to the better level measures the lower level's width ([Ciroth et al. 2013](references.md#ciroth2013) derived pedigree factors empirically in the same way). Pairs are pooled across municipalities through the hub, per input and level. The width blends a provisional value with the pairs, the provisional value counting as `n₀ = 10` pairs: `σ² = (n₀ σ₀² + Σ ln²(ratio)) / (n₀ + n)`. With 10 pairs the data count for half, with 30 for three quarters. The width shows its source: "provisional, no source" or "from n pairs". A systematic difference between levels (median ratio away from 1) is reported, not corrected (#98).
  3. **Provisional widths** (placeholders, versioned in the parameter set and moved by the sensitivity analysis): facility data ±10 %, declared ±20 %, regulatory ±35 %, a single expert value ±50 %, general value instead of a specific one ±10 % more (combined as in 1).
  4. **Expert ranges are widened.** Experts' 90 % intervals typically contain the true value about half the time ([McKenzie et al. 2008](references.md#mckenzie2008)); an elicited low and high are therefore moved away from the most likely value by a factor 2.4 (`1.645 / 0.674`, the ratio of the normal quantiles for 90 % and 50 % coverage) and used as the PERT bounds, clipped to the physical range (≥ 0; ≤ 1 for shares). The factor is a parameter with its source, replaced if calibration data for social services become available.
  5. **Several sources for one value:** the width comes from their spread (OQ-4); the source-level width applies when there is one source.
  6. **Group and all residents drawn together.** For `demand_rate` and `intensity`, the rows of a group and of `ALL` for the same service are drawn with a common quantile (the same uniform number), so a higher demand than expected applies to everyone. On import, the package is checked at the most likely values: a unit where a group's demand exceeds the demand of all residents is reported with the unit and group (a warning). Draws that still violate it are counted and reported (ADR 0021), not corrected.
  7. **Availability.** The general availability row is one draw per Monte Carlo draw for all facilities it applies to (the uncertainty is one lack of knowledge about the municipality's facilities); a facility's own row is drawn separately.
- **Rationale.** No source gives widths for the data of social service facilities. The pedigree approach supplies the form (a quality level becomes a multiplicative factor) and its later empirical derivation supplies the way (measure the spread between better and worse sources); the platform's own pairs of sources make the widths measurable, and the hub pools them so that a few facilities per municipality add up. Blending avoids a threshold: with 10 pairs an estimated spread can be off by a factor 0.73 to 1.65 (90 % interval), so a few pairs move the width only partly. Experts' overconfidence is measured in the literature and corrected explicitly. A common quantile removes most draws where a group exceeds all residents in the demo (3 % to 0 % at a 12 % group share, 15 % to 0.7 % at 20 %); where it does not, the most likely values themselves put a group above all residents, which the import check reports.
- **Rejected.** Fixed widths with no data path (judgement that never improves); a width from experts every time (much work, not comparable between municipalities); a full correlation matrix (no data); correcting all-residents demand up to the group's in each draw (it would hide a problem of the data).
- **Spec impact.** Spec 01 R16, R24, R34; ADR 0021; Paper 1 §9; implementation #234.
- **Amendment (2026-12-16, maintainer): facility data from a source are exact.**
  1. A facility input that comes from a data source (the facility's own data, a declaration, a regulation) is used as given, with no uncertainty. Places, staff, staff hours, opening hours and the declared maximum are records, not measurements. This replaces decision point 1 for these values; widths by source level and their estimation from pairs of sources (points 2 and 3) no longer apply to them.
  2. The source level is still recorded and shown, and still decides which value is used when there are two (OQ-42).
  3. **Estimates keep a range**, because they are not data: a facility input given by an expert (for example a new facility in a scenario) is drawn with the expert width (single value ±50 %; a low, most likely and high value widened as in point 4); the facilities of a neighbour without data keep the median and the range of the known facilities of the same type (OQ-28).
  4. **Productivity and availability stay uncertain** (parameters of the parameter set, not facility data); the uncertainty of capacity comes from them and from estimated inputs.
  5. Points 6 (group and all residents drawn together) and 7 (availability) stand. Point 4 stands, applied **at the draw**: a row stores what the expert said, and the factor `expert_widening` (a parameter, default 2.4) widens it when the run draws it, so one factor applies to every expert range (ADR 0021).
- **Rationale of the amendment.** An opening schedule or a count of staff read from a source is known; drawing it ±10–35 % would add an uncertainty that does not exist and widen every interval for no reason. What is not known is how much service those hours produce (productivity) and how much of the time they are available (availability), and the values nobody recorded (estimates).
- **Rejected in the amendment.** Widths for every source level, as decided on 2026-12-11 (uncertainty that the data do not have).

**OQ-44 (meaning of an accessibility change in a what-if scenario, §13; raised 2026-12-01 from reading the text).** Scenario D is "Accessibility −20 %". The scenario schema (ADR 0016) has only per-edge changes. To decide before that scenario ticket: whether −20 % means travel times +20 %, access weights −20 % or `T₀` −20 %; for all modes or one; for the whole area or part of it. **Status: decided (2026-12-11).** (#58)

- **Test (2026-12-11, synthetic data only, 60 units, 2,000 draws).** Municipality's service gap ratio for all residents, home care / desk: baseline 25.2 % / 26.7 %; travel times +20 % on all modes 33.4 % / 29.8 %; walking only 25.2 % / 27.5 %; car only 33.4 % / 28.9 %; `T₀` −20 % 35.1 % / 30.8 %; access weights −20 % everywhere 25.2 % / 26.7 %, exactly the baseline.
  - **Weights scaled everywhere change nothing.** 2SFCA shares each facility's capacity in proportion to weighted demand; a common factor on every weight cancels between the two steps.
  - **Times and `T₀` are linked.** The weight depends on time / `T₀` only (OQ-36): times +20 % equal `T₀` −16.7 %, and `T₀` −20 % equals times +25 %.
  - **The mode matters.** Home-care staff drive, so slower walking changes nothing for that service.
- **Decision.** "Accessibility −20 %" is a **travel-time increase on roads the user selects**: per selected edge, per mode (walking, car; public transport once timetables exist), a relative change of travel time, for example +20 %. This is the existing scenario change of an edge (`EdgeChange`, ADR 0016), applied before travel times are computed (#79). Scenario D of Paper 1 §13 is such a scenario; the result page says it in words ("if the selected roads take 20 % longer").
- **Rationale.** A slower trip is a change in the world that a municipality can foresee or cause (road works, fewer services, traffic) and is applied to the network like closed roads and traffic (OQ-53), so new facilities of the same scenario get correct times. `T₀` describes behaviour, is already uncertain (OQ-3) and is assessed in the sensitivity analysis (OQ-43), as decided for public transport (OQ-52).
- **Rejected.** Access weights −20 % (no effect when applied everywhere, which would mislead); `T₀` −20 % as a scenario (a behavioural assumption, not a change in the world).
- **Later, nice to have.** Selecting the roads by drawing a polygon on the map, or the whole study area at once (all edges in it get the change; an edge crossing the boundary gets it on its part inside).
- **Spec impact.** Spec 01 §2 (point 12), R28; ADR 0016 (no schema change); Paper 1 §13.

**OQ-46 (accessibility indicator on the maps, §5, §15.1; raised 2026-12-02 with Spec 01).** §5 turns travel times into access weights and maps `Accessibility^{g,m}` per group and per mode, but does not say which quantity is mapped. Facilities offer different services, so it is also unclear whether the indicator is per service. **Status: decided (2026-12-11).** (#54)

- **Options.**
  1. **2SFCA accessibility per mode**: `Σ_f R_{f,s} · w_if^{g,m}`, with `R_{f,s}` from the baseline competition step (OQ-2, OQ-6): service units per unit of demand that the group would receive if it used only mode `m`; per service.
  2. **Weighted count of reachable facilities** `Σ_f w_if^{g,m}` offering the service: ignores capacity and competition.
  3. **Travel time to the nearest facility** offering the service: simple and close to Paper 2 access deterrence (OQ-11), but ignores capacity and alternatives.
  4. Capacity-weighted `Σ_f C_f · w_if^{g,m}`: not a measure of supply (OQ-2), because it counts a facility's capacity once for every unit that reaches it.
- **Recommendation:** option 1 per service, since it is the standard 2SFCA accessibility and consistent with supply; option 3 shown next to it as an explanation ("nearest facility 78 min on foot").
- **Decision.**
  1. **Indicator: demand coverage per mode** (option 1): `Σ_f R_{f,s} · w_if^{g,m}`, with `R_{f,s}` from the all-residents competition step of the run (R19). In words: if everyone in the unit travelled by this mode, the share of their demand that could be covered. Per service, group and mode (walking, car; public transport where timetables exist, OQ-52); for staff-travel services, one map with the staff's fastest mode (R12). Above 100 % means spare capacity.
  2. **Next to it, as an explanation:** the travel time to the nearest facility offering the service (option 3), in the unit's details.
  3. **Facility coverage:** each facility shows `R_{f,s}`, the share of the access-weighted demand reaching it that its functional capacity can cover (above 100 %: spare places; no demand reaching it: reported, R20).
  4. **Several origins** (OQ-51): computed per origin; the unit takes the population-weighted mean.
  5. **Uncertainty:** both carry their draws; the map colours the most likely category, the details give the median and the interval (R30).
  6. **Categories and map design:** 90 % and above, 70–90 %, below 70 %, mirroring the provisional service gap thresholds of OQ-7 (10 % and 30 %) and changing with them. Colours green `#009E73`, orange `#E69F00`, red `#D55E00` (Okabe–Ito, readable with the common forms of colour blindness). *Amended 2026-12-14 (maintainer, #85): the colours follow the one scale of ADR 0026, blue for 90 % and above, the light neutral for 70–90 %, orange below 70 %; the symbols stay.* Units: a light tint of the category. Facilities: a white circle with a thick ring in the category colour, a dark outline and a symbol (✓, !, ✕), so they stand out from units of the same colour and the category is never shown by colour alone.
- **Rationale.** Coverage counts the places of the facilities and the people competing for them, as the allocation does; travel time alone rates a unit next to a full facility as well served and a unit with two facilities at 18 minutes as poorly served. Coverage per facility shows where a facility is overloaded. Mirroring the service gap thresholds keeps one meaning of red across the maps.
- **Rejected.** Travel time as the main indicator (ignores places and alternatives); weighted count of reachable facilities (ignores places); capacity in reach (counts the same places for every unit that reaches them).
- **Wording.** Greek «κάλυψη της ζήτησης», never bare «κάλυψη», which already means data coverage in the hub (glossary).
- **Spec impact.** Spec 01 §4.3, §4.5, R14; Paper 1 §5, §15.1.

**OQ-47 (maximum acceptable waiting time in the static weekly gap, §8; raised 2026-12-02 with Spec 01).** OQ-8 and OQ-26 define unmet expressed need as requests not fulfilled within the service's maximum acceptable waiting time, while the Paper 1 gap is a weekly balance `max(0, D − S)` without queues. With waiting times longer than a week (14 days for the demo desk), it is unclear whether the waiting time changes the Paper 1 gap. **Status: decided (2026-12-11).** (#55)

- **Options.**
  1. No role in Paper 1: in a typical week at steady state, demand above supply is unmet every week regardless of the threshold; the threshold takes effect where queues are observed (tickets, Paper 4); stated as a limitation.
  2. Carry-over between weeks with the week-to-week variation of demand: a week's supply serves requests of earlier weeks within the threshold.
- **Decision: option 2, with the variation that needs no new data, in steps of a day (default) or a week.**
  1. **Requests vary at random.** Within each draw, the number of people making requests in a step is Poisson with the typical week's mean (`P × r`, R6) times the step's share, for each unit, group, service and car-access class; each brings `k` service units. People request independently, so this variation exists even when the mean is constant.
  2. **A queue with the waiting time.** In each step the draw's typical-week supply (R19), times the step's share, serves requests first in, first out; a request not served within the service's maximum acceptable waiting time (OQ-26) is unmet.
  3. **Step of a day (default).** The waiting time counts calendar days, as the resident waits, so a request is unmet if not served within that many days of the request. A day's supply is the weekly supply times that day's share of the facility's weekly opening hours (OQ-39). Requests fall on the opening days in equal shares, unless the data package gives the service's shares by weekday (optional). Both are assumptions, shown as such when the data do not give them.
  4. **Step of a week (alternative).** Faster; the waiting time counts whole weeks, `W = max(1, ⌊days / 7⌋)`, and changes of opening days with the same weekly hours have no effect. It is a run setting, as an alternative of the method compared between runs (OQ-43).
  5. **The step is recorded with the run** and shown on the run page and in a unit's details; runs with different steps are compared only with a visible "different method" mark.
  6. **The draw's gap** is the mean weekly unmet demand over simulated weeks after a warm-up; the gap ratio divides it by the mean demand. The interval over draws keeps its meaning (uncertainty of the inputs); the variation between steps enters each draw's mean.
  7. **Known answer.** With a week step and `W = 1` the gap is `E[max(0, N k − S)]` with `N` Poisson: mean demand 100 and supply 100 (k = 1) give 3.986 per week; 90 give 0.750; 110 give 10.911, where the weekly balance gives 0, 0 and 10. A day step with a facility open one day a week, all requests on that day and a 6-day waiting time gives the same values.
- **Rationale.** The weekly balance of a typical week does not see that weeks differ. When the waiting time is short, a busy week's surplus is lost, so the balance understates the gap where a facility is just sufficient; when it is long, a quiet week absorbs the surplus. A synthetic test (capacity 100 per week, Poisson weekly requests) gave 4.0 unmet per week with a 7-day limit and 0.4 with 14 days, where the weekly balance gives 0; with mean demand 110, 10.8 and 9.8 against 10. Monte Carlo draws are versions of the typical week under input uncertainty, not consecutive weeks, so the steps are simulated inside each draw. The day step takes any waiting time as given and shows the effect of opening days; the week step is about seven times faster in the queue and serves first looks and many scenarios.
- **Rejected.** Option 1: it leaves out an understatement that can be corrected without new data. A week step only: it rounds waiting times and cannot show changes of opening days.
- **Limitations.** Seasonality and special weeks (winter, benefit deadlines) vary more than Poisson; they need weekly request counts for at least a year from the municipality and are left for when such data exist. Queues within a day (hourly demand, for example Erlang formulas) are left for Paper 4. Supply per unit is the typical week's allocation; the allocation is not recomputed every step.
- **Spec impact.** Spec 01 §2 item 8, R33, KA-8; Paper 1 §8, §15. Implemented with #231; the scenario change of opening hours is #233.

**OQ-48 (population change of a group in a what-if scenario, §13, §15.7; raised 2026-12-02 with Spec 01).** Scenarios may change population per unit and group (ADR 0016). Since all residents compete for capacity (OQ-6), a change to a group may or may not change the all-residents population. **Status: decided (2026-12-11).** (#56)

- **Options.**
  1. The group change adds or removes the same people from all residents (new residents).
  2. All residents unchanged (composition change, for example ageing).
  3. The scenario states both changes explicitly; the platform checks group ≤ total.
- **Recommendation:** option 3; it needs a field for an all-residents change in the scenario schema (ADR 0016).
- **Decision.**
  1. **The user states what the change means**, with no default: *new residents* (all residents change by the same number of persons), *same residents* (all residents unchanged: a change of composition, for example ageing), or *other* (the user gives the change of all residents). The platform refuses a result where a group exceeds all residents.
  2. **All-residents demand changes by the demand of the people who changed**, not by the average rate: for new residents, `Δ × r_g × k_g` (they bring the demand of their group); for the same residents changing group, `Δ × (r_g × k_g − r^{all} × k^{all})`, the all-residents average standing for their demand before. Computed with each draw's rates.
  3. **Other groups are unchanged** unless the scenario changes them too; their results still change through the competition for capacity. Two changes in one unit that concern the same people (older and low income) use *other* to give the change of all residents once.
  4. Example (invented): 1,000 residents, 300 older, rates 5 % (all), 10 % (older), 6 % (low income); one facility with 45 places. "+100 older": new residents give all-residents demand 60 and a service gap of 25 % for older people and for low-income people (10 % in the baseline); same residents give 55 and 18 %.
- **Rationale.** The platform cannot infer from a group how all residents change (OQ-6); a silent assumption would hide the choice. With the average rate, ageing would leave the competition unchanged, and new older residents would count as average residents although they request twice as much; adding the demand of the people who changed keeps the competition consistent with who lives in the unit.
- **Rejected.** Always new residents; always the same residents; all-residents demand from the average rate.
- **Limitation.** For the same residents, the average rate stands for their demand before; people outside the group request less than the average, so the increase is slightly understated. Composing all-residents demand from age groups (OQ-56) would remove it.
- **User interface.** The editor's wording and layout for the three choices are reviewed with the maintainer before v0.3 is completed.
- **Spec impact.** Spec 01 R28; ADR 0016 (`population_changes` gain the change of all residents); Paper 1 §13.

**OQ-55 (population of the analysis year: projecting the census by age; raised 2026-12-11 by the maintainer).** Population per unit comes from a census of a given year (2021), while an analysis describes a later year. Cohorts age in between: five years after the census, people aged 60–64 are 65–69, so a group defined by age (for example 65+ or 75+) is undercounted if census counts are used as they are. Status: open, to decide once the age detail of the population data is known (#205).

- **Option under discussion.** Bring the census population to the analysis year in data preparation by the cohort-component method: shift each age group forward by the years elapsed, apply survival probabilities by sex and age, and optionally net migration by age; record the steps in a `DP-NNN` note. The projected counts then carry uncertainty that grows with the years elapsed (an uncertain input, OQ-45). The same method can also define a future-year scenario (OQ-48).
- **Data needed.**
  1. Population per spatial unit (postal code) **by sex and five-year age group**, up to 85+ (finer above 75 if 75+ groups are used), at the census reference date: from the census at building-block level aggregated to postal codes (#205), or another table that gives age per small area.
  2. **Survival probabilities** by sex and age: life tables of ELSTAT, national or regional, for the years between the census and the analysis year.
  3. **Net migration** by age, optional: annual population estimates by region, sex and age (ELSTAT), applied as rates; or municipal records where they describe residents.
  4. **Births**, only if a group includes children: births or fertility rates by region.
  5. Groups not defined by age (low income, mobility limitation): not projected by cohorts; kept at the census share, or from their own source, stated in the `DP` note.
- **Spec impact.** Spec 01 §4.1 (population), DP notes, ADR 0013 (population date in the package); Paper 1 §3.3.

**OQ-56 (all-residents demand composed from age groups; raised 2026-12-11 by the maintainer).** All-residents demand is `Pop × r^{all} × k^{all}` (R6), with one average rate. When the age structure changes (ageing, a projected population, OQ-55, or a population scenario, OQ-48), the average stays fixed, so the competition for capacity does not reflect that older residents request more. Example (invented): 1,000 residents of whom 300 older, rates 5 % (all) and 10 % (older); 100 residents turning 65 leave all-residents demand at 50 with the average, but raise it to 55 when the change in their own demand is added. Status: open.

- **Option under discussion.** Compose all-residents demand from age groups, each with its own rate and intensity: `D^{all} = Σ_a Pop_a × r_a × k_a`, which follows the age structure of each unit and year. Groups defined otherwise (low income) remain lenses with their own rates.
- **Data needed.**
  1. Population per spatial unit **by age group** (the same table as OQ-55, item 1).
  2. **Demand rate per age group** and service: the share of each age group that requests the service in a typical week, for example from the service's records (beneficiaries by age per year, divided by population by age), regional statistics or literature (OQ-6).
  3. **Intensity per age group** and service (service units per person per week), from the same records.
  4. A check: the composed demand against the service's recorded totals, where they exist (activity reports).
- **Relation.** Changes the all-residents level of R6 and of OQ-6 (demand rates); the group level stays as it is. Until decided, scenarios use the rule decided in OQ-48.
- **Spec impact.** Spec 01 §4.2 (demand rate), R6; ADR 0021 (`demand_rate` keyed by age group); Paper 1 §6.

**OQ-49 (group gap from the two car-access classes, §8; raised 2026-12-02 with Spec 01).** OQ-5 splits each group into classes with and without car access and breaks the gap down by class. If one class receives more supply than its demand and the other less, the group gap differs depending on whether it is computed on the group totals or as the sum of the class gaps. **Status: decided (2026-12-02).**

- **Options.**
  1. **Sum of class gaps:** surplus of the car class does not cover people without a car, since supply follows the people who can reach it; the class breakdown then adds up to the group gap.
  2. **Gap of group totals** `max(0, D − S)`: surplus of one class offsets the gap of the other; the breakdown does not add up.
- **Status: decided (2026-12-02): option 1, sum of class gaps.**
- **Decision.** `SG_{i,g,s} = Σ_κ max(0, D_{i,g,s}^κ − S_{i,g,s}^κ)` over the classes with and without car access; the gap ratio is `SG / D`. The same rule applies to the all-residents lens.
- **Rationale.** Supply follows the people who can reach it, so a surplus of people with a car does not serve people without one; the class breakdown adds up to the group gap, which keeps the explanation of OQ-5 ("mostly a gap of people without a car") exact.
- **Rejected.** Gap of group totals (hides the gap of people without a car behind the surplus of people with one; the breakdown would not add up).
- **Limitation.** The group gap is never smaller, and can be larger, than the gap of group totals; the difference is surplus that stays with the car class.
- **Example** (Spec 01 §9, KA-3b): group demand 6 with a car and 14 without; supply 6.48 and 8.09. Sum of class gaps 0 + 5.91 = 5.91; gap of totals would be 5.43.
- **Spec impact.** Spec 01 R22, §4.3, §9; Paper 1 §8, §15.

**OQ-50 (structure of the Paper 1 BBN, §2, §9; raised 2026-12-02 with Spec 01).** Which edges the Paper 1 BBN has: whether accessibility feeds effective supply, whether population group feeds demand only, and whether the uncertain inputs are nodes. Since the CPTs are learned from the Monte Carlo draws (OQ-4), the structure decides which explanation queries can be answered (§9: is a high gap due to low capacity, low accessibility or high demand?). **Status: decided, provisionally (2026-12-10).** (#53)

- **To investigate.** Which parents Effective supply has (functional capacity, accessibility, competing demand of all residents, OQ-6); whether accessibility is one node or one per mode or car-access class (OQ-5); whether population group is a node or the network is built per group (as Paper 3 runs vulnerability per group); which uncertain inputs (Spec 01 §4.2) become nodes so that their per-draw states can be stored (OQ-4); CPT size for the chosen structure (with OQ-7); whether the zone type of a unit (OQ-54) is a node.
- **Candidate.** Accessibility → Effective supply, as in §2 and in the 2SFCA computation, with the network built per group; to be checked on the demo draws (how much each structure explains, size of CPTs).
- **Investigation (2026-12-10, synthetic data only).** Draws from the platform's own chain (T₀ by level, class weights, 2SFCA, service gap, joint draws from the parameter set; #66–#70) on the demo and on a random synthetic area of 50 units. Thirteen candidate structures, one network per group and service, nodes in three states (OQ-7). Each was judged on how well it predicts the service gap state from its causes on draws it did not see, and on whether its explanation queries ("given a High service gap, how often is access low?") match the frequencies in the draws.
  - A network in which supply is the only path to the service gap keeps less information than its causes. With demand as an input of supply, as in the computation and in Paper 1's final diagram, it explained 30 % of the service gap's uncertainty and answered correctly about supply, but put low access at 69 % of High service gaps where the draws show 81 %. Without a supply node it explained 42 % and every explanation matched the draws within 2 points.
  - Access and capacity in reach move together (correlation 0.98), because the second is computed with the first; a network that treats them as independent gives wrong explanations.
  - Where residents travel, access **without a car** separates High service gaps from the others: low in 88 % of High service gaps and in none of the others. Access averaged over both classes shows it only weakly (37 % against 9 %).
  - The physical → functional capacity step adds no information (availability varies by draw only).
  - A structure-learning check (pgmpy hill climbing, BIC) found every edge of the chosen structure for a service residents travel to; its own structures differed between services and often reversed edges, so it serves as a check, not as the source of the structure.
  - With the demo's placeholder values the service gap hardly varies (home care almost never above 10 %, the desk almost always High), so the demo needs other placeholders before a network can learn from it (#219).
- **Decision (provisional).** One network per group and service, with five nodes:

  ```mermaid
  flowchart LR
      D["Demand of the group"] --> G["Service gap state<br/>Low / Medium / High"]
      AN["Access without a car"] --> G
      AC["Access with a car"] --> G
      AN --> AC
      AN --> C["Capacity in reach"]
      AC --> C
      C --> G
  ```

  1. **Demand**: the group's estimated demand in service units per week.
  2. **Access without a car** and **access with a car**: the sum of the class weights `w` over the facilities offering the service (OQ-3, OQ-5). For staff-travel services both equal the staff weight (R12).
  3. **Capacity in reach**: the sum over facilities of functional capacity × the class weights averaged by the car-access share.
  4. **Service gap state**: the states of OQ-7.
  5. Inputs in terciles of their draws over all core units (OQ-7); each draw enters as hard evidence.
  6. **Supply is not a node.** It stays explicit as a computed result of every run (R19, shown on the maps), next to every explanation; the network explains the service gap by its causes.
- **Rationale.** Access is the interface between the supply of services and the abilities of the people who use them, and depends on supply and demand ([Lévesque et al. 2013](references.md#levesque2013), p. 2). The resources available with their capacity (here capacity in reach) are a dimension distinct from a person's ability to reach care, which depends on personal mobility and available transportation (p. 6); the dimensions are not independent (p. 6), which the edges from access to capacity in reach express. Availability and geographic accessibility are separate dimensions of access ([Penchansky & Thomas 1981](references.md#penchansky1981)); a car is an axis of transport-related exclusion ([Lucas 2012](references.md#lucas2012)), hence access per car-access class (OQ-5). On the synthetic draws this structure explained the most and gave correct explanations.
- **Rejected for now.** Supply as the only path to the service gap, as in Paper 1 §2, §9 and the final diagram (keeps less information; its supply answers are right but its cause answers are not); supply as an extra node beside the service gap (supply answers less accurate, largest tables); one access node for both classes (hides the cause without a car); the capacity chain physical → functional as separate nodes (no added information); a structure learned from the draws (differs by service and reverses edges).
- **Limitation.** The sources are about health care; using them for social services is our assumption. The gap state's table has 81 parent combinations, many of which never occur because access and capacity in reach move together; queries are about combinations that occur. Explanations depend on the discretisation (OQ-7).
- **Provisional until** the other sources are read (Marcot et al. 2006, Chen & Pollino 2012, Neil et al. 2000; Penchansky & Thomas 1981) and the domain expert has commented; and checked again, with the structure-learning test, on the first real study area (v0.4).
- **Spec impact.** Spec 01 §2 (point 10), §4.4, R26; Spec 00 §4.4 (Paper 1 BBN); Paper 1 §2, §9, final diagram.
- **Amendment (2026-12-15, maintainer, #89): explanation per spatial unit and per area.** The network is learned from all core units of one group and service, and the spatial unit is not a node, so a query to the network gives the same answer to every unit in the same gap state. A unit's details therefore give both:
  1. **The unit's own explanation**, from its draws: among its draws in a gap state, how often each cause is in each state, next to how often in all its draws. Example (demo, all residents, desk, A4): High in 79 % of draws; in those, access without a car is low in 100 %.
  2. **The rule of the area**, from the network: `P(cause state | gap state)` over all core units (A4's example: 76 %).
  The cause whose adverse state (high demand; low access or capacity in reach) is most frequent in the unit's draws is marked as the most likely cause.
- **Rationale of the amendment.** The unit's own frequencies say why this unit's gap is high; the network says what goes with a high gap across the municipality, and is the structure that experts check and Paper 4 updates. Side by side they show whether the unit follows the area's rule.
- **Rejected in the amendment.** The network's answer alone (the same sentence for every unit in a state); the unit's frequencies alone (leaves the network out of what users see).
- **Amendment (2026-12-26, maintainer): causes and their relations without a network (OQ-4 amendment).**
  1. **The four causes and their states stay**: demand, access without a car, access with a car, capacity in reach, in terciles of their draws (OQ-7). Supply stays an explicit result, not a cause.
  2. **The unit's explanation does not change**: the frequencies in its own draws.
  3. **The area's explanation is counted too**: how often each cause is in each state among the draws of all core units in a gap state. It replaces the network's `P(cause state | gap state)`. Both explanations are then the same measure, for one unit and for all.
  4. **The diagram stays as a stated assumption**, not as a network with probability tables. It says which cause comes before which, and only the what-if guide (OQ-61) uses it. One relation is added, because each unit has its own demand and its own access:

     ```mermaid
     flowchart LR
         AN["Access without a car"] --> AC["Access with a car"]
         AN -. "same unit" .-> D["Demand of the group"]
         AC -. "same unit" .-> D
         AN --> C["Capacity in reach"]
         AC --> C
         AN --> G["Service gap state<br/>Low / Medium / High"]
         AC --> G
         D --> G
         C --> G
     ```

     The dotted lines do not say that access produces demand. They say that the two go together across units, so a question about demand compares draws with the same access.
- **Limitation of the amendment.** An explanation says what goes together with a high gap, not what causes it. The relations are an assumption to be discussed with the domain expert, and remain provisional.
- **Amendment (2026-12-26, maintainer): what the unit's details name.** Replaces the mark of one most likely cause (amendment of 2026-12-15). Two separate statements, each with its shares next to it:
  1. **Standing difficulty**: every cause whose adverse state (high demand; low access or capacity in reach, in the terciles over all core units) holds in at least **90 %** of all the unit's draws. It says how the unit differs from the others. Access is named before capacity in reach, which follows from it.
  2. **What the answer depends on**: whether the gap is high depends mostly on the cause that rises most in the unit's High draws, with terciles cut **within the unit's own draws**, if its adverse third is at least **10 points** more frequent there than in all the unit's draws. It points to the value worth measuring better.
  3. **Neither holds**: "none of the four causes stands out here". A unit without High draws has no statement about a high gap.
  4. **Wording.** Draws are possible values of a situation that is not known exactly, not successive weeks. The text says "depends on how large the demand really is", never "the gap rises when demand rises". High demand reads "many requests compared with other units".
- **Test (synthetic; demo 1.0.0, model 0.12.0, 10,000 draws, seed 1; 6 units, 4 lenses, 2 services: 48 cases).** The single mark named a cause that is less than 10 points more frequent in the High draws than in all draws in 22 cases, and one that holds in less than half of the High draws in 3. The two statements say something in 46 (standing difficulty 14, dependence 35, both 3). With terciles over all units for the second statement, 4 cases instead of 2 would have none. No case changes in five runs of 1,000 draws. Example (all residents, desk, A1): access without a car is low in 96 % of all draws, a standing difficulty; high demand within the unit's own draws rises by 24 points.
- **Rationale of the amendment.** The two statements lead to different actions: where to intervene, and what to measure. One mark mixed them.
- **Rejected in the amendment.** The most frequent adverse cause alone (often as frequent in all draws); the cause that rises most alone (says nothing for a unit whose access is always low).
- **The two limits are provisional**, chosen on the demo after seeing the results, without a source. They are recorded with a version in each run. The final values come in three steps, each with its criterion fixed before it runs:
  1. **Synthetic areas with a known answer.** Areas are built where one cause is made the reason on purpose, each of the four in turn, and areas where none is. For the second limit, the smallest value is kept that names a cause wrongly in at most 5 % of the areas without one; the test also reports how often the true cause is found. If a cause is rarely found at any limit, the rule changes, not the limit.
  2. **Experts, for the first limit.** Data cannot say how often is "standing": it is the meaning of a word. For units of the first study area, experts who do not see the platform's statement say which difficulties are standing. The limit that agrees best is chosen on half of the units and checked on the other half.
  3. **Fixed before the results.** The limits are fixed before the results of the study area are read, and a sensitivity check reports how many statements change with 80 % and 95 %, and with 5 and 15 points.
- **Limitation of the amendment.** On the demo the second statement always names demand, whose range is the widest; whether it finds another cause is what step 1 tests. It has to agree with the sensitivity analysis (OQ-43). Competition by other residents for the same facilities is not one of the four causes.
- **Amendment (2026-12-26, after step 1): the rule for what the answer depends on.** Replaces point 2 of the amendment above; the standing difficulty and its provisional 90 % do not change.
  1. **Measure.** For each cause, how well its values separate the unit's High draws from its other draws: the probability that a High draw has a larger value than another draw (ties count half), minus 50 %, in points and without its sign. 0 means no difference, 50 complete separation. No terciles are used.
  2. **Named cause.** The one with the largest value, if it is at least **18 points**.
  3. **Access before capacity in reach.** Capacity in reach is named only if it is at least 5 points above every access that reaches the limit; otherwise the access is named, because it comes first in the relations above and the two move together.
  4. **Either direction.** A high gap can go with **high** access: when everyone reaches further, more people compete for the same facilities. The statement therefore says which value the answer depends on, not that the value is unfavourable.
  5. **All draws High, or none**: no statement about what it depends on.
- **Test of step 1 (synthetic areas with a known answer).** One input is made responsible for at least 80 % of the variance of the gap ratio, in a random unit of a new random area (1,000 draws, High in 10–90 % of them); in two kinds of areas none of the four causes is responsible (competition by other residents; labels at random). Criteria fixed before each run: a cause named wrongly in at most 5 % of each kind without one, the right cause in at least 80 % for every cause; limit set on half of the cases, checked on the other half; 400 cases per kind and service.
  - The former rule failed: it needed 14–15 points instead of 10, found access with a car in 0–24 % and could name nothing where the gap is High in more than 77 % of draws.
  - Two revisions followed, each on new areas. The last one is the rule above. On the check half it finds demand 100 %, capacity in reach 100 %, access without a car 100 %, access with a car 96 % (residents travel) and 85 % (staff travel), and names a cause wrongly in at most 2 % of either kind without one.
  - On the demo (48 cases) it names demand in 43, access without a car in 1 and nothing in 4, where every draw is High. Two cases change between runs of 1,000 draws; in them two causes are almost equal.
- **Limitation.** The rule was revised twice after seeing results, so the last test is the only independent one. In the test one input is responsible on purpose; when several matter alike, the one named can change between runs, and the shares next to the statement show it. The 80 %, 5 % and 5 points are our judgement, without a source. Step 2 (experts) and step 3 remain.

**OQ-51 (origin points of a spatial unit for travel times, §5; raised 2026-12-04).** Travel time `T_if^{g,m}` is measured from unit `i` to facility `f`, but the paper does not say from which place inside the unit. Today one network node per unit is used (the node given by the source, otherwise the node nearest to a point on the unit's surface; DP-003 step 6, `hub.base.centroid_rule`). A single point hides differences inside the unit (OQ-37) and can lie where nobody lives. **Status: decided (2026-12-09).** (#192)

- **Options.**
  1. **One representative node per unit** (today): simple, needs no extra layer; wrong for large or elongated units and for units whose geometric centre is empty.
  2. **Population-weighted centre** of the unit: one node, from population on a finer grid or on building blocks (needs the population layer of OQ-37).
  3. **Several origins per unit, weighted by population**: settlement nodes (οικιστικές περιοχές) or the centre of each residential land-use patch; `T_i` is the population-weighted mean (or each origin enters `w(T)` and the weights are averaged), so a unit with two villages is not described by the empty land between them.
  4. **Origins from building footprints** or address points: the finest; needs data that is rarely open and raises small-number and privacy questions (OQ-21, OQ-35).
- **To decide.** Which option the baseline uses; whether the weight `w(T)` is applied per origin and then averaged, or to the mean time (these differ because `w` is not linear); how the choice is stored in the package (layer of origins with population share, stable ids, method and version, `DP-NNN` note; ADR 0013 format change); and that the same origins serve every group (group travel times act through `T₀`, OQ-36).
- **Data needed for options 2–3** (issue #164): land-use or settlement layer and a way to assign population to its parts, both with a processing note and a licence.
- **When.** The mechanism is decided and implemented on synthetic data in v0.3 (#192, #194; maintainer decision, 2026-12-07). Which origins a real study area uses is judged in v0.4 with its open data (#164).
- **Status: decided (2026-12-09): option 3, several origins per unit, with access weight and gap per origin.**
- **Decision.**
  1. **Origins** are network nodes next to each residential part of the unit, each with its share of the unit's population; the shares of a unit sum to 1. The same origins serve every group (group differences act through `T₀`, OQ-36).
  2. **Weight per origin.** `w(T)` is applied to the travel time of each origin, never to a mean time of the unit. Example (invented): origins at 10 and 50 min with `T₀` = 45 min: the first counts almost fully and the second not at all; the mean time of 30 min would let both count about half.
  3. **Gap per origin.** Origins are the demand points of the 2SFCA allocation; supply and gap are computed per origin and the unit's gap is the **sum of its origins' gaps**, as for the car-access classes (OQ-49). Example (invented): two villages of 50 people, one facility with 80 places that only one village reaches: 50 unmet, not the 20 of the unit as a whole, which would give the empty places to people who cannot reach them.
  4. **Reporting.** Maps and totals stay per spatial unit (invariant 1); the unit's details list its origins with their gap and the places left over, to explain the unit's value.
  5. **Preparation outside the platform**, documented step by step in the user guide with a QGIS Processing model: residential polygons (building blocks, else the residential classes of a land-cover layer) cut at the unit boundaries; one point on the surface of each part, linked to the nearest network node within a maximum distance (else reported); population from the blocks where they have it, else shared by area; check that every inhabited settlement has at least one origin. Which source a real study area uses is chosen in v0.4 (#164).
  6. **A package without origins** keeps one node per unit (option 1), through the same unit-to-node table, so results are unchanged. **A package with origins lists every unit** (a unit with one residential part has one origin with share 1); the import refuses a package whose origins layer leaves out a unit.
- **Rationale.** A unit with two villages is described by where people live, not by the empty land between them; the gap per origin keeps supply with the people who can reach it.
- **Rejected.** One node per unit (hides villages that cannot reach a facility); one origin per settlement (a settlement can have separate parts); a population-weighted centre (still one point).
- **Limitation.** In the proportional 2SFCA allocation a near origin can receive more places than its demand while a far one has a gap, so the unit's gap can be somewhat larger than with an allocation capped by demand; that comparison is the sensitivity alternative N-2b (OQ-2). Sharing population by area assumes the same density in every residential part.
- **Already in place (#166, ADR 0024).** The core travel-time functions (`travel_times`, `nearest_times`) take any mapping of origin id to network node, so several origins per unit pass as ordinary origins; what this question decides is only which origins, with what population shares, and how their times combine into the unit's value.
- **Spec impact.** Spec 01 §4.3 (travel time), R13; Paper 1 §5; DP-003 step 6; ADR 0013.
- **Amendment (2026-12-16, maintainer, #194): many origins, adapted to density.** Origins may be many (for example the street corners of building blocks), so:
  1. **Origins by density.** In the urban zone (OQ-54), building blocks are grouped in grid cells, 500 m by default (a setting of the preparation, recorded in its DP note), cut at the unit boundary and at major barriers (fast roads, rivers, railways); each cell is one origin, on the network node nearest to its population-weighted centre, with the cell's residents. In the other zones each residential part is one origin, as in decision 5, so a separate settlement always has its own origin. Rejected: an origin per street corner or per block (many points with few residents, travel times within 1–3 min of each other, well below the uncertainty of `T₀`, and much more computation); one origin per network node (hardly fewer origins in a dense centre).
  2. **BBN nodes of a unit** (OQ-50): the population-weighted mean over its origins, as for demand coverage (OQ-46 decision 4), so the network learns one case per unit and draw (the least noise).
  3. **The settlement is not hidden.** The unit's gap is the sum of its origins' gaps (decision 3), so the explanation can say where it comes from: a part (a settlement, or a grid cell) whose share of the unit's gap is at least twice its share of residents, with at least 10 % of the residents (display thresholds, settings with these defaults), is named with both shares, draw by draw with their ranges. Example (invented): "20 % of the residents have 70 % of the service gap; no facility is reached there on foot." Rejected: one BBN case per origin (many small, noisy cases; changes the unit of the network); the worst origin (a corner with a few residents would describe the whole unit); the access of the worst fifth of residents as the node (a share with no source).
  4. **Nearest facility of a unit:** the facility nearest for the most residents (origins weighted by their share, over the draws), with the median minutes and their range, and the share of residents who reach no facility within `T₀`; the route shown starts from the origin closest to that median. Rejected: the origin with the largest share (arbitrary among many small origins); a mean of minutes (meaningless when origins reach different facilities or none).
  5. **The unit's details** give a summary by part instead of a list of every origin (replaces decision 4's list).
  6. **The platform must handle many origins**; #194 measures its time and memory on a synthetic area of that size. Which origins a real study area uses, and whether 250 m, 500 m or one origin per node changes its results, is tested on the first real study area (#164).
- **Rationale of the amendment.** Detail where it changes travel times (separate settlements, barriers), not where it only adds points; a unit-level network keeps the explanation steady, and the exact split of the gap by part shows the settlement that a mean would hide.

**OQ-52 (public transport access: timetables, outward and return, §5; raised 2026-12-07).** OQ-5 gives people without a car the better of walking and public transport, without saying how a public transport travel time is obtained. Outward and return journeys differ, and with few services a day the return may not exist within the facility's opening hours. **Status: decided (2026-12-09).** (#202)

- **Options.**
  1. **Timetables, both directions**: for chosen departure times within the opening hours, the outward trip with its waiting and the first return trip; no pair of trips means not reachable by public transport. One method for towns and villages; needs timetables (for example GTFS).
  2. **Fixed time per direction plus waiting from the frequency** (half the interval between services): simple; does not show a return that is hours later or missing.
- **Status: decided (2026-12-09): option 1, timetables in both directions, averaged over all opening hours.**
- **Decision.**
  1. **Examined times.** Every opening day of the facility, from its weekly pattern of opening hours (OQ-39, weekly part), at a fixed step within the opening hours. The step is a run setting, 30 minutes by default.
  2. **Time at one examined time.** Walking to the stop, waiting and riding to the facility, arriving by the examined time; then, after a visit of the **service's visit length** (a service attribute), waiting and riding back and walking home, by the first return trip of the same day. The visit itself is not counted. The two directions are added, so public transport has its own `T₀`, on the round trip.
  3. **Weight.** The time becomes a weight with `w(T)` of OQ-3 and the public transport `T₀`. Without an outward or a return trip the weight is 0.
  4. **Summary.** The public transport weight of a unit and facility is the **mean of the weights over all examined times**. Example (invented): seven examined times with weights 1, 0.5 and five times 0 give 0.21.
  5. **Use.** The class without a car takes the larger of the walking and the public transport weight (OQ-5). *Amended 2026-12-11 (OQ-36): trips may be mixed (walk one direction, ride the other), and the best option is taken at each examined time.*
  6. **`T₀` of public transport** is an uncertain parameter with a range, like the other `T₀` (OQ-3, levels of R9); its values come from sources (OQ-45). It is not a scenario parameter: its influence is shown by the sensitivity analysis (OQ-43) and by local overrides of the parameter set compared run against run (ADR 0021).
  7. **Staff-travel services (amends OQ-5).** The staff use the **fastest** of walking, car and public transport: the largest weight, each mode with the service's `T₀` for that mode (R9, level `m × s`). Public transport follows points 1–4 from the facility to the unit and back.
- **Rationale.** Timetables show a return that is hours later or missing, which a fixed time per direction hides; averaging over all opening hours does not assume that people travel at the best hour; one method works for towns and villages.
- **Rejected.** Fixed time per direction plus waiting from the frequency (hides a missing return); outward trip only (the return may not exist); the best hour of the day (optimistic).
- **Limitation.** Every examined time counts equally, as if a need could arise at any opening hour with the same probability.
- **Future work (N-52a).** When installations have operation data, the hub's onboarding steps could ask each facility how its staff travel (for example the share with a car); a weighting by those shares could then replace the fastest mode.
- **Spec impact.** Spec 01 §4.3, R11, R12, KA-4; Spec 00 §4.1 (travel time); ADR 0021 (`services.csv`: a visit length per service, `T₀` per mode for staff, `staff_mode` no longer selects one mode); Paper 1 §5; #64, #66, #94, #195.

**OQ-59 (public transport stops: link to the walking network, stops a trip may use, changes, §5; raised 2026-12-13).** OQ-52 times a public transport trip from walking to the stop to walking home, without saying how a stop joins the walking network, which stops a person may walk to, or whether a trip may change vehicles. The demo links each stop to one walking node with a number of walking minutes (`transit_stop_links.csv`; the `transit_stops` layer: `node_id`, `walk_min`), and its hand checks use only the stop of the origin's node and the stop of the facility's node, one vehicle per direction (DP-001). A real timetable has many stops, some between nodes and several near one origin. **Status: decided (2026-12-14).** (#279)

- **Options.**
  1. **Link of a stop to the walking network.**
     - *Nearest node with a fixed walking time* (as in the demo): simple; the walk to the stop is the same for every group and does not see closed roads, steps or slope (OQ-36).
     - *Stop on the nearest walking edge*: the edge is split where the stop projects onto it, so the walk to the stop is part of the network and follows the group's rules, closures and scenarios; needs a walking edge near every stop.
     - *Link given by the data*: the package keeps `node_id` and `walk_min`, and the rule lives in the data preparation (`DP-NNN` note, #210); simplest for the model, but the result depends on how each area is prepared.
  2. **Stops a trip may use.**
     - Only the stops linked to the origin's node and the facility's node.
     - Every stop within a maximum walk on the walking network from the origin and from the facility; the limit is an uncertain parameter (OQ-45), possibly per group; the trip takes the best combination.
     - Every stop, with no limit of its own: the walk counts in the round trip and the public transport `T₀` bounds it.
  3. **Changes of vehicle.**
     - None: one vehicle per direction.
     - At most one change, at the same stop or a short walk away, with a minimum change time.
     - Any number (a full timetable search).
- **Example (invented).** From origin O, stop S1 is 2 minutes away with two buses a day to the facility; stop S2 is 8 minutes away on a line every 15 minutes. With only the origin's own stop, S1 counts and most examined times get a long wait or no trip; with every stop within 10 minutes, S2 gives a short round trip at almost every examined time.
- **To decide.** One option per point; for a walking limit, its value, its source and whether it depends on the group; for changes, the minimum change time; whether the walk between stops at a change follows the walking network.
- **Relation.** OQ-52 (the trip at an examined time), OQ-36 (steps and slope on foot), OQ-51 (several origins per unit), OQ-45 (values of uncertain parameters).
- **Decision (maintainer, 2026-12-14).**
  1. **Stops on the walking network.** Each stop is placed on the nearest walking edge, which is split where the stop projects onto it. The walk to, from and between stops follows the walking network and the group's rules: steps, slope, closed roads and scenarios (OQ-36). A stop that cannot be placed on a walking edge is reported and not used.
  2. **Every stop within a walking limit.** At each end, a trip may start or end at every stop within a maximum walk on the walking network from the origin or the facility, and takes the best combination. The limit is an uncertain parameter (OQ-45), the same for every group; the walking time itself already differs by group.
  3. **Up to three changes of vehicle** per direction. At a change a person may walk to another stop, on the walking network and within the same walking limit. A minimum change time is an uncertain parameter (OQ-45).
- **Rationale.** On the network, the walk to a stop sees the same steps, slope and closures as every other walk, so a group that cannot use steps is not given a stop it cannot reach. A stop a few minutes further may have far more services than the nearest one. Trips in a town often need a change, and up to three changes cover the journeys within a municipality while keeping the search bounded.
- **Rejected.** The nearest node with a fixed walking time (the same for every group, blind to steps and closures); a link given by the data (the result depends on how each area is prepared); only the stops of the origin's and the facility's node (hides better stops nearby); every stop with no limit of its own (a search over all stops of a large municipality); no change, or one or two (hide common trips in towns); any number of changes (an unbounded search).
- **Values.** The walking limit and the minimum change time come from sources, with the other values of OQ-45; the demo uses placeholders.
- **Spec impact.** Spec 01 §4.3, R11, R13; ADR 0013 and the `transit_stops` layer (the platform computes the link from the stop's position, in place of `node_id` and `walk_min` of schema 2.1); parameter set (ADR 0021: walking limit to a stop, minimum change time); DP-001, DP-002, DP-007 (the hub linked each stop to its nearest walking node, #195; by position since #292); Paper 1 §5; implemented in #94; #210.

**OQ-61 (what-if queries on the Paper 1 BBN, §9, §10; raised 2026-12-15).** The BBN of Paper 1 explains a computed service gap (OQ-4, OQ-50). A BN can also answer the other way: if a cause were in another state, how likely would a high gap be? Scenarios are computed exactly by the full model (OQ-4), so a rule must say whether the network gives such answers, and in what form. **Status: decided (2026-12-15).** (#320)

- **Options.**
  1. **None**: what-if questions only through scenarios.
  2. **Observational**: `P(gap state | cause = state)`.
  3. **Interventional**: `P(gap state | do(cause = state))`, with the OQ-50 structure, as a guide to which scenario to try, never as a result in service units.
- **Test (synthetic, 2026-12-15).** On the demo (all residents, desk, 1,000 draws), the gap is High in 31 % of draws. Where capacity in reach **is** high it is High in 6 %; if capacity in reach is **set** high (intervention) it is High in 15 %, and set low in 45 %. High capacity in reach goes with good access, so the observational answer mixes the two causes.
- **Decision (maintainer, 2026-12-15).** Option 3, as a **guide**, not a result:
  1. For the area only (one network per group and service, learned over all core units), not per spatial unit.
  2. Next to the explanation, in words, for example "if capacity in reach were high, the probability of a high service gap would fall from 31 % to about 15 %; try it with a scenario", with a link to the scenario editor.
  3. Always with the note that it is a guide from the network, and that a scenario measures the change in service units.
  4. Probabilities of the gap states only, never values in service units, so that it cannot be read as a scenario result (OQ-4).
  5. Only for cause states seen in the draws.
- **Rationale.** The intervention says what changes when **only** that cause changes, which is what a municipality asks before it acts. The observational answer mixes causes that move together, and overstates the gain of a change to the facilities (6 % against 15 % on the demo). A guide helps choose which scenario to build; the full model still gives the one number for each question.
- **Rejected.** None (loses the guide); observational answers (overstate the gain of an intervention).
- **Limitations.** The answer rests on the OQ-50 structure, which is provisional, and on terciles, which lose detail.
- **Spec impact.** Spec 01 §2 (point 10), §4.5; Paper 1 §9, §10; implementation #322, screen with #90.
- **Amendment (2026-12-26, maintainer): answers that rest on combinations never drawn.** An intervention may need combinations of causes that no draw holds; their row in the probability table is uniform (1/3 per gap state) and enters the answer.
  1. **Every answer for a cause state seen in the draws is computed and shown.** With each one the run stores the share of its weight that falls on combinations never drawn.
  2. **Above 5 % the answer is marked** as not accurate, with its share, and is shown apart, in a closed section for checking. The 5 % is provisional. Below it there is no mark; the share is in the details.
  3. **Where the staff travel, "access with a car" alone cannot be set**: both accesses equal the staff weight (R12), so no draw can ever separate them. The guide says so, instead of a sentence with a probability. Setting access without a car moves both and stays a valid question.
  4. **No draws are made up to fill the combinations.** More draws may fill the rare ones; #322 reports how many answers stay marked at 1,000 and at 10,000 draws.
- **Test for the amendment (synthetic, 2026-12-26; demo 1.0.0, model 0.12.0).** Of 96 answers (4 groups including all residents, 2 services, 4 causes, 3 states; 1,000 draws, seed 1), 17 have more than 5 % of their weight on combinations never drawn: 12 are point 3 (up to 67 % for home care), 5 are capacity in reach at the desk for single groups. For all residents at the desk, setting capacity in reach high gives a High gap in 9–21 % over 11 seeds with 1,000 draws, and in 14–16 % over 4 seeds with 10,000, so the known answer of #322 uses 10,000 draws.
- **Rationale of the amendment.** Showing the answers with a mark lets the network be checked, and keeps an inaccurate number from being read as a finding. Made-up draws would change the probabilities of the area that the network learns.
- **Rejected in the amendment.** Leaving out every answer with any such combination (loses 46 of 96, most for less than 1 % of their weight); leaving out those above 5 % (hides what is needed for checking); showing all without a mark.
- **Amendment (2026-12-26, maintainer)): the guide is computed from the draws.** Paper 1 has no network (OQ-4 amendment), so the same question, "what if only this cause were set?", is answered by comparing draws of all core units:
  1. **Rule.** Take the draws where the cause is in the chosen state, and group them by the state of the causes to be held equal. Average `P(gap state)` over the groups, each with its share among **all** draws: `P(gap state | do(cause = state)) = Σ_z P(z) · P(gap state | cause = state, z)`.
  2. **Causes held equal**, from the relations of OQ-50: for **demand** and for **capacity in reach**, both accesses; for **access with a car**, access without a car; for **access without a car**, none.
  3. **Combinations never drawn.** Groups without any draw in the chosen state are left out and the shares of the rest are scaled to 1. The run stores the share left out. The mark above 5 % (provisional) stays.
  4. **The rest of the decision stays**: for the area only, probabilities only, a guide that points to a scenario, only states seen in the draws; where the staff travel, access with a car is not set alone.
- **Test for this amendment (synthetic; demo 1.0.0, model 0.12.0, all residents, desk, 10,000 draws, seed 1).** The gap is High in 34 % of draws. With capacity in reach **set** high it is High in 16 %, and set low in 50 %; where capacity **is** high, in 11 %. With demand set low it is High in 19 % (28 % where demand is low). Of 96 answers 13 are marked, 12 of them access with a car where the staff travel. Over seeds 1 to 3, capacity set high gives 16 to 17 %; with 1,000 draws and seed 1, 13 %.
- **Rejected in this amendment.** No guide (loses the pointer to a scenario); demand compared without holding access equal (mixes demand with the unit's access: 28 % instead of 19 %); a value of 1/3 for combinations never drawn (says nothing about the area).

**OQ-60 (why a scenario changes the service gap, in words, §9, §12; raised 2026-12-15).** A run says **what** a scenario changes in each spatial unit ("the service gap for Home care grows by 1 hour a week"), not **why**. In 2SFCA the supply of a unit is `S_i = Σ_f R_f d_i w_if`: it changes through the unit's access weights `w_if` (the trip to the facilities) and through the ratios `R_f = C_f / L_f` of the facilities it reaches (capacity `C_f` and the weighted demand `L_f` that competes for it). Both often change together, so a rule must say how the change is shared. **Status: decided (2026-12-15).** (#312)

- **Options.**
  1. **The rule that shares the change.** One cause after the other (trip first, or hours per person first): simple, but the result depends on the order. Symmetric: the mean of the two orders (the Shapley value of two factors), `ΔS_trip = Σ_f d_i (w'_if − w_if)(R_f + R'_f)/2` and `ΔS_hours = Σ_f d_i (R'_f − R_f)(w_if + w'_if)/2`, exact and order-free.
  2. **How many causes a sentence names.** Two (the trip; hours per person), or three (the trip; capacity; competition).
  3. **What is explained.** The supply, which is shared exactly; the gap is demand minus supply, bounded at zero.
- **Test (synthetic, 2026-12-15).** On the demo, 1,000 draws, with the town roads 20 % slower by car (#199), home care: A1 gains 0.9 hours a week (most likely 0.4–2.6): the trip costs 0.7, hours per person add 1.6, as far-off units reach the facilities less. A3 loses 0.7: the trip costs 1.6, hours per person add 0.9. The two parts add up to the change in every draw. The orders differ little here (A3, trip: −1.55 one way, −1.67 the other, −1.61 symmetric). With "Staff +1 on F1" (#78) the whole change is capacity.
- **Decision (maintainer, 2026-12-15).**
  1. **Symmetric rule**, computed draw by draw on the run's own weights and ratios, with the scenario and the baseline of the same seed; each part has its median and interval.
  2. **Two causes in the sentence**: the trip to the facilities, and hours per person at the facilities. The details split hours per person into capacity and competition with the same symmetric rule (`ΔR_f` into `ΔC_f` and `Δ(1/L_f)`).
  3. **The supply is explained**; where demand does not change, the gap changes by minus the supply change, except where the gap is zero. A change of demand (OQ-48, #80) becomes a third cause when population changes take effect.
  4. **Words**: "the trip to the facilities" / «η διαδρομή προς τις δομές» (for staff-travel services "the staff's trip to the unit" / «η διαδρομή του προσωπικού προς τον ΤΚ»), "hours per person at the facilities" / «οι ώρες ανά άνθρωπο στις δομές», with capacity / δυναμικότητα and competition / ανταγωνισμός in the details. Example: "Home care supply in A1 rises by 0.9 hours a week (most likely 0.4–2.6). The trip to the facilities gets worse (−0.7), but hours per person at the facilities rise (+1.6)."
- **Rationale.** The symmetric rule depends on no arbitrary order and adds up exactly; it uses only numbers the run already has, so it invents nothing and is reproducible. Two causes keep the sentence short; the third split is there for scenarios that change both capacity and access. The words name what a municipality can act on: the roads and the facilities.
- **Rejected.** One cause after the other (depends on the order); a sentence written by a language model (may state a reason that does not hold, and is not reproducible); explaining the gap directly (bounded at zero, so it cannot be shared exactly).
- **Relation.** The BBN explanation queries (OQ-50, #89) answer why a unit's gap is high, with probabilities; this answers why a scenario changes it. OQ-44 (scenario D), OQ-48 (population changes), OQ-6 (all-residents competition).
- **Spec impact.** Spec 01 §8.4 (explanations), R28; phrasebook and glossary; Paper 1 §9, §12; implemented in #313; the amendment in #317.
- **Amendment (2026-12-15, maintainer): a new facility is a cause of its own.**
  1. When a scenario adds a facility, the supply it gives a unit, `D_i · w'_{i,new} · R'_new`, is a third cause, **the new facility**, named in the sentence with its range: "the new facility F-NEW adds +4". Several new facilities are named in one clause, each with its own line in the details.
  2. The symmetric rule shares only the change that comes through the facilities present in both situations, between the trip and hours per person as before. The three parts still add up to the change in every draw.
  3. The new facility leaves the ratios `R_f` of the existing facilities unchanged: in 2SFCA (R19) the load `L_f` depends only on the access weights to facility `f` itself. Hours per person change only when the scenario also changes a capacity or a trip (clarified by the maintainer, 2026-12-24).
  Example (invented): a new desk gives A5 4 appointments a week, and the scenario also gives the existing desk F1 one more person, which gives A5 0.5 more: "the new facility F-NEW adds +4, and hours per person at the facilities rise (+0.5)".
- **Rationale of the amendment.** A facility that does not exist in the current situation has weight 0 and ratio 0 there, so the symmetric rule gives exactly half of its supply to each cause. That split comes from the formula, not from the roads or the hours. Naming the facility says what the municipality did, and it is the cause it can act on.
- **Limitation (2026-12-24).** People who would move from an existing facility to the new one still count in full in the demand of both, so the relief of the existing facilities does not appear in the results. An allocation that shares each unit's demand among the facilities it reaches (three-step methods) would show it; it is a possible extension.
- **Rejected in the amendment.** Half and half, as implemented in #313 (says that the trip to the facilities improves when no road changed); all to the trip (hides that the facility brings its own hours).

**OQ-53 (traffic and parking in car travel times, §5; raised 2026-12-07).** Car travel times come from the network alone. Traffic at busy hours and the time to park can move a facility across the cut-off `T₀`, mostly in town centres. **Status: decided (2026-12-09).** (#203)

- **Options.**
  1. **Two uncertain parameters**: a factor on car times (traffic) and extra minutes per car trip (parking), sampled in Monte Carlo and part of the sensitivity analysis.
  2. **Network times only**, stated as a limitation.
- **Status: decided (2026-12-09): option 1, keyed by zone type.**
- **Decision.**
  1. **Traffic** is a factor on the car time of each **network edge**, by the zone type the edge lies in (urban, peri-urban, rural; layer in OQ-54). An edge that crosses zones is split at the boundary and each part takes its zone's factor.
  2. **Parking** is extra minutes per car trip, by the zone type of the **destination**: the facility for client trips, the unit for staff-travel services.
  3. Both are **uncertain parameters** per zone type, sampled in Monte Carlo and among the sensitivity factors (OQ-43); the same values for residents and staff. One factor for the whole day, not one per hour.
  4. **Without a zone layer**, one value per parameter applies to the whole study area. **Without a value**, nothing is added (factor 1, 0 minutes) and the run says so.
  5. First values from people who know the area, with ranges (OQ-45).
  Example (invented): 10 min on urban edges × 1.3 + 5 min parking = 18 min.
- **Rationale.** Keyed by edge and destination, the times are right for any facility, including a new one in a what-if scenario, without anyone declaring them; three zone types need six values instead of two per unit, and an expert can judge them per zone type.
- **Rejected.** Network times only (town-centre facilities would look closer than they are); a factor per unit (many values, and a trip's delay happens along the route, not at its origin).
- **Limitation.** One factor for the whole day: busy hours enter only through the range of the factor. Whether a person can go during opening hours is not modelled.
- **Spec impact.** Spec 01 §4.2, R9, R11; Paper 1 §5; ADR 0021 parameter list; #204; demo zone layer (DP-001).

**OQ-54 (zone type layer: source and rules, §3, §5; raised 2026-12-09 with OQ-53).** OQ-53 keys traffic and parking by zone type (urban, peri-urban, rural). Which source gives the zones and how they are drawn is not specified. The demo uses a synthetic layer. **Status: decided (2026-12-11).** (#207)

- **Options for the source.**
  1. **GHS-SMOD** (Global Human Settlement Layer, European Commission): degree of urbanisation on 1 km grid cells, from population density and cluster size ([GHSL Data Package 2023](references.md#ghsl2023)).
  2. **CORINE Land Cover** (Copernicus): land cover classes; minimum mapping unit 25 ha.
  3. **ELSTAT** urbanity of a municipal or local community (urban, semi-urban, rural), given by its most populous settlement.
- **Decision.**
  1. A data package carries the zone layer as **polygons with one of the three zone types**, whatever the source; the package records the source. The platform does not depend on one dataset.
  2. The **default source is GHS-SMOD**, with **one class mapping for every area**:

     | GHS-SMOD class | Zone type |
     | --- | --- |
     | 30 urban centre, 23 dense urban cluster | urban |
     | 22 semi-dense urban cluster, 21 suburban or peri-urban | peri-urban |
     | 13 rural cluster, 12 low density rural, 11 very low density rural, 10 water | rural |

     So a dense town of at least 5 000 inhabitants is urban.
  3. A **facility** and a **travel origin** take the type of the polygon they lie in; road edges are split at zone boundaries (OQ-53).
  4. A zone layer **covers every network edge, facility and origin** of the package, or the import rejects it. A package without a layer keeps one value per parameter (OQ-53).
  5. CORINE remains an accepted source for preparing the layer; its mapping belongs to the preparation guide.
- **Rationale.** Traffic and parking follow how many people live and move in a place; GHS-SMOD classifies by population density and cluster size, is available for every area and gives the same rule everywhere. Zone types in the package keep the method independent of the source.
- **Rejected.** CORINE as the default (it classifies land cover, not how many people a place holds); the ELSTAT community urbanity (one value for a whole community, its fields included); mappings per area (results would not be comparable).
- **Limitation.** 1 km cells are coarse at the edge of a settlement. Classes follow residents, so an industrial or commercial area without residents can come out rural. A town under 5 000 inhabitants is not urban.
- **Other uses, not decided here.** The zone type as a node in the Paper 1 BBN (OQ-50); zone type as a similarity criterion when observations are pooled across units in Paper 2 (OQ-8); `T₀` per zone type (OQ-3 levels).
- **Spec impact.** Spec 01 §4.2, data needed; DP-003; ADR 0013; `docs/data-sources.md`; #208, #210.

**OQ-57 (rule for the suggested facility, §5.4a; raised 2026-12-11).** The service search (ADR 0025) suggests a facility. The nearest open one is simple, but a person is better served by a facility that is less burdened. OQ-46 gives the coverage of each facility in a typical week. How travel time and coverage are weighed is not specified. **Status: decided (2026-12-13).** (#240)

- **Options.**
  1. **Nearest open facility only**: simple; ignores that it may be overloaded.
  2. **Nearest, then coverage within a tolerance**: keep the open facilities at most `X` minutes further than the nearest; among them take the best coverage category (90 % and above, 70–90 %, below 70 %); on a tie the nearest. Categories, not numbers, because coverage has an interval.
  3. **One score** adding travel time and an expected wait: needs waiting times per facility, which Paper 1 does not give.
- **Recommendation (maintainer's direction, 2026-12-11).** Option 2, with `X` set by the user and a default given by the municipality; until a default exists, 0 (the nearest only). The page says "less burdened" (EL «λιγότερο επιβαρυμένη»), not that a facility "has places". Example (invented): A 8 min, coverage 55 %; B 14 min, 95 %; C 10 min, 80 %. With `X` = 10, B is suggested; with `X` = 5, C.
- **To decide.** The rule; the default of `X` and who sets it; the wording and the limits shown to the user (coverage is a typical week, not today's queue; if everyone is sent to one facility its coverage no longer holds).
- **Decision (maintainer, 2026-12-13).**
  1. **Rule: option 2.** Keep the open facilities offering the service that are at most `X` minutes further than the nearest one (same mode as the search); among them suggest the one with the best facility coverage category (90 % and above, 70–90 %, below 70 %; OQ-46); on a tie, the nearest.
  2. **`X`:** the person searching can change it each time; the municipality gives the default in the installation's settings; until it does, `X` = 0, the nearest only.
  3. **Category from the interval:** the most likely category of the facility's coverage, as on the maps of OQ-46, from the Paper 1 run of the current situation on the active data. Without such a run, the nearest is suggested and the page says why.
  4. **Wording and limits:** the page says "less burdened" (EL «λιγότερο επιβαρυμένη»), never that a facility "has places", and states two limits: coverage describes a typical week, not today's queue; if everyone is sent to the same facility, its picture changes.
- **Rationale.** Nobody is sent more than `X` minutes further than the nearest facility, so the rule never trades much travel for a small gain; categories rather than numbers, because coverage has an interval; `X` = 0 keeps today's behaviour until the municipality chooses.
- **Rejected.** The nearest only (ignores burden); one score of travel time plus expected wait (needs waiting times per facility, which Paper 1 does not give).
- **Spec impact.** ADR 0025; Spec 01 R19 (coverage); implemented in #241.

**OQ-63 (what v0.3 fixes and what v0.4 sets, §14; raised 2026-12-29 by the maintainer).** v0.3 completes the method of Paper 1 on synthetic data; v0.4 applies it to a first municipality. Several choices are provisional and were to be looked at again with real data. Which of them may still change in v0.4, on what grounds, and when are the criteria fixed? **Status: proposed (2026-12-29): points 1 and 2 are the maintainer's direction, points 3 to 6 wait for confirmation.** (#428)

- **Proposal.**
  1. **Method in v0.3, values in v0.4.** v0.3 fixes the formulas, the rules and the relations between quantities. v0.4 sets the values and ranges of the parameters, from sources and experts. No parameter is fitted to observed results: Paper 1 has no observations of the service gap (OQ-4), and comparison with service records stays in Paper 4 (Spec 01 §2, point 13). The step is called **setting the parameters**, not calibration.
  2. **Fixed in v0.3:** 2SFCA as the baseline allocation (OQ-2), and the relations between the causes of the gap (OQ-50), on the basis of the literature. Neither waits for real data or for experts.
  3. **Order in v0.4.** All values and ranges are set, with their source, and stored as a version of the parameter set before the results of the study area are read. The version and the date are in the run record (ADR 0017).
  4. **Criteria**, fixed now:

     | Choice | What is done | When it changes |
     | --- | --- | --- |
     | Demand rates, intensity, `T₀`, car access, productivity, availability | set from sources, else from experts (OQ-45, #98, #113) | a better source, whatever its effect on the results |
     | Gap thresholds 10 % and 30 % (OQ-7) | experts say from which unmet share a gap is medium or high, on invented examples, without seeing results | only before the results are read; afterwards the ±5 point sensitivity is reported |
     | Limit of a standing difficulty, 90 % (OQ-50) | step 2 of OQ-50: chosen with experts on half of the units, checked on the other half | as OQ-50 states |
     | Range of estimated neighbour facilities, ±50 % (OQ-28) | each known facility is hidden and estimated (#376); it uses capacities, not results | about 9 in 10 do not fall inside their 90 % range |
     | 2SFCA as the baseline (OQ-2) | if the three-step alternative is adopted (#351), both are run and the difference in the gap and its states is reported per unit | not in v0.4; a large difference is reported as a limitation |
     | Relations between the causes (OQ-50) | the experts of the study area comment on them, and disagreements are recorded (#115) | not in v0.4, except as in point 5 |

  5. **When a result looks implausible.** First the data and the values are checked against their sources. A value changes only if its source was wrong or a better one is found, never because the result is unexpected. If the method itself is at fault, the OQ is amended, the model gets a new version, and the results before and after are both reported.
  6. **What the results may claim.** v0.4 shows whether the results are plausible and how uncertain they are. It does not show that the estimated service gap equals the real one, and every presentation of the results says so.
- **Rationale.** Values and criteria chosen after the results are seen can be fitted to them, and the check then shows nothing. Separating method from values lets v0.4 change its inputs without a new model.
- **Options not proposed.** Fitting parameters to recorded totals: several combinations of demand, `T₀` and productivity can give the same total, so the fitted values may not be identifiable. A check against recorded totals that were not used for the inputs: such totals show served demand, not need, and the comparison belongs to Paper 4. Leaving the baseline allocation open until real data exist: without observations, real data show how much two allocations differ, not which is closer to reality.
- **Limitation.** The criteria are a judgement, without a source. A plausible result can still be wrong.
- **Experts** are found with the first municipality, in v0.4 (maintainer, 2026-12-29). v0.3 rests on the literature: the sources a method decision needs are found and read before it is decided.
- **To confirm.** Points 3 to 6; which of the sources that OQ-50 lists as unread are needed to fix its relations.
- **When decided.** Amend OQ-2 (N-2a) and OQ-50 ("Provisional until"), Spec 01 §2, §7.1 and §9; add the Paper 1 §14 row to `paper-revisions.md`.

## Paper 2 (hidden need)


**OQ-58 (a postal code that spans two municipalities; raised 2026-12-12 in #201).** The spatial unit «ΤΚ» is the postal code (#201). A spatial unit belongs to one municipality, which decides whether it is reported (R1) and which neighbours form the buffer (OQ-28). Postal code areas follow mail delivery, not administrative boundaries, so one may lie in two municipalities. **Status: decided (2026-12-13).** (#201)

- **Decision (maintainer, 2026-12-13).**
  1. **Settlements decide, not area.** The settlements of a postal code (its residential parts, from building blocks or the residential classes of land use, as for the origins of OQ-51) are found first. When a municipal boundary crosses only uninhabited land, the postal code stays one spatial unit, in the municipality of its settlements.
  2. **Split only where people live on both sides.** When the postal code has residents in two municipalities, it is split at the boundary; each part is a spatial unit of its own municipality, named after the postal code and the municipality (for example «ΤΚ 15125, τμήμα του δήμου Χ»), with the settlements on its side.
  3. **A settlement cut by the boundary** gives each part its own residents: from the building blocks where population is known per block (each block lies in one municipality), otherwise by the share of the settlement's residential area on each side.
- **Rationale.** A municipality sees and is reported for its own residents only, every resident is counted once, and the population follows where people live; a boundary over fields or mountains does not create units without people.
- **Rejected.** The whole postal code in the municipality with most of its residents (residents of the neighbour would be reported as the municipality's, and the other way round); the postal code in every municipality it touches (residents counted twice in totals); always splitting at the boundary (parts without residents).
- **Limitation.** Sharing by residential area assumes the same density on both sides of the boundary (as in OQ-51); building blocks avoid it where they exist.
- **Where it is done.** In the preparation of the data (hub base step, DP-003; the QGIS guide of #210), not in the model, which takes the spatial units as they are. Implemented and checked on synthetic data, with an example of each case, in #274.
- **Spec impact.** Paper 1 §3 (study area and spatial unit); Spec 01 §6; DP-003.
**OQ-8 (from probability to quantity, §12).** `P(HN = Low/Medium/High)` must become `ExpectedHiddenNeed` in the same units as demand to compute `ETN = EstimatedDemand + ExpectedHiddenNeed`. The conversion is not defined. **Status: decided (2026-11-23).**

- **Goal stated by the author.** The method must support statements of the form "X % of the group has need that is not visible", so hidden need is measured in **people of the group**, not as a share of estimated demand. (Rejected: hidden need as a share of estimated demand, because a group that barely appears in services would then also show almost no hidden need, which may be exactly where hidden need is largest.)
- **Decision ("need prevalence × non-take-up").**
  1. `p_{i,g,s}`: **need prevalence**, the share of the group that needs the service in the reference period.
  2. `τ_{i,g,s}`: **take-up**, the share of people with need who **express** it, that is make a request, **whether or not they are then served**. `1 − τ` is **non-take-up**: people with need who never make a request because they do not seek the service, cannot access it, are discouraged by cost, distance or expected waiting, or use alternatives (Paper 2 §1.1).
  - **Separation of concepts (decided 2026-11-23):** **hidden need** is need that is never expressed (Paper 2). **Unmet expressed need** (requests not fulfilled within the maximum acceptable waiting time, or expired) belongs to Service Gap (Paper 1) and Service Loss (Paper 3). Defining `τ` as "served" instead would make capacity shortages look like low take-up and count the same unmet need twice.
  3. Visible need (people) `= Population × p × τ`. **Hidden need (people) `= Population × p × (1 − τ)`**. **Share of the group with hidden need `= p × (1 − τ)`**. Total need (people) `= Population × p`.
  4. The Paper 2 BN has four parents: Social Susceptibility, need-based gap (OQ-10), access deterrence and alternatives outside the network (OQ-11). Its target node is interpreted as the **level of non-take-up**, with states defined as ranges of `1 − τ` (for example Low 0–20 %, Medium 20–50 %, High 50–80 %; exact bounds to be set with experts).
  5. Expected non-take-up is `Σ P(state) × value`, with values sampled within each range in Monte Carlo (not fixed midpoints), so results are reported with an interval, for example "7–17 % of the group (90 % interval) has hidden need".
  6. In service units (OQ-24): `ETN = Population × p × k`; hidden need in units `= Population × p × (1 − τ) × k`.
- **Source of `p`.** To be determined during the work: survey or administrative data if available (candidates to check: EU-SILC, EHIS, SHARE for older people; usually national or regional, not per ΤΚ), otherwise expert elicitation. `p` is an uncertain parameter, configured per group, service and, where data allow, area. Not hard-coded.
- **Meaning of Paper 1 demand.** Paper 1's `DemandRate` is **visible use under average conditions** (typically a national or regional rate), not need prevalence. If a source gives prevalence, it feeds `p`. This must be stated explicitly in Paper 1 §6.
- **Use of observations (revised 2026-11-23; replaces an earlier consistency check).**
  - *Rejected:* requiring "visible need `Population × p × τ` ≈ Paper 1 estimated demand". Paper 1 demand applies an average rate and is not a local observation, so local differences are exactly what the method should reveal; and enforcing equality would fix `τ = D / (Population × p)` arithmetically, leaving the BN nothing to estimate.
  - *Decided:*
    1. **Aggregate calibration** where aggregate administrative figures exist (for example people served in the whole municipality): the sum of visible need over all units should be close to them; local differences are allowed.
    2. **Observed use as evidence**: local administrative records now, tickets later (Paper 4), enter the BN as observations and update take-up by Bayesian **parameter learning** of `P(non-take-up | parents)`, pooling information across units with similar characteristics. Same mechanism as OQ-16; weight of experts against data per OQ-27. Updating per cell (unit × group × service × period) is avoided because counts are small and privacy rules (OQ-21) restrict them.
    3. Paper 1 demand is kept only as a **descriptive indicator**: the ratio of visible need to `D` shows where local use departs from the average.
  - *Identifiability (limitation to state in Paper 2):* use data observe only the product `p × τ × k` (how many requests), not need and take-up separately. Hidden-need estimates therefore rest on independent information about `p` (surveys or experts). Mandatory sensitivity analysis of hidden need with respect to `p`.
  - *Persons versus requests:* anonymous tickets count requests, not people. A ticket field "first request in this period" (yes/no, no identifier) allows counting people without identifying them, which separates `k` from `p × τ`.
  - *Completeness of recording:* if some facilities or channels (phone, walk-in) are not recorded, observed use is too low, `τ` is underestimated and hidden need overestimated. Recording coverage is tracked per facility and period, and updating uses only data from facilities with full or known coverage.
  - *Change over time:* take-up changes when services change; learning the CPT parameters (not a fixed `τ` per unit) lets `τ` follow changes in its parents.
- **Rationale.**
  1. Answers the author's question directly and bounds hidden need by the population automatically.
  2. Splits two different questions (how many need, how many do not reach the service), each easier for experts ("out of 100 older people who need care, in an area with low accessibility and few alternatives, how many do not receive it?") and each validated separately.
  3. Builds on the established non-take-up literature and on possible survey data for prevalence.
  4. Links to Paper 4: tickets count people who reach services, informing `τ` once `p` is known.
  5. Simplifies OQ-10: total need is `Population × p`; the BN only splits it into visible and hidden.
  6. Easy to implement: array multiplications plus the discrete BN already required.
- **Notes for future work** (tracked as `research-question` issues):
  - **N-8a: Intensity of hidden need.** People with hidden need may need more service units than visible users (for example because need accumulates). Initially the same `k` is used for both; revisit with data.
  - **N-8b: Small area estimation.** If regional survey data on unmet need become available, downscale them to spatial units with small area estimation methods using unit covariates, as an independent validation of the Paper 2 BN.
  - **N-8c: Direct validation of hidden need.** Tickets never show hidden need, by definition. Plan a validation study with direct measurement: outreach in a sample of units (home visits or telephone survey counting people with need who never requested help) and referrals from other actors (doctors, social workers, parishes) of people unknown to the services.
- **Spec impact.** Paper 2 §1.1, §2, §10, §12, §17, §19.2 (non-take-up interpretation, people-based outputs, interval reporting), Paper 1 §6 (meaning of `DemandRate`), Paper 3 §5 (`ETN` definition).

**OQ-9 (susceptibility index, §6–7 vs Paper 3 §12).** Paper 2 writes `SS_{i,g}`, Paper 3 writes `SS_g`. Is susceptibility group-level or unit-and-group-level? **Status: decided (2026-11-23).**

- **Decision:** `SS_{i,g,s}`, per spatial unit, group **and service**.
- **Rationale.** Indicators such as living alone or household composition vary spatially, and a group is not equally prone to unmet provision for every service (for example older people living alone are highly susceptible for home care, much less for employment services).
- **Consequences.**
  1. Indicators, or their weighting, may differ by service; experts define them per group and service. The rule of Paper 2 §7 still applies: an indicator used to define the group is never reused as susceptibility evidence.
  2. More elicitation effort than a single susceptibility per group; to be organised in the elicitation protocol (with OQ-7).
  3. Unit-level indicators may be unavailable at fine resolution or based on very small counts; their uncertainty enters Monte Carlo, and small area estimation may be needed (see N-8b).
  4. Susceptibility still never depends on the service system (availability, accessibility, capacity), as Paper 2 §6.2 requires; spatial variation comes only from social characteristics.
- **Spec impact.** Paper 2 §6–7 and Paper 3 §12, §17 (write `SS_{i,g,s}`).

**OQ-10 (total need and hidden need, §4, §10 and Paper 3).** How total need, hidden need and Paper 1 demand relate, so that each piece of information is counted once when Paper 3 computes Service Loss from `ETN`. **Status: decided (2026-11-23).**

- **Resolved by OQ-8.** Total need is `Population × p × k` and does not contain Paper 1 estimated demand, so demand is counted once.
- **Remaining problem found: a loop.** Paper 1 Service Gap is computed from estimated demand, which reflects visible use (`p × τ`). Using it as a parent of non-take-up means that a group with low take-up shows low demand, hence a small gap, hence the BN infers low non-take-up: the group with the most hidden need would appear to have the least.
- **Decision ("option A").** The parent of non-take-up in Paper 2 is a **need-based gap**: `max(0, Population × p × k − Supply)`, the shortfall of supply (2SFCA, OQ-2) relative to **total need**, not relative to current users. It does not depend on `τ`, so the loop is broken. Paper 1's demand-based Service Gap is unchanged and keeps answering Paper 1's question.
- **Rationale.** People are discouraged by full facilities and long waits relative to everyone who needs the service, not relative to those already using it.
- **Rejected.** Supply per inhabitant as parent (ignores how many need the service); keeping Paper 1 Service Gap with sensitivity checks (leaves the loop in place).
- **Spec impact.** Paper 2 §9.2: Paper 2 reuses Paper 1 supply and compares it with total need.

**OQ-11 (parents of hidden need, §8–§10).** Which variables are parents of Hidden Need in the Paper 2 network, and whether there are edges between them. **Status: decided (2026-11-23).**

- **Edge set.** Four parents of the non-take-up node, no edges between them: Social Susceptibility, need-based gap (OQ-10), access deterrence, alternatives outside the network. Susceptibility is independent of the service system (§6.2), so it has no edge to the Service Gap or to Accessibility.
- **Problem found.** The need-based gap uses 2SFCA supply, which already includes accessibility (through `w(T)`) and all reachable facilities. With accessibility and alternatives defined as in Paper 2 §9.3–9.4 (travel time, number and capacity of alternative facilities), the same information would enter twice. The three parents would also be derived from the same facilities and network, so experts would be asked about combinations that hardly occur.
- **Decision ("option A"): non-overlapping definitions.**
  1. **Need-based gap**: how adequate the facility network is for everyone who needs the service. Already includes access and alternative facilities.
  2. **Access deterrence**: accessibility only as a **direct deterrent to seeking** the service (for example travel time to the nearest facility offering it), a different mechanism from how much capacity reaches the unit.
  3. **Alternatives outside the network**: only options **not** among the modelled facilities (private services, family, NGOs, parishes), matching Paper 2 §1.1 ("use alternative solutions"). Where no data exist, start from expert estimates.
- **Rejected.** Keeping only susceptibility and the need-based gap: simpler (9 combinations) but loses the "too far to ask" and "covered elsewhere" mechanisms.
- **Still to address (with OQ-7).** Four three-state parents give 81 CPT rows. Candidate techniques: intermediate nodes (for example combining access deterrence and outside alternatives) or parametric elicitation such as ranked nodes ([Fenton, Neil & Caballero, 2007](references.md#fenton2007)). Elicitation should skip or flag implausible combinations.
- **Spec impact.** Paper 2 §8 (diagram), §9.3–9.4 (definitions of accessibility and alternatives), §10.

## Paper 3 (disruption, vulnerability)

**OQ-12 (baseline gap inside service loss, §14–15).** `PUN = max(0, ETN − AvailableService^D)` and `SL = PUN / ETN`. Because baseline supply may already be below `ETN`, `SL` mixes the baseline gap with disruption-induced loss. Should loss be measured relative to baseline available service? **Status: decided (2026-11-23).**

- **Definitions.** For unit `i`, group `g`, service `s`, scenario `c`:
  - `AS⁰`: available service without disruption (baseline); `ASᴰ`: available service under the scenario.
  - `PUN⁰ = max(0, ETN − AS⁰)`: **baseline gap**, need already unmet before any disruption.
  - `PUNᴰ = max(0, ETN − ASᴰ)`: unmet need under the scenario.
- **Decision.**
  1. **Disruption loss** is the counterfactual difference `ΔPUN = PUNᴰ − PUN⁰` (equivalently, covered need without disruption minus covered need with it). It is always computed and stored in absolute units (see OQ-24).
  2. **Service Loss (BN evidence)** is `SL = (PUNᴰ − PUN⁰) / ETN` ("option A"), in `[0, 1]`, equal to 0 when nothing changes.
  3. **Baseline gap** stays outside Service Loss. Its effect is examined through Need Pressure in sensitivity analysis, as Paper 3 §6 already specifies. It becomes an additional BN parent only if sensitivity shows it adds independent information, and only through an ADR.
  4. **Relative Service Loss** `SL′ = (PUNᴰ − PUN⁰) / min(ETN, AS⁰)` ("option A′", share of the service the group was receiving that is lost) is computed and stored as a secondary indicator for maps and sensitivity analysis. It is **not** a BN node.
- **Rationale.**
  1. Each parent of Vulnerability measures only its own aspect: Group Exposure (how much of the group is affected), Service Loss (how much service the event removes), Social Susceptibility (how prone the group is). The pre-existing condition of the group belongs to susceptibility or Need Pressure, not to the loss.
  2. Passes the logical check that a zero-severity scenario gives zero loss, and keeps the baseline gap out of Vulnerability, as Paper 3 §6 does for Need Pressure.
  3. Consistent with Paper 4: loss is measured against pre-event performance (as in the resilience literature, for example [Bruneau et al., 2003](references.md#bruneau2003)), so `ServiceLoss(t)` starts at 0 and returns to 0 on full recovery.
  4. Normalising by `ETN` keeps the paper's wording ("share of estimated need"), matches the logic of Group Exposure (share of the group), and is stable for small values.
- **Known limitation.** `SL` understates the consequence for groups that already had very little coverage (for example `AS⁰` 100 → 0 with `ETN` 800 gives `SL = 0.125` while `SL′ = 1.0`). This is why `SL′` is kept as a secondary indicator.
- **Expert elicitation note.** Experts filling the Vulnerability CPT must be told that "Service Loss High" means "the disruption left a large additional share of the group's total need uncovered", not "the group lost most of what it was receiving".
- **Spec impact.** Paper 3 §14–15 and §28 use these definitions.

**OQ-13 (affected population, §11).** How `AffectedPopulation` is derived from dependency and accessibility (Paper 1), disrupted facilities and the disrupted network is described only in outline. Catchment and dependency rules are not specified. Status: open.

**OQ-14 (disrupted service function, §13).** `AvailableService^D = f(Capacity^D, Accessibility^D)` is unspecified. Is it the Paper 1 supply formula with disrupted inputs? Status: open.

**OQ-15 (vulnerability states and thresholds, §17, §21).** The network uses Low / Medium / High, while the elicitation table contains "Very High". Discretisation thresholds for Group Exposure and Service Loss are not given. **Status: partly decided (2026-11-23).**

- **Decided:** Vulnerability has three states, Low / Medium / High. "Very High" is removed from the elicitation table of Paper 3 §21.
- **Open:** discretisation thresholds for Group Exposure and Service Loss (with OQ-7).

**OQ-24 (unit of need and depth of loss; raised while deciding OQ-12).** In what unit are need, capacity and loss measured, and how is the depth of loss per person described? **Status: decided (2026-11-23).**

- **Decision: unit of need ("people × intensity").**
  1. Need is described by two quantities: the number of people with need `N_{i,g,s}` in the reference period, and the intensity `k_{g,s}`, the service units one person needs in that period (visits, appointments or hours, defined per service).
  2. Need in service units is `N × k`. Capacity, 2SFCA allocation, Service Gap, unmet need and Service Loss are computed in **service units**. People are recovered when needed.
  3. Each service has its own unit. Quantities of **different services are never summed**, consistent with the unit of analysis, which includes the service.
  4. `k_{g,s}` is an uncertain parameter sampled in Monte Carlo, like the demand rate. People with need are `N = Population × p` (OQ-8); Paper 1's demand rate is visible use, not need prevalence (corrected by OQ-8).
  5. Severity weighting across services is **not** applied now (see N-24a).
- **Decision: depth of loss ("option B").**
  1. The BN keeps Service Loss in service units (OQ-12); depth per person is not a BN parent.
  2. How shortage is spread among people (**rationing**) is a scenario parameter with two bounding cases: **uniform** (everyone receives proportionally less) and **concentrated** (some are fully served, others not at all).
  3. Secondary indicators are computed and stored for both cases, following the Foster–Greer–Thorbecke family of poverty measures ([Foster, Greer & Thorbecke, 1984](references.md#foster1984)): **breadth** (share of people who lose any service), **depth** (mean loss of those affected) and **severity** (loss weighted towards those who lose most, for example squared per-person loss).
  4. Results report how conclusions change between the two rationing cases.
  5. In Paper 4 the actual rationing pattern is estimated from tickets (fulfilled, overdue, expired requests per person).
- **Rationale.** Capacity data (places, staff, throughput) is naturally in service units, and intensity differs strongly between groups (for example several visits a month for the elderly against one for the unemployed), so counting only people would hide real differences. Counting only units would hide how many people are affected. Rationing is unknown without operational data, so it is bounded by scenarios rather than assumed.
- **Notes for future work** (tracked as `research-question` issues):
  - **N-24a: Severity weighting.** Weight service units by criticality or time-sensitivity (for example medical against administrative). Candidate for Paper 4, where resource types already appear. Weights require expert justification.
  - **N-24b: Breadth as BN parent ("option C").** Consider breadth as an extra parent of Vulnerability only if sensitivity analysis shows it matters. It enlarges the expert table and correlates with Group Exposure.
- **Spec impact.** Paper 1 §6–8 (demand, capacity and gap expressed in service units with `N` and `k`), Paper 2 §12 (hidden need in the same units), Paper 3 §13–15 (loss in units, rationing scenarios, secondary indicators), Paper 4 §4.2, §9 (observed rationing from tickets).

**OQ-25 (reference period).** Need and capacity must be measured over the same period (for example week or month). The choice also relates to the DBN time step in Paper 4 (OQ-17). **Status: decided (2026-12-01).**

- **Decision.** The reference period is **one week (`P1W`), the same for all services**. The Paper 1 baseline describes the **typical week** of the data year. Demand, capacity, supply and gap are service units per week.
- **Rationale.**
  1. **The goal is a weekly forecast** (maintainer): the baseline has the same step as the weekly DBN of Paper 4 (OQ-33), so no conversion is needed between papers.
  2. **Services cannot be stored:** a long period offsets shortages against surpluses and hides gaps. Example (invented): capacity 110 hours a week, demand 130 in 26 winter weeks and 90 in 26 summer weeks; per year the gap is 0, per week it is 20 hours in every winter week, 520 hours a year never delivered.
  3. **On the scale of the maximum acceptable waiting time** (OQ-26; 7 and 14 days in the demo).
  4. **Matches how facilities are organised:** weekly opening hours (already structured, OQ-39), staff hours per week.
- **Rejected.** Year (hides seasonal gaps and long waits); month (longer than the waiting thresholds; a month is about 4.35 weeks, which does not match the Paper 4 step); a period per service (more complex for no gain, since sources are converted anyway; maps of two services not directly comparable).
- **Consequences.**
  1. `DemandRate` is the share of the group that uses the service in a typical week; `k` is units per person per week.
  2. Sources over other periods are converted **in service units**, which is linear (annual hours / 52). Converting **shares of people** is not linear (a long-term client counts once a year and in every week): it needs the mean duration of service, recorded in the `DP-NNN` note and sampled in Monte Carlo as an uncertain parameter.
  3. **Seasonality is not part of the Paper 1 baseline**; Paper 4 covers it (OQ-34).
  4. The hub facility template (`docs/data-processing/facility-import.md`, `throughput` "per reference period") must say "per week" (see also OQ-42 on what throughput means).
- **Spec impact.** Paper 1 §3 or notation section (period), §6 (conversion of sources), §16 (limitation: no seasonality). Platform: `ReferencePeriod("P1W")` in run settings.

**OQ-26 (delay versus loss).** When does a late service count as lost? **Status: approach decided (2026-11-23), values open.**

- **Decision.** Each service has a **maximum acceptable waiting time**. A request not fulfilled within it counts as unmet need. This matches the overdue and expired request indicators of Paper 4 §4.2.
- **Open.** The threshold value per service, and whether it differs by group. To be set with domain experts and recorded per service in configuration, not in code.

## Paper 3 and Paper 4

**OQ-16 (definition of vulnerability, Paper 3 §2, §17 vs Paper 4 §2.1, §10).** Paper 3 infers `V_{i,g,sc}` (original notation) per scenario from exposure, service loss and susceptibility. Paper 4 defines vulnerability as a baseline predisposition from demographic and socioeconomic factors and baseline accessibility and capacity, independent of a scenario, and updates it from observations. Reconcile: is vulnerability per scenario, a baseline, or both? **Status: decided (2026-11-23).**

- **Problem found.** In Paper 4, Expected Consequence combines Vulnerability with the functional state of the system. If Vulnerability is Paper 3's (which already contains the disruption through Group Exposure and Service Loss), the disruption is counted twice. If it is Paper 4's baseline predisposition, it largely duplicates Social Susceptibility (Paper 2) plus the baseline system (Paper 1).
- **Decision ("option D"): vulnerability is the relationship, not a number.**
  1. The vulnerability of a group is **how a disruption is turned into consequences for that group**, given its Social Susceptibility. In the BN it is the conditional relationship `P(V | GE, SL, SS)`, that is the CPT of the Vulnerability node, by analogy with vulnerability or fragility curves in seismic engineering (damage as a function of intensity, not the damage of one event; verify literature, for example the HAZUS methodology, before citing).
  2. **Paper 3** builds the relationship (CPT initialised by expert elicitation) and **evaluates it at scenarios**. `V_{i,g,s,c}` means "vulnerability evaluated at scenario `c`". Paper 3 §2 is kept, with wording adjusted to say that the scenario value is an evaluation of the group's vulnerability relationship.
  3. **Paper 4** evaluates the same relationship at **observed** disruptions: tickets give the functional state, from which observed `GE(t)` and `SL(t)` are derived, and the relationship gives the Expected Consequence. The disruption enters **once**, through `GE` and `SL`, so there is no double counting.
  4. **Bayesian updating in Paper 4** updates the **parameters of the relationship** (the CPT probabilities), not a state: standard parameter learning in Bayesian networks with the expert-elicited CPT as prior (for example Dirichlet distributions per CPT row; [Koller & Friedman, 2009](references.md#koller2009)). Paper 4's statement that vulnerability is not a static indicator holds: the relationship learns from real operation.
  5. Paper 4 §2.1 inputs are **not** a separate vulnerability concept: demographic and socioeconomic factors enter through Social Susceptibility; baseline accessibility and capacity enter through the simulation that produces `GE` and `SL`, and through Need Pressure.
  6. **Vulnerability is not risk.** Averaging vulnerability over scenarios weighted by their probability of occurrence gives **risk**, which is a separate output. Vulnerability results must never depend on which scenarios happen to be included in a run.
- **Rationale.** Keeps Paper 3's definition almost unchanged, counts each loss once in Paper 4, avoids overlap with Social Susceptibility, makes results independent of the chosen scenario set, and turns Paper 4's updating into standard, well-documented parameter learning. The earlier proposal (vulnerability as an average over scenarios) was rejected because it conflates vulnerability with risk and depends on the scenario set.
- **Additions agreed with this decision.**
  1. **Maps at reference scenarios.** Vulnerability is mapped at standardised **reference scenarios** (for example minor, moderate, severe disruption), so that areas and groups are compared at the same intensity. Risk maps are produced separately, only if disruption probabilities become available. Since OQ-32 (2026-11-26), hazard forecasts and warnings provide such probabilities in Paper 4.
  2. **Weight of experts against data:** new question OQ-27.
  3. **Observation node.** Because Vulnerability is latent, Paper 4 needs a measurement node `P(ObservedConsequence | V)` stating what is observed for each vulnerability level. To be specified together with OQ-18.
- **Spec impact.** Paper 3 §2 and §17 (wording), Paper 3 §25–26 (maps at reference scenarios), Paper 4 §2.1, §8, §10 and the diagram in §15 follow this decision. The domain invariant 2 (now in the root `AGENTS.md`) is updated accordingly.

## Paper 4 (operations, dynamics, resilience)

**OQ-17 (DBN structure, §5, §12).** How facility functional state is derived from indicators (rules or learned), their thresholds, the time-slice length and the DBN topology (for example first-order Markov) are not specified. **Time step:** decided in OQ-33 (2026-11-26: a weekly and an hourly scale with the same structure); the derivation of the functional state, its thresholds and the topology stay open here, as does the dependence on neighbouring units (OQ-35). Status: open.

**OQ-18 (observed consequence, §9).** How observed group consequence is computed from tickets, and against which denominator. Tickets observe demand, not hidden need. Since OQ-16, this also includes the measurement node `P(ObservedConsequence | V)` that links the latent Vulnerability to what tickets show. Status: open.

**OQ-19 (resilience estimation, §13).** How the five trajectory indicators combine, how continuous trajectories map to `P(Resilience)`, and the baseline reference level are open. The research description states that final selection and weighting of indicators is part of the research. Status: open.

**OQ-20 (resource mobilisation, §6).** Parameters, activation delays and capacity limits of volunteer and other additional resources are not specified, and Paper 3 explicitly excludes adaptive capacity. Status: open.

**OQ-27 (weight of expert priors against observed data; raised with OQ-16).** When the Vulnerability CPT is learned from observed disruptions, the expert-elicited CPT acts as a prior with an equivalent sample size: how many observed disruptions should it take to move the experts' judgement? Options include a fixed equivalent sample size per CPT row, elicited confidence per row, or hierarchical pooling across units and groups. Also open: how to handle the small number of real disruptions and the dependence between observations in the same disruption. Status: open.

**OQ-21 (re-identification risk, §4.1).** Tickets are anonymous, but spatial unit, group and timestamps together can identify people in small units. Decide minimum cell sizes (k-anonymity), retention and aggregation rules before collecting any real data. These rules also limit how finely observations can be used for learning (OQ-8, OQ-16). The ticket field "first request in this period" (OQ-8) must not become an identifier. Status: open.

**OQ-31 (forecasting in Paper 4: users, levels and platform; decided by the maintainer 2026-11-26).** Paper 4 monitors operations and recovery from tickets and a DBN, but does not say whether the platform also estimates the present and forecasts ahead, for whom, and how. **Status: decided (2026-11-26).**

- **Decision.**
  1. **Forecasting (πρόγνωση) and (near) real-time maps are part of Paper 4**, not a separate paper.
  2. **Two users:**
     - **daily operations** (καθημερινή λειτουργία; the head of the social service): an estimate of the present and a forecast from days to weeks ahead, updated once a day;
     - **crisis** (κρίση; Civil Protection together with the social service): a horizon from hours to 3 days, updated every 15–60 minutes, started by a warning or by hand; the main map is the **risk map** (OQ-32).
  3. **Three levels:**
     - **current picture** (τρέχουσα εικόνα): the observations;
     - **nowcast** (εκτίμηση του τώρα): filtering with the DBN;
     - **forecast** (πρόγνωση): prediction with the DBN, together with external signals (OQ-40).
  4. **Scheduled runs, not streaming.** Each update is a scheduled run in the worker, a normal, reproducible run (ADR 0017); maps show the time of the update.
  5. **Uncertainty is always shown**, as probabilities, intervals and fan charts (βεντάλιες); totals and sums are computed draw by draw (ADR 0008, `summarise_total`).
  6. **Decision support, not automatic action.** A forecast supports decisions and never acts by itself: operational support is a response of the system (AGENTS.md invariant 7).
- **Prerequisites stated with the decision.** Real recording of requests and facility state in the municipality (the Paper 4 pilot), and anonymity limits for small numbers on maps (OQ-21).
- **Rationale (from the notes).** The two users differ in horizon and update frequency but use the same model; making each update a normal run keeps every map reproducible and comparable.
- **Rejected options.** A separate forecasting paper; continuous streaming updates; forecasts that trigger actions automatically.
- **Left open here.** A retention rule for the volume of crisis-mode results (frequent runs; see the retention note of ADR 0017).
- **Spec impact.** Paper 4 gains a forecasting section (users, levels, update cycle); the DBN section (§12) is used for filtering and prediction; facility and territorial output (§14) gains time-stamped maps with uncertainty. Domain model §1 and §4.4. See `paper-revisions.md`.

**OQ-32 (risk maps from hazard forecasts; decided by the maintainer 2026-11-26).** Until now risk maps were to be produced "only if disruption probabilities exist" (OQ-16). **Status: decided (2026-11-26).**

- **Decision.** A weather forecast or a warning gives **probabilities of disruption**. **Risk = vulnerability weighted by these probabilities** (AGENTS.md invariant 2). This makes risk maps possible in Paper 4; in crisis mode the risk map is the main map (OQ-31).
- **Rationale.** The definition of risk is unchanged (OQ-16): what was missing were the probabilities, which hazard forecasts provide. Vulnerability stays a relationship evaluated at disruptions, and its results still do not depend on which scenarios are included.
- **Rejected option.** Keeping risk maps out of scope until historical disruption frequencies exist.
- **Left open.** Which external sources, under which licences, and how they become a disruption probability per facility or edge: OQ-40.
- **Spec impact.** Paper 4 forecasting section (risk maps); Paper 3 §25–26 note that risk maps come from Paper 4.

**OQ-33 (DBN time step: two time scales; decided by the maintainer 2026-11-26, replacing "hourly only").** The time-slice length of the DBN was open (OQ-17). **Status: decided (2026-11-26).**

- **Decision: two scales, to start with.**
  1. **Daily operations: a one-week step** (βήμα μία εβδομάδα), with a horizon from weeks to months (one month = 4 steps).
  2. **Crisis: a one-hour step**, with a horizon from hours to a few days.
  3. **Same network structure, different transition probabilities** per scale.
  4. **Hand-over between the two.** A crisis run starts from the current estimate of the weekly model. When the crisis ends, its results (facilities affected, accumulated need, recovery) return to the weekly model as observations.
  5. **Few crisis data:** the hourly model relies on expert estimates and on the vulnerability relationship of Paper 3 (OQ-16); how sparse hourly observations are used is OQ-38.
- **Rationale (from the notes).** Weekly counts are more stable and have fewer zeros, and the week matches the service's weekly planning; a crisis needs hours.
- **Rejected option.** One hourly step for everything (the earlier choice, replaced by this decision).
- **Considered for later (not rejected).** A one-day step for daily operations, which captures differences within the week.
- **Spec impact.** Paper 4 §12 (time slice and the two parameter sets), §5 (facility state per time step), forecasting section; OQ-17 keeps the topology and state derivation.

**OQ-34 (one-month forecast and conditional forecasts; decided by the maintainer 2026-11-26).** What the daily-operations forecast covers and how it handles disasters it cannot foresee. **Status: decided (2026-11-26).**

- **Decision.**
  1. **One month ahead** on the weekly scale: filtering (where the system is now), then prediction of 4 steps.
  2. It covers **seasonality, trends, known events** (planned closures or openings, payments, holidays) and **recovery**.
  3. It does **not** predict a disaster that comes without warning. For that there is the **conditional forecast** (υπό όρους πρόγνωση, "if a heatwave comes in July"): a Paper 3 scenario applied on top of the forecast.
  4. **Backtesting** at horizons of 1, 2 and 4 weeks (the measures are open: OQ-41).
- **Rationale.** Keeps the forecast honest about what it can know; disasters enter as explicit, labelled scenarios, so the same scenario engine (ADR 0016, OQ-30) serves Papers 3 and 4.
- **Rejected option.** A forecast that claims to include unannounced disasters.
- **Spec impact.** Paper 4 forecasting section; scenario overlays on forecast runs (with OQ-30).

**OQ-38 (sparse hourly observations in crisis mode; raised 2026-11-26).** Real crises are rare and hourly counts per facility are small and often zero, so the hourly model of OQ-33 has little data to learn from or to filter with. Status: open.

- **From the notes:** the hourly model relies on expert estimates and on the Paper 3 vulnerability relationship; crisis results return to the weekly model as observations (OQ-33).
- **To decide:** how hourly observations enter the filter (aggregation over several hours or facilities, observation model for zero counts), how they update the hourly transition probabilities (with OQ-27), and the anonymity limits for small hourly counts (OQ-21).

**OQ-39 (facility calendars; raised 2026-11-26).** The hourly model needs, per facility, when it is open: opening hours, public holidays, duty rotas (εφημερίες). When a facility is closed, need accumulates. Status: open.

- **From the notes:** opening hours already exist in the hub's facility import template, as free text; they must be stored **structured**, not as free text.
- **Decided (maintainer, 2026-11-29, PR #14): the weekly pattern.** The template's `operating_hours` follow a documented format (`Mo-Fr 08:00-16:00; Sa 09:00-13:00`, `docs/data-processing/facility-import.md`), parsed on import in both roles into a weekly pattern (weekdays with time intervals; days not named are closed), stored and published in packages as `operating_hours_pattern` with the original text kept for display (`solidaritynode_core.model.opening_hours`). Values in another form are kept as text and reported as a warning.
- **To decide:** exceptions to the weekly pattern (public holidays, seasonal hours, duty rotas, intervals past midnight), where holidays come from, and how accumulated need is released when the facility opens again.

**OQ-40 (external hazard sources, licences and conversion to disruption probabilities; raised 2026-11-26).** Risk maps (OQ-32) and forecasts (OQ-31) need external signals. Status: open.

- **Candidate sources in the notes:** the national meteorological service (ΕΜΥ), meteo.gr, Copernicus, Civil Protection warnings; each with its licence and attribution.
- **To decide:** which sources, under which licences (`docs/data-sources.md`); how a hazard field or warning becomes a **probability of disruption per facility or network edge**; and how sources are distributed. The notes recommend (with OQ-35) that national hazard fields are registered **once in the hub** and that every installation takes its part from **the same source and version**, so municipalities stay consistent.

**OQ-41 (evaluation of forecasts; raised 2026-11-26).** How forecasts are judged before they are trusted. Status: open.

- **From the notes:** calibration of probabilities and backtesting (at 1, 2 and 4 weeks for the monthly forecast, OQ-34).
- **To decide:** the measures (for example calibration and sharpness, proper scoring rules), the reference forecasts to compare against, and the minimum history needed before forecasts are shown to users.

## General

**OQ-22 (terminology).** "ΤΚ" (Local Community) versus a generic spatial unit; group names (Low-income, Economically vulnerable); language of identifiers and documentation. Status: open.

**OQ-23 (Digital Twin wording).** Paper 1's conclusion calls the result a "probabilistic baseline Digital Twin", while the research description says a Digital Twin is not assumed from the start. Keep wording consistent in README and docs. Status: open.

**OQ-28 (study-area buffer and cross-border demand; raised 2026-11-24 with the deployment model).** People near a municipal boundary use facilities in neighbouring municipalities, and neighbouring residents use facilities inside it. A municipal installation therefore needs its municipality **plus a buffer** of neighbouring units, facilities and network. Open: buffer definition (fixed distance, travel-time threshold, or whole neighbouring municipalities); whether demand from buffer units competes for capacity in the 2SFCA allocation (OQ-2) while results are reported only for the municipality's own units; and how edge effects are tested. **Added:** when a buffer municipality is not yet onboarded (for example `facilities: missing`), results near that boundary are biased; decide whether to report a warning only (current platform behaviour), widen uncertainty, or use open-data facility estimates for the buffer. **Status: decided (2026-12-01, decisions 1–2: buffer and competition; 2026-12-11, decisions 3–4: edge-effect test and missing neighbours; 2026-12-25, amendment of decision 1: time limit).**

- **Decision 1: buffer from travel time, in spatial units (ΤΚ).**
  1. The buffer contains **the ΤΚ and facilities of neighbours that interact with the municipality through 2SFCA**: (a) facilities that the municipality's residents reach within `T₀`; (b) ΤΚ that reach those facilities within `T₀` (competitors). Anything farther away does not change the municipality's results.
  2. **Whole neighbouring municipalities are not needed**, since the spatial unit is the ΤΚ. Onboarding status is still tracked per municipality in the hub; facilities are imported for the whole municipality and the package carries those inside the buffer.
  3. The hub builds the buffer with a **generous time limit** (the upper value of the car `T₀`; since the amendment of 2026-12-25 below, the largest of every walking and car `T₀`) and records it in the package `manifest.json`. If an installation uses a larger `T₀`, the platform **warns** that the buffer may be too small, so a package does not change with every parameter change.
- **Rationale (decision 1).** Complete (no competitor or facility that changes the result is missing); no useless parts, so smaller packages (matters with large neighbours); works on islands through the network, ferries included; justified by the method itself (OQ-2, OQ-3); no new data. The demo does not change (B1, B2 and F4 stay in).
- **Rejected (decision 1).** Whole neighbouring municipalities, today's hub placeholder (a municipality behind a small neighbour may be missing, or a large neighbour adds useless parts; not justified by the method); a fixed distance (ignores the network, wrong in mountains and on islands); whole municipalities touched by the travel-time buffer (complete but larger for no reason, since the unit is the ΤΚ).
- **Decision 2: everything counts, only the municipality is reported.**
  1. Buffer ΤΚ **compete** normally in 2SFCA, with all their residents (OQ-6).
  2. Buffer facilities **serve** normally.
  3. Results are **reported only for the municipality's ΤΚ** (`role = core`). Buffer ΤΚ are computed but not shown, since their own neighbours beyond the buffer are missing from the package and their results are biased.
- **Rationale (decision 2).** The only option that gives a correct result for the municipality; the same logic as OQ-6 (everyone who uses the facilities competes); the municipality's results are reliable because the buffer was defined to contain everyone who affects them; the edge problem moves to the outer edge of the buffer, where nothing is reported. Demo (older people, desk, walking, `T₀` 45 min, demand rate 13 %, all invented): gap of municipality A 57 with this option, 50 if buffer demand is ignored (understated), 60 without a buffer (overstated); supply of A3 (18 min from F4) 59, 83 and 40 respectively.
- **Rejected (decision 2).** Buffer facilities serve but buffer residents do not compete (understates the gap, like leaving out residents in OQ-6); no buffer (overstates the gap near the boundary and ignores neighbours who use the municipality's facilities).
- **Investigation of the open parts (2026-12-11, synthetic data only).** A municipality of 30 units and 6 facilities inside a ring of neighbours with 70 units and 10 facilities; the municipality's service gap ratio for all residents over 2,000 draws.
  - **Growing the buffer** (car time limit 10, 20, 30, 45, 60, 90 min): home care 9.8 %, 6.1 %, then 6.4 % from 30 min on; desk 29.1 %, 27.2 %, then 27.3 %. Beyond a limit the result no longer changes.
  - **Neighbour without facility data:** with the neighbour's facilities known, 6.4 % (home care) and 27.3 % (desk); left out, 14.2 % and 31.9 % (overstated); estimated from open data with a typical capacity and a wide range, 3.2 % and 27.5 %, with the known value inside the 90 % interval in both services.
- **Decision 3 (2026-12-11): edge-effect test by shrinking the buffer.**
  1. With every new data version, next to the baseline run, the municipality's service gap ratio per service is computed with the package's buffer limit and with 3/4 of it.
  2. If the difference is less than **1/10 of the width of the 90 % interval** at the package's limit, the run page says the buffer is sufficient; otherwise it warns that the buffer may be too small, naming the services.
  3. The study-area report (#114) shows the series of limits (1/2, 3/4, 1).
- **Rationale (decision 3).** A sufficient buffer gives almost the same result when slightly reduced, because what is removed is too far to matter; the test needs no larger package. A difference below a tenth of the interval is small next to the uncertainty the result carries anyway.
- **Rejected (decision 3).** Growing the buffer (the hub would build packages 1.5 times larger only for the test).
- **Decision 4 (2026-12-11): a neighbour without facility data is estimated, with a wide range.**
  1. The hub places the neighbour's facilities from open data (OpenStreetMap, municipal websites, public lists of facilities), with quality `estimated`.
  2. Their capacity inputs are the **median of the known facilities of the same type** (level 4 of the source ladder, OQ-42).
  3. Their uncertainty is a factor on capacity whose range is the **spread of the known facilities of that type** (in the study area and the hub); with fewer than five known facilities of the type, a conservatively wide range applies. The distribution family and the exact widths follow OQ-45.
  4. The units next to that neighbour keep the edge-effect warning on every output (R3): the existing outline on the map, with a text saying that the neighbour's facilities are estimated and the result there is more uncertain.
- **Rationale (decision 4).** Leaving the facilities out overstates the service gap near the boundary (more than double for home care in the test) without the interval showing it; the estimate removes most of the bias and turns the rest into visible uncertainty. Taking the range from the spread of known facilities makes it grow or shrink with what is actually known.
- **Rejected (decision 4).** A warning only (biased result, interval unchanged); leaving the units near the boundary out of the results (the municipality loses results for part of its area).
- **Spec impact.** Paper 1 §3 (study area), §7, §15 (maps show the municipality only), §16 (limitation when a neighbour has no facility data). Platform: new buffer rule `travel_time` in the hub (ADR 0013, DP-003), with the time limit in the manifest; 2SFCA runs over all package ΤΚ and facilities; maps, tables and totals include `role = core` only.
- **Amendment of decision 4, point 3 (2026-12-26, maintainer, #326): one rule for the range, whatever the number of known facilities.**
  1. The capacity of an estimated facility is the capacity from the median inputs times a lognormal factor with median 1, one factor per facility. Its width **blends a starting range with the spread of the known facilities** of the same type, in the form of OQ-45 (point 2): `σ² = (n₀ σ₀² + Σ ln²(xᵢ / median)) / (n₀ + n − 1)`, where `x₁ … xₙ` are the capacities of the `n` known facilities. A single known facility has no spread, so the starting range applies unchanged.
  2. The starting range and its weight `n₀` are **parameters of the parameter set**, shown and changed on the Parameters page and recorded with every run. Provisional values: ±50 % (90 % of draws within ±50 %, `σ₀` = 0.301), as for a single expert value in OQ-45, and `n₀ = 10`. Example (invented): known capacities 50, 100 and 200 hours give `σ` = 0.395, so a 90 % range of 52 to 191 hours around 100.
  3. This replaces "with fewer than five known facilities, a conservatively wide range".
  4. **A type with no known facility is not estimated.** There is no median to start from, so the facility is reported and left out, and the units next to that neighbour keep the warning that their result may look worse than it is.
  5. **Check with real data** (#376, v0.4): each known facility in turn is hidden and estimated from the others; about 9 in 10 should fall inside their 90 % range. The starting range is then set from the result.
- **Rationale of the amendment.** With two or three facilities a spread estimated from them alone can be far too small or too large by chance; the blend moves gradually from the starting range to the data, without a threshold at five. Parameters can be changed and examined in the sensitivity analysis without a new version of the model.
- **Rejected in the amendment.** A threshold with a fixed wide range below it (a jump between four and five facilities); the spread of the known facilities alone (unstable with few).
- **Limitations of the amendment.** The starting range is a judgement without a source, and may be too narrow where facilities of one type differ much in size. Facilities missing from the open data stay missing, and so do those of a type with no known facility: the service gap near the boundary may then be overstated.
- **Amendment of decision 1 (2026-12-25, maintainer, #307): the time limit covers every walking and car `T₀`.** The limit is the largest upper value among the `T₀` of the residents and of the staff of a service, on foot and by car, over every group and service of the parameter set. It was the upper value of the car `T₀` alone.
  - **Rationale.** The buffer keeps what residents or staff reach on foot or by car, so a `T₀` left out of the limit could give a neighbour a weight above 0 while the package lacks it. Example: residents by car up to 45 min and staff by car up to 60 min give a limit of 60.
  - **Unchanged.** Public transport does not count, since the buffer is selected with walking and car times. The demo keeps 45 min.
  - **A `T₀` without an upper value (lognormal).** The limit is the larger of the hub setting and the largest upper value of the other `T₀`, and a run warns. Example: setting 45 min, residents by car lognormal, staff by car up to 60 min give 60; with staff up to 40 min it stays 45.
- **Clarification of decision 3 (2026-12-16, maintainer, #198).** The difference is that of the **medians** of the municipality's service gap ratio for all residents (Σ gap / Σ demand over the core units, draw by draw), at the full limit and at 3/4 of it, **on the same draws** (same seed); it is compared with 1/10 of the width of the 90 % interval at the full limit. At 3/4, buffer units and facilities are chosen again by the decision 1 rule; core units and their facilities stay. Example (demo, limit 45 min): at 33.75 min the buffer keeps the same units, so the difference is 0 and the buffer is sufficient.

**OQ-29 (facility on anonymous tickets; raised 2026-11-24 in the bootstrap PR).** Paper 4 §4.1 and the privacy rule list spatial unit, group, service and timestamps, but not the facility. Facility functional state (Paper 4 §5), facility operational output (§14) and recording coverage (OQ-8) are per facility, so they cannot be computed without it. **Status: decided (2026-11-24).**

- **Decision.** Every ticket records the `facility_id` of the facility where the request is made or scheduled (in practice the facility that issues the QR or appointment).
- **Rationale.** A facility is not personal data, and it is required for the facility layer of Paper 4. Without it, facility state would need a separate data source and recording coverage could not be measured.
- **Privacy constraint.** The combination spatial unit × group × service × facility × time raises re-identification risk in small units. The facility field is subject to the rules decided in OQ-21 / ADR 0010 (minimum cell sizes, aggregation, retention); until those are decided, no ticket is stored (as today).
- **Spec impact.** Paper 4 §4.1 (ticket fields), §5 and §14; the privacy rule in AGENTS.md (allowed ticket fields).

**OQ-30 (order of applying interventions and disruptions in one scenario; raised 2026-11-25 with ADR 0016).** A scenario may combine what-if interventions (Paper 1 §13, §15.7: new facilities, capacity, network and population changes) with disruptions (Paper 3 §7–10: facility severities `DS_{f,c}`, closed edges). The papers do not say in which order they apply, and the order changes results: a disruption can hit a new facility only if the facility exists first, and a relative capacity change gives a different value before or after a severity is applied. This touches the method, so it must be confirmed when the Paper 3 spec is written (and then recorded in `paper-revisions.md`). **Status: proposed (2026-11-25).**

- **Proposed default** (used by the platform, `core.scenarios.apply_overlay`, ADR 0016): interventions first, in the order new facilities, capacity changes, network changes (edge changes, then new edges), population changes; then disruptions (severities, then closed edges), which may also hit the new facilities and new edges of the same scenario.
- **Rationale.** A disruption acts on the system as it is after the planned interventions ("what if we add a centre, and then a flood closes the road to it?"); applying disruptions first would make it impossible to disrupt what an intervention adds.
- **Open.** Whether some combinations should be refused; whether a severity applies to a facility's capacity before or after a capacity change to the same facility (only recorded today, no behaviour).
- **Maintainer's note (2026-11-26).** The notes list the confirmation of this order (interventions first, then disruptions) for the Paper 3 spec. Not yet decided: the status stays proposed until the spec confirms it.

**OQ-35 (spatial dependence and neighbourhood definition, all papers; raised 2026-11-26 from the maintainer's notes).** Spatial units are not independent. The notes identify four mechanisms, each needing its own "neighbourhood" (γειτονιά):

| Mechanism | Neighbourhood | Paper | How |
| --- | --- | --- | --- |
| Units share facilities: when a facility closes, demand goes to the next ones | **functional**: units that use the same facilities (from the 2SFCA allocation) | 1, 3 | already in the model, through the network (AGENTS.md invariant 3) |
| A disruption spreads (flood, heatwave, fire) | **hazard**: same basin, zone, island or forecast field | 3, 4 | shared (correlated) draws of the hazard field for all units, not independent draws per unit |
| Small numbers: the need of a small ΤΚ is estimated with large uncertainty | **geographic**: adjacent units or units within a travel time | 2 | spatial smoothing (for example BYM/CAR-type models) that borrows information from neighbours |
| Pressure transmitted over time (crisis) | **functional** and **hazard** | 4 | DBN nodes of unit `i` depend on the state of its neighbours in the previous step |

- **Scaling notes for all of Greece (from the notes).**
  1. Neighbourhoods are computed **in the hub during onboarding** and shipped in the package as a new layer: an adjacency graph with stable ids, method, version and a `DP-NNN` note.
  2. The **buffer** (OQ-28) exists for exactly this: neighbours across the boundary are in the package, and the package improves when a neighbour is onboarded.
  3. **Islands:** a network-based neighbourhood (including ferries) is natural; a purely geographic one is not.
  4. **Hazards beyond municipal boundaries:** national hazard fields are registered once in the hub; each installation takes its part from the same source and version (OQ-40).
- **To decide (per paper):** which neighbourhood each mechanism uses, its parameters (adjacency or travel-time threshold), whether the geographic smoothing of Paper 2 is adopted (with N-8b small area estimation), and how the DBN neighbour dependence of Paper 4 is structured (with OQ-17). The package layer for neighbourhoods needs a format change (ADR 0013) once a method needs it.
- Status: open.

