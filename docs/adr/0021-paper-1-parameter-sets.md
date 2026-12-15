# 0021. Parameter sets for Paper 1 (uncertain inputs and service configuration)

- Status: Accepted (principle, 2026-12-02; schema, 2026-12-02, #50; amended 2026-12-10, #66: `t0_staff` per mode and a visit length per service, after OQ-52; 2026-12-10, #70: a group without its own row is not computed, and one random stream per row)
- Date: 2026-12-02
- Deciders: maintainer
- Related: OQ-3, OQ-4, OQ-5, OQ-52, OQ-6, OQ-24, OQ-25, OQ-42, OQ-45; ADR 0013, ADR 0014, ADR 0017; Spec 01 §4.2, §8.3, R9, R12, R15, R23, R24, R32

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
- **The hub is told about every local override** (maintainer, 2026-12-02, #50): an override is also sent to the hub as a submission (ADR 0014 Part A, extended below), so the hub can adopt better local figures as defaults in a later package. The override applies locally at once; it does not wait for the hub.
- The demo packages ship a synthetic parameter set, labelled as placeholders (DP-001, DP-002).

## Schema

Specified with #50 for the first Paper 1 slice. It fixes **how** a value is written, not **which** values hold: real values, how much wider each lower source-ladder level is, dependences between inputs and the elicitation protocol stay with OQ-45 and OQ-42 (open parts).

### What a row is

One row of the parameter set is **one uncertain quantity**: one random variable. In Monte Carlo draw `n` the sampler draws every row once and uses that value wherever the row applies (joint draws, R23). Rows are drawn independently of each other (OQ-4); dependences are OQ-45. One known consequence: independent draws of `demand_rate` for `ALL` and for a group can give a draw where the group's demand in a unit exceeds the demand of all residents, which Spec 01 §2 (point 5) does not allow. The sampler reports such draws (unit, group, service, draw) instead of correcting them; how to make the two consistent is a dependence for OQ-45. A row is a scenario-independent **parameter** (Spec 00 §4, kind PARAMETER), never a BN node and never an input of a facility (AGENTS.md invariant 9): which drawn inputs become BBN nodes is OQ-50.

Facility inputs with their own source-ladder level (places, staff hours, opening hours, declared maximum: Spec 01 §4.1, R16) stay in the facility tables of the package (#62), not here.

### Files in the package

Under `parameters/` in the package (ADR 0013, schema 2.1), in the package CSV dialect:

- `parameters/values.csv`: the uncertain parameters, one row each.
- `parameters/services.csv`: the service configuration, one row per service of the package.

### `parameters/values.csv`

**Key columns.** Empty means "not specific" in that dimension.

| Column | Values | Notes |
| --- | --- | --- |
| `parameter` | code from the parameter table below | required |
| `group_id` | a package group id, or `ALL` for the all-residents lens | `ALL` is reserved and is never a package group id |
| `service_id` | a package service id | |
| `mode` | `walk`, `car` (public transport where GTFS exists, OQ-5) | |
| `component` | `places`, `staff_hours`, `opening_hours` (OQ-42) | productivity only |
| `area_id` | a municipality id or a spatial unit id of the package | |
| `facility_id` | a package facility id | availability only |
| `zone_type` | `urban`, `peri_urban`, `rural`: the zone types of the package's `zones` layer (OQ-53, OQ-54) | traffic and parking only; optional column, read as empty in packages made before it (2026-12-15, #208) |

**Distribution columns.** Fill the columns of the row's family and leave the others empty.

| `family` | Columns | Rules | Typical source (OQ-4) |
| --- | --- | --- | --- |
| `pert` | `low`, `most_likely`, `high` | `low ≤ most_likely ≤ high`, `low < high`; standard PERT (shape 4) | expert judgement as three points |
| `triangular` | `low`, `most_likely`, `high` | as `pert` | expert judgement as three points |
| `beta` | `alpha`, `beta` | both `> 0`; shares only | a measured share, for example 140 of 400 → `alpha = 140`, `beta = 260` |
| `lognormal` | `median`, `gsd` | `median > 0`, `gsd > 1` (geometric standard deviation; `mu = ln median`, `sigma = ln gsd`) | a measured positive quantity |
| `fixed` | `value` | | a known value |

Every family is stored with **exact parameters**: the sampler draws exactly what is written, with no conversion. Three-point judgements are written as `pert` or `triangular`, whose parameters are the judgement itself. Turning a three-point judgement into a Beta or a lognormal needs a choice (are `low` and `high` bounds or percentiles?) that belongs to the elicitation protocol (OQ-45). It is not made here. A conversion tool can be added once OQ-45 decides it, and its output fits this schema. The `most_likely` column is named so that it is not confused with the travel `mode` key.

**Provenance columns.**

| Column | Values | Notes |
| --- | --- | --- |
| `unit` | the unit of the parameter table below | must match the parameter |
| `source` | a `sources[].name` of the manifest | required |
| `source_level` | a level of the parameter's source ladder (table below), or empty where no ladder is defined yet | |
| `note` | free text | for example "placeholder" |

Screens show every row with its median and 90 % interval, computed from the distribution, so that a person can check that the written numbers mean what they intended.

### Parameters and their keys

| `parameter` | Spec 01 §4.2 | Required key | Optional key | Unit | Allowed families | Source ladder |
| --- | --- | --- | --- | --- | --- | --- |
| `demand_rate` | `r_s^{all}`, `r_{g,s}` | `group_id` (`ALL` or a group), `service_id` | `area_id` | share per week | `beta`, `pert`, `triangular`, `fixed` | not defined (OQ-6) |
| `intensity` | `k_s^{all}`, `k_{g,s}` | `group_id`, `service_id` | | service units per person per week | `lognormal`, `pert`, `triangular`, `fixed` | not defined (OQ-24) |
| `t0` | `T₀` of residents | `mode` | `group_id`, `service_id` | minutes | `lognormal`, `pert`, `triangular`, `fixed` | fallback by key (R9) |
| `t0_staff` | `T₀` of staff (R12), one per mode the staff use | `service_id`, `mode` | | minutes | `lognormal`, `pert`, `triangular`, `fixed` | fallback by key (R9) |
| `car_access_share` | `a_g`, `a_{i,g}`, `ā` | `group_id` (`ALL` for `ā`) | `area_id` | share | `beta`, `pert`, `triangular`, `fixed` | `area`, `national` (OQ-5) |
| `productivity` | per component | `service_id`, `component` | | service units per place, per staff hour or per opening hour per week | `lognormal`, `pert`, `triangular`, `fixed` | `regulatory`, `expert` (OQ-42) |
| `availability` | `Availability_f` | | `facility_id`, `service_id` | share | `beta`, `pert`, `triangular`, `fixed` | `facility_data`, `expert` (OQ-42) |
| `mean_duration` | mean duration of service | `group_id`, `service_id` | | weeks | `lognormal`, `pert`, `triangular`, `fixed` | not defined (OQ-25) |
| `traffic_factor` | factor on the car time of an edge, by the zone type it lies in (OQ-53; #208) | | `zone_type` (empty: the whole study area) | factor | `lognormal`, `pert`, `triangular`, `fixed` | not defined (OQ-45) |
| `parking_min` | minutes added once per car trip, by the zone type of the destination (OQ-53; #208) | | `zone_type` (empty: the whole study area) | minutes per car trip | `lognormal`, `pert`, `triangular`, `fixed` | not defined (OQ-45) |
| `expert_widening` | factor that widens an expert's three-point range at the draw (OQ-45 point 4, amended 2026-12-16; default 2.4) | | | factor | `fixed` | none |
| `width_expert` | width of a facility input given by an expert: 90 % of its draws within ± this share (OQ-45, amended 2026-12-16; ±50 % provisionally) | | | share | `fixed` | none |

Shares take values in `[0, 1]` (`pert`, `triangular` and `fixed` rows are checked against it); `lognormal` is refused for shares. Key columns not listed for a parameter must be empty.

**Which row applies.** For a cell (unit, group, service, mode, facility), the row with the most specific matching key applies. Key columns are compared in the order `facility_id`, `area_id` (a spatial unit before a municipality), `service_id`, `group_id`. For `t0` this gives per mode, then per group, then per service, as R9 states. A cell with no matching row is an error that names the parameter and the cell. The fallback row is used as written: its range is already the range of its own level (R9), and no automatic widening is applied (widths: OQ-42 open part, OQ-45). Two rows with the same key are refused. A cell that falls back to a less specific row shares that row's draw with every other cell that uses it (R23). **`ALL` is never a fallback for a group** (maintainer, 2026-12-10): a group without a row of its own for a parameter it needs is **not computed**, and the run reports which group, parameter and area are missing. Example: the demo has a car-access share for older people only in M-A, so older people have no result in M-B. **One random stream per row:** a row's draws come from the run's seed and the row's key, so adding, removing or overriding one row never changes the draws of the others; two runs that differ by one override differ only through it.

### `parameters/services.csv`

| Column | Values | Notes |
| --- | --- | --- |
| `service_id` | a package service id | one row per service |
| `who_travels` | `residents`, `staff` | R12 |
| `visit_length_min` | minutes, `> 0` and at most 1440 | required; public transport looks for the return trip after the visit (OQ-52). A staff-travel service needs a `t0_staff` row for each of `walk` and `car`, and the staff use the fastest (R12); a residents service has no `t0_staff` row |
| `uses_places`, `uses_staff_hours`, `uses_opening_hours` | `true`, `false` | capacity components of the bottleneck rule (R15); at least one `true`, and each `true` component needs a `productivity` row |

Service configuration is configuration, not an uncertain quantity: it is not drawn.

### Demo example (synthetic placeholders)

The demo has groups `G-OLD`, `G-MOB`, `G-LOW`, services `S-HC` (home care, hours) and `S-SD` (social services desk, appointments), and modes `walk` and `car` (DP-001). Every number below is invented for the example. The demo package files (#61, DP-001, DP-002) use these rows and add the rest, all marked `placeholder`; their `source` is the manifest source `SolidarityNode synthetic demo dataset`. The import checks the layer against this schema and the preview shows how many rows it has.

`parameters/services.csv`:

```csv
service_id,who_travels,visit_length_min,uses_places,uses_staff_hours,uses_opening_hours
S-HC,staff,60,false,true,false
S-SD,residents,30,false,true,true
```

`parameters/values.csv` (an excerpt; the full set covers every cell):

```csv
parameter,group_id,service_id,mode,component,area_id,facility_id,family,low,most_likely,high,alpha,beta,median,gsd,value,unit,source,source_level,note
demand_rate,ALL,S-SD,,,,,beta,,,,6,194,,,,share per week,Synthetic demo,,placeholder
demand_rate,G-OLD,S-SD,,,,,pert,0.02,0.04,0.07,,,,,,share per week,Synthetic demo,,placeholder
intensity,ALL,S-SD,,,,,fixed,,,,,,,,1,service units per person per week,Synthetic demo,,placeholder
t0,,,walk,,,,pert,20,30,40,,,,,,minutes,Synthetic demo,,placeholder
t0,G-OLD,,walk,,,,pert,15,20,30,,,,,,minutes,Synthetic demo,,placeholder: group correction
t0,,,car,,,,pert,20,30,45,,,,,,minutes,Synthetic demo,,placeholder
t0_staff,,S-HC,walk,,,,pert,15,20,30,,,,,,minutes,Synthetic demo,,placeholder
t0_staff,,S-HC,car,,,,pert,20,30,40,,,,,,minutes,Synthetic demo,,placeholder
car_access_share,ALL,,,,,,beta,,,,280,120,,,,share,Synthetic demo,national,placeholder
car_access_share,G-OLD,,,,M-A,,beta,,,,140,260,,,,share,Synthetic demo,area,placeholder
productivity,,S-HC,,staff_hours,,,pert,0.7,0.8,0.9,,,,,,service units per staff hour,Synthetic demo,expert,placeholder
productivity,,S-SD,,opening_hours,,,lognormal,,,,,,2,1.2,,service units per opening hour,Synthetic demo,regulatory,placeholder
availability,,,,,,,pert,0.8,0.9,0.95,,,,,,share,Synthetic demo,expert,placeholder
```

What these rows say: older people walk up to about 20 minutes, everyone else about 30 (the `G-OLD` row is more specific than the per-mode row, R9); the home-care staff walk up to about 20 minutes or drive up to about 30, whichever gives the larger weight; a home-care visit lasts 60 minutes and a desk appointment 30; 70 % of all residents have a car (`ā`, a national figure), 35 % of older people in M-A (an area figure, more specific); every facility is available about 90 % of a typical week unless a facility row says otherwise.

### Local overrides in an installation

- An override is a row with the same columns and the same key rules as `values.csv` or `services.csv`; it replaces the package row with the same key, or adds a more specific one (for example a `t0` for one service). Its `source` is free text naming the local source, and `source_level` follows the same ladders.
- Overrides are kept in the installation's database as **override sets**: each change creates a new immutable set version `N = 1, 2, …` (as scenario versions, ADR 0016), with who changed what and when. Nothing in the imported package changes.
- **Effective parameter set** = rows of the active package version plus the override rows of set `N`. Its **version** is recorded as `<package_id> <package version>+local.<N>` (`+local.0` without overrides), and its **hash** is the SHA-256 of the canonical JSON of the effective rows sorted by key. The hash covers the key, family, distribution columns and the service configuration, **not** `source`, `source_level`, `note` or `unit`: they describe a value without changing what is drawn, so correcting a source does not force runs to compute again (the same reasoning as #118 for scenario names).
- **New package version.** Overrides are kept. Each override stores the hash of the package row it replaced (none if it added a key); after the import the platform lists the overrides whose package row changed or disappeared, so a person can keep or drop them. An override whose key no longer resolves (for example a removed service) is reported and does not apply.
- **The hub is told.** Each saved override set is sent to the hub as a submission of kind `parameters` (ADR 0014 Part A: same connection, token, offline file, lifecycle and review), with the changed rows and their sources. A hub administrator may adopt a value as a default in a later package; the hub never changes an installation's overrides. Values computed from the installation's own operation data (for example a demand rate from the request log) are **not** sent until ADR 0014 Part B and ADR 0010 are decided; such an override stays local and is marked so.

### Run record and input hash (ADR 0017)

- A run of a model that reads the parameter set (the model registry says so per model; `paper1-service-gap` does, `diagnostic-v0` does not) records `parameter_set_version` and `parameter_set_sha256`, and stores the effective rows with its results (`metadata.json`), so the run can be reproduced without the installation's database (R32).
- For those models `parameter_set_sha256` enters the input hash. For models that do not read the parameter set nothing is added, so their hashes and reuse are unchanged.
- A run whose model reads the parameter set refuses to start when the package has no `parameters/` layer, with a message saying which package version is needed.

## Consequences

- ADR 0013: schema 2.1 adds the `parameters/` layer (optional, so 2.0 packages still import); DP-002 and DP-006 gain the build of the layer (#61 for the demo, #121 for the hub assembly).
- ADR 0014: Part A gains submissions of kind `parameters`; the override screen is #120 and its submission to the hub #122, after the first slice (#72 excludes the overrides UI).
- ADR 0017: the run record gains `parameter_set_version` and `parameter_set_sha256` (#72).
- Until OQ-45 is decided, every value is a placeholder or comes with its family chosen by the source rule of OQ-4; no real values are entered (#97 and OQ-45). Since 2026-12-11 the mechanism of OQ-45 is decided (Spec 01 R34): rows gain the expert widening factor and the common quantile of a group's and the `ALL` row (implemented with #234); real values stay with #98. Since the amendment of 2026-12-16, facility inputs from a data source are exact and only estimated inputs have a range (OQ-45). **Exception to drawing exactly what is written (2026-12-16, maintainer):** a row marked as an expert's range stores what the expert said, and is drawn with its low and high moved from the most likely by the parameter `expert_widening` (default 2.4, OQ-45 point 4), so that one factor applies to every expert range and can be changed or tested in the sensitivity analysis; screens show the range as written and the range drawn.
- Revisit if hub defaults and local overrides diverge so much that runs of different municipalities are not comparable, or if OQ-45 decides dependent draws (a correlation column or group of rows would be added).
