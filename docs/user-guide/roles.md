# Roles

> Describes platform version **0.2**.

| Role | Greek | Can |
| --- | --- | --- |
| **Viewer** | θεατής | See shared scenarios and their runs: results, map, table, exports. Cannot create, edit or run scenarios. |
| **Analyst** | αναλυτής | Everything a viewer can, plus create, edit, run, duplicate and share their own scenarios, run the baseline, and make **submissions** of facility corrections to the hub (and withdraw their own). |
| **Administrator** | διαχειριστής | Everything an analyst can, on every scenario (including other users' private ones) and every submission, plus manage users, import data packages and choose the active data version, see the **connection to the hub**, download new package versions from it, and see which user each pseudonymous id stands for. |
| **Hub** (outside your installation) | | Builds and publishes data packages; receives submissions (proposed corrections) and decides on them ([Working with the hub](hub-updates.md)). |

A **package** is what holds, a **scenario** is what if, and a **submission** is a proposed correction to the hub. Viewers do not see submissions.

**Private** scenarios are visible to their owner and to administrators; **shared** scenarios to every user. A run inherits the visibility of its scenario: a run of a private scenario is "not found" for other users.

The same table, with the reasons, is in [Concepts](../concepts.md#who-does-what); the decision is [ADR 0015](../adr/0015-authentication-and-roles.md).
