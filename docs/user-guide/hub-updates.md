# Working with the hub

> Describes platform version **0.2**. For the municipality: what you send to the hub, what you receive, and how an update arrives. The hub's own screens are in [Hub](hub.md).

Your installation gets its official data from the **hub** (κεντρική εγκατάσταση). The hub never connects to your installation: your installation contacts the hub (or you exchange files), and an administrator imports every new package after a preview.

A **package** is what holds (the official data you run on); a **scenario** is what if (a change you test); a **submission** is a proposed correction to the hub. A submission never changes your data: if the hub approves it, it comes back to you inside the next package.

## What you send

- **Your facilities**, in the hub's import template (XLSX with instructions in Greek and English, or CSV, or GeoPackage): name, location (coordinates; addresses are not geocoded), type, services with their capacity (places, staff, throughput in the unit of each service), opening hours (in the template's format, for example `Mo-Fr 08:00-16:00; Sa 09:00-13:00`, so that they can be used hour by hour; other text is kept and reported), status, data quality, and the source. See [Facility import](../data-processing/facility-import.md#opening-hours).
- **Corrections and new facilities** later: ask the hub for the current list of your facilities in the template, edit it and send it back. Rows keep their permanent id (`HF-…`), so the hub sees exactly which fields changed.
- **Never personal data.** Facilities are organisations, not people: no names of staff or responsible persons, no personal phones or e-mails. The hub drops such columns and lists them in its report. A switchboard number and a generic e-mail (`info@…`) are fine.

**What may leave your installation** is reference data about organisations (facilities). Data about people or about individual requests (for example the request log of the Paper 4 pilot) never leaves it, and neither do scenario results ([ADR 0014](../adr/0014-upward-data-flow.md)).

## Submissions

Analysts and administrators have **Submissions** in the menu; viewers do not.

![Submission checked locally](../uat/screenshots/02-hub-onboarding/41-submission-local-report.png)

1. **New submission from a file**: choose one of your core municipalities and the template file (the current facilities come from the hub as before), tick **corrections** or **complete list** as on the hub, and click **Check locally**. Or **New submission with the form**: choose a facility of your active data and fill only what changes.
2. Your installation checks it **with the hub's own checks**, on your active package, and shows the **validation report** and the **preview of changes**. Personal-data columns are dropped here, before anything is sent. Fix errors in the file and check it again. A file that would change nothing cannot be sent or exported; the page says so.
3. **Send to the hub.** The worker sends it (it never waits in your browser). If the hub cannot be reached, the submission stays **sent** and is tried again later (first after a minute, then less often); **Check now** tries at once. The page then says "The hub could not be reached. Try again later."; the technical reason (for example a name that does not resolve) is under **Technical details**.
4. Follow its **status** in the list: draft → sent → received → pending review → approved (or rejected, with the hub's comment) → published in a version → imported. The hub checks it again; if its own checks fail, it is **rejected by validation**. You can **withdraw** it until a hub administrator presses **Start review** (reading it does not count); after that the hub refuses and the history says so. A withdrawn submission shows no conflict any more: nothing is left to decide.
5. If the hub changed a facility after your package, the hub decides for each conflicting change whether to **apply your change** or **keep its value**; your submission page shows which.

![Status of submissions](../uat/screenshots/02-hub-onboarding/50-submission-statuses.png)

The hub sees your user only as a **pseudonymous id** (`u-…`) and the role; only administrators of your installation see who it is (**Admin** → **Connection to the hub**).

Installations without a network path to the hub use **Export submission file** and give the signed file to the hub team, who upload it on their side. For a **complete list**, type the number of facilities that will be closed first, as for **Send to the hub**. The installation token is enough to sign the file: the installation never needs to have reached the hub. **Withdraw** on an exported file that the hub has not acknowledged withdraws it here at once; if the file still reaches the hub, the hub team decides on it like any other.

When automatic contact is switched off (`SOLIDARITYNODE_HUB_SYNC=false`), **Send to the hub** is not offered: the submission page says so and offers **Export submission file**.

## Connection to the hub (administrators)

![New version available](../uat/screenshots/02-hub-onboarding/51-new-version-available.png)

**Admin** → **Connection to the hub** shows whether a hub is configured, whether an installation token is present (never the token itself), the last contact and the last check, and the last problem. **New version available** lists package versions the hub published for your study area; **Download** fetches one (and checks its SHA-256) and opens the usual **import preview**; **Confirm import** imports it. Submissions included in it become **imported**.

### When the hub issues a new token

The hub team registers your installation once and gives your administrator an **installation token** over a safe channel (it is shown to them only once). A new token replaces the old one at once. A token has the form `sn_inst_<installation id>_<secret>`: the id lets your installation sign offline files without ever having reached the hub. A token without the id (issued by an earlier development build) is refused by `make check-config`: ask the hub team for a new one.

1. Put it in `.env` on the server of your installation, next to the hub's address:

   ```bash
   SOLIDARITYNODE_HUB_URL=https://hub.example.org/api
   SOLIDARITYNODE_HUB_TOKEN=sn_inst_…
   ```

2. Restart the worker and the backend so they read it:

   ```bash
   make up
   ```

3. Check the connection: **Admin** → **Connection to the hub** → **Check now**. After a few seconds **Last contact** shows the time and **Registered as** shows your installation and study area. "Missing, unknown or revoked installation token" means the token was mistyped or replaced again.

`SOLIDARITYNODE_HUB_SYNC=false` switches automatic contact off (offline installations); `SOLIDARITYNODE_HUB_SYNC_SECONDS` (default 300) sets how often the worker checks. The settings are listed in [CONTRIBUTING](https://github.com/SolidarityNode/snode/blob/main/CONTRIBUTING.md#configuration).

## What you receive

A **data package**, a `.zip` file named after your study area and version (for example `study-area-a-1.1.0.zip`). It contains your municipality (core) and its neighbours (buffer), their spatial units, population by group, network and facilities, the data quality and coverage of every layer, licences, processing notes and a changelog. Every feature keeps the same id in every version.

## How an update arrives

```mermaid
sequenceDiagram
    actor M as Municipality
    participant H as Hub
    actor A as Your administrator
    participant I as Your installation
    M->>I: Submissions → check locally, send
    I->>H: submission (worker; or an offline file)
    H->>H: check again, preview, approve (conflicts resolved)
    H->>H: new package version (for example 1.1.0)
    Note over H: also when a neighbour in your buffer is onboarded
    I->>H: next check: new version available
    A->>I: Admin → Download, preview, confirm import
    I->>I: new active data version, baseline run, scenarios checked again; submission imported
```

1. The hub publishes a new version when your data changes, and also when a **neighbouring municipality** in your buffer is onboarded or corrected: its facilities then appear in your package as buffer facilities.
2. Your administrator imports it as in [Data packages and updates](data-updates.md): **Admin** → **Download** under **New version available** (or upload the `.zip`, or `make import-package PKG=<file>`), read the preview (added, changed and closed features, coverage changes), confirm.
3. When a neighbour's facilities arrive, the **edge-effect warning** (OQ-28) disappears for your units next to it: the platform no longer assumes facilities are missing there.

The version number tells you what kind of update it is: `1.1.0` adds or changes data, `1.0.1` only corrects errors. Earlier versions stay in your installation, and runs keep the version they used.
