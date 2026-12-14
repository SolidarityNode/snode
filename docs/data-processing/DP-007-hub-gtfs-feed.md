# DP-007: Hub public transport feed (GTFS) into a package (automated)

| Field | Value |
| --- | --- |
| Status | done |
| Author | SolidarityNode contributors |
| Date | 2026-12-13 |
| Municipality / study area | any study area registered in a hub |
| Used in | every package published by a hub when a `transit` source is registered (#195); Paper 1 §5.6 (OQ-52) |
| QGIS version | not used |
| Reproducible file | `backend/src/solidaritynode_backend/services/hub/transit.py` (called by the job `hub_publish`, DP-006) |

## Purpose
Turn a public transport feed in GTFS into the timetable of a study area's package (ADR 0013,
schema 2.1), keeping departure times, both directions and the days each trip runs, which the
public transport access of OQ-52 needs (Spec 01 R11).

## Sources
| Source | Version / download date | Licence | File in `data/local/` |
| --- | --- | --- | --- |
| the latest registered `transit` source: a GTFS feed (`.zip`) | as registered (name, version, SHA-256 in the manifest's `sources`) | as registered; recorded per layer | the hub storage (`sources/`) |

Synthetic demo feed: `data/synthetic/demo/hub/sources/gtfs.zip` (DP-005). A real feed: #107.

## Coordinate reference system
GTFS stops are WGS 84 (`stop_lat`, `stop_lon`); PostGIS projects them to the hub CRS
(`ST_Transform`), the CRS of `layers.gpkg`.

## Steps
1. **Registration** (Sources screen or `sources.json`): the file must be a zip with
   `stops.txt`, `routes.txt`, `trips.txt`, `stop_times.txt` and `calendar.txt` and their
   required columns; `calendar_dates.txt` is optional. A feed whose `calendar.txt` has no rows
   is refused: dates only give no typical week, and OQ-52 averages over a typical week.
2. **Stops** (at publish, DP-006): every stop a trip calls at is projected; a stop outside the
   spatial units of the package (core and buffer municipalities) is left out and listed.
3. **Link to the walking network**: the nearest node of the package on at least one walkable
   edge. `walk_min` is the straight distance at 12 min per km (5 km/h, about the flat-ground
   speed of [Tobler 1993](../specs/references.md#tobler1993)), rounded to 0.1 min. A stop
   farther than `SOLIDARITYNODE_HUB_TRANSIT_MAX_LINK_M` (default 400 m, a placeholder) is
   left out and reported as a warning: the road to it is likely missing from the network data.
4. **Trips**: a trip keeps its calls at the kept stops, with their times and `stop_sequence`;
   a trip with fewer than two kept calls is left out. A trip whose service is not in
   `calendar.txt` (it runs only on the dates of `calendar_dates.txt`) is left out and reported.
5. **Tables**: `transit/routes.txt`, `trips.txt`, `stop_times.txt`, `calendar.txt` with the
   routes, services and calls in use; `transit/calendar_dates.txt` with the exceptions of the
   kept services, copied as they are (the model does not read them yet).
6. **Earlier stops**: a stop of the previous package version that is no longer kept stays in
   the package, closed (`valid_to` = publish date), as packages never drop features.
7. **Coverage**: `transit` of a municipality with at least one kept stop takes the quality and
   version of the feed; other municipalities stay `missing`. A new feed version marks the study
   area for update (minor version, changelog line "public transport: <name> <version>").
8. **Report**: the publish record keeps the counts (stops in the feed, kept, outside, too far,
   closed; lines; trips kept, in the feed, dates only) and the checks shown under **Build
   report** on the Study areas screen.

## Output
| File in the package | Layers / tables | Feature count | Key fields |
| --- | --- | --- | --- |
| `layers.gpkg` | `transit_stops` (point) | kept stops plus closed earlier ones | `stop_id`, `node_id`, `walk_min` |
| `transit/*.txt` | GTFS subset (ADR 0013) | as the feed, cut to the study area | `route_id`, `trip_id`, `stop_id`, `service_id` |

Synthetic feed for study area A (core M-A, buffer M-B and M-C): 11 stops in the feed, 9 kept
(ST-D1 outside, ST-IND 700 m from the network), 3 lines, 70 trips kept of 71 (the Christmas Eve
bus runs on one date only).

## Checks
- [x] Departure times, both directions and service days survive the conversion; the
      round trips of the package equal the hand-checked ones of DP-001 (backend tests
      `tests/hub/test_transit.py`)
- [x] Stops outside and too far are left out and reported; a stop the next feed lacks stays,
      closed; without a feed the package has no public transport
- [x] A feed without a file, a column or a weekly calendar is refused on registration
- [x] The package imports into an installation (DP-006 step 4)

## Assumptions and limitations
- One straight link per stop to its nearest walking node. OQ-59 (decided 2026-12-14) places
  each stop on the nearest walking edge instead and lets a trip use every stop within a walking
  limit; the link changes with #94.
- `stop_times` without times (GTFS allows interpolated times) are refused by the package check;
  a feed needs a time at every call.
- Stations (`location_type` 1) and stops no trip calls at are not used.

## Open issues
- How far a person may walk to a stop, and changes between trips: the model (#94).
- Real feed and its licence: #107.
