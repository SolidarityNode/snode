---
date: 2026-12-14
summary: "A scenario can add a road or change the travel time of a road, and runs use the changed network."
---

# Scenarios can change the road network

A scenario can now add a new road between two points of the network, or change how long a road takes on foot or by car. Runs of the scenario compute travel times on the changed network.

## What you can do now

- Test a new road: for example, a road from one spatial unit to a facility shortens the trip of that spatial unit.
- Test a faster or slower road, in minutes, in percent, or as a speed in km/h.
- See each change on the run page, under the spatial units it touches.

The scenario editor has no fields for these changes; a scenario that contains them keeps them when you save. Runs of scenarios use the diagnostic model.

See [Scenario editor](../user-guide/scenario-editor.md#what-has-an-effect-today).

*Technical details: [#79](https://github.com/SolidarityNode/snode/issues/79).*
