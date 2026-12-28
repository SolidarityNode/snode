# Accessibility maps

On a run of the current situation, **Accessibility maps** opens one map per service, group and mode. Choose them in one row above the map: **Service**, **Group** (all residents first, then the groups) and **Mode** (on foot or by car; for a service where the staff travel, such as home care, only "staff travel, fastest way").

## What the colours answer

**A spatial unit: "Can the residents here be served?"** Suppose everyone in the spatial unit, of the chosen group, travelled by the chosen mode. The colour shows the share of their demand that the facilities they reach could cover. It counts how far the facilities are, their places, and the other residents who compete for the same places. The value is written on the spatial unit.

**A facility: "Is this facility enough for those who come to it?"** The ring shows the share of the demand reaching the facility, weighted by distance, that its places can cover. There is one value per facility and service, for all residents together, so it is the same for every group and mode.

| Category | Spatial unit | Facility |
| --- | --- | --- |
| 90 % and above (better) | blue tint | blue ring, ✓ |
| 70–90 % | light grey | grey ring, ! |
| below 70 % (worse) | orange tint | orange ring, ✕ |
| no demand reaches it | — | dashed grey ring, – |

Above 100 % means spare capacity. The limits mirror those of the service gap: a service gap ratio of 10 % and 30 %.

## Uncertainty

Each value comes from many draws of the uncertain inputs. The colour shows the **most likely category**: the one that holds the most draws. Click a spatial unit or a facility to see its median and its range, the share of draws in that category, and, for a spatial unit, its nearest facility on foot and by car, with the minutes there and back. By car, traffic and parking change from draw to draw: the facility shown is the nearest in most draws, its minutes are the median with their range, and the share of draws where it is the nearest is given when it is not all of them. Parking is counted on the way there only. On foot, the two ways differ where the road has a slope, and the coverage counts their mean. The two tables under the map give the same values.

## What limits a facility

Click a facility to see also **What limits the capacity** for the chosen service, in this run: places, staff hours or opening hours, with the share of the draws, and the source of each input. A warning appears when the facility delivers more services per week than its capacity: check its data ([Study area](study-area.md#what-you-see)).

## Reading them together

- **An orange spatial unit next to an orange facility:** that facility has too few places.
- **An orange spatial unit with blue facilities far away:** the places exist, but the residents cannot reach them. Transport, a mobile unit or a closer facility would help.
- **A blue spatial unit next to an orange facility:** the spatial unit also reaches facilities with spare places, but the nearby facility is under pressure.

## What the map does not say

- It is not the service gap. It assumes that everyone uses one mode; the service gap on the [Run](run.md) page uses the real shares of residents with and without a car.
- It does not show quality or waiting times.
- Facility coverage does not show which group presses on a facility.
