# Run

> Describes platform version **0.1.0**.

A **run** (εκτέλεση) computes one scenario version on one data version, in the background, and never changes afterwards ([Concepts](../concepts.md#run-the-answer-kept-unchanged)).

## Start a run

Open a scenario and click **Run this version** (or **Run** in the [Scenarios list](scenarios.md)). Optional settings before you start:

- **Random seed**: a number that fixes the random draws, so the run can be repeated exactly. Leave it empty and one is drawn and recorded ([FAQ](faq.md#what-is-the-seed)).
- **Pause after each step**: slows the run down so that progress and cancelling can be followed (for testing).

Before it starts, the platform estimates the size of the results file and warns if it is large.

The run page also warns when a T₀ of the run is above the time limit of the data package's buffer. The package then lacks neighbouring spatial units and facilities farther away, so results near the municipality's boundary may be biased. Ask the hub for a package with a larger limit.

### When an earlier run opens instead

If a finished run has the same inputs, it opens at once and nothing is computed again. For a scenario, what counts is its content, that is its changes:

- **Only the name or the description changed**: the earlier run opens. Its page says "Same content as version 1; reused." and keeps the name and the version it was computed for.
- **A value changed**: a new run is computed. If you change the value back, the earlier run opens again.
- **A duplicated scenario** is computed again, even when nothing changed in it.

### Run with the plain cut-off

In a run of the accessibility model, a facility counts less the longer the trip, down to zero at the time limit T₀. To see how much the results depend on this gradual decrease, open a finished run and click **Run with the plain cut-off**. The same scenario runs again on the same data, seed and number of draws, with the [parameter set](parameters.md) now in use. This time a facility counts in full up to T₀ and not at all beyond it.

Such a run is for comparison only, and its page says so:

- **From a run of the current situation**, **Compare with baseline** shows the plain cut-off next to the gradual decrease.
- **From a scenario run**, **Compare with baseline** needs a run of the current situation with the plain cut-off too. To compare the two forms of the same scenario, use **Runs of this scenario** → **Compare with this run**.
- **If something else differs** between the two runs, such as the parameter set or the seed, the comparison names it: the difference then does not come from the form alone. When the parameter set has changed, first run the scenario again, then click **Run with the plain cut-off** on that new run.

## Follow it

The **Status** goes **queued** → **running** (with a progress bar and "… % done") → **succeeded**, **failed** or **cancelled**. You can leave the page; the run continues.

![A run while it is running](../uat/screenshots/01-platform/05-run-running.png)

- **Cancel run** stops it at its next step: "Cancelled by a user while running." No results are kept.
- If the worker stops or loses the database during the run, the run ends as **failed** with a message saying so. **Start the run again**: a failed run is never reused.

![A cancelled run](../uat/screenshots/01-platform/09-run-cancelled.png)

## Which model a run uses

- A run of the **current situation** (a scenario without changes, such as "Baseline (no changes)") uses the **accessibility model** `paper1-service-gap`, when the data package has a parameter set. The import of a data package starts this run.
- A run of a scenario that **changes something** uses the accessibility model too, on the same draws, so its page and **Compare with baseline** show each change with its range. With it starts a second run with the diagnostic model `diagnostic-v0`, linked as **Travel times (without traffic and parking)**: the minutes to the nearest facility before and after the scenario, which explain the result. The import also starts a run of the current situation with the diagnostic model, to compare these with.
- Data without a parameter set run with the diagnostic model only.
- Only runs of the same model are compared ([Compare](compare.md)).

## Results of the current situation { #results-of-the-current-situation-paper-1 }

A run of the current situation also checks whether the neighbouring municipalities in the data package are enough. It computes the municipality's service gap ratio again, with the neighbours chosen at 3/4 of the hub's time limit. A line under the title says **The buffer is enough** when the results stay within a tenth of their range. Otherwise a warning names the services: ask the hub to widen the buffer.

For each spatial unit of the municipality, the run shows:

- **Estimated demand**: the requests expected in a typical week;
- **Supply**: the part of the facilities' capacity that reaches the spatial unit;
- **Service gap**: the demand left unmet, and the **service gap ratio**, its share of the demand;
- **Service gap, residents with a car** and **without a car**: the service gap split by access to a car;
- **Demand coverage on foot** and **by car**: the share of the demand that could be covered if everyone in the spatial unit used that mode. It counts the facilities' capacity and the other residents who compete for it. Above 100 % means spare capacity. For a service where the staff travel (home care), one **Demand coverage, staff travel** uses the staff's fastest way. **Accessibility maps** shows them by category, with the coverage of each facility ([Accessibility maps](accessibility-maps.md)).

Values are per week, in the unit of the service (hours or appointments); the demand coverage is a share. Each value has its range. Under **Group**, **All residents** comes first; the groups follow. The results of the groups do not add up to those of all residents, because a person can belong to more than one group. These runs have no yellow banner; the line under the status names the model and its version.

A group that the run could not compute stays in the list, greyed out, with the reason, for example "Older people (not computed: no car-access share for this group in M-B)". The data package lacks a value the group needs; all residents are always computed.

Car times include traffic and the time to park, by the type of zone the road or the destination is in (urban, peri-urban, rural); both are values of the [Parameters](parameters.md) page. When the data package has no value for one of them, a note under the group list names it, and car times leave it out.

Public transport is not counted: residents without a car walk to the facilities. A line under the title says so.

**Walking times include the slope** of each road: a walk takes longer uphill and a little less on a gentle descent. A line under the title says so. It also says how many roads have no slope in the data and count as flat, or that all of them do. The travel-time run shows the way there; the service gap uses the mean of the way there and the way back.

**Selected spatial unit:** the map and the table share one selected spatial unit. Click it on the map, and its table row is highlighted and comes into view; click a row, and the map outlines the spatial unit. With the keyboard, move between the rows with Tab or the arrow keys and press Enter or Space. The box **Selected spatial unit** under the map shows its value, its range and what they mean.

**In plain words:** the **Notes** of every row say what the number means, for example: "In a typical week, about 5 appointments for “Social services desk” that the residents of Unit A5 in the group “Older people” without a car would ask for are not covered by the facilities they can reach. These are appointments for the whole spatial unit, not per person. One appointment is one visit to the facility." The number in the sentence is rounded; the exact value and its range are next to it. When the most likely value is 0, the sentence says so, and the range shows how high the value may go.

**Details of a spatial unit:** click a spatial unit on the map or in the table, or choose it under **Details of a spatial unit**, to see all its values for the chosen group and service, each with its range: estimated demand, supply, the service gap and its ratio, and the service gap of residents with a car and without a car. The service gap is the sum of those two. On a scenario run, each value also stands without the scenario, with the difference.

**Why the supply changes:** on a scenario run, this section gives one sentence per spatial unit whose supply changes, for the chosen group and service. For example: "A1: the supply of Home care rises by 0.9 hours per week (most likely between +0.4 and +2.6). The trip to the facilities gets worse (−0.7), but hours per person at the facilities rise (+1.6)." The change is shared between two causes: the trip to the facilities (for home care, the staff's trip to the spatial unit) and hours per person at the facilities. A facility the scenario adds is a cause of its own, named first: "The new facility F-NEW adds (+4)." **Details** have a line for each new facility and split hours per person into capacity and competition, each with its range. The parts add up to the change in every draw.

**Why the service gap is high:** the details of a spatial unit also explain its service gap by four causes: demand, access without a car, access with a car, and capacity in reach.

- **Standing difficulty** names what is unfavourable, compared with the other spatial units, in at least 90 % of the draws (provisional). It shows where to act.
- **What a high service gap depends on** names the value that best tells the draws with a high service gap from the others. It shows what is worth measuring better.
- On a scenario run, a sentence says in how many draws the service gap would be high without the scenario, and the difference of the two shares.
- The table says how often each cause is low, medium or high in the draws with a high service gap, next to all the draws and to the whole area.

A draw is one possible value of what is not known exactly, not a week. A service gap is high when more than 30 % of the demand is left unmet (provisional). The explanation says what goes together with a high service gap, not what causes it.

**What if only one cause changed:** this section is about the whole area, not one spatial unit. Choose one cause and set it low, medium or high. You see how likely a low, medium or high service gap would be, next to today. For example: "If capacity in reach were high, the probability of a high service gap would fall from 35 % to about 13 %."

It is a guide to which scenario to try, not a result; only a [scenario](scenario-editor.md) measures the change in hours or appointments. A state that never appeared in the model's draws cannot be chosen. An answer that is not accurate is in a closed section, with the reason. Where the staff travel to the residents, access with a car cannot be set alone.

Runs of the diagnostic model and of earlier versions of the accessibility model have no explanation and no guide, and say so.

## Read the results

![Results of a run: banner, map, legend and table](../uat/screenshots/01-platform/06-run-results.png)

1. The yellow banner, on runs of the diagnostic model: **Diagnostic model: not a research result.** Its link **What the platform computes** opens [the method page](method.md).
2. Under **Show**, choose the **Group**, **Service** and **Indicator**.
3. The **map** colours the spatial units of the municipality; those of a neighbouring municipality are grey ("Not reported"). The road network, the roads the scenario closes (thick and dashed), the starting point of each spatial unit (the dot from which its travel times are measured) and the facilities that offer the chosen service are drawn over the map (switch them off in **Map layers**). In the table, a value that changes with the scenario is **bold** with a small square in its map colour, and the notes name the road the scenario closes when the trip gets longer. Purple outlines mark the [edge effect](faq.md#what-is-the-edge-effect). A sentence above the legend says what the colours mean and which way is better: **blue is better, orange is worse**, and the two ends of the scale are named in words (for a walking time, "shorter time (better)" and "longer time (worse)"). An indicator without a better or a worse (a count, the diagnostic noise) is drawn in greys, and its sentence says so.
4. **Route of a spatial unit** (travel-time indicators): click a spatial unit on the map or in the table, or choose it under **Route of a spatial unit**. The map outlines the spatial unit and draws, in yellow, its nearest facility that offers the service and the quickest route to it with the scenario; the legend names all three. A sentence says it in words, with and without the scenario, for example "Unit A3: with the scenario, the nearest facility that offers Home care is Community centre 1, 66.55 min; without it, the same facility, 30.28 min (walking)." The minutes are the run's travel times.

    ![The route of A3 on the run map](../uat/screenshots/01-platform/21-run-route.png)

5. A **sentence** above the table says what changes with the scenario, for example: "With the scenario, “Shortest walking time …” changes in 1 of the 6 postal codes (ΤΚ): Unit A3: on foot, people need 36.27 min more to reach the nearest facility offering Home care (from 30.28 min to 66.55 min). Nothing changes in the other 5."
6. The **table** gives, per postal code (ΤΚ), its name and code, the value **With the scenario**, the value **Without the scenario**, the **Difference** (with "better" or "worse" when the indicator has a direction, and under it a sentence on what it means, for example "on foot, people need 36.27 min more to reach the nearest facility offering Home care") and **Notes**: in a run of the accessibility model the value in plain words, "⚠ at the municipality's edge" ([edge effect](faq.md#what-is-the-edge-effect)) and a small mark for estimated or open data. Hover over a note for its explanation. The first column is named after the spatial units of the data package: "Postal code (ΤΚ)" in Greek municipalities, otherwise "Spatial unit".

    A run of a scenario also computes the current situation, with the same data, parameters and draws. So the value **Without the scenario** and the **Difference** are always there, and only the scenario makes the difference. It is taken in each draw and has its own range, for example "+6.52 hours per week (most likely between +0.54 and +11.07) (worse)". Its most likely value may not equal **With the scenario** minus **Without the scenario**; a line above the table says so.

    A spatial unit counts as changed when its value changes in at least one draw. When the most likely difference is 0, the table says in how many draws it changes.

    A run made before `paper1-service-gap` 0.16.0 shows the difference of the two most likely values, without a range. To see the range, run the scenario again.

**Uncertainty is always shown.** When an indicator is uncertain, a value reads `18 min (most likely 15–22)`: the most likely value (the median of the draws) and the range that holds it in 90 % of the draws; hover over it for the explanation. When an indicator has no uncertainty (for example a travel time on the network), the value is shown alone, and one note above the table says "This indicator is computed exactly from the data, with no uncertainty."

![The noise indicator with intervals](../uat/screenshots/01-platform/07-run-noise-intervals.png)

**Map layers** (both off by default):

- **Uncertainty**: a second map, in greys, of how wide the range is: the darker a spatial unit, the less certain its value. In a run of the accessibility model it shows the range of the **service gap ratio**, so large and small spatial units can be compared; **Range of** switches it to the chosen indicator. Under it, a sentence names the spatial units with the widest and the narrowest range, for example "Widest range: Unit A4, 0.55 (most likely 0–0.82), width 0.82." A wide range does not mean a large service gap;
- **Data quality**: hatching for estimated data, dots for open data.

Below the table:

- **Totals for the municipality** (runs of the accessibility model): the estimated demand, the supply and the service gap of the whole municipality for the chosen group and service, each with its range, and the service gap in plain words. The range is that of the total, not the sum of the ranges of the spatial units. On a scenario run, each total also stands without the scenario, with the difference, which is taken between the two totals of each draw. A service gap can remain even when the total supply is larger than the total demand, because supply left over in one spatial unit does not cover another. Shares, such as the service gap ratio, have no total. When a spatial unit has no value, the total is not given and the spatial unit is named.
- **Hand-check of travel times**: the diagnostic travel times are checked against hand-computed values from the data package.
- **What the scenario changes, per postal code (ΤΚ)**: each change in words, with the names of the facilities and services, for example "Community centre 1: Home care: staff from 4 to 4.8" or "network edge E02 is closed".
- **Changes applied in this run** (runs of a scenario with the accessibility model): each change in words, for example "F1: S-HC staff 4 -> 5" and the staff hours it gives.
- **Recorded, but not used by the results yet**: changes the platform keeps but does not apply yet ([Scenario editor](scenario-editor.md#what-has-an-effect-today)).

## Reproducibility

The **Reproducibility** section lists what is needed to repeat the run: scenario and data versions, code version, model and version, random seed, configuration, checksums and the software versions that executed it. A run of the accessibility model also lists the **form of the access weight** (gradual decrease or plain cut-off), its **parameter set and version** (with its SHA-256) and its **reference period**, `P1W` (one week). An orange note marks code with local changes (`-dirty`): such a run can be repeated only on the machine that made it.

## Export

- **Export CSV**: a zip with `results.csv` (median, interval, mean and, for a scenario, the [value without it and the difference](#the-effect-of-a-scenario)), the model's tables (travel times and changes per spatial unit, or, for a run of the accessibility model, the capacity of each facility and [why the service gap is high](#why-the-service-gap-is-high)) and `metadata.json` with every reproducibility field. For a run of the accessibility model, `metadata.json` also holds the parameter set the run drew from.
- **Export GeoPackage**: a `results` layer of spatial unit polygons, for QGIS or other GIS software.
- **Download samples (Parquet)**: the same zip as Export CSV, plus `samples.parquet` with every Monte Carlo draw of the run, for your own analysis (other intervals, totals draw by draw). A run of the accessibility model adds `inputs.parquet`: the value of every uncertain parameter in each draw, so each result can be traced back to the inputs that gave it.

### The effect of a scenario

In `results.csv` and `municipality_totals.csv`, for a run of a scenario:

- `baseline`, `baseline_low`, `baseline_high`: the value without the scenario and its range.
- `difference`, `difference_low`, `difference_high`: with the scenario minus without it, and its range.
- `changed_share`: the share of draws in which the value changes.
- `difference_kind` (only in `results.csv`): `draws` when the difference was taken in each draw, `exact` for a value without uncertainty.

`effect_shares.csv` gives how likely each state of the service gap and each category of the demand coverage is, with and without the scenario. `effect_facilities.csv` gives the same comparison for the coverage of each facility. The difference of two shares has no range.

### Why the service gap is high

The run page shows this in the details of each spatial unit. Two tables give it for all of them, for each social group and service:

- `gap_explanations.csv`: how often each cause is low, medium or high in the draws with a low, medium or high service gap, for the spatial unit (`unit`) and for the whole area (`area`). `unit_all` and `area_all` give the same share over all draws, to compare.
- `gap_statements.csv`: two answers per spatial unit. `standing_difficulty` marks a cause that is unfavourable, compared with the other spatial units, in at least 90 % of the draws: it shows where to act. `depends_on` marks the cause whose values best tell the draws with a high service gap from the others: it shows what is worth measuring better. The table also has the measures behind both answers. The 90 % is provisional.

The explanation says what goes together with a high service gap, not what causes it. Runs made before `paper1-service-gap` 0.13.0 have the tables `bbn_cpts.csv` and `bbn_explanations.csv` instead.

### What if only one cause changed

`gap_what_if.csv` has every answer of the guide on the run page. For the whole area, each social group and each service, it says how likely a low, medium or high service gap would be if only one cause were low, medium or high.

- `probability_set`: the probability with that cause set; `probability_as_is`: the probability in the run as it is. For example, a high service gap at the social services desk of the demo goes from 35 % to 13 % if capacity in reach is high.
- `not_accurate`: the answer rests on too few combinations of causes. `left_out_share` is the share of the draws it could not use; the mark is set above 5 % (provisional).
- `cannot_be_set`: `staff_travel` where the staff travel to the residents. There, access with and without a car is the same, so access with a car cannot change alone and has no probability.

The guide gives probabilities, not hours or appointments, and depends on how the platform assumes the causes are related. To measure a change, [run a scenario](scenario-editor.md).

### Samples are kept 30 days

The samples (every draw of the run) are kept **30 days**; the line next to **Download samples** says until when. An administrator can keep them with no expiry date. After they are deleted, the results, maps, intervals and exports **stay**; only what needs the draws is locked (🔒).

A locked button offers **Recompute samples**, to everyone, viewers included. The platform draws the run again with the same seed and puts the samples back if they are identical; they are then kept another 30 days. If they come out different, nothing is replaced and the page says so: start a new run instead.

## After a data update

A run keeps the data it used. If the active data is newer, the page says "This run used data 1.0.0; the active data is 1.1.0." and offers **Rerun on data 1.1.0**, which makes a new run. **Runs of this scenario** lists every run, with **Compare with this run**.

![A rerun on data 1.1.0](../uat/screenshots/01-platform/14-rerun-1-1-0.png)

A viewer sees the same page without the **Run**, **Rerun** and **Cancel** buttons:

![The run page for a viewer](../uat/screenshots/01-platform/16-viewer-run.png)
