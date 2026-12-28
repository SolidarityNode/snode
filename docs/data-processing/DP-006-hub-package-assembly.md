# DP-006: Hub package assembly (automated)

| Field | Value |
| --- | --- |
| Status | done (v0.2) |
| Author | SolidarityNode contributors |
| Date | 2026-11-26 (parameter set: 2026-12-15; source of the time limit, municipalities of the network: 2026-12-25; origins: 2026-12-28) |
| Municipality / study area | any study area registered in a hub |
| Used in | every package published by a hub |
| QGIS version | not used; `layers.gpkg` opens in QGIS 3.x |
| Reproducible file | `backend/src/solidaritynode_backend/services/hub/publish.py` (job `hub_publish`), `services/hub/parameters.py` (parameter set) |

## Purpose
Assemble a versioned data package (ADR 0013, schema 2.1) for one study area from the curated
features of the hub (DP-003, DP-004).

## Sources
`hub_features`, the latest `groups` and `services` sources, the processing records since the
previous version, the latest version of the study area's parameter set (`hub_parameter_sets`).

## Coordinate reference system
The hub CRS, declared in every table of `layers.gpkg` and in the manifest.

## Steps
1. **Buffer** by the study area's rule. `travel_time` (default; OQ-28 decision 1, Spec 01
   R2): on the network of the features valid at the publish date, with walking and car times
   in both directions, keep (a) the facilities the core units reach within the study area's
   time limit and (b) the units that reach those facilities within it, plus each kept
   facility's own unit; core units and facilities are always kept
   (`solidaritynode_core.accessibility.travel_time_buffer`). A unit with origins (step 2a) counts
   from each of their nodes and from its own node: what its residents reach is reached from where
   they live. The buffer municipalities are those
   of the kept units and facilities, plus those step 2 adds for the network. The time limit is the first of these that exists (#307):
      1. the study area's own `buffer_time_limit_min`;
      2. the largest upper value of `T₀` in the latest version of the study area's parameter
         set: the largest value the walking and car rows of `t0` and `t0_staff` can draw, over
         every group and service
         (`high` for `pert` and `triangular`, `value` for `fixed`);
      3. the hub setting `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN`. It also applies when
         none of these rows has a value above 0. When one of them is lognormal, it has no upper
         value: the limit is the larger of the setting and the upper values of the other rows; the study area then says why.

   The limit goes into the manifest as `buffer.time_limit_min`, and its source into the
   processing record of the package. A limit that differs from the last package's makes the
   study area **Update available** (a minor version). Alternatives: whole neighbouring municipalities, or
   units within a distance.
2. **Features valid at the publish date** of those municipalities (the kept units and
   facilities for `travel_time`; units within the distance for `distance`), plus every feature an earlier version had, so the installation's
   import never sees a feature vanish. Nodes inside the units plus the nodes units and
   facilities point to (for `travel_time` also every node within the limit of a core unit or a
   kept facility, so every route that counts is in the package); edges with both ends kept. `role` is `core` or `buffer` by
   municipality.

   With every rule, the municipality of each kept node and edge is a municipality of the
   package (#366): its boundary, its row in the coverage matrix and its place in
   `buffer_municipalities`. So a road into a neighbour stays complete when none of the
   neighbour's units or facilities is kept, and it brings none of them. Such a neighbour
   without facility data gives the edge-effect warning to the core units it touches, like any
   other buffer municipality.
2a. **Origins** (#194; OQ-51, Spec 01 R13a): when the units of the package have origins from the base
   step (DP-003 step 6a), they become the layer `origins`, with their nodes. Every unit of the
   package, core and buffer, needs at least one, or none has any. A package with a unit left out,
   with shares that do not sum to 1, or with an origin on a node that the hub lacks is not published:
   the study area shows the reason as an error before publishing. A closed origin of an earlier
   version stays in the layer with its `valid_to` and counts no residents.
3. **Write** `layers.gpkg` (reproducible bytes), `tables/*.csv`, `manifest.json` with
   coverage of every municipality and layer (the coverage matrix), layer licences and
   attributions, sources with checksums, `provenance` (processing records), changelog (earlier
   entries plus a generated entry), file checksums. `tables/facility_services.csv` has the OQ-42
   columns of the import template (DP-004, #76), as given. A service without hours of its own gets
   the facility's as `opening_hours` when its `hours_source` is given.
   `tables/total_population.csv` has all residents of every unit of the package, core and buffer
   (OQ-6; #309), from the base step (DP-003 step 4a). Units without a value are left out of the
   table and listed as a warning (`hub.publish.no_total_population`) in the preview of the study
   area and in the build report; when no unit has one, the package has no such table. The package
   is published, but the Paper 1 model refuses to run on it.
3a. **Public transport** (#195): when a `transit` source is registered, its latest GTFS feed is
   converted for the study area (DP-007): the layer `transit_stops` (each stop by its position), the tables of `transit/`,
   the coverage `transit` and a build report.
3b. **Parameter set** (#121, ADR 0021): when the study area has one, its latest version is
   written as `parameters/values.csv` and `parameters/services.csv` (the ADR 0021 columns, in the
   uploaded row order, UTF-8, commas, `\n`). Rows whose `facility_id` or `area_id` is not in
   this package (kept on upload by the administrator) are left out and listed in the preview and
   in the publish record. The set's source (name, version, licence, attribution) is added to the
   manifest's `sources` with `layer_type` `parameters`, unless a hub source of the same name is
   already cited. The sources of values adopted from municipal submissions (#122, ADR 0014 A10)
   are added the same way, as long as a row of the package cites them. A new parameter set version makes the next package a minor version.
4. **Validate** with the installation's reader (`services/packages.read_package`); a package
   that would not import is not published.
5. **Store** the directory and a `.zip` under `packages/<study area>/`; the row becomes
   immutable (database trigger). A fingerprint of every feature is kept for the propagation
   check and the next version.

## Output
`<hub storage>/packages/<study area>/<version>/` and `<study area>-<version>.zip`.

## Checks
- [x] An uploaded parameter set is checked with the installation's code (the CSV reader and the
      ADR 0021 checks): the same broken row gives the same message in the hub and in the
      installation (test `test_the_hub_and_the_installation_refuse_the_same_file`)
- [x] The demo parameter set uploads; its availability row for facility `F2` (an id of the
      demo package, `HF-…` in the hub) is listed, and left out of the package when kept
      (tests `test_the_demo_set_passes_and_lists_the_facility_the_package_lacks`,
      `test_package_carries_the_layer_and_preview_lists_rows_left_out`)
- [x] Assembling the same version again gives the same archive, byte for byte, with the
      `parameters/` layer (test `test_the_assembled_package_is_reproducible_byte_for_byte`)
- [x] A value adopted from a municipal submission is the package's default, and its source is in
      the manifest (test
      `test_an_override_is_sent_reviewed_adopted_published_and_matches_after_the_import`)
- [x] Published packages import into a municipal installation (test
      `test_onboarding_b_marks_a_for_update_and_b_arrives_as_verified_buffer`, e2e test)
- [x] `tables/total_population.csv` has the totals of DP-001 and DP-005, and a baseline run of
      `paper1-service-gap` on the package succeeds; units without a value are in the preview and the
      report (`backend/tests/hub/test_total_population.py`)
- [x] Origins (`backend/tests/hub/test_origins.py`): a package with the origins of DP-005 imports, and
      its run splits the gap of A5 between the village and the hamlet; without `B2` it is refused,
      naming it; a removed origin is closed in the next version. Buffer by hand, car minutes: with
      residents of B2 at `N-B1`, 1 min from F4, a limit of 3 keeps B2 (5 min from its own node); with
      residents of A3 there, a limit of 2 keeps F4 (3 min from A3's node)
- [x] Shared features have identical ids, geometry and attributes in every package (test
      `test_shared_features_have_the_same_ids_in_every_package`)
- [x] `travel_time` known answers on the demo: limit 45 keeps B1, B2 and F4 (and C, D, which
      also reach A's facilities within 45 car minutes); limit 3 keeps only B1 and F4 of the
      neighbours, with the route A3–F4–B1 (tests `test_default_limit_keeps_b1_b2_and_f4`,
      `test_short_limit_keeps_only_what_interacts`; core `test_demo_buffer_known_answers`)
- [x] The limit from the parameter set, on the demo: a car `T₀` up to 45 gives 45 and one up to
      40 gives 40, both with all twelve units; a walking or staff `T₀` up to 50 gives 50; every
      `T₀` up to 3 keeps only M-B of the neighbours; with a lognormal one the larger of the hub setting
      and the others counts (tests
      `test_the_limit_is_the_largest_upper_t0_of_the_parameter_set`,
      `test_walking_and_staff_t0_set_the_limit_too`,
      `test_the_parameter_sets_limit_chooses_the_buffer`,
      `test_a_t0_without_upper_bound_keeps_the_hub_setting`,
      `test_a_larger_upper_t0_beats_the_setting_next_to_a_lognormal_one`)
- [x] The municipality of every node and edge is in the package (#366): on the demo, M-A
      without any facility and limit 45 keeps the units of M-A only, with M-B, M-C and M-D for
      their roads; with facilities and limit 4, node `N-C1` (4 car minutes from A4) brings M-C
      without its units; the same for the alternative rules (tests
      `test_a_study_area_without_any_facility_is_published`,
      `test_a_road_into_a_neighbour_brings_its_municipality_only`,
      `test_the_other_rules_keep_the_municipality_of_a_node_too`)

## Assumptions and limitations
- Version: minor for additions, closures or updates; patch when every change comes from
  changesets marked as corrections; major only for a schema change.
- The base step (DP-003) loads the area around a municipality with the hub setting's limit. For
  a study area whose limit is larger than the setting, raise the setting to that limit and run
  the base step again for its municipalities and for the neighbours that have facilities in the
  buffer, so that no neighbour is missing: the units that compete for a facility come with the base
  step of the facility's own municipality (DP-003 step 2, #385). The study area
  and the check of a parameter set warn when the limit is larger than that of the latest base
  step (its processing record) of a core municipality, or of a neighbour with a facility within
  the limit, or when that step ran with another buffer rule and so without a time limit (#368,
  #399). Facilities enter the buffer as the base steps load their roads, so look at the warning
  again after each base step.
- The public transport `T₀` does not set the limit: the buffer is selected with walking and car
  times.
- A package keeps every feature of the version before it, so a smaller limit removes nothing
  from a study area already published.
- Packages are not signed (ADR 0013, ADR 0014).
