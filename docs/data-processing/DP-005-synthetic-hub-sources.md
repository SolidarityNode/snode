# DP-005: Synthetic national sources and facility files for the hub

| Field | Value |
| --- | --- |
| Status | done |
| Author | SolidarityNode contributors |
| Date | 2026-11-26 |
| Municipality / study area | six fictional municipalities M-A to M-F |
| Used in | hub tests (`backend/tests/hub/`), `make uat-hub`, `make test-e2e`, UAT 02; no paper |
| QGIS version | not used (built by script); the GeoPackages open in QGIS 3.x |
| Reproducible file | `scripts/generate_hub_sources.py` (deterministic, standard library only) |

## Purpose
Raw sources as a national provider would deliver them, but covering **six** municipalities, so
that onboarding only some of them, reusing ids across onboardings and propagating updates can be
tested; plus facility files for the import screen.

## Sources
| Source | Version | Licence | File |
| --- | --- | --- | --- |
| Synthetic demo dataset (DP-001) | constants of `generate_demo_data.py` | AGPL-3.0-or-later | `data/synthetic/demo/hub/` (committed) |

## Coordinate reference system
EPSG:2100, as DP-001 (fictional grid in open sea).

## Steps
1. Municipalities A (0–6 × 0–4 km) and B (6–8 × 0–4 km) with their units, population, groups,
   services, facilities and network are those of DP-001. **C** (0–3 × 4–6 km, units C1, C2)
   touches A4 and A5 only; **D** (8–10 × 0–4 km, units D1, D2) touches B only.
