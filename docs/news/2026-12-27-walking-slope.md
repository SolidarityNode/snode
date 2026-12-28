---
date: 2026-12-27
summary: "Walking times now count the slope of each road, uphill and downhill."
---

# Walking uphill takes longer, and the platform counts it

A road that climbs is slower on foot. The platform now adds the slope of each road to walking times, in each direction, with a known function of walking speed (Tobler's function).

## What you can do now

- Open **Accessibility maps** and click a spatial unit: the way to the nearest facility and the way back have their own minutes.
- See results that count both ways: access on foot uses the mean of the way there and the way back. The same holds for staff who walk to the residents.
- Read on the page of a run whether some roads have no slope in the data and count as flat.

Walking times in the data are for flat ground, so the slope is added once. Travel times do not include public transport. The platform runs on synthetic data, with invented elevations.

See [Accessibility maps](../user-guide/accessibility-maps.md#uncertainty) and [Run](../user-guide/run.md).

*Technical details: [#93](https://github.com/SolidarityNode/snode/issues/93).*
