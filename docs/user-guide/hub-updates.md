# Working with the hub

> Describes platform version **0.2**. For the municipality: what you send to the hub, what you receive, and how an update arrives. The hub's own screens are in [Hub](hub.md).

Your installation gets its official data from the **hub** (κεντρική εγκατάσταση). The hub never connects to your installation: your installation contacts the hub, or you exchange files. An administrator imports every new package after a preview.

A **package** is what holds; a **scenario** is a change you test; a **submission** is a correction you propose to the hub. A submission never changes your data: if the hub approves it, it comes back inside the next package.

## What you send

- **Your facilities**, in the hub's import template (XLSX with instructions in Greek and English, CSV or GeoPackage): name, coordinates, type, services with their capacity, opening hours, status, data quality and source. Addresses are not geocoded. Opening hours in the template's format (for example `Mo-Fr 08:00-16:00; Sa 09:00-13:00`) are used hour by hour; see [Facility import](../data-processing/facility-import.md#opening-hours).
- **Corrections and new facilities**: ask the hub for your current facilities in the template, edit the file and send it back. Rows keep their permanent id (`HF-…`), so the hub sees which fields changed.
- **Never personal data.** Facilities are organisations: no staff names, personal phones or personal e-mails. Such columns are dropped and listed in the report. A switchboard number and a generic e-mail (`info@…`) are fine.

- **Values of the parameter set** you change on the [Parameters](parameters.md) page, with their source. They are sent when you save them ([below](#parameter-values)). Values marked **Computed from our own operation data** are never sent.

Only this reference data leaves your installation. Data about people or individual requests, and scenario results, never leave it ([ADR 0014](../adr/0014-upward-data-flow.md)).

## Submissions

Analysts and administrators have **Submissions** in the menu; viewers do not.

![Submission checked locally](../uat/screenshots/02-hub-onboarding/41-submission-local-report.png)

1. **New submission from a file**: choose one of your core municipalities and the template file, tick **corrections** or **complete list**, and click **Check locally**. Or **New submission with the form**: choose a facility and fill only what changes.
2. Your installation runs **the hub's own checks** on your active package and shows the **validation report** and the **preview of changes**. Personal-data columns are dropped before anything is sent. A file that changes nothing cannot be sent.
3. **Send to the hub.** The worker sends it. If the hub cannot be reached, the submission stays **sent** and is tried again later; **Check now** tries at once. The reason is under **Technical details**.
4. Follow its **status**: draft → sent → received → pending review → approved (or rejected, with the hub's comment) → published in a version → imported. If the hub's checks fail, it is **rejected by validation**. You can **withdraw** it until a hub administrator presses **Start review**.
5. If the hub changed a facility after your package, it decides for each conflicting change whether to **apply your change** or **keep its value**; your submission page shows which.

![Status of submissions](../uat/screenshots/02-hub-onboarding/50-submission-statuses.png)

The hub sees your user only as a **pseudonymous id** (`u-…`) and the role.

Without a network path to the hub, use **Export submission file** and give the signed file to the hub team. The installation token is enough to sign it. When automatic contact is off (`SOLIDARITYNODE_HUB_SYNC=false`), **Send to the hub** is not offered, only **Export submission file**.

### Parameter values { #parameter-values }

Saving on the [Parameters](parameters.md) page makes the submission by itself: the new value applies in your installation at once, and what changed is proposed to the hub. Without a connection to the hub the submission stays a **draft**, which you can export as a file.

Its page shows each proposed value next to the package's, both with their range. **History of changes** on the Parameters page shows the status of each submission. If the hub approves it, the value is the default of the next package.

If you mark a value as **Computed from our own operation data** after it was sent, its submission is withdrawn with the next check of the hub, unless the hub has already started its review. Its other values are proposed again.

Some values stand only together: when the staff of a service go to the residents, the service needs both time limits of the staff's trip. A change therefore takes along the earlier values it needs, if the package does not have them yet. If one of those is **local only**, the change is not proposed.

If the hub's checks refuse a submission, correct or remove the value they name: then the rest is proposed again.

## Connection to the hub (administrators)

![New version available](../uat/screenshots/02-hub-onboarding/51-new-version-available.png)

**Admin** → **Connection to the hub** shows whether a hub and a token are configured (never the token itself), the last contact and the last problem. **New version available** lists packages the hub published for your study area. **Download** fetches one, checks it and opens the **import preview**; **Confirm import** imports it, and the submissions it contains become **imported**.

### When the hub issues a new token

The hub team gives your administrator an **installation token** (`sn_inst_<installation id>_<secret>`) over a safe channel. A new token replaces the old one at once. `make check-config` refuses a token without the installation id: ask the hub team for a new one.

1. Put it in `.env` on your server, next to the hub's address:

   ```bash
   SOLIDARITYNODE_HUB_URL=https://hub.example.org/api
   SOLIDARITYNODE_HUB_TOKEN=sn_inst_…
   ```

2. Restart the services:

   ```bash
   make up
   ```

3. **Admin** → **Connection to the hub** → **Check now**. **Last contact** shows the time and **Registered as** your installation. "Missing, unknown or revoked installation token" means the token was mistyped or replaced.

`SOLIDARITYNODE_HUB_SYNC_SECONDS` (default 300) sets how often the worker checks the hub; see [configuration](https://github.com/SolidarityNode/snode/blob/main/CONTRIBUTING.md#configuration).

## What you receive

A **data package**, a `.zip` named after your study area and version (for example `study-area-a-1.1.0.zip`). It holds your municipality (core) and its neighbours (buffer): spatial units, population by group, network, facilities, the data quality and coverage of each layer, licences, processing notes and a changelog. Every feature keeps its id across versions.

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

The hub publishes a new version when your data changes, and when a **neighbouring municipality** in your buffer is onboarded or corrected. Your administrator imports it as in [Data packages and updates](data-updates.md). When a neighbour's facilities arrive, the **edge-effect warning** disappears for your spatial units next to it.

`1.1.0` adds or changes data; `1.0.1` only corrects errors. Earlier versions stay in your installation, and runs keep the version they used.
