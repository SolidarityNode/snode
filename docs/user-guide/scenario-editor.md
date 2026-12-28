# Scenario editor

> Describes platform version **0.1.0**. For analysts and administrators.

![The scenario editor](../uat/screenshots/01-platform/04-scenario-editor.png)

## Write a scenario

1. **Scenarios** → **New scenario**.
2. Type a **Name** (required) and, if useful, a **Description**.
3. Choose the **Visibility**: **private** (you and administrators) or **shared** (every user, including viewers).
4. Describe the changes, by clicking on the map or using **Facilities and edges (text list)**:
    - **Close an edge**: click a road segment; it turns orange and dashed. Tick the transport modes it is closed for (walking, car). Segments that cannot be closed say so. In **Facilities and edges (text list)**, a closed segment has **Closed**: *in both directions* (the default) or *only from* one node *to* the other, for example a lane closed one way. The run page says which way ("network edge E02 is closed from N-A2 to N-A3"). If newer data no longer allows that way for a mode, the scenario needs attention.
    - **Disruption severity DS** of a facility: select it and type a value from 0 (none) to 1 (complete), for example 0.5 (moderate).
    - **Capacity change**: choose a service, an input, **percent of baseline** or **absolute amount**, and the amount; **Add change**. The inputs are places, staff (persons), staff hours per week, hours open per week, and throughput, the services delivered per week (a check, not capacity). A change of staff changes the staff hours in proportion, with the facility's own hours per person: a facility with 4 persons and 130 hours gets 162.5 hours with **Staff +1**.
    - **Slower roads (accessibility change, scenario D)**: tick the roads, choose **Travel by** (car or walking) and **Longer by (%)**, then **Make … roads slower**. Every trip on those roads takes that much longer, for example the roads of a town centre 20 % longer by car during works. The list of changes shows the roads as one line; **Remove** takes them all away.
    - **Add a new facility**: an id, a name, the network node where it stands and a service. Give the inputs the service uses (places, staff hours, hours open) and the **source level** of each: facility data, declared by the municipality, regulatory data or expert estimate. **Add facility** stays grey until every input you give has its source level.
5. A scenario with a disruption must state its **Rationing case (OQ-24)** (for example *uniform*).
6. Watch **Validation**: it says "The scenario is valid for the active data." or lists what is wrong; **Save** and **Save and run** stay grey until the scenario is valid. [**Preview**](#preview-before-you-save) shows the results before you save.
7. **Save**: "Saved as version 1." Each later **Save as new version** keeps the earlier versions, so every run can say exactly which version it used.
8. To see the results at once, press **Save and run** instead: it saves in the same way, starts a [run](run.md) of the new version on the active data and opens the run page. If saving fails, nothing runs and the message says why. To run a version you have already saved, press **Run this version**.

**Changes relative to the baseline** lists everything the scenario changes, in words.

## Preview before you save

**Preview** computes what a run of the changes on the screen would give, without saving anything. It needs valid changes, but no name. The result opens under the buttons:

- the same map, table and indicators as on the [run page](run.md), with the range of every value;
- the number of draws and the random seed, the same as those of a run you start from this page: with the same data and parameters, the run gives the same numbers;
- the difference from the current situation, when there is a finished run of the current situation with the same draws. The page of a saved run compares with the newest run of the current situation, so its difference may not be the same.

While other calculations are running, the preview says that it is waiting. **Cancel preview** stops it.

**Out of date** means that something changed after the preview: the changes or the random seed on the screen, the active data or the parameter set. Press **Preview** again; the new one replaces the one before.

A preview is not a [run](../concepts.md#run-the-answer-kept-unchanged). Only you see it, it appears in no list, and it cannot be exported, compared or linked to. It is deleted when you leave the page, or after 15 minutes if the browser stops reading it, for example on a sleeping computer. For a report or a decision, use **Save and run**.

## What has an effect today

On data with a parameter set, a scenario runs with the same model as the current situation, on the same draws, so its results compare with it, with intervals. The model applies closed edges, capacity changes, new facilities and network changes. A capacity change counts only when its input limits the facility: home care limited by staff does not change when you add places. The run page lists the changes it applied.

A network change is a new edge between two nodes, or a change of the travel time or speed of an edge for one mode. Slower roads are such changes, in percent. The editor has no fields for the others yet; a scenario that contains them keeps them when you save.

**Travel times (without traffic and parking)** on the run page opens a second run of the scenario, with the diagnostic model. It shows the minutes to the nearest facility before and after the scenario, and lists each change under the spatial units it touches. Use it to see why a result changed.

A change of an edge applies in both directions. A speed in km/h needs the length of the edge, and new edges have none: give such a change in percent or in minutes.

Walking times are for flat ground: the platform adds the slope, uphill and downhill. A new edge takes its slope from the elevation of its two nodes, in a straight line between them; without elevations in the data it counts as flat.

Other changes are **recorded only** (καταγράφεται μόνο): saved, listed and shown on the run page, with no effect on results:

- the disruption severity of a facility (no method turns it into lost capacity);
- population changes (they have no fields in the editor; scenarios that contain them keep them when you save).

When a scenario combines interventions and disruptions, the platform applies the interventions first and the disruptions after.

## Data version

A scenario is created against one data version ("Version 1, created against data 1.0.0, owner demo-analyst"). A run always uses the **active** data; when they differ, the page says so next to the buttons. See [Data packages and updates](data-updates.md).
