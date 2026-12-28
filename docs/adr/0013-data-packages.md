# 0013. Data packages: format, versioning, checksums and buffer

- Status: Accepted for v0.1, to be revisited
- Date: 2026-11-24 (accepted for v0.1: 2026-11-25)
- Related: Spec 00 §3 (Data package, Study area, Onboarding, Stable identifiers), OQ-28; ADR 0003, 0008, 0009, 0012; `docs/data-processing/README.md` rule 9

## Context

Spec 00 §3: a data package is a **versioned (semantic versioning), checksummed** bundle for one study area **plus a buffer** of neighbouring units (OQ-28), with layer coverage, changelog and provenance, produced by the hub and imported by an installation after a preview of changes. Features keep stable ids and carry `municipality_id`, `role` (core | buffer), `quality`, `valid_from` / `valid_to`. Each package's `manifest.json` lists the `DP-NNN` processing notes behind its data (`docs/data-processing/README.md`, rule 9).

## History

The bootstrap used a draft manifest (`format_version: "0.1-draft"`, still in
`data/synthetic/demo/manifest.json`, the source dataset of DP-001) and a temporary `demo`
schema loaded by `make seed`. Both are replaced by the format and import below (migration 0003
drops the `demo` schema; the demo packages are built by DP-002).

## Options to evaluate

1. **Directory or zip of GeoPackage + CSV/Parquet + `manifest.json`** (as in the demo): opens in QGIS, simple to check.
2. **Single GeoPackage** containing all layers, tables and the manifest as a table.
3. **Frictionless Data Package** (`datapackage.json`) conventions, extended with spatial metadata.

## Questions to answer before deciding

- Exact layer list and schemas (with ADR 0003 and ADR 0009); large arrays in Parquet (ADR 0008).
- Buffer definition (OQ-28) and how buffer features are marked and reported.
- Import workflow: preview of changes (added, changed, closed features), validation, rollback.
- Signing in addition to checksums? Where are packages published?
- How do runs record the package version for reproducibility (ADR 0017)?

## Decision

**Accepted for v0.1, to be revisited: option 1, a directory or archive (`.zip`, `.tar`,
`.tar.gz`) with a `manifest.json`, one GeoPackage with the layers and CSV tables.** Schema version
`2.0`.

**Why schema 2.0 (GeoPackage instead of GeoJSON).** Schema 1.0 stored the layers as GeoJSON with
coordinates in **EPSG:2100** and the obsolete GeoJSON 2008 `crs` member. RFC 7946 GeoJSON allows
only WGS 84 (EPSG:4326) longitude/latitude, so those files were not valid GeoJSON and other tools
could misread them. Schema 2.0 keeps the **projected CRS** declared in the manifest (distances
and areas in metres, as the network and accessibility need) in a format that declares it
properly: one GeoPackage `layers.gpkg` with one table per layer. It is read and written with the
standard library (`backend/src/solidaritynode_backend/gpkg.py`, the bootstrap's writer plus a
reader), opens in QGIS, and is built byte-for-byte reproducibly. Schema 1.x packages are refused
with the usual "schema version not supported" message.

`manifest.json` keys: `format` (`solidaritynode-data-package`), `schema_version` (`MAJOR.MINOR`;
an installation reads one major version and refuses others with a clear message), `package_id`,
`version` (semantic versioning), `created`, `synthetic`, `description`, `crs` (`EPSG:n`),
`study_area` (`core_municipalities`, `buffer_municipalities`), `buffer` (`rule`, `description`;
rule `travel_time` adds `time_limit_min`, the limit in minutes that installations compare with
every walking and car `T₀`: OQ-28 decision 1, #74), `coverage` (per municipality and layer `boundaries`,
`population`, `network`, `facilities`, `transit`: `status` `missing | open_data | estimated |
verified_by_municipality` and the layer `version`), `layers` (per layer: `table` in
`layers.gpkg`, `geometry_type`, `licence`, `attribution`; all required), `sources` (name,
licence, attribution), `processing_notes`
(`DP-NNN`, required), `changelog` (must contain the package version), `files` (`path`, `sha256`,
`bytes` for every file; unlisted files are refused).

