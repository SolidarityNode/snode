# Paper revision notes

> What changes in the **method** of each paper, one line per change: the paper section, what changes, why in one line, and the decision it comes from (`OQ-n` in [`open-questions.md`](open-questions.md), where the full reasoning, rejected options and limitations are kept). Add a line whenever a decision changes the method (AGENTS.md invariant 10). The paper texts and any draft wording for them stay outside the repository (AGENTS.md, "Documentation rules").

## Cross-cutting

| Section | What changes in the method | Why, in one line | Decision |
| --- | --- | --- | --- |
| All papers, notation | `i` spatial unit, `f` facility, `g` group, `s` service, `m` mode, `c` scenario, `t` time, `l` state; demand, supply and gap belong to `i`; travel time `T_if^{g,m}`; `k` intensity, `p` prevalence, `τ` take-up. Paper 1 §5–8 replaces `j`; Paper 3 replaces `s` for scenario with `c` | one consistent notation across the four papers | OQ-1 |
| All papers, units | Need, capacity, supply, gap and loss in service units per reference period (one week, OQ-25); need = people with need × intensity (`N × k`); different services are never summed | capacity data are in service units; intensity differs by group | OQ-24 |
| Papers 1, 3, 4, unmet need | Each service has a maximum acceptable waiting time; a request not fulfilled within it counts as unmet | delay beyond a threshold is loss | OQ-26 (values open) |

## Paper 1: Accessibility and service capacity

