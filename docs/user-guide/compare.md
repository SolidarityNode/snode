# Compare

> Describes platform version **0.1.0**.

On a succeeded run, **Compare with baseline** opens the **Compare runs** page: run A (yours) next to run B (the baseline, no changes).

Only runs of the same model are compared. B is the run of the current situation made with the same model as A ([Which model a run uses](run.md#which-model-a-run-uses)). Two runs of different models are refused, with a message that names both models.

![Comparison with the baseline](../uat/screenshots/01-platform/10-compare-baseline.png)

## What you see

- Three maps: **A**, **B** and the difference between them. Each map shows the road network, the facilities of the service and the roads its run closes.
- **One colour scale for A and B**: a spatial unit with the same value has the same colour on both maps. Blue is better and orange is worse; a sentence above the legend says what the colours mean.
- **The difference map**, titled "Where A is better or worse than B", uses the same colours: blue where A is better than B, orange where it is worse, a light neutral where nothing changes. Its legend names both ends in words, for example "shorter time in A than in B (by up to 6 min) (better)". An indicator without a better or a worse is drawn in greys by the size of the difference.
- The table names each run in its column, for example "A, UAT close E02: most likely value (90 % interval)" and "B, Baseline (no changes): …". A is the run you came from (usually the scenario) and B the one it is compared with (usually the baseline). A value that changes is **bold**, with a small square in its colour on the difference map, and the notes say when a road the scenario closes makes the trip longer. Under the maps the two legends sit side by side. The column **Difference A − B: A compared with B** says it in words, for example "+36.27 min (worse)": with the scenario, people need 36.27 minutes more.
- **Selected spatial unit**: click a spatial unit on any of the maps, and its table row is highlighted and comes into view; click a row (or press Enter or Space on it), and all three maps outline the spatial unit. The box under the maps shows its value in A and in B, each with its range.
- **In plain words**: for results of the accessibility model, that box and the **Notes** of every row say what the values mean, for A and for B, or once when both read the same ([Run](run.md#results-of-the-current-situation-paper-1)).
- **Route of a spatial unit**: click a spatial unit on a map or in the table, or choose it under **Route of a spatial unit**, when a travel time is shown. Maps A and B each show, with their own run, the spatial unit outlined, its nearest facility that offers the service in yellow and the quickest route to it in yellow over a dark casing. So you see whether the route changes: with "UAT close E02", A3 reaches Community centre 1 in 30.28 minutes on map B, and on map A the route avoids E02 and takes 66.55 minutes. The legend under the maps names the selected spatial unit, the quickest route and the nearest facility, and a sentence says it in words.

![A3 selected: its route on map B and on map A](../uat/screenshots/01-platform/22-compare-route.png)

- **The range of the difference**: when only the scenarios of the two runs differ, the difference is taken in each draw and has its own range, for example "+6.52 hours per week (most likely between +0.54 and +11.07) (worse)". Its most likely value may not equal A minus B. Otherwise the table shows the difference of the two most likely values, without a range, and a line above the maps says why ([When the difference has a range](#when-the-difference-has-a-range)).
- **Uncertainty** switches maps A and B to the width of their intervals, again with one scale, in greys.
- **Why the supply changes**: when A is a scenario and B the current situation, a sentence per spatial unit says how much of the change of supply comes from the trip to the facilities how much from hours per person at the facilities, and how much a new facility adds ([Why the supply changes](run.md#results-of-the-current-situation-paper-1)).

## When the difference has a range

The difference has a range when the two runs share their data, parameter set, model version, seed, number of draws and form of the access weight. **Compare with baseline** picks such a run of the current situation when there is one, otherwise the newest.

- **Something else differs**, such as the parameter set: the line names it. The difference then holds everything that changed between the two runs. The effect of the scenario alone is on the [page of its run](run.md#read-the-results).
- **Two scenarios**: the range needs the samples of both runs. If they were deleted, the line links to the runs where you can press **Recompute samples**.
- **A run made before `paper1-service-gap` 0.16.0**: run the scenario again.

A value without uncertainty, such as a travel time, has an exact difference.

## Which runs can be compared

- Two runs on the **same data version**: any two scenarios.
- Two runs of the **same scenario** on different data versions: the page says "Same scenario across data versions 1.0.0 → 1.1.0." This shows what the data update changed.
- A run with the [plain cut-off](run.md#run-with-the-plain-cut-off) and one without it: only for the same scenario with the same content, on the same data version. When the parameter set, the seed and the number of draws are also the same, the page says that the difference shows how much the results depend on the shape of the access weight. Otherwise it names what else differs.
- Different scenarios on different data versions: refused, because the difference would mix two causes.

![The same scenario across two data versions](../uat/screenshots/01-platform/15-compare-cross-version.png)

From a run page, **Runs of this scenario** → **Compare with this run** compares two runs of the same scenario.