Files: `layers.gpkg` with tables `municipalities`, `spatial_units`, `facilities`,
`network_nodes`, `network_edges` (geometry column `geom`, 2D, every table in the manifest CRS:
a layer in another CRS is refused with a message naming both), `tables/{groups,services,
population,facility_services}.csv`, `checks/hand_check_travel_times.csv` (optional),
`parameters/{values,services}.csv` (optional, schema 2.1, below). The reader
opens the GeoPackage read-only with `trusted_schema` off, runs `quick_check`, and refuses
non-GeoPackage files, Z/M coordinates and extended geometry blobs.

**CSV dialect**: UTF-8 (a leading byte-order mark is tolerated), comma delimiter, dot as
decimal separator, one header row with the expected column names, numeric columns as plain
numbers. Anything else is refused with a message that says what to change, for example a
semicolon delimiter or comma decimals from a Greek-locale spreadsheet, or a Windows-1253 file.

**One name for the verified state**: `verified_by_municipality`, for feature `quality` and
layer `coverage` alike (coverage used `verified` in schema 1.0; migration 0008 renamed stored
rows). Every feature has a **stable id** (the same in
every package and installation; for units the official statistical code where one exists,
otherwise a hub-assigned id) and `municipality_id`, `role` (`core | buffer`), `quality`
(`open_data | estimated | verified_by_municipality`), `valid_from`, `valid_to` and
`processing_note`. Features are closed with `valid_to`, never deleted; a feature is open when
`valid_to` is empty or after the package date.

Import (`make import-package PKG=…` or the Admin screen): validate the manifest, schema version
and checksums → preview against the active version (added, changed, closed features per layer,
coverage changes) → import after confirmation, in one transaction. Rules: the same version with
the same manifest is a no-op; the same version with different content, a vanished feature or an
incompatible schema is refused. Every imported version is kept (`data_versions`,
`data_features`, `data_records`, `data_coverage`); the new one becomes active; runs keep their
version. Each import creates a baseline run (empty scenario) on the new version. Scenarios are
revalidated against it; references to closed or missing features are reported.

**Rollback**: an administrator can make an earlier imported version active again (Admin screen,
`make activate-version VERSION=x.y.z`, `POST /data-versions/{id}/activate`). Like an import, it
queues a baseline run on that version, or reuses its finished one with the same inputs (ADR 0017),
and revalidates every scenario; nothing is deleted.

**Licences**: every layer carries a licence and an attribution in the manifest (for example
ODbL 1.0 with "© OpenStreetMap contributors" for OpenStreetMap-derived network layers). The
Study area screen lists them. Distributing a package carries the obligations of each layer's
licence (attribution, share-alike for ODbL derivatives, terms of official sources); **legal
review is needed before any package with real data is distributed**.

Edge effects (OQ-28, **warning only**): a core unit whose geometry touches a buffer municipality
with `facilities: missing` carries an edge-effect warning on maps and results.

The temporary `demo` schema is dropped by migration 0003.

