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
- Some changes are **recorded only** (road travel times, new roads, population): saved and
  listed, with no effect on results.

## Run: the answer, kept unchanged

A run is one execution of one scenario version on one data version.

- It records everything needed to repeat it: scenario, data, code, model, seed and settings.
- It **never changes** after it finishes. The same inputs again open the existing run.
- Results come with their uncertainty: a central value (the median) and an interval.
- Results come from a **diagnostic model** that only checks that the platform works. They are
  not research results, and every page says so.

## When the data is updated

A **baseline run** is queued on the new data, every scenario is **checked again** (one that names
something that no longer exists shows **Needs attention**), and existing runs keep the data they
used. Details: [Data packages and updates](user-guide/data-updates.md).

## Who does what

| Role | Can |
| --- | --- |
| **Viewer** | See shared scenarios and their runs: results, map, table, exports. Cannot create, edit or run scenarios; to see results of a scenario that was never run, ask an analyst to run it. |
| **Analyst** | Everything a viewer can, plus create, edit, run, duplicate and share their own scenarios, run the baseline, and submit facility corrections to the hub. |
| **Administrator** | Everything an analyst can, on every scenario (including other users' private ones) and every submission, plus manage users, import data packages and choose the active data version, and see the connection to the hub. |
| **Hub** (outside your installation) | Onboards municipalities, curates their facilities, builds and publishes data packages; receives **submissions** (proposed corrections of facilities) from municipal installations and decides on them ([Hub](user-guide/hub.md), [Working with the hub](user-guide/hub-updates.md)). |

A **package** is what holds, a **scenario** is what if, and a **submission** is a proposed correction to the hub: it changes nothing locally until it returns in a package.
