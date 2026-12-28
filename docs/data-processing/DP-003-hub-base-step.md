# DP-003: Hub onboarding, base step (automated)

| Field | Value |
| --- | --- |
| Status | done (v0.2; to be revisited with real sources) |
| Author | SolidarityNode contributors |
| Date | 2026-11-26 (area of both legs, closing, facilities linked to a far node: 2026-12-26; origins: 2026-12-28) |
| Municipality / study area | any municipality onboarded in a hub, plus its buffer |
| Used in | every package published by a hub (`processing_notes`, `provenance` of the manifest) |
| QGIS version | not used: PostGIS in the hub database. A manual QGIS alternative may live in `data-processing/qgis/` |
| Reproducible file | `backend/src/solidaritynode_backend/services/hub/base.py` (job `hub_onboard_base`) |

## Purpose
Prepare the base layers (boundaries, spatial units, population, network) of one municipality and
its buffer from registered national raw sources, with stable ids, so facilities can be imported
and packages published. Each run writes a **processing record** (inputs with versions and
SHA-256, parameters, outputs, checks) that cites this note.

## Sources
The **latest registered source** of each type at the time the step is queued (see the hub
**Sources** screen); the record lists name, version, SHA-256, licence and attribution.

| Layer type | Format | Required columns |
| --- | --- | --- |
| `boundaries` | GeoPackage, polygon table | `municipality_code`, `name` |
| `spatial_units` | GeoPackage, polygon table | `unit_code`, `name`, `municipality_code` (optional `centroid_node_code`; optional `total_population`, all residents of the unit, step 4a) |
| `network` | GeoPackage, point table and line table | nodes: `node_code` (optional `kind`); edges: `edge_code`, `from_node`, `to_node`, `length_m`, `travel_time_walk_min`, `travel_time_car_min` (optional `closable`; optional direction, step 5a) |
| `population` | CSV (UTF-8, comma) | `unit_code`, `group_id`, `population` (optional `settlement_code`, `block_code`: the row is then for a settlement or building block of the unit, step 4) |
| `settlements` (optional, step 3a) | GeoPackage, polygon table, and optionally a second one of building blocks | settlements (residential areas): `settlement_code`, `name`; building blocks: `block_code` (optional `settlement_code`, needed where settlements number their blocks alike). A table with `block_code` is read as building blocks, never as settlements; a file with only such a table is refused |
| `origins` (optional, step 6a) | GeoPackage, point table | `origin_id`, `unit_id`, `node_id`, `population_share` (optional `name`): the columns of the package layer (ADR 0013) |
| `groups`, `services` | CSV | as the package tables of ADR 0013 |

The spatial unit is **data, not an assumption**: whatever polygons the registered source holds
(communities, census blocks, grid cells) become the units. The choice of unit for large
municipalities is an open item of the Paper 1 spec (ADR 0013).

## Coordinate reference system
Output in `SOLIDARITYNODE_HUB_CRS` (default EPSG:2100). A source in another EPSG CRS is
reprojected with PostGIS `ST_Transform` while it is read; the report lists it
(`hub.base.reprojected`).