1a. **Postal codes across a municipal boundary** (OQ-58, #274). **E** (160–164 × 0–8 km) and **F**
   (164–168 × 0–8 km) lie 160 km east of A, outside the candidate area of the others, and share the
   boundary x = 164 km. Their units are five postal codes (no Greek code starts with 9; the
   source names the municipality of the post office):

   | Postal code | Box (km) | Settlements | Case | Units | G-OLD, G-MOB, G-LOW |
   | --- | --- | --- | --- | --- | --- |
   | 90001 | 160–165.5 × 6–8 | OIK-1 in E | boundary over fields only | `90001` (E) | 240, 60, 150 |
   | 90002 | 160–168 × 4–6 | OIK-2 in E, OIK-3 in F | a village on each side | `90002-M-E` | 130, 35, 80 |
   | | | | | `90002-M-F` | 90, 25, 60 |
   | 90003 | 160–168 × 2–4 | OIK-4, cut (400 m, 200 m), six building blocks | by building block | `90003-M-E` | 42, 12, 24 |
   | | | | | `90003-M-F` | 58, 17, 36 |
   | 90004 | 165.5–168 × 6–8 | OIK-5 in F | not crossed | `90004` (F) | 70, 18, 45 |
   | 90005 | 160–168 × 0–2 | OIK-6, cut (300 m, 200 m), no blocks | by area, 60 % and 40 % | `90005-M-E` | 61, 17, 33 |
   | | | | | `90005-M-F` | 40, 11, 22 |

   `settlements.gpkg` holds the six settlements and the six blocks of OIK-4 (180 × 80 m, streets of
   20 m, the boundary along a street). `population.csv` has columns `settlement_code` and
   `block_code`, empty for A–D. By area, 90003-M-F would have 33 older people of the 100; its blocks
   are denser and give 58. In 90005, 101 older people make 60.6 and 40.4, so 61 and 40. Eight
   nodes, one per village and one on each side of a cut settlement, and edges E26–E33 join them.
1b. **All residents** (OQ-6; #309): `spatial_units.gpkg` has the column `total_population`. A1 to B2
   have the totals of DP-001; the others are invented, each at least every group of its unit: C1
   690, C2 540, D1 920, D2 830, 90001 1110, 90002 1015, 90003 460, 90004 320, 90005 465. The
   parts of the split postal codes share them by residential area (DP-003 step 4a): 90002 580 and
   435 (400 m and 300 m), 90003 307 and 153 (400 m and 200 m), 90005 279 and 186 (300 m and
   200 m).
2. Five edges are added, numbered from E21 so that they never collide with the edges of DP-001:
   E21 (A4–C1), E22 (C1–C2), E23 (B1–D1), E24 (D1–D2), E25 (B2–D2). The node of the hamlet of
   A5 (`N-A5-H`, DP-001) is in the network. Every node has `elevation_m` (DP-001's, and invented
   for C1, C2, D1, D2); every edge has an OpenStreetMap-style `highway` tag, `steps` on E14 (the
   flight of steps of DP-001, with no car time; `oneway_car` `no`), `residential` elsewhere
   (#91).
   Direction (ADR 0024) as in DP-001, in the two forms a source may use (DP-003 step 5a):
   walking as times per direction (`travel_time_walk_tf_min`; for flat ground, so the same both
   ways: the slope comes from the elevations, OQ-36, #93) and
   cars as an OSM-style field `oneway_car` (`-1` on E11: only B2 → B1; `no` elsewhere).
   Facility access nodes N-F1 … N-F4 stay in the network.
   DP-001 splits E03, E06, E08 and E09 at zone boundaries (#208); a national source has no zones,
   so the script joins their parts again.
3. Population of C1, C2, D1, D2 and of the postal codes of E and F is invented.
3a. **Public transport** (#195): `sources/gtfs.zip`, a regional GTFS feed: the two lines of
   DP-001 (town bus, village bus) and a regional **line 3** on weekdays, A3 – community centre F4
   – industrial area of B1 – D1 (two trips each way; riding minutes along the roads, 4 + 3 + 6).
   The industrial area (`ST-IND`) lies 700 m from the nearest walking edge, on a road the network
   source lacks; D1 lies in M-D. Exceptions by date (`calendar_dates.txt`): no weekday service
   on 25 December, and a Christmas Eve bus on line 1 (service `XMAS`) on 24 December only. The
   zip has fixed file dates and no compression, so its bytes are stable.
3b. **Origins** (OQ-51, #194): `origins/origins.gpkg`, one point per place where residents live, in
   the columns of the package layer. A1 to B2 have the origins of DP-001 (A5: the village `A5-1` with
   0.8 and the hamlet `A5-2` with 0.2 of the residents); every other spatial unit has one origin on
   its node with share 1, also each part of a split postal code, by the id of the part
   (`90003-M-F`). `origins/origins-incomplete.gpkg` is the same without `B2`, to show how a package
   with origins for some units only is refused. Both are registered by hand (UAT 02) and are not in
   `sources.json`: origins are optional.
4. `sources/sources.json` holds the registration metadata (version `2026-12`; `2026-11` for
   the groups, services and timetable, unchanged since; `DP-005`,
   quality `open_data`, `synthetic: true`).
5. `imports/`: `facilities-M-A.csv` (F1–F3 of DP-001, verified), `facilities-M-B.csv` (F4),
   `facilities-M-E.csv` (a service desk in settlement OIK-4, reached from F by car),
   `facilities-M-A-errors.csv` (row 2 without name, row 3 unknown service `S-XX`, row 4 unit
   `visit` for an appointment service and unknown source level `survey`, row 5 point inside M-B), `facilities-M-A-personal.csv`
   (columns `contact_person`, `mobile`, and a mobile number in `public_phone` of row 2),
   `facilities-M-A-update.csv` (HF-000002 throughput 100 → 90, new day centre 5).
   The capacity fields (staff hours per week, declared maximum, source levels; OQ-42, #76) are
   those of DP-001. Every facility is open Mon-Fri 08:00-16:00; only F4 / S-SD has hours of its
   own (Mo-Fr 08:00-14:00). Day centre 5, which DP-001 does not have, has 35 staff hours and the
   level `expert` for every value. All are placeholders.

## Output
`data/synthetic/demo/hub/sources/` (4 GeoPackages, 3 CSV, a GTFS zip, `sources.json`),
`data/synthetic/demo/hub/origins/` (2 GeoPackages) and
`data/synthetic/demo/hub/imports/` (6 CSV).

## Checks
- [x] Running the script twice gives identical files (GeoPackages written with
      `reproducible=True`)
- [x] The committed sources are those the script writes, byte for byte
      (`test_the_committed_sources_are_those_the_script_writes`,
      `test_the_committed_origins_are_those_the_script_writes`)
- [x] Onboarding E or F gives the units and residents of step 1a, computed by hand
      (`backend/tests/hub/test_split_units.py`)
- [x] The totals of M-A and M-B in a hub package are those of DP-001
      (`backend/tests/hub/test_total_population.py`)
- [x] Onboarding A selects A, B, C; onboarding B selects A, B, D (tests)

## Assumptions and limitations
Everything is invented; no value is a research parameter.