| Section | What changes in the method | Why, in one line | Decision |
| --- | --- | --- | --- |
| §3, notation | Reference period is one week; all quantities are service units per week; the baseline is a typical week | services cannot be stored, so longer periods hide gaps; same step as the weekly forecast of Paper 4 | OQ-25 |
| §3 (study area), §7, §15 | The study area is the municipality plus a buffer of neighbouring ΤΚ defined by travel time; buffer residents compete and buffer facilities serve; only the municipality is reported | the buffer holds exactly what interacts with the municipality through 2SFCA | OQ-28 (partly) |
| §3 (study area), §14, §16 | Edge-effect test by shrinking the buffer to 3/4 (difference below 1/10 of the 90 % interval); a neighbour without facility data is estimated from open data with the median capacity of known facilities of the same type and a range from their spread, and its border units keep a warning | leaving facilities out overstates the gap near the boundary; the estimate turns the bias into visible uncertainty | OQ-28 |
| §3.2, §7 | Physical capacity by a bottleneck rule over places, staff hours and opening hours, with a source ladder per facility; `Availability` is typical-week availability, not disruption; actual throughput is a check, not capacity | computable from public data; staff and hours scenarios take effect; use is not capacity | OQ-42 |
| §3.2, §7 | Source ladder ordered actual facility data, municipal declaration, regulatory, expert; the bottleneck rule takes the level of its weakest input; a declared maximum replaces it only when its source is at least as good | a declaration is checked against the facility's data, not the reverse; use the best available source | OQ-42 (amendment 2026-12-10) |
| §2, §9, final diagram | The BBN, one per group and service, explains the service gap state by demand, access without a car, access with a car and capacity in reach (access feeds capacity in reach); supply stays explicit as a computed result of the run, not a node (provisional) | access is the interface of supply and of people's ability to reach care, which differs with and without a car; a supply node keeps less information than its causes | OQ-50 |
| §4, §9, §15 | A group without its own value for a parameter it needs (for example its car-access share) is not computed and is reported; the all-residents value is never used in its place | a group's value is not the population's; a result built on it would look like knowledge | ADR 0021 (amendment 2026-12-10) |
| §3.3, §4, §5 | Group travel time: speed through `T₀`; slope from a DEM for all pedestrians; steps impassable for the mobility-limited group | a constant speed factor equals a smaller `T₀`; passability varies by edge | OQ-36 |
| §5 | Slope: Tobler's function as a factor per walking edge and direction; walking time is the mean of outward and return | a visit needs both directions; group speeds are kept | OQ-36 |
| §5 | Without a car, a trip may be walked in one direction and ridden in the other, each direction with its own time; the best option at each examined time | people walk downhill and ride back; a missing return by bus need not mean no access | OQ-36 |
| §3.4, §4, §5 | Two classes per group, with and without car access, each using the fastest available mode; for outreach services the staff travels | models the constraint, not mode choice; consistent with 2SFCA | OQ-5 |
| §5 | Public transport access from timetables: the round trip at every opening time of every opening day (30-minute step), with the service's visit length; weight 0 without a return; the mean weight over all examined times; its own uncertain `T₀`; outreach staff use the fastest of walking, car and public transport | a missing or late return shows; no assumption that people travel at the best hour | OQ-52 |
| §5 | Car times include traffic, a factor per road edge by zone type (urban, peri-urban, rural), and parking, minutes by the zone type of the destination; both uncertain, one value for the area without a zone layer | a town-centre facility is further than the network says; right for new facilities too | OQ-53 |
| §3, §5 | Zone types come from a polygon layer, by default the degree of urbanisation of GHS-SMOD (1 km): urban centre and dense town urban, semi-dense town and suburb peri-urban, the rest rural; one mapping for every area | traffic and parking follow how many people a place holds; the same rule everywhere keeps results comparable | OQ-54 |
| §5, §7, §8 | Travel times start from several origins per spatial unit (network nodes next to each residential part, with population shares); the access weight and the gap are computed per origin and the gap summed per unit; maps stay per unit | a unit is described by where people live; places stay with those who can reach them | OQ-51 |
| §8–10 | Gap states from fixed thresholds of the gap ratio (Low < 10 %, Medium 10–30 %, High > 30 %), provisional and versioned, with a ±5-point sensitivity test; other BN nodes in terciles of their draws over all units; each draw as hard evidence | states mean the same in every area and scenario; every state has draws to learn from | OQ-7 |
| §4 | Demand profile: likelihood of **requesting** the service under average conditions, not of needing it | consistent with visible use (Paper 1) and need (Paper 2) | OQ-8 |
| §4, §6, §7, §15.4 | Groups are lenses on the whole population: all residents compete for capacity, each group receives its supply, groups are not summed; the overall result is computed for the whole population | avoids double counting and the omission of residents outside the groups | OQ-6 (partly) |
| §5, §7, §11–12 | `w(T)` is a Gaussian decay with cut-off `T₀` (per mode, optionally per group and service); a plain cut-off only as a sensitivity alternative | same data as a plain cut-off, without its steps | OQ-3 |
| §5, §15.1 | The accessibility maps show demand coverage per service, group and mode (the 2SFCA accessibility: the share of a unit's demand that could be covered by that mode), with the nearest travel time as an explanation, and the coverage of each facility; three categories mirror the service gap thresholds | travel time alone ignores places and competition | OQ-46 |
| §6 | `DemandRate` is visible use: the share of the group that **makes requests** under average conditions (typically a national or regional rate), not the share that needs the service; demand is `N × k` in service units | keeps Paper 1 consistent with the hidden-need decomposition of Paper 2 | OQ-8, OQ-24 |
| §7 | Effective capacity and supply by 2SFCA: each facility's capacity is shared among the units and groups that reach it, in proportion to access-weighted demand | each facility's shares sum to its capacity, so supply is counted once | OQ-2 |
| §8, §15 | The group gap is the sum of the gaps of the classes with and without car access; a surplus of one class does not offset the gap of the other | supply follows the people who can reach it | OQ-49 |
| §8, §16 | The gap counts requests not served within the service's maximum waiting time: requests vary at random (Poisson) and a queue carries them over within the waiting time, in steps of a day (default, shows opening days) or a week (faster) | a typical-week balance misses the surplus of busy weeks, which is lost when the waiting time is short | OQ-47 |
| §9 | The width of an uncertain value follows the quality of its source: provisional widths now, then estimated from pairs of sources pooled across municipalities; expert ranges are widened for overconfidence; a group and all residents are drawn together | no source gives widths for social-service data; the platform can measure them, and experts' ranges are known to be too narrow | OQ-45 |
| §8 | The Service Gap covers unmet **expressed** need only; need never expressed is Paper 2 | hidden, unmet expressed and met need never overlap | OQ-8 |
| §9–11, closing paragraph | `P(SG)` comes from Monte Carlo on 2SFCA; the BBN's CPTs are learned from the draws and checked by experts; the BBN explains; experts give input distributions | coverage stays a network computation and Papers 1–3 treat gaps alike | OQ-4 |
| §12, §15.6 | Sensitivity as variance-based indices of the service gap ratio: first-order shares from every run's draws, the full method (with interactions) on request; factors grouped as demand, access, capacity; method alternatives (plain cut-off, thresholds ±5) as comparisons of runs | the shares §12 reports need a variance-apportioning method; the first-order estimate costs no extra runs | OQ-43 |
| §13 | What-if scenarios rerun the same Monte Carlo with the scenario overlay, and `P(High SG)` is compared with the baseline | after OQ-4 the probability of a gap comes only from Monte Carlo | OQ-4 |
| §14 | CPT updating from observed data is a future direction (Paper 4) | parameter learning belongs to Paper 4 | OQ-16, OQ-27 |
| §13 | A population change in a scenario states whether it adds new residents or changes the same residents (or gives the change of all residents); all-residents demand changes by the demand of the people who changed, so other groups feel it through the competition for capacity | the platform cannot infer how all residents change from one group; the average rate would hide ageing | OQ-48 |
| §13 | Scenario D ("accessibility −20 %") is a travel-time increase on roads the user selects, per mode, for example +20 %; not a change of access weights (a common factor on all weights has no effect in 2SFCA) or of `T₀` (a behavioural assumption assessed in the sensitivity analysis) | a slower trip is a change in the world that a municipality can foresee or cause | OQ-44 |
| Final diagram | Order: demand and supply, then the Service Gap, then Monte Carlo; the BBN learns from the simulated gap and explains it | the diagram follows §6–9 and OQ-4 | OQ-4 |

Open items affecting Paper 1: group definitions and demand rates (OQ-6, open part), BN engine (OQ-7, ADR 0004), edge-effect test and missing neighbours (OQ-28, open parts), spatial unit for large municipalities (OQ-37), spatial dependence between units (OQ-35), method of sensitivity analysis (OQ-43), meaning of an accessibility change in a scenario (OQ-44), distributions of uncertain inputs (OQ-45), accessibility indicator on the maps (OQ-46), role of the maximum waiting time in the weekly gap (OQ-47), population changes in scenarios (OQ-48), structure of the BBN (OQ-50), zone type layer (OQ-54). Spec: [`01-accessibility-capacity.md`](01-accessibility-capacity.md). Future work: 3SFCA (N-2a); constrained allocation as a sensitivity alternative (N-2b).

## Paper 2: Hidden need

| Section | What changes in the method | Why, in one line | Decision |
| --- | --- | --- | --- |
| §1.1, §2, §10, §12 | Need is decomposed into prevalence `p` and take-up `τ` (share of those with need who **express** it, served or not); hidden need = `Population × p × (1 − τ)`; three kinds of need (hidden, unmet expressed, met) never overlap | answers "what share of the group has need that is not visible"; avoids counting the same unmet need twice | OQ-8 |
| §10, §12 | The BN target is the level of non-take-up (`1 − τ`) in ranges; hidden need is reported as a share of the group with an interval from Monte Carlo | bounds hidden need by the population and keeps uncertainty visible | OQ-8 |
| §10, learning | Observed use (records now, tickets in Paper 4) updates the parameters of `P(non-take-up \| parents)` with the expert CPT as prior; aggregate calibration where aggregate figures exist; no local consistency check against Paper 1 demand | local departures from the average are what the method should reveal | OQ-8, OQ-16, OQ-27 |
| §6–7 | Social Susceptibility is `SS_{i,g,s}`, per unit, group and service; group-definition variables are never reused | indicators vary spatially and by service | OQ-9 |
| §8 (diagram), §9.3–9.4, §10 | Four parents of non-take-up with no edges between them; accessibility only as access deterrence; alternatives only outside the modelled network | the need-based gap already contains accessibility and in-network alternatives | OQ-11 |
| §9.2 | The parent is the need-based gap `max(0, Population × p × k − Supply)`, not the Paper 1 Service Gap | the demand-based gap creates a loop through take-up | OQ-10 |
| §4, §22 | Total need `ETN = Population × p × k`, split by the BN into visible and hidden | removes the dependence of total need on estimated demand | OQ-8, OQ-10 |

Open items affecting Paper 2: source of `p` (OQ-8), CPT size and elicitation (OQ-7), geographic smoothing for small numbers (OQ-35). Future work: intensity of hidden need (N-8a), small area estimation (N-8b), direct validation of hidden need (N-8c).

## Paper 3: Vulnerability

| Section | What changes in the method | Why, in one line | Decision |
| --- | --- | --- | --- |
| §2, §17 | Vulnerability is the relationship `P(V \| GE, SL, SS)`; `V_{i,g,s,c}` is that relationship evaluated at scenario `c`; vulnerability is distinguished from risk, and results do not depend on which scenarios are run | a single number depends on the chosen intensity; the relationship does not | OQ-16 |
| §14–15, §28 | Baseline gap `PUN⁰` and disruption loss `ΔPUN = PUNᴰ − PUN⁰`; `SL = ΔPUN / ETN`; Relative Service Loss `SL′ = ΔPUN / min(ETN, AS⁰)` as a secondary indicator, not a BN node | zero severity gives zero loss; the baseline gap does not leak into Vulnerability | OQ-12 |
| §13–15 | Rationing as a scenario parameter with uniform and concentrated bounds; breadth, depth and severity of per-person loss as outputs | the spread of a loss among people is unknown without operational data | OQ-24 |
| §12, §17, §21 | `SS_{i,g,s}` instead of `SS_g`; Vulnerability has three states (no "Very High") | consistent with Paper 2 and the BN states | OQ-9, OQ-15 |
| §25–26 | Vulnerability maps at standardised reference scenarios; risk maps come from Paper 4 (hazard forecasts) | areas and groups are compared at the same intensity | OQ-16, OQ-32 |

Open items affecting Paper 3: affected population and catchments (OQ-13), disrupted service function (OQ-14), discretisation thresholds (OQ-15), order of interventions and disruptions (OQ-30), correlated hazard draws across units (OQ-35). Future work: breadth as a BN parent (N-24b).

## Paper 4: Resilience

| Section | What changes in the method | Why, in one line | Decision |
| --- | --- | --- | --- |
| §2.1, §8, §10, §15 | No separate baseline vulnerability; Expected Group Consequence is the Paper 3 relationship evaluated at observed `GE(t)`, `SL(t)`; Bayesian updating learns the CPT parameters; a measurement node `P(ObservedConsequence \| V)`; diagram updated | the disruption enters once; no duplication of Social Susceptibility | OQ-16, OQ-18, OQ-27 |
| §11–13 | `ServiceLoss(t)` uses the Paper 3 definition, so trajectories start and end at zero | loss is measured against pre-event performance | OQ-12 |
| §4.2, §9 | The actual rationing pattern is estimated from tickets; tickets inform take-up `τ` once `p` is known | replaces the bounding cases of Paper 3 with observations | OQ-24, OQ-8 |
| §4.1 | Ticket fields: `facility_id`, a "first request in this period" flag, groups as flags, recording coverage per facility and period; under the OQ-21 privacy rules | facility state and coverage need the facility; people counted without identifiers | OQ-29, OQ-8, OQ-6, OQ-21 |
| New section (forecasting) | Forecasting is part of Paper 4: two users, three levels (current picture, nowcast, forecast), scheduled reproducible runs, decision support only; risk maps from hazard forecasts; one-month and conditional forecasts with backtesting; opening hours as a weekly pattern | the same DBN serves monitoring, nowcasting and forecasting | OQ-31, OQ-32, OQ-34, OQ-39 |
| §12 | Two time scales with the same structure: a one-week step for daily operations and a one-hour step for crises, with hand-over between them | weekly counts are stable and match planning; crises need hours | OQ-33 |

Open items affecting Paper 4: DBN structure (OQ-17), observed consequence (OQ-18), resilience estimation (OQ-19), resource mobilisation (OQ-20), privacy of tickets (OQ-21), neighbour dependence in the DBN (OQ-35), forecasting details (OQ-38 to OQ-41), boundary with a future digital twin (ADR 0020). Future work: constrained allocation for redistribution (N-2c), severity weighting by service (N-24a).
