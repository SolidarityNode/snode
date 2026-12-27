# DP-002: Synthetic demo data packages 1.0.0 and 1.1.0

| Field | Value |
| --- | --- |
| Status | done |
| Author | SolidarityNode contributors |
| Date | 2026-11-24 (schema 2.0: 2026-11-25; public transport: 2026-12-13; 1.1.0 parameter: 2026-12-14; zones: 2026-12-15; OQ-45 rows and origins: 2026-12-16; opening hours: 2026-12-25; stops by position: 2026-12-26) |
| Municipality / study area | fictional study area A: municipality M-A (core) plus M-B (buffer) |
| Used in | data package `demo-study-area-a` 1.0.0 and 1.1.0 (`data/synthetic/packages/`); tests and UAT only, no paper |
| QGIS version | not used (built by script); `layers.gpkg` opens in QGIS 3.x |
| Reproducible file | `scripts/build_demo_packages.py` |

## Purpose
Two versions of one data package in package schema 2.0 (ADR 0013), so tests and UAT can
exercise package import, the preview of changes, coverage, edge-effect warnings, revalidation of
scenarios and reruns on a new data version. Not used in any paper. Every value is a placeholder;
quality labels and coverage statuses are invented.

## Sources
| Source | Version / download date | Licence | File in `data/local/` |
| --- | --- | --- | --- |
| Synthetic demo dataset (DP-001) | generator constants and `hand_check_travel_times.csv` as committed | AGPL-3.0-or-later (repository) | none (output is committed under `data/synthetic/packages/`) |

## Coordinate reference system
EPSG:2100 (GGRS87 / Greek Grid), unchanged from DP-001. Every table of `layers.gpkg` declares
SRS 2100 (EPSG) and the manifest states `"crs": "EPSG:2100"`. The platform reprojects to
EPSG:4326 only for display. (Schema 1.0 wrote GeoJSON with EPSG:2100 coordinates and the
obsolete `crs` member, which RFC 7946 does not allow; schema 2.0 replaced it.)

## Steps

1. **Read the DP-001 constants** (municipalities, units, groups, population per group and in total, services,
   facilities, capacity inputs, edges) from `scripts/generate_demo_data.py`.
2. **Add per-feature metadata** to every municipality, unit, facility, network node and edge:
   `municipality_id`, `role` (`core` | `buffer`), `quality` (`open_data` | `estimated` |
   `verified_by_municipality`), `valid_from` (2026-01-01), `valid_to`, `processing_note`
   (`DP-002`). Invented labels: units of M-A `open_data`, units of M-B `estimated`, facilities
   `verified_by_municipality`, network `open_data`.