## Steps
1. **Find the municipality** in the boundaries source (streamed row by row).
2. **Select the area**: the municipality and its buffer (`SOLIDARITYNODE_HUB_BUFFER_RULE`).
   `travel_time` (default; OQ-28 decision 1, Spec 01 R2) loads the **candidate area**: the
   municipalities and units within the straight-line distance a car covers in
   `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN` (default 45) at 130 km/h, the motorway limit
   (45 min: 97.5 km). No car route reaches farther within the limit. A buffer has two legs, each
   up to the limit: from the municipality to a facility, then from that facility to the units that
   compete for it. One candidate area holds one leg, and the hub holds both (#385):
      1. every facility the municipality reaches is within its own candidate area;
      2. a facility enters the hub only after the base step of the municipality it lies in
         (DP-004). That step loaded the candidate area around it, so every unit that reaches the
         facility within the limit is there too, however far it is from the first municipality.

   This holds for every study area whose limit is not above the setting with which these base
   steps ran (limitations below). The buffer itself (what interacts through the network) is
   selected when a package is published (DP-006). The alternatives: `whole_neighbouring_municipalities`
   keeps every municipality whose boundary intersects it; `distance` keeps the units within
   `SOLIDARITYNODE_HUB_BUFFER_DISTANCE_M` of it. Only rows whose bounding box meets the area are decoded
   (bounding-box prefilter on the GeoPackage blob header), so national files are never loaded
   whole.
3. **Spatial units** of the selected municipalities (or within the distance).
3a. **Units that a municipal boundary crosses** (OQ-58), when a `settlements` source is registered.
   A unit is crossed when more than 1 m² of it lies in a second municipality (less comes from the
   precision of the coordinates). Its settlements are the residential areas inside it, and they
   decide, not its area:
   1. **Residents per municipality.** A population row is given for a building block, a
      settlement or the whole unit. A block is found by its settlement and its code, inside
      the unit; if the source gives it no settlement, by its code alone. Its residents go to its
      municipality (the one with most of the block's area inside the unit). A settlement's residents go to its municipality or, if the boundary
      cuts it, are shared by its residential area on each side. Residents known only for the
      whole unit are shared by the residential area of all its settlements (the assumption of
      OQ-51, decision 5). People are shared whole: each side gets the whole part of its share and
      those left over go to the largest remainders, so the parts always sum to the source.
   2. **Residents in one municipality only** → the unit stays whole and belongs to that
      municipality, also when the source names another (`hub.base.unit_municipality`).
   3. **Residents in more than one** → one unit per municipality, cut at the boundary, with id
      `<unit_code>-<municipality_code>` and the name of the unit and the municipality ("ΤΚ 15125,
      τμήμα του δήμου Χ", or "…, part of …" when the municipality's name in the source is not in
      Greek letters). Land of the unit in a municipality where none of its residents live goes to
      the nearest part. A part's node is found by step 6, also when the source gives the unit one.
      Parts whose residents were shared by area get quality `estimated`.
   4. A side where the source counts no resident of any group makes no unit. If the population of
      the unit is missing, every municipality with some of its residential area counts as
      inhabited.

   A crossed unit with no settlement in the source stays whole in the municipality of its source
   (`hub.base.boundary_no_settlements`, warning). The rule is the same whichever of the
   municipalities is onboarded, so a neighbour finds the same ids. When the step splits a unit
   stored earlier, the old unit is closed, and its facilities move to the part that contains them
   (`hub.base.facilities_relinked`).

```mermaid
flowchart TD
    A["Unit crossed by a<br/>municipal boundary"] --> B{"Settlements<br/>in the source?"}
    B -- no --> W["Whole, municipality of the source<br/>(warning)"]
    B -- yes --> C["Residents per municipality:<br/>blocks, else settlements,<br/>cut ones by residential area"]
    C --> D{"Residents in how<br/>many municipalities?"}
    D -- one --> E["Whole, in that municipality"]
    D -- more --> F["One unit per municipality,<br/>cut at the boundary"]
```

4. **Population** rows of those units (CSV streamed). A unit's population is the sum of its rows.
   A group is given at one level: for the unit, or for its settlements, or for the blocks of a
   settlement.
4a. **All residents** (OQ-6; #309), when the units have the column `total_population`: the number of
   all residents of the unit, whom every group competes with for capacity. It is stored with the
   unit. The source gives it for the whole unit, so the parts of a split unit (step 3a) share it as
   residents known only for the whole unit: by the residential area of the parts, as whole people.
   Those parts get quality `estimated`. A share smaller than one of the part's groups (Spec 01 R5)
   is left out, with a warning. Without the column, or for a unit without a value, the step goes on
   with a warning and the packages lack the number (DP-006).
5. **Network**: nodes inside the selected units; edges whose two ends are kept (edges leaving
   the area are counted and left out).
5a. **Direction** (ADR 0024). An edge is drawn from `from_node` to `to_node`; the package gets
   the time per mode from → to (`travel_time_<mode>_min`) and to → from
   (`travel_time_<mode>_tf_min`, empty = not passable that way). Per mode, the first of these
   that the source has:
   1. a column `travel_time_<mode>_tf_min` (times per direction, the package's own form);
   2. a direction field for that mode, `oneway_<mode>` (for example `oneway_car`, `oneway_walk`;
      OSM `oneway:foot`, or a QGIS direction field per mode);
   3. for cars only, a general direction field: `oneway` (OSM), `dir_travel` (ArcGIS) or
      `direction` (INSPIRE). Pedestrians are not bound by it, as in OSM.

   | Meaning | Values (any case) |
   | --- | --- |
   | one-way, as drawn (from → to) | `yes`, `true`, `1`, `FT`, `F`, `inDirection`, `forward` |
   | one-way, against the drawing (to → from) | `-1`, `reverse`, `TF`, `T`, `inOppositeDirection`, `backward` |
   | both directions | `no`, `false`, `0`, `B`, `bothDirections`, `both`, empty |

   For a one-way edge the source time is the time of the direction that can be travelled. Any
   other value is reported (`hub.base.direction_unknown`, warning) and taken as both directions.
   A source without any of these columns gives the same time both ways, reported as
   `hub.base.no_direction` (info); one-way edges per mode are counted (`hub.base.one_way`).
   The rules for preparing such a field in QGIS, and for checking a package's network there,
   are in [Networks in QGIS](network-qgis.md).
5b. **Elevation, steps and slope** (#91; OQ-36, Spec 01 R13). A node's elevation is the source
   column `elevation_m` (metres; empty: unknown). An edge is a flight of steps when the source
   has a true `steps` column or the OpenStreetMap tag `highway=steps`. The slope of an edge is
   `100 × (elevation of to_node − elevation of from_node) / length_m`, in % from → to, empty
   unless both ends have an elevation; the package carries it as `slope_pct` and the steps as
   `steps` (ADR 0013). A slope measured along the edge from a DEM is #105.
   **Walking times of a source are for flat ground**: the platform adds the slope itself, uphill
   and downhill, once per edge and direction, and an edge without a slope counts as flat. A source
   whose walking times already contain the slope must be converted before it is registered. An edge
   with a slope and different walking times per direction is reported (`hub.base.slope_twice`,
   warning), because its slope may count twice. An edge with no time
   for a mode either way is not passable by that mode (a footpath, a flight of steps); an edge
   needs a time for at least one mode.
5c. **Corrections made in the hub** (#188, ADR 0014, ADR 0024). The direction and the minutes of an
   edge per mode, and whether a scenario may close it (`closable`), can be corrected in the hub
   without a new source: **Road network of this municipality** on the municipality page. The form
   makes a changeset of kind `edge`. An administrator approves it, as for facility edits (DP-004).
   Geometry, length and nodes change only with a new version of the network source
   ([Networks in QGIS](network-qgis.md)).
      1. *Checks of the form* (errors): an open direction needs minutes above 0; a closed one has
         none; at least one mode can use the edge.
      2. *Approval* writes the values to the edge and a processing record (kind
         `network_changeset`). It is refused if the edge changed after the preview or while a base
         step updates the network. The edge keeps the source's values next to the corrected ones. The two
         directions of a mode are one correction, also when only one of them was changed;
         `closable` is another.
      3. *Connectivity* (ADR 0024) is checked again in the background (record kind
         `network_check`), as in the checks below, on the hub's network of the municipalities that
         the municipality's latest base step covered.
      4. *The next base steps* put the corrected values back on the edge that the source gives,
         before the checks (`hub.base.corrections_kept`, info). Other values follow the source. When
         the source changes either direction of a corrected mode, or a corrected `closable`, the
         correction stays as it was approved, with a warning in every base step
         (`hub.base.correction_source_changed`). A corrected direction is never combined with a new
         value of the other direction, because the two together could close a road that is open in
         the source and in the correction. The warning ends when the edge is corrected again, or
         when a changeset with the same values is approved: it confirms the correction and changes
         no data. When the source comes to agree with a correction in both directions, the source's
         values are used from then on.
      5. *A correction is not kept*, with a warning, in three cases. (a) The source gives the edge
         other nodes or turns it round: a correction belongs to the edge as drawn
         (`hub.base.correction_dropped`). (b) With the source's new values no mode could use the
         corrected edge (`hub.base.correction_no_mode`). (c) The edge is no longer in the source
         and is closed (`hub.base.correction_closed`). An edge without an `edge_code` is known by
         its geometry (step 7), so one that is redrawn, even slightly, is closed and a new edge
         takes its place. Give edges a code to avoid this.
      6. The network keeps the licence of its source. The package names the changeset under
         `provenance`; a version with corrections only is a patch version (DP-006).
6. **Unit nodes**: `centroid_node_code` of the source if present; otherwise the network node
   nearest to `ST_PointOnSurface(unit)`. *Assumption*, reported as `hub.base.centroid_rule`.
6a. **Origins** (#194; OQ-51, Spec 01 R13a), when an `origins` source is registered. An origin is a
   place where residents of a spatial unit live: a network node with its share of the unit's
   residents. Origins are prepared outside the platform (OQ-51, decision 5). The step checks them
   and stores them as the source gives them: it computes no share and chooses no node.
      1. Rows are chosen by `unit_id`, the id of the spatial unit in the hub, and not by position.
         Rows of units outside the area are skipped.
      2. The shares of a unit must sum to 1 (to within 0.000001), and every node must be in the
         network source. Otherwise the step stops.
      3. A part of a unit split at a municipal boundary (step 3a) has an id of its own, and its
         origins name it (`90002-M-E`). Rows that name the whole unit are left out, with a warning
         that gives the ids of the parts, because their shares are of the whole unit.
      4. A unit without an origin, while others have some, is a warning here. A package needs
         origins for all its units or for none (DP-006 step 2a), and a base step does not know yet
         which units a package will hold.
      5. An origin that is no longer in the source, or whose unit was closed, is closed. A version
         of the source without rows closes them all, and the units start from their one node again.
7. **Ids**: official codes of the source (`municipality_code`, `unit_code`, `node_code`,
   `edge_code`). A unit or edge without a code gets a hub id (`HU-…`, `HE-…`) found again by the
   SHA-256 of its source geometry. A feature already present (earlier onboarding of a
   neighbour) is **reused**; changed data updates it; a feature that disappeared from the
   source within the selected municipalities is **closed** (`valid_to`), never deleted. The
   network is read around the units of the area only, so nodes and edges of the same
   municipalities beyond those units are left as they are (#385): the base step of another
   municipality loaded them, and closes them if they disappear.
7a. **Facilities linked to a far node** (#399). An import links a facility to the nearest open node
   of that day (DP-004). When nodes were opened, added or closed since then, another open node may
   be nearer. The step lists such facilities, of any municipality, inside the area it read, with
   the distance to each of the two nodes in a straight line. It does not change them: import the
   facility again.
8. **Checks** (below). Any error stops the step and nothing is stored (one transaction).
9. **Status**: the municipality goes from `not_started` to `base_ready`; buffer municipalities
   get an onboarding row (status `not_started`).

## Output
| Table | Content |
| --- | --- |
| `hub_features` | `municipalities`, `spatial_units` (with `population`, `total_population` where known, and `centroid_node_id`), `network_nodes`, `network_edges`, `origins` (with `unit_id`, `node_id`, `population_share`, `name`); `quality` from the source, `processing_note` `DP-003` |
| `hub_processing_records` | one record per run (kind `onboarding_base`); per approved correction of an edge, one of kind `network_changeset` and one of kind `network_check` |

## Checks
- [x] CRS of every source table is an EPSG code (error otherwise); reprojection reported
- [x] Geometry validity of municipalities, units, settlements and building blocks (`ST_IsValid`;
      error), before any unit is split
- [x] Duplicate unit codes (error); nodes without code (error); edges with missing or negative
      length or negative travel times, or no mode with a time in either direction (error)
- [x] Direction values not recognised (warning, taken as both directions); no direction
      information in the source (info); one-way edges per mode (info)
- [x] The core municipality has at least one unit (error)
- [x] Steps found (info, `hub.base.steps`, also when none: OpenStreetMap often lacks steps,
      so check where they matter); nodes without elevation (info, `hub.base.no_elevation`: their
      edges have no slope and count as flat); an elevation that is not a number (error)
- [x] Walking times for flat ground: edges with a slope and different walking times per direction,
      with their number and the first ten (warning, `hub.base.slope_twice`; #93)
- [x] Network connectivity per mode, respecting one-way edges (ADR 0024): number of strongly
      connected parts (info); units whose node is outside the largest part, with whether it
      reaches the main network but cannot come back (`hub.base.unit_no_return`), can be reached
      but has no way out (`hub.base.unit_no_exit`) or neither (`hub.base.unit_disconnected`)
      (warnings, not errors: data near the edge of an area has such cases). The package import
      preview repeats the check for units and facilities.
- [x] Corrections of edges (step 5c). Known answer by hand on the demo: E13 (N-A4 → N-A5) made
      one-way for cars as drawn leaves A4, C1 and C2, which lie behind it, with no way back by car;
      base steps with the same source, with changed values, with the edge turned round, redrawn
      without a code, one-way the other way, and closed to the only mode left. By hand: corrected
      to 10 min as drawn and closed the other way, with the source now closed as drawn and 10 min
      the other way, it stays 10 min as drawn
      (`backend/tests/hub/test_edges.py`)
- [x] Units split at a municipal boundary, with the residents of each part and how they were
      shared (`hub.base.unit_split`, `residents_by_settlement`, `residents_by_block`,
      `residents_by_area`, `residents_unit_by_area`; info); units a boundary crosses only over
      uninhabited land (`boundary_uninhabited`, info); no settlements source (`no_settlements`,
      info). Known answers by hand: `backend/tests/hub/test_split_units.py`, on the example of DP-005
- [x] Population rows of a crossed unit that name a settlement or block not found in it, a block
      that the source has more than once in it (`duplicate_code`), a block without its settlement,
      or a group given at two levels (errors)
- [x] All residents per unit: a value that is not a whole number, or smaller than one of the unit's
      groups (errors); no column (`hub.source.no_total_population`, also shown when the source is
      registered) or units without a value (`hub.base.total_population_missing`; warnings); the
      shares of a split unit (info). Known answers by hand: 460 people of 90003 on 400 m and 200 m
      give 307 and 153 (`backend/tests/hub/test_split_units.py`, `test_total_population.py`)
- [x] Population: unknown group, non-integer value, duplicate unit and group (errors); units
      missing a group (warning); total per municipality (info) and the stored total equals the
      source rows read for the same units (error if not)
- [x] Open facilities whose node is not their nearest open node any more (warning,
      `hub.base.facility_far_node`, with both distances). A node farther by at most 1 cm counts as
      equally near, since stored coordinates are rounded to the millimetre. Known answers by hand,
      on a facility imported while its road was closed: 25,097 m to its node, 2,200 m to the
      nearest (`backend/tests/hub/test_base_area.py`)
- [x] Origins (step 6a): a row without `origin_id` or point (`hub.base.origin_incomplete`), a share
      that is not a number above 0 and up to 1 (`origin_share_value`), shares that do not sum to 1
      (`origin_shares`), a repeated `origin_id` (`duplicate_code`), a node that is not in the network
      source (`origin_node_unknown`) (errors); units without an origin (`origins_missing`), a split
      unit named whole (`origin_unit_split`), a node outside the area of the step
      (`origin_node_outside`) (warnings); no origin in the whole area (`no_origins`, info). An origin
      on another node than its unit's has the connectivity check of the units, named
      `unit/origin` (`backend/tests/hub/test_origins.py`)
- [x] Rerun with the same sources changes nothing (test `test_rerun_is_idempotent_and_neighbours_reuse_ids`)
- [x] The `travel_time` rule loads the candidate area: on the demo, 45 min at 130 km/h covers M-A to M-D (test `test_base_step_loads_the_candidate_area`)
- [x] Both legs are in the package (#385), by hand on five units along a motorway: units 62.5 and
      75 car minutes from the municipality, beyond its own candidate area, compete for a facility
      that it reaches in 37.5; they are in its buffer whichever base step runs last, and no
      facility can be imported before the base step of its municipality
      (`backend/tests/hub/test_base_area.py`)
- [x] A base step closes a node or edge that is gone from the part of the source it read, and
      no other; the box read from a source in another CRS holds the whole area (same file)

## Assumptions and limitations
- The spatial units of a real municipality are postal codes (ΤΚ, #201). The census is not published per postal code, so the population source must already be aggregated to the postal-code polygons (from building blocks or settlements), with its own processing note and quality label.
- Sharing by residential area (step 3a) assumes the same density on both sides of the boundary; building blocks avoid it where they exist (OQ-58, limitation).
- All residents of a split unit are shared by area also where the groups are known per settlement or
  block, because the source gives the total for the whole unit only. The two can differ.
- Where the boundary and the settlements come from sources that do not fit exactly, a sliver of a settlement can fall on the other side. It makes a unit only if at least one resident is counted there; the report gives the share of each side, so check small ones.
- The residents are those of the groups in the population source: a side with residents but none in any group makes no unit.
- Unit nodes by nearest node (step 6) when the source gives none.
- An origins source is not derived from the population or the settlements, and the platform does
  not check that its shares agree with them.
- Transit, DEM and susceptibility sources can be registered but are not processed yet; the slope comes from the elevation of the nodes (#91), a DEM along the edges with #105.
- A changed source is detected only when the base step is run again for a municipality.
- Both legs of a buffer are in the hub only when the municipalities of its facilities, not only
  its core municipalities, ran their base step with the rule `travel_time` and a limit at least as
  large as the buffer's. After raising the setting, run the base step again for all of them. The
  hub's warning names those that still need it (#368, #399, DP-006).
- The candidate area of `travel_time` is wide (about 100 km for 45 min). The hub holds it; packages carry only what the network selection keeps (DP-006).

## Open issues
OQ-28 (edge-effect test, decision 3; neighbours without facility data, decision 4); the choice of spatial unit for large municipalities (Paper 1 spec).
