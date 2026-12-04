# Run

> Describes platform version **0.1.0**.

A **run** (εκτέλεση) computes one scenario version on one data version, in the background, and never changes afterwards ([Concepts](../concepts.md#run-the-answer-kept-unchanged)).

## Start a run

Open a scenario and click **Run this version** (or **Run** in the [Scenarios list](scenarios.md)). Optional settings before you start:

- **Random seed**: a number that fixes the random draws, so the run can be repeated exactly. Leave it empty and one is drawn and recorded ([FAQ](faq.md#what-is-the-seed)).
- **Pause after each step**: slows the run down so that progress and cancelling can be followed (for testing).

Before it starts, the platform estimates the size of the results file and warns if it is large.

## Follow it

The **Status** goes **queued** → **running** (with a progress bar and "… % done") → **succeeded**, **failed** or **cancelled**. You can leave the page; the run continues.

![A run while it is running](../uat/screenshots/01-platform/05-run-running.png)

- **Cancel run** stops it at its next step: "Cancelled by a user while running." No results are kept.
- If the worker stops during the run, it ends as **failed** with a message saying so; **start the run again** (a failed run is never reused).
- If the worker loses its connection to the database during the run (for example while the database restarts), the run is marked **failed** with the same message about two minutes later. The worker reconnects on its own and goes on with the next queued runs.

![A cancelled run](../uat/screenshots/01-platform/09-run-cancelled.png)

## Read the results

![Results of a run: banner, map, legend and table](../uat/screenshots/01-platform/06-run-results.png)

1. The yellow banner: **Diagnostic model: not a research result.**
2. Under **Show**, choose the **Group**, **Service** and **Indicator**.
3. The **map** colours the core units; buffer units are grey ("Not reported"). Orange outlines mark the [edge effect](faq.md#what-is-the-edge-effect).
4. A **sentence** above the table says what changes with the scenario, for example: "With the scenario, “Shortest walking time …” changes in 1 of the 6 local communities (ΤΚ): Unit A3, from 30 min to 66 min (+36 min (worse)). It does not change in the other 5."
5. The **table** gives, per local community (ΤΚ), its name and code, the value **With the scenario**, the value **Without the scenario**, the **Difference** (with "better" or "worse" when the indicator has a direction, and under it a sentence on what it means, for example "on foot, people need 36 min more to reach the nearest facility offering Home care") and **Notes**: "⚠ at the municipality's edge" ([edge effect](faq.md#what-is-the-edge-effect)) and a small mark for estimated or open data. Hover over a note for its explanation. The first column is named after the spatial units of the data package: "Local community (ΤΚ)" in Greek municipalities, otherwise "Spatial unit".

**Uncertainty is always shown.** When an indicator is uncertain, a value reads `18 min (most likely 15–22)`: the most likely value (the median of the draws) and the range that holds it in 90 % of the draws; hover over it for the explanation. When an indicator has no uncertainty (for example a travel time on the network), the value is shown alone, and one note above the table says "This indicator is computed exactly from the data, with no uncertainty."

![The noise indicator with intervals](../uat/screenshots/01-platform/07-run-noise-intervals.png)

**Map layers** (both off by default):

- **Uncertainty**: a second map, in blues, of the width of the 90 % interval;
- **Data quality**: hatching for estimated data, dots for open data.

Below the table:

- **Hand-check of travel times**: the diagnostic travel times are checked against hand-computed values from the data package.
- **What the scenario changes, per local community (ΤΚ)**: each change in words, with the names of the facilities and services, for example "Community centre 1: Home care: staff from 4 to 4.8" or "network edge E02 is closed".
- **Recorded, but not used by the results yet**: changes the platform keeps but does not apply yet ([Scenario editor](scenario-editor.md#what-has-an-effect-today)).

## Reproducibility

The **Reproducibility** section lists everything needed to repeat the run: scenario and version, data package and version, code version (git commit), model and version, random seed, configuration, input hash, the checksum of the samples file, and the environment that executed it (platform, Python and NumPy versions). An orange note appears when the code had local changes (`-dirty`): such a run can be repeated only on the machine that made it. Details: [ADR 0017](../adr/0017-run-reproducibility-and-result-storage.md).

## Export

- **Export CSV**: a zip with `results.csv` (median, interval, mean), travel times, per-unit changes and `metadata.json` with every reproducibility field.
- **Export GeoPackage**: a `results` layer of unit polygons, for QGIS or other GIS software.
- **Download samples (Parquet)**: the same zip as Export CSV, plus `samples.parquet` with every Monte Carlo draw of the run, for your own analysis (other intervals, totals draw by draw).

### Samples are kept 30 days

The samples are every draw of the run. To save space they are kept **30 days** after they are written; the line next to **Download samples** says until when ("Samples kept until 02/01/2027"), and its tooltip explains it. An administrator can keep a run's samples with no expiry date. When the samples are deleted, the results, maps, intervals and exports above **stay**; only what needs the draws is locked, shown with a 🔒.

Pressing a locked button explains why and offers **Recompute samples**. Everyone can press it, viewers included. The platform draws the same run again with the same seed, checks that the samples are identical to the original ones, and puts them back into the same run; they are then kept another 30 days. If the platform changed since the run and the samples come out different, nothing is replaced and the page says so: start a new run of the scenario instead. Details: [ADR 0017](../adr/0017-run-reproducibility-and-result-storage.md#retention-of-samples-decided-2026-12-03-41).

## After a data update

A run keeps the data it used. If the active data is newer, the page says "This run used data 1.0.0; the active data is 1.1.0." and offers **Rerun on data 1.1.0**, which makes a new run. **Runs of this scenario** lists every run, with **Compare with this run**.

![A rerun on data 1.1.0](../uat/screenshots/01-platform/14-rerun-1-1-0.png)

A viewer sees the same page without the **Run**, **Rerun** and **Cancel** buttons:

![The run page for a viewer](../uat/screenshots/01-platform/16-viewer-run.png)
