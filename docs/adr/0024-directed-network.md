# 0024. Directed network: direction and travel time per direction

- Status: Accepted (2026-12-06)
- Date: 2026-12-06
- Deciders: maintainer
- Related: ADR 0013 (data packages), ADR 0016 (scenarios), DP-003 (hub base step), OQ-5, OQ-36, Spec 01 §4.3 (R13); issues #165 to #169

## Context

Today a network edge has `from_node_id`, `to_node_id` and one travel time per mode
(`travel_time_walk_min`, `travel_time_car_min`), valid in both directions. The core model builds
an undirected graph. Real networks have one-way streets, and a travel time can differ by
direction (uphill and downhill on foot, OQ-36). Services where the staff travels measure time
from the facility to the unit, others from the unit to the facility (OQ-5, Spec 01 §4.3); on an
undirected graph the two were the same.

Established conventions:

- **ArcGIS Network Analyst** keeps one cost field per direction of an edge (for example
  `FT_Minutes` from-to and `TF_Minutes` to-from) and a one-way field
  ([Esri](../specs/references.md#esrinetwork)).
- **pgRouting** has `cost` (source to target) and `reverse_cost` (target to source); a negative
  value means the direction is not in the graph ([pgRouting](../specs/references.md#pgrouting)).
- **INSPIRE Transport Networks** gives a link a direction from the code list
  `LinkDirectionValue`: `bothDirections`, `inDirection`, `inOppositeDirection`, relative to the
  link's digitising order ([Commission Regulation (EU) No 102/2011](../specs/references.md#eu2011);
  [Technical Guidelines](../specs/references.md#inspiretn)). It is the EU standard that public
  road data in INSPIRE form (for example from a national mapping agency or a region) follows.
- **OpenStreetMap** marks one-way ways with `oneway=yes`, `-1` or `no`, also per mode
  ([OSM wiki](../specs/references.md#osmoneway)).

## Options

1. **A second travel time per mode for the opposite direction**: one row per street, ids and
   scenarios unchanged, room for a different time per direction; two columns per mode.
2. **A one-way flag and one time**: simplest; no room for a time per direction, so OQ-36 would
   need another format change.
3. **Two directed rows per street, each with its own id**: as graph libraries store it; twice the
   rows, and ids of closed edges in existing scenarios change.

## Decision

**Option 1, with the names of the conventions above.**

1. **Travel times.** `travel_time_<mode>_min` is the time from `from_node_id` to `to_node_id`
   (ArcGIS "FT"); a new optional column `travel_time_<mode>_tf_min` is the time from
   `to_node_id` to `from_node_id` (ArcGIS "TF"; pgRouting `reverse_cost`). An **empty** value
   means the edge cannot be travelled in that direction by that mode (no negative numbers: they
   are easy to mistake for a data error; an export to ArcGIS or pgRouting writes them as negative).
   A missing `_tf_` column means the same time in both directions, so every package made so far
   keeps its meaning.
2. **Which direction a service uses.** Services where the client travels use unit to facility;
   services where the staff travels (OQ-5) use facility to unit.
3. **Closures in scenarios.** `closed_edges` keeps its form (edge ids and modes, ADR 0016) and
   gains an optional `directions` map from edge id to `inDirection` or `inOppositeDirection`
   (INSPIRE values, relative to `from_node_id` → `to_node_id`); an edge not in the map is closed
   in `bothDirections`. Existing scenarios close both directions, as before.
4. **Connectivity.** The hub base step and the package checks find strongly connected components
   per mode and **warn** about spatial units and facilities that can reach the network but not
   come back, or the reverse, naming them. It is a warning, not an error: real data near the edge
   of a study area has such cases.
5. **Package schema.** The new column is optional in **schema 2.1** (not yet released, like the
   other optional additions of v0.2, ADR 0013); installations read packages with or without it.
6. **Sources.** The base step maps OSM `oneway` (per mode), ArcGIS `FT`/`TF` fields and INSPIRE
   road links (`direction`, `LinkDirectionValue`) onto the two columns; the rules go into DP-003.
   OpenStreetMap stays the default source: no open, street-level road network in INSPIRE form
   for Greece was found on 2026-12-06 (EuroRegionalMap is open but at 1:250 000, too coarse for
   local access). An INSPIRE network is read when a source provides one.

Out of scope: public transport (GTFS is directed by nature and comes with its data); whether
slope makes uphill and downhill times differ stays OQ-36.

```mermaid
erDiagram
    network_edges {
        text edge_id PK
        text from_node_id
        text to_node_id
        float travel_time_walk_min "from → to"
        float travel_time_walk_tf_min "to → from; empty: not passable; column absent: same"
        float travel_time_car_min "from → to"
        float travel_time_car_tf_min "to → from"
    }
    scenario_closed_edges {
        text edge_ids
        text modes
        map directions "edge id → inDirection | inOppositeDirection; default bothDirections"
    }
    network_edges ||--o{ scenario_closed_edges : "closed in"
```

## Consequences

- The core model builds a directed graph; travel times name their direction. Nearest-facility
  searches run from the facilities on the reversed graph (#166).
- The hub base step reads direction from its sources and checks strong connectivity (#167); the
  package reader, the demo data and the hand-check table carry both directions (#168); the
  scenario schema and editor offer one-way closures (#169).
- A data package without the new column behaves exactly as today.
- Revisit if a source needs turn restrictions (forbidden turns at junctions), which this format
  does not hold.
