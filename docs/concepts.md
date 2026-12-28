# How SolidarityNode works: the main ideas

For municipal staff: analysts, viewers and administrators. Words in **bold** are the names you
see on screen.

## The short version

- A **data package** says *what is true*: the official data of the study area.
- A **scenario** asks *what if*: a hypothesis on top of that data.
- A **run** computes the answer: one scenario on one version of the data, kept unchanged
  forever.

## Data package: what is true

A data package holds the official, shared data of the study area: the spatial units and their
population by social group, the facilities and the services they offer, and the road network.

- It is **built and published by the hub**, from official and open sources ([Working with the
  hub](user-guide/hub-updates.md)).
- It is **imported only by an administrator** (**Admin** → **Data packages**).
- Every import is a new **data version**; one is **active**, and earlier ones are kept.
- The **Study area** page shows the active version, its licences and the quality of each layer.

To try a change, write a **scenario**. If the data itself is wrong, send the correction to the
hub: it arrives in the next data version, for everyone.

## Scenario: what if

A scenario is a hypothesis: a list of changes on top of the data. Examples: "road E02 is
closed", "facility F3 has one more staff member", "a new community centre opens at node N-B2".

- It never changes the data; it only describes changes relative to it, and is checked against
  the active data version.
- It has an **owner** and a **visibility**: **private** (its owner and administrators) or
  **shared** (every user).
- Every save is a new **version**; earlier versions stay.
- Some changes are **recorded only** (disruption severities, population): saved and listed,
  with no effect on results.

## Run: the answer, kept unchanged

A run is one execution of one scenario version on one data version.

- It records everything needed to repeat it: scenario, data, code, model, seed and settings.
- It **never changes** after it finishes. The same inputs again open the existing run.
- Results come with their uncertainty: a central value (the median) and an interval.
- Runs of the current situation and of scenarios use the **accessibility model**, when the data
  have a parameter set. Runs of the **diagnostic model**, which only checks that the platform
  works, say so on their page. All data are synthetic, so no result describes a real place.

## The method behind the results

The platform is built for a method in four parts, one per research paper: accessibility and
capacity, hidden need, vulnerability, and resilience. Which steps it computes today is in the
[method overview](specs/method-status.md); the method itself is in the
[specifications](specs/README.md).

**The unit of analysis.** Every quantity belongs to one spatial unit, one social group, one
service and one period of time: for example, older people in spatial unit A3, home care, in a
typical week. Groups overlap (an older person may also have limited mobility), so their numbers
are never added together.

**Three kinds of variable.** The method keeps them apart:

- **Inputs**: data from the package, such as population or the places of a facility.
- **Uncertain parameters**: values known only within a range, such as the share of a group that
  uses a service. A run draws them many times; this gives the interval of each result.
- **Computed values**: what the model calculates from inputs and parameters, such as travel
  times.

The changes in a scenario, such as a closed road, are settings of the scenario, not variables.

**Why a service gap is high.** The same draws that give the interval also explain the result. The
platform counts how often demand is high, access is low or the capacity in reach is low in the
draws with a high service gap. This says what goes together with a high service gap, not what
causes it.

**Vulnerability, resilience and risk are different things.**

- **Vulnerability**: what a group loses when a disruption hits, given how susceptible the group
  is and what alternatives it has.
- **Resilience**: how the service a group receives falls and recovers over time after a
  disruption.
- **Risk**: vulnerability weighted by how likely each disruption is.

## When the data is updated

A **baseline run** is queued on the new data, every scenario is **checked again** (one that names
something that no longer exists shows **Needs attention**), and existing runs keep the data they
used. Details: [Data packages and updates](user-guide/data-updates.md).

## Who does what

| Role | Can |
| --- | --- |
| **Viewer** | See shared scenarios and their runs: results, map, table, exports. Cannot create, edit or run scenarios; to see results of a scenario that was never run, ask an analyst to run it. |
| **Analyst** | Everything a viewer can, plus create, edit, run, duplicate and share their own scenarios, run the baseline, and submit facility corrections and parameter values to the hub. |
| **Administrator** | Everything an analyst can, on every scenario (including other users' private ones) and every submission, plus manage users, import data packages and choose the active data version, and see the connection to the hub. |
| **Hub** (outside your installation) | Onboards municipalities, curates their facilities, builds and publishes data packages; receives **submissions** (proposed corrections of facilities and values of the parameter set) from municipal installations and decides on them ([Hub](user-guide/hub.md), [Working with the hub](user-guide/hub-updates.md)). |

A **package** is what holds, a **scenario** is what if, and a **submission** is a proposed correction to the hub: it changes nothing in your data package until it returns in the next one.
