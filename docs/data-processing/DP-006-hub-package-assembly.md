# DP-006: Hub package assembly (automated)

| Field | Value |
| --- | --- |
| Status | done (v0.2) |
| Author | SolidarityNode contributors |
| Date | 2026-11-26 |
| Municipality / study area | any study area registered in a hub |
| Used in | every package published by a hub |
| QGIS version | not used; `layers.gpkg` opens in QGIS 3.x |
| Reproducible file | `backend/src/solidaritynode_backend/services/hub/publish.py` (job `hub_publish`) |

## Purpose
Assemble a versioned data package (ADR 0013, schema 2.1) for one study area from the curated
features of the hub (DP-003, DP-004).

## Sources
`hub_features`, the latest `groups` and `services` sources, the processing records since the
previous version.

## Coordinate reference system
The hub CRS, declared in every table of `layers.gpkg` and in the manifest.

## Steps
1. **Buffer** by the study area's rule. `travel_time` (default; OQ-28 decision 1, Spec 01
   R2): on the network of the features valid at the publish date, with walking and car times
   in both directions, keep (a) the facilities the core units reach within the study area's
   time limit and (b) the units that reach those facilities within it, plus each kept
   facility's own unit; core units and facilities are always kept
   (`solidaritynode_core.accessibility.travel_time_buffer`). The buffer municipalities are those
   of the kept features. The limit (`buffer_time_limit_min` of the study area, default
   `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN`, the upper value of the car `T₀`) goes into the
   manifest as `buffer.time_limit_min`. Alternatives: whole neighbouring municipalities, or
   units within a distance.
2. **Features valid at the publish date** of those municipalities (the kept units and
   facilities for `travel_time`; units within the distance for `distance`), plus every feature an earlier version had, so the installation's
   import never sees a feature vanish. Nodes inside the units plus the nodes units and
   facilities point to (for `travel_time` also every node within the limit of a core unit or a
   kept facility, so every route that counts is in the package); edges with both ends kept. `role` is `core` or `buffer` by
   municipality.
3. **Write** `layers.gpkg` (reproducible bytes), `tables/*.csv`, `manifest.json` with
   coverage of every municipality and layer (the coverage matrix), layer licences and
   attributions, sources with checksums, `provenance` (processing records), changelog (earlier
   entries plus a generated entry), file checksums.
3a. **Public transport** (#195): when a `transit` source is registered, its latest GTFS feed is
   converted for the study area (DP-007): the layer `transit_stops`, the tables of `transit/`,
   the coverage `transit` and a build report.
4. **Validate** with the installation's reader (`services/packages.read_package`); a package
   that would not import is not published.
5. **Store** the directory and a `.zip` under `packages/<study area>/`; the row becomes
   immutable (database trigger). A fingerprint of every feature is kept for the propagation
   check and the next version.

## Output
`<hub storage>/packages/<study area>/<version>/` and `<study area>-<version>.zip`.

## Checks
- [x] Published packages import into a municipal installation (test
      `test_onboarding_b_marks_a_for_update_and_b_arrives_as_verified_buffer`, e2e test)
- [x] Shared features have identical ids, geometry and attributes in every package (test
      `test_shared_features_have_the_same_ids_in_every_package`)
- [x] `travel_time` known answers on the demo: limit 45 keeps B1, B2 and F4 (and C, D, which
      also reach A's facilities within 45 car minutes); limit 3 keeps only B1 and F4 of the
      neighbours, with the route A3–F4–B1 (tests `test_default_limit_keeps_b1_b2_and_f4`,
      `test_short_limit_keeps_only_what_interacts`; core `test_demo_buffer_known_answers`)

## Assumptions and limitations
- Version: minor for additions, closures or updates; patch when every change comes from
  changesets marked as corrections; major only for a schema change.
- Packages are not signed (ADR 0013, ADR 0014).