3. **Opening hours** (find a service, #239): each facility gets `operating_hours` in the
   documented format of OQ-39 and the same hours as a weekly pattern in
   `operating_hours_pattern`. They are the union of the hours of its services in DP-001
   (`facility_hours`, #278), so no service is open while its facility is closed: F1
   `Mo-Fr 08:00-20:00; Sa 09:00-13:00`, F2 `Mo-Fr 08:00-18:00`, F3 `Mo-Fr 14:00-21:00`, F4
   `Mo-Fr 08:00-18:00; Sa 08:00-16:00`. F1 closes before F3, so in the evening the suggested
   facility from A3 is F3. The backend tests `test_demo_hours_text_and_pattern_agree` and
   `test_demo_services_are_open_only_while_their_facility_is` check that the pattern equals the
   text and covers the hours of every service.
4. **Assign facilities and nodes to spatial units** by point-in-square on the synthetic grid
   (F1 → A2, F2 → A6, F3 → A1, F4 → B1); network edges take the municipality of their start node.
5. **Edges**: one feature per stable `edge_id` with `travel_time_walk_min` and
   `travel_time_car_min` (12 and 2 minutes per km, DP-001) and a straight `LineString` between
   its nodes for display; `length_m` stays authoritative (E13 is a winding road).
6. **Version 1.0.0**: facilities F1, F2, F3; F4 (in M-B) left out. Coverage M-A: boundaries,
   population, network `open_data`, facilities `verified_by_municipality`, transit `open_data` (#64); M-B: boundaries
   and network `open_data`, population `estimated`, facilities and transit `missing`.
7. **Version 1.1.0**: add F4 (`verified_by_municipality`); F2 / S-SD throughput 100 → 90
   (correction); F3 `valid_to = 2026-12-01` (closed, kept). Coverage: facilities
   `verified_by_municipality` for both
   municipalities, layer version `1.1.0`. In `parameters/values.csv` the walking `T₀` of older
   people is revised from PERT 15, 20, 30 to 15, 22, 30 minutes (placeholder), so that a local
   override of that row is reported after the update (#120, ADR 0021); every other parameter
   row is the same as in 1.0.0. Both versions carry the two rows of OQ-45 (#234):
   `expert_widening` (fixed 2.4) and `width_expert` (fixed 0.5), so the demo's expert ranges
   (productivity, general availability) are widened at the draw.
8. **Hand-check table**: copy `data/synthetic/demo/hand_check_travel_times.csv`, keep only rows
   whose facility is open in the version, and replace `scenario_id` by the set of closed edges
   (`""` for the baseline, `E02` for `C-DEMO-REF`); keep `direction` (`to_facility`,
   `from_facility`; ADR 0024). The times are not recomputed; on foot they include the slope of the
   direction walked (OQ-36, DP-001), so an import that applies the slope reproduces them.
9. **Public transport** (#64; OQ-52): the stops of DP-001 become the layer `transit_stops`
   (point in EPSG:2100, `stop_id`, `name`, metadata as above, quality `open_data`), with no link
   to a node: the model computes the walk from the position (OQ-59, #292, #94); `routes.txt`, `trips.txt`, `stop_times.txt` and `calendar.txt` of the DP-001
   GTFS subset are copied to `transit/` with their GTFS names and columns; the hand-checked
   round trips are copied to `checks/hand_check_transit.csv`. Both versions carry them (all
   stops lie in M-A).
10. **Zones for traffic and parking** (#208; OQ-53, OQ-54): the zones of DP-001 become the
   layer `zones` (polygon, `zone_id`, `zone_type` urban, peri_urban or rural, metadata as above,
   quality `open_data`); `spatial_units`, `facilities` and `network_edges` gain `zone_type`, the
   type of the zone each lies in. The edges split at a zone boundary in DP-001 come with their
   parts (`E03a`, `E03b`, …) and the nodes between them (`kind` `zone_boundary`); each part takes
   the municipality of its first node, so `E03b` and `E06b` belong to M-B. The traffic and
   parking rows of the parameter set come with the column `zone_type`. Both versions carry them.
10a. **Origins** (#194; R13a, OQ-51): the settlements of DP-001 become the point layer `origins`
   (`origin_id`, `unit_id`, `name`, `node_id`, `population_share`, metadata as above, quality
   `estimated`): one origin per unit with share 1, and A5 with its central village (0.8, `N-A5`)
   and its hamlet (0.2, `N-A5-H`). Both versions carry it. The known answers with these origins and
   with one point per unit are `core/tests/fixtures/paper1_known_answers*.csv`
   (`scripts/paper1_known_answers.py`).
11. **Write** `layers.gpkg` with the shared standard-library GeoPackage writer
   (`backend/src/solidaritynode_backend/gpkg.py`; one table per layer, typed columns, BOOLEAN
   as 0/1, the SQLite version field of the header fixed so the bytes do not depend on the SQLite
   version), the CSV files (UTF-8, comma, dot decimals, header row), then `manifest.json`
   (schema 2.1: schema 2.0 plus the optional `tables/total_population.csv` and the `parameters/`
   layer of ADR 0021, whose `source` is the manifest's one source, and the optional OQ-42
   columns of `tables/facility_services.csv`, and `spatial_unit_type: postal_code` (the units are shown as postal codes, ΤΚ; #162, #201); with a licence and attribution per layer) with the SHA-256 checksum and size of
   every file.

```bash
python3 scripts/build_demo_packages.py
```

## Output
| File | Layers / tables | Feature count (1.0.0 / 1.1.0) | Key fields |
| --- | --- | --- | --- |
| `layers.gpkg` table `municipalities` | municipalities | 2 / 2 | `municipality_id`, `role` |
| `layers.gpkg` table `spatial_units` | spatial units | 8 / 8 | `unit_id`, `municipality_id`, `role`, `quality` |
| `layers.gpkg` table `facilities` | facilities | 3 / 4 (1 closed) | `facility_id`, `node_id`, `unit_id`, `valid_to` |
| `layers.gpkg` table `network_nodes` | network nodes, with `elevation_m` (schema 2.1, #63); kind `settlement` for the hamlet of A5 (#193), `zone_boundary` where an edge was split (#208) | 17 / 17 | `node_id`, `unit_id` |
| `layers.gpkg` table `network_edges` | network edges; times from → to (`travel_time_<mode>_min`; on foot for flat ground, OQ-36) and to → from (`travel_time_<mode>_tf_min`, empty = not passable; ADR 0024, schema 2.1); `steps` (E14, a flight of steps with no car times; E10 drawn with a bend as a winding road; schema 2.1, #63); `slope_pct`, the slope in % from → to from the elevation of the two ends (schema 2.1, #91); `zone_type` (#208) | 19 / 19 | `edge_id`, `from_node_id`, `to_node_id`, `closable` |
| `tables/groups.csv`, `services.csv`, `population.csv` | attributes | 3, 2, 24 | |
| `tables/total_population.csv` | all residents per unit (OQ-6) | 8 / 8 | `unit_id` |
| `parameters/values.csv`, `parameters/services.csv` | parameter set, copied from DP-001 (placeholders) | 46, 2 / 46, 2 | `parameter` + key columns, `service_id` |
| `tables/facility_services.csv` | capacity inputs, with the OQ-42 fields of DP-001 | 4 / 6 | `facility_id`, `service_id` |
| `layers.gpkg` table `transit_stops` | public transport stops, by position (schema 2.1, #64, #292) | 8 / 8 | `stop_id` |
| `layers.gpkg` table `zones` | zones for traffic and parking, one type each (schema 2.1, #208); `spatial_units` and `facilities` carry `zone_type` too | 3 / 3 | `zone_id`, `zone_type` |
| `transit/routes.txt`, `trips.txt`, `stop_times.txt`, `calendar.txt` | public transport timetable, GTFS subset (schema 2.1, #64) | 2, 66, 206, 3 / same | `route_id`, `trip_id`, `stop_id`, `service_id` |
| `checks/hand_check_transit.csv` | hand-checked round trips by public transport (DP-001) | 222 / 222 | `unit_id`, `facility_id`, `day`, `examined_time` |
| `checks/hand_check_travel_times.csv` | expected times, both directions; with `closed_edges` `E14` on foot, the times avoiding the steps (#63) | 240 / 240 | `closed_edges`, `mode`, `direction`, `unit_id`, `facility_id` |

## Checks
- [x] CRS is EPSG:2100 in every GeoPackage table and in the manifest (a layer in another CRS is
  refused, backend test `test_layer_in_another_crs_is_refused`)
- [x] Feature counts as in the table above (backend test `test_packages.py`)
- [x] Building twice gives byte-identical output, also with different SQLite versions (checked
  with 3.46 and 3.53; backend test `test_demo_packages_are_current`)
- [x] Checksums verified on import (`make import-package`)
- [x] Total population at least each group of its unit; a package where a group is larger is
  refused on import (Spec 01 R5; backend test `test_group_larger_than_all_residents_is_refused`)
- [x] Timetable: every reference resolves, stop times never go back along a trip, the calendar
  has 0 or 1 per weekday; a broken timetable is refused with its file and line (backend test
  `test_transit.py`)
- [x] Zones: with a `zones` layer every zone, spatial unit, facility and network edge has a zone
  type of urban, peri_urban or rural; a package without one still imports, and its features carry
  no zone type (backend test `test_package_zones.py`)
- [x] Spot checks: the platform's diagnostic model reproduces every hand-check time (core test
  `test_diagnostic.py`)

## Assumptions and limitations
- The manifest declares the buffer rule `travel_time` with `time_limit_min` 45, the upper value
  of the demo's car `T₀` (OQ-28 decision 1); within it, B1, B2 and F4 interact with M-A, so the
  buffer is the whole of M-B. No feature changes.
- Straight edge geometries are for display only.

## Open issues
- OQ-28: the edge-effect test (decision 3) and neighbours without facility data (decision 4).
