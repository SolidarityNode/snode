# Admin

> Describes platform version **0.2**. For administrators only; other users see "This page is for administrators."

New installation? Start with [First steps for the municipal administrator](onboarding.md): first administrator, users, first import and rollback, sign-in locks, in order.

## Data packages

![Preview of a data package before import](../uat/screenshots/01-platform/11-admin-preview.png)

- **Active data**: the data version that new scenarios and runs use.
- **Imported versions**: every version ever imported. Earlier ones are **kept** for their runs; **Make … active again** goes back to one (rollback).
- **Packages available on the server**, or **upload a package archive** (.zip, .tar.gz).
- **Preview** shows, before anything is imported: whether it is new, an update or already imported; the changes per layer (added, changed, closed, unchanged features); coverage changes; the **parameter set** of the package (how many values, how many service configurations, how many are placeholders), or that it has none; the package changelog; and any validation problems (in English, since they quote file and column names).
- A package of **another study area** than the active data is marked in red at the top of the preview: importing it replaces the whole active data set, and **Confirm import** stays greyed out until you type the package id shown there.
- **Confirm import** imports it in one step. The new version becomes active, a **baseline run** is queued, and scenarios that refer to closed or missing features are listed.

![After the import](../uat/screenshots/01-platform/12-admin-imported.png)

**Connection to the hub** (between the active data and the imported versions) shows whether a hub is configured and reachable, offers **Download** when the hub published a new version for your study area (it then opens the same preview), and lists which user each pseudonymous id sent to the hub stands for. What to do when the hub issues a new token: [Working with the hub](hub-updates.md#when-the-hub-issues-a-new-token).

What this means for everyone else: [Data packages and updates](data-updates.md). From a terminal, the same actions are `make import-package PKG=…` and `make activate-version VERSION=…`.

## Users

- **New user**: e-mail address, name and role (viewer, analyst, administrator). The user receives a welcome e-mail with a sign-in link and code; there are no passwords ([Signing in](login.md)).
- In a user's row: change the **role**, **Block** or **Unblock** them, or **Edit** the name and e-mail address. Blocking, and a new address, end the user's open sessions.
- You cannot demote or block yourself, and the last active administrator can never be demoted or blocked.
- The first administrator of a new installation is created in a terminal with `make create-admin`. If e-mail does not work, `make login-link EMAIL=…` prints a one-time sign-in link.

Roles are explained in [Roles](roles.md).

## Results storage

"N samples file(s) for N run(s): … MB; free on the results volume: … MB."

The table **Runs with samples** lists each run with its data version, the size of its samples file and until when its samples are kept. Samples are deleted **30 days** after they are written (`SOLIDARITYNODE_SAMPLES_RETENTION_DAYS`); results and summaries stay, and anyone who can see the run can recompute them ([The run page](run.md#samples-are-kept-30-days)). Tick **Keep** to keep a run's samples with no expiry date; only administrators can. To delete expired samples at once, rather than wait for the worker's hourly check, run `make expire-samples` (`DRY_RUN=1` only lists them; `DAYS=0` treats every unkept run as expired, for tests).

Back up the database and the results volume together (a backup guide is not written yet; see the [changelog](../../CHANGELOG.md)).