**Schema 2.1 (2026-12-02, ADR 0021, #50): parameter set layer.** Schema 2.1 adds the optional
`parameters/` layer: `parameters/values.csv` (the uncertain parameters of the Paper 1 model,
each with its distribution, source and source-ladder level) and `parameters/services.csv` (the
service configuration: who travels, the staff's mode, the capacity components). Columns, keys
and checks are in [ADR 0021](0021-paper-1-parameter-sets.md#schema). Both files are listed in
`files` like every other file, and their `source` values must be names in `sources`. The
change is **additive**, so the minor version rises: an installation that reads 2.x imports 2.0
packages as before (they have no parameter set, and a model that needs one refuses to run with a
message), and imports 2.1 packages with or without the layer. A package with only one of the two
files is refused.

**Schema 2.1 (2026-12-03, #60): total population.** The optional table
`tables/total_population.csv` (`unit_id`, `population`) gives the number of **all residents**
of each unit, whom every group competes with for capacity (OQ-6). Each unit appears at most
once, and a package where a group of a unit is larger than its total is refused (Spec 01 R5).
Additive like the parameter set layer: a package without the table imports as before, with no
total population. The Paper 1 model needs the number for every unit, and refuses a run on a package
that lacks one. The hub takes it from the column `total_population` of the spatial units source
(DP-003, DP-006; #309).

**Schema 2.1 (2026-12-06, ADR 0024, #168): direction.** `network_edges` may carry
`travel_time_walk_tf_min` and `travel_time_car_tf_min`, the time from `to_node_id` back to
`from_node_id`; `travel_time_<mode>_min` is from → to. An empty value means that way cannot be
travelled by that mode; a missing column means the same time both ways, so every earlier
package keeps its meaning. Edge times must be numbers of minutes ≥ 0 or empty. The hand-check
table may have a `direction` column (`to_facility`, the default, or `from_facility`).

**Schema 2.1 (2026-12-13, #91; OQ-36): slope.** `network_edges` may carry `slope_pct`, the
slope in % from `from_node_id` to `to_node_id` (from `to_node_id` back: the same with the other
sign), computed by the hub (DP-003). Where both ends have an elevation, the import refuses a slope
flatter than their difference over the length; a steeper one is accepted, so that a slope
measured along the edge from a DEM (#105) fits. Optional: without it, no slope.

**Walking times are for flat ground (2026-12-27, #93; OQ-36).** `travel_time_walk_min` and
`travel_time_walk_tf_min` give the minutes on flat ground. The platform adds the slope
(`slope_pct`) once, uphill and downhill; an edge without a slope counts as flat, and a run records
how many do. The import warns, without refusing, about edges with a slope and different walking
times per direction, because their slope may count twice. The format does not change. The hand-check
table gives walking times with the slope, as people walk them.

**Schema 2.1 (2026-12-13, #63; OQ-36): elevation and steps.** `network_nodes` may carry
`elevation_m`, the elevation of the node in metres (empty: unknown), and `network_edges` may
carry `steps`, true when walking along the edge means climbing a flight of steps (Spec 01 R13:
impassable for the mobility-limited group). `steps` describes the walking way only; car times
stay as given. Both columns are optional: a package without them keeps its meaning (no
elevation, no steps). Elevation must be a finite number, steps a boolean.

**Schema 2.1 (2026-12-13, #64; OQ-52): public transport.** A package may carry a public
transport timetable as a GTFS subset in `transit/`, with the GTFS file names and columns:
`routes.txt` (`route_id`, `route_type`, and `route_short_name`, `route_long_name`),
`trips.txt` (`route_id`, `service_id`, `trip_id`, and `trip_headsign`, `direction_id`),
`stop_times.txt` (`trip_id`, `arrival_time`, `departure_time`, `stop_id`, `stop_sequence`) and
`calendar.txt` (`service_id`, one 0/1 column per weekday, `start_date`, `end_date` as
`YYYYMMDD`). The stops are the layer `transit_stops` of `layers.gpkg` (points in the package
CRS, `stop_id`, `name`; until #292 also a walking node and minutes, see below). The four tables
come together, with the layer; every reference must resolve, times are `H:MM:SS` (past 24:00 for
trips after midnight) and never go back along a trip. Optional: a package without them keeps its
meaning (the class without a car walks, R11). The hand-check
table `checks/hand_check_transit.csv` may give expected round trips. A package may also carry
`transit/calendar_dates.txt` (`service_id`, `date` as `YYYYMMDD`, `exception_type` 1 or 2), the
exceptions by date of services in the calendar, copied from the feed by the hub (DP-007, #195);
the model does not read them yet.

**Schema 2.1 (2026-12-26, #292; OQ-59): stops by position.** The position of a stop is all the
model needs: it will place the stop on the nearest walking edge and compute the walk from there
(#94). `transit_stops` no longer carries `node_id` and `walk_min`; a package that has them still
imports, and the two columns are ignored and not stored. No released version checked them.

**Schema 2.1 (2026-12-15, #208; OQ-53, OQ-54): zones for traffic and parking.** A package may
carry the layer `zones` of `layers.gpkg`: polygons in the package CRS, each with `zone_id` and
`zone_type`, one of `urban`, `peri_urban`, `rural`, whatever the source (OQ-54). With it,
`spatial_units`, `facilities` and `network_edges` carry `zone_type`, the type of the zone each
lies in; an edge that crosses a zone boundary is split there when the data are prepared, so each
part has one type (OQ-53). The import refuses a missing or unknown zone type, and a zone type
without the layer. Optional: a package without it keeps its meaning, and one value per traffic
and parking parameter applies to the whole study area. The parameter set may key
`traffic_factor` and `parking_min` by `zone_type` (ADR 0021).

**Schema 2.1 (2026-12-16, #194; R13a, OQ-51): origins of the spatial units.** A package may
carry the point layer `origins` of `layers.gpkg`: each origin with `origin_id`, `unit_id`,
`node_id` (a network node), `population_share` in (0, 1] and the usual metadata. With it, every
spatial unit has at least one origin and the shares of a unit sum to 1; the import refuses a
package that leaves out a unit, names a node outside the network or has shares off 1. Optional:
a package without it keeps one node per unit (`centroid_node_id`), with the same results. In
the urban zone origins are grid cells of building blocks (500 m by default), elsewhere one per
residential part (OQ-51 amendment); the preparation is recorded in the package's DP note.
An origin closed by the package's date (`valid_to`) stays in the layer, since features are never
dropped, and counts neither for the shares nor as an origin of its unit; a package whose origins
are all closed has one node per unit (2026-12-28). The hub's packages carry the layer when an
`origins` source is registered (DP-003 step 6a, DP-006 step 2a).

**Schema 2.1 (2026-12-04, #162): spatial unit type.** The optional manifest key
`spatial_unit_type` says what the spatial units are, for screens: `postal_code` (a Greek
postal code, ΤΚ, ταχυδρομικός κώδικας; #201), `local_community` (a Τοπική Κοινότητα, valid for
packages made before #201) or `spatial_unit` (the default, also when the key is absent). Any
other value is refused. The demo packages and the hub's packages say `postal_code` (2026-12-13,
#201; they said `local_community` before); OQ-37 may give large municipalities another unit.

**Schema 2.1 (2026-12-03, #62): capacity fields (OQ-42).** `tables/facility_services.csv` may
carry, per facility and service, `staff_hours_week`, `opening_hours` (the template's text form,
for example `Mo-Fr 08:00-16:00`, OQ-39), `declared_max_week`, and the source-ladder level of
each input: `places_source`, `staff_source` (persons and hours), `hours_source` and
`declared_source`, each one of `declared`, `facility_data`, `regulatory`, `expert`. A level
needs its value; opening hours must parse; hours and maxima are not negative. `throughput` keeps
its name and means services actually delivered in a typical week: a check, never capacity
(R18). A table without these columns imports as before. Hub packages carry them since #76, from
the import template (DP-004).

**Why:** opens in QGIS, keeps the projected CRS properly declared, simple to check by hand,
needs no new library to read or write.

## Decisions of the hub onboarding PR (v0.2)

**Accepted for v0.2, to be revisited** (the hub, ADR 0012; processing notes DP-003 to DP-006):

- **Schema 2.1**, written by the hub: schema 2.0 plus optional manifest keys. `coverage` holds
  every layer of the hub's coverage matrix (`boundaries`, `spatial_units`, `population`,
  `network`, `facilities`, `transit`, `susceptibility`; the five of 2.0 stay required),
  `coverage_layers` lists them, `provenance` lists the processing records behind the version
  (kind, date, `DP-NNN`, inputs with versions and SHA-256), `provenance_until_record` marks
  where the next version's changes start, and `buffer` gains `distance_m`. Installations read
  any 2.x, so 2.1 packages import with the existing import and preview unchanged. Facility
  tables may carry extra columns (`external_id`, `address`, `operating_hours`, public contact),
  and `operating_hours_pattern`: the weekly pattern parsed from `operating_hours` as JSON
  (`{"mo": [["08:00", "16:00"]], …, "su": []}`; `null` when the text is not in the template's
  format), read by installations into the core model (OQ-39: weekly pattern only).
- **Stable ids**: official codes of the registered sources (`municipality_code`, `unit_code`,
  `node_code`, `edge_code`); hub-assigned `HU-…`/`HE-…` (found again by the SHA-256 of the
  source geometry) for units and edges without code; facilities `HF-000001`… from a sequence
  that never goes back. A feature present from an earlier onboarding is reused, never
  duplicated.
- **Buffer**: default `whole_neighbouring_municipalities` (as the demo packages), configurable
  per hub (`SOLIDARITYNODE_HUB_BUFFER_RULE`) and per study area; alternative `distance`
  (`SOLIDARITYNODE_HUB_BUFFER_DISTANCE_M`). **OQ-28 stays open**: these are placeholders.
- **Content of a version**: core and buffer features valid at the publish date **plus every
  feature of the previous version** (with its `valid_to`), so a version never drops a feature
  and the import never refuses it.
- **Versioning**: `1.0.0` first; **minor** when the changes add, close or update features or
  change coverage; **patch** when every change comes from changesets marked as corrections;
  **major** only for a schema change of the format. Changelog: the earlier entries plus one
  generated entry (feature ids added, changed, closed; coverage changes; summaries of the
  processing records), with an optional line written by the publisher; in English (it is
  package data).
- **Propagation**: a study area is listed as *update available* when its next package would
  differ from its last one (per-feature fingerprint of geometry, metadata and properties, plus
  coverage). Publishing is always a deliberate action.
- **Immutability**: a published package row cannot be changed or deleted (database trigger);
  its directory and `.zip` stay in the hub storage. Every package is read back with the
  installation's validator before it is published.
- **Distribution**: download from the hub (screen or `make hub-export-package`) and manual
  import (`make import-package`, Admin screen). Signing is still needed before any automatic
  download (see Consequences).

## Consequences

- Every version is stored in full: fine for a municipality, revisit for large study areas.
- **Checksums detect corruption, not tampering**: whoever can change a file can also change
  the manifest. Packages must be **signed** (and signatures verified) before any automatic
  download from the hub is added (ADR 0014); until then packages are imported by hand from a
  trusted source.
- Large arrays in packages (Parquet) are not needed yet.

### Open for later (from UAT, no code now)

- **How real data corrections reach the hub.** Analysts never upload data: hypothetical changes
  are scenarios (`docs/concepts.md`), and real corrections or new facilities go to the hub and
  arrive in the next package version. In v0.2 the hub imports the files a municipality sends
  (template and validation of DP-004); every changeset records a `source` that can later say
  "submitted by municipality X". The submission flow itself (form, upload from an
  installation, evidence) is a separate issue (ADR 0014).
- **Choice of spatial unit for large municipalities.** For a municipality such as Athens, the
  7 municipal communities are too coarse to show differences in access within it. Which
  spatial unit to use (census tracts, building blocks, a grid) is a method choice for the
  Paper 1 spec (Spec 01), not a package format question; the package format already carries
  whatever unit the spec chooses. Tracked as OQ-37.
