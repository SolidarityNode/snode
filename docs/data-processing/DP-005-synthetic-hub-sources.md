# DP-005: Synthetic national sources and facility files for the hub

| Field | Value |
| --- | --- |
| Status | done |
| Author | SolidarityNode contributors |
| Date | 2026-11-26 |
| Municipality / study area | four fictional municipalities M-A, M-B, M-C, M-D |
| Used in | hub tests (`backend/tests/hub/`), `make uat-hub`, `make test-e2e`, UAT 02; no paper |
| QGIS version | not used (built by script); the GeoPackages open in QGIS 3.x |
| Reproducible file | `scripts/generate_hub_sources.py` (deterministic, standard library only) |

## Purpose
Raw sources as a national provider would deliver them, but covering **four** municipalities, so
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
2. Five edges are added, numbered from E21 so that they never collide with the edges of DP-001:
   E21 (A4–C1), E22 (C1–C2), E23 (B1–D1), E24 (D1–D2), E25 (B2–D2). The node of the hamlet of
   A5 (`N-A5-H`, DP-001) is in the network. Every node has `elevation_m` (DP-001's, and invented
   for C1, C2, D1, D2); every edge has an OpenStreetMap-style `highway` tag, `steps` on E14 (the
   flight of steps of DP-001, with no car time; `oneway_car` `no`), `residential` elsewhere
   (#91).
   Direction (ADR 0024) as in DP-001, in the two forms a source may use (DP-003 step 5a):
   walking as times per direction (`travel_time_walk_tf_min`; E04 9 min F4 → B1, 6 back) and
   cars as an OSM-style field `oneway_car` (`-1` on E11: only B2 → B1; `no` elsewhere).
   Facility access nodes N-F1 … N-F4 stay in the network.
3. Population of C1, C2, D1, D2 is invented.
3a. **Public transport** (#195): `sources/gtfs.zip`, a regional GTFS feed: the two lines of
   DP-001 (town bus, village bus) and a regional **line 3** on weekdays, A3 – community centre F4
   – industrial area of B1 – D1 (two trips each way; riding minutes along the roads, 4 + 3 + 6).
   The industrial area (`ST-IND`) lies 700 m from the nearest node, on a road the network
   source lacks; D1 lies in M-D. Exceptions by date (`calendar_dates.txt`): no weekday service
   on 25 December, and a Christmas Eve bus on line 1 (service `XMAS`) on 24 December only. The
   zip has fixed file dates and no compression, so its bytes are stable.
4. `sources/sources.json` holds the registration metadata (version `2026-11`, `DP-005`,
   quality `open_data`, `synthetic: true`).
5. `imports/`: `facilities-M-A.csv` (F1–F3 of DP-001, verified), `facilities-M-B.csv` (F4),
   `facilities-M-A-errors.csv` (row 2 without name, row 3 unknown service `S-XX`, row 4 unit
   `visit` for an appointment service and unknown source level `survey`, row 5 point inside M-B), `facilities-M-A-personal.csv`
   (columns `contact_person`, `mobile`, and a mobile number in `public_phone` of row 2),
   `facilities-M-A-update.csv` (HF-000002 throughput 100 → 90, new day centre 5).
   The capacity fields (staff hours per week, declared maximum, source levels; OQ-42, #76) are
   those of DP-001. Every facility is open Mon-Fri 08:00-16:00; only F4 / S-SD has hours of its
   own (Mo-Fr 08:00-14:00). Day centre 5, which DP-001 does not have, has 35 staff hours and the
   level `expert` for every value. All are placeholders.

## Output
`data/synthetic/demo/hub/sources/` (3 GeoPackages, 3 CSV, a GTFS zip, `sources.json`) and
`data/synthetic/demo/hub/imports/` (5 CSV).

## Checks
- [x] Running the script twice gives identical files (GeoPackages written with
      `reproducible=True`)
- [x] Onboarding A selects A, B, C; onboarding B selects A, B, D (tests)

## Assumptions and limitations
Everything is invented; no value is a research parameter.
