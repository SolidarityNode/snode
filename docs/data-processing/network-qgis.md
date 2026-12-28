# Networks in QGIS

For analysts who prepare a network source for the hub or check a data package's network in QGIS.
The format is decided in [ADR 0024](../adr/0024-directed-network.md); the hub reads it as in
[DP-003](DP-003-hub-base-step.md), step 5a.

## Two ways of writing direction

| | The platform (data packages) | QGIS network analysis |
| --- | --- | --- |
| Direction | a time per direction: `travel_time_<mode>_min` (from → to) and `travel_time_<mode>_tf_min` (to → from); empty = not passable that way | a **direction field**, with the values you name for forward, backward and both |
| Time | minutes per edge and direction | one **speed field** (km/h) per edge; time = geometry length ÷ speed |

QGIS keeps one-way edges. It does **not** keep a different time per direction, since it has one
speed per edge. In QGIS you check one-way edges; times per direction are checked in the platform and
its hand-check table. On foot, uphill and downhill times come from the platform: the walking times
of a source are for flat ground and the slope of each edge is added to them (OQ-36, DP-003 step 5b),
so walking times found in QGIS do not include it.

## From QGIS to the hub

A network source for the hub (DP-003) may carry direction as a field instead of times per
direction: `oneway_walk`, `oneway_car`, or for cars `oneway`, `dir_travel` or `direction`. Use the
values below; the time in `travel_time_<mode>_min` is then the time of the direction that can be
travelled.

| Meaning | Values the hub reads (any case) |
| --- | --- |
| one-way, as drawn (from → to) | `forward`, `yes`, `true`, `1`, `FT`, `F`, `inDirection` |
| one-way, against the drawing (to → from) | `backward`, `-1`, `reverse`, `TF`, `T`, `inOppositeDirection` |
| both directions | `both`, `no`, `false`, `0`, `B`, `bothDirections`, empty |

A QGIS direction field with `forward` / `backward` / `both` can be kept as it is, named
`oneway_car` or `oneway_walk`.

A single wrong direction or travel time needs no new source: correct it in the hub
([DP-003](DP-003-hub-base-step.md), step 5c). New roads, split edges and moved nodes come from here.

## From a data package to QGIS

1. Open the package's `layers.gpkg` in QGIS and add the layer `network_edges`.
2. Add the direction and speed fields, with the script or with the field calculator:
    - **Script** (QGIS 3.38 or later): Processing Toolbox → Scripts → *Add Script to Toolbox…* →
      `data-processing/qgis/scripts/package_network_directions.py`. Run **SolidarityNode →
      Package network: direction and speed fields** on `network_edges`. It writes a new layer.
    - **Field calculator**, for each mode (here car; for walking replace `car` by `walk`):

      `direction_car` (text):

      ```text
      CASE
        WHEN "travel_time_car_min" IS NULL AND "travel_time_car_tf_min" IS NULL THEN 'none'
        WHEN "travel_time_car_tf_min" IS NULL THEN 'forward'
        WHEN "travel_time_car_min" IS NULL THEN 'backward'
        ELSE 'both'
      END
      ```

      `speed_car_kmh` (decimal number):

      ```text
      ($length / 1000) / (coalesce("travel_time_car_min", "travel_time_car_tf_min") / 60)
      ```

      A package without the `_tf_` columns (made before ADR 0024) has the same time both ways:
      use `'both'` and `"travel_time_car_min"`.
3. Filter out the edges the mode cannot use: layer filter `"direction_car" <> 'none'`.
4. Processing → Network analysis → **Shortest path (point to point)**, with:

    | Parameter | Value |
    | --- | --- |
    | Path type to calculate | Fastest |
    | Direction field | `direction_car` |
    | Value for forward direction | `forward` |
    | Value for backward direction | `backward` |
    | Value for both directions | `both` |
    | Default direction | Both directions |
    | Speed field | `speed_car_kmh` |
    | Topology tolerance | 0 |

    The cost of the fastest path is a time in hours: multiply by 60 for minutes.

The speed is computed from the **geometry** length (`$length`), so QGIS's time equals the
package's time even where `length_m` is longer than the drawn line (a winding road, such as E13
in the demo).

**Check on the demo package** (`data/synthetic/packages/demo-1.0.0`): by car from N-F4 to N-B2,
0.183 h (11 min, around the one-way E11); from N-B2 to N-F4, 0.083 h (5 min, along E11). These
are the hand-check times of the package (`from_facility` and `to_facility`, F4 and B2).

**Processing calls.** The calls below are those the steps make; copy the exact ones from
Processing → History into this page when you first run them in QGIS (data-processing rule):

```python
processing.run(
    "script:package_network_directions",
    {"INPUT": "layers.gpkg|layername=network_edges", "OUTPUT": "TEMPORARY_OUTPUT"},
)
processing.run(
    "native:shortestpathpointtopoint",
    {
        "INPUT": "<output of the script>",
        "STRATEGY": 1,
        "DIRECTION_FIELD": "direction_car",
        "VALUE_FORWARD": "forward",
        "VALUE_BACKWARD": "backward",
        "VALUE_BOTH": "both",
        "DEFAULT_DIRECTION": 2,
        "SPEED_FIELD": "speed_car_kmh",
        "DEFAULT_SPEED": 50,
        "TOLERANCE": 0,
        "START_POINT": "<x,y [EPSG:2100]>",
        "END_POINT": "<x,y [EPSG:2100]>",
        "OUTPUT": "TEMPORARY_OUTPUT",
    },
)
```
