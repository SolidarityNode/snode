# Frequently asked questions

> Describes platform version **0.1.0**.

## Why do some results say "diagnostic model"? { #why-does-every-result-say-diagnostic-model }

Runs of the current situation and of scenarios use the accessibility model and have no banner. The diagnostic model runs on data without a parameter set, and next to the accessibility model, to give the travel times ([Run](run.md#which-model-a-run-uses)). The diagnostic model, `diagnostic-v0`, computes simple things (travel times on the network after the scenario's changes, and random noise) to check that the platform works: scenarios are applied, runs are reproducible, uncertainty is stored and displayed, exports are complete. **Its numbers are not accessibility, need, vulnerability or resilience**, and every page says so. Plans are on the [roadmap](../roadmap.md).

## What is the seed?

Results come from Monte Carlo simulation: many random draws. The **random seed** (a whole number) fixes those draws, so the same run gives exactly the same numbers again. If you give none, the platform draws one and records it, so the run stays reproducible. Change the seed only to check that conclusions do not depend on one particular set of draws.

## Why did my run open at once, without computing?

The platform found a run with exactly the same inputs: the same scenario content, data version, code, model, seed and settings. A run never changes, so the existing one is the answer: it opens instead of computing again. A failed or cancelled run is never reused, and a run whose results file fails its integrity check is not reused either (the page says why). A new name or description alone is not a new input ([Run](run.md#when-an-earlier-run-opens-instead)).

To get a new run, change something that matters: a value in the scenario, another seed, or new data.

## What is the edge effect?

People near a municipal boundary often use facilities on the other side. The study area includes a **buffer** of spatial units of neighbouring municipalities for this reason. If a neighbouring municipality has **no facility data**, results for the spatial units next to it may be biased (for example travel times that are too long). Those spatial units get an orange outline and the warning "⚠ edge effect (OQ-28)" (φαινόμενο ορίου). The warning disappears when the hub adds the neighbour's facilities.

## Why is a result "Not reported" for some spatial units?

They are spatial units of a neighbouring municipality and are in the data only so that cross-boundary use is counted. Results are reported only for the spatial units of your municipality.

## Why are some changes "recorded only"?

The scenario format holds changes that no method uses (disruption severities, population changes). They are saved and shown, so nothing is lost, but they do not change results ([Scenario editor](scenario-editor.md#what-has-an-effect-today)).

## Can I upload my own data?

No. Data comes from the hub as data packages, imported by an administrator, so every installation uses checked data with known sources. To test a change, write a scenario; to correct the data, send the correction to the hub ([Data packages and updates](data-updates.md)).

## Is any personal data stored?

No. The platform holds synthetic or aggregated data only. Service requests are not recorded.

## Where do I report a problem?

Tell your administrator, or open an issue on GitHub with the steps, what you expected, what you saw, and the build line from the footer. Never paste sign-in links, codes or real personal data ([UAT guide](../uat/README.md#6-reporting-a-problem)).
