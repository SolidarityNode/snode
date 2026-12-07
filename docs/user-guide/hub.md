# Hub

> Describes platform version **0.2** (hub onboarding). For the hub team, which prepares data for all municipalities. Screenshots come from the [UAT 02](../uat/02-hub-onboarding.md) walk-through on synthetic data.

The **hub** (κεντρική εγκατάσταση) is the same software as a municipal installation, run with `DEPLOYMENT_MODE=hub`. It keeps national **raw sources**, **onboards** municipalities one by one, curates their **facilities**, and **publishes data packages** that municipal installations import ([Concepts](../concepts.md), [Working with the hub](hub-updates.md) for the municipality's side). The menu has **Onboarding**, **Sources**, **Facilities**, **Coverage**, **Study areas and packages**, **Installations** (administrators), **Admin** (users) and **Health**; a "hub" badge next to the name says which role you are using.

```mermaid
flowchart LR
    S["Sources<br/>register files"] --> O["Onboarding<br/>base step per municipality"]
    O --> F["Facilities<br/>import, check, approve"]
    F --> C["Coverage<br/>what is missing"]
    F --> P["Study areas<br/>publish a package"]
    P --> M["Municipal installation<br/>imports it"]
    M -. "submission<br/>(proposed correction)" .-> F
```

| Who | Can |
| --- | --- |
| **Viewer** | see everything: sources, onboarding, coverage, facilities and their history, study areas, packages |
| **Analyst** | also upload facility files and propose manual edits (they wait for approval) |
| **Administrator** | also register sources, run the base step, change the onboarding status, approve or reject changesets (including submissions from municipal installations), create study areas, publish packages, register installations and their tokens, manage users |

## Sources

![Sources](../uat/screenshots/02-hub-onboarding/03-sources.png)

A **raw source** is a versioned file: boundaries, spatial units, network, population, groups, services (and DEM, public transport or other files, which are stored but not processed yet). Registering one only **stores** it with its SHA-256 checksum and checks its structure (tables and columns, or the CSV header); nothing is processed. Fill in name, layer type, version or download date, coverage, licence, attribution and the processing note (`DP-NNN`). Registering the same file again with the same name and version changes nothing; different content under the same version is refused: register it as a new version. A network may give **one-way edges**, as times per direction or as a direction field with OSM, ArcGIS, INSPIRE or QGIS values ([Networks in QGIS](../data-processing/network-qgis.md)); without one, every edge has the same time both ways and the report says so. Large files can also be registered from the terminal:

```bash
make hub-register-source FILE=/path/boundaries.gpkg NAME="National boundaries" LAYER=boundaries SOURCE_VERSION=2026-11 LICENCE=CC-BY-4.0 ATTRIBUTION="Source agency" NOTE=DP-003
```

## Onboarding

![Onboarding list](../uat/screenshots/02-hub-onboarding/01-onboarding-list.png)

The **Onboarding** list shows every municipality of the latest boundaries source with its status:

| Status | Meaning |
| --- | --- |
| not started | nothing done yet (a municipality may already have base data as the buffer of a neighbour) |
| base data ready | the base step succeeded |
| facilities in progress | at least one facility changeset was approved |
| in review | an administrator marked it ready for review |
| published | a package with it as core municipality was published |

**Start onboarding** queues the **base step**: for the municipality plus its buffer it clips boundaries, spatial units, population and network from the latest sources, gives every feature its permanent id (the official code where one exists), and runs the checks. It runs in the background; the municipality page shows its progress and a **Cancel** button (a cancelled or failed step stores nothing). Running it again with the same sources changes nothing. Onboarding a neighbour later reuses everything already there: only new features are added.

![Municipality page with the base-step report](../uat/screenshots/02-hub-onboarding/02-municipality-base-report.png)

The municipality page shows the **validation report** of the base step (errors, warnings, information: reprojection, invalid geometries, one-way edges per mode, network parts per mode, units that can reach the network but not come back or the reverse (check the one-way edges), population totals, the nearest-node rule for units), the sources it used with versions and checksums, the status history (who and when), and buttons to mark it **ready for review** or send it back. The buffer rule is configurable and its definition is an open question (OQ-28).

## Facilities

On **Facilities**, choose an onboarded municipality. Download the **import template** (XLSX with instructions in Greek and English, CSV, or GeoPackage) or the **current facilities** in the template, to extend or correct them. The columns and checks are described in [Facility import](../data-processing/facility-import.md). **Facilities are organisations, not people**: never enter names, personal phone numbers or personal e-mails.

1. Choose the file, state its source (and licence, attribution, a comment), tick **corrections** if the file only fixes errors, and **complete list** only if facilities missing from the file must be closed. Click **Check the file**.
2. Read the **validation report**. Errors (missing name, unknown service, wrong unit, point outside the municipality …) block the approval: fix the file and upload it again. Personal-data columns are dropped and listed as warnings.

   ![Validation report with errors](../uat/screenshots/02-hub-onboarding/05-validation-report-errors.png)

3. Read the **preview of changes**: facilities added (they get an id such as `HF-000001` when approved), updated (each changed field with its old and new value) and closed.

   ![Changeset preview](../uat/screenshots/02-hub-onboarding/07-changeset-preview.png)

4. An administrator **approves** or **rejects** it. For a complete list, the approval asks you to type how many facilities will be closed. Nothing is deleted: a closed facility keeps an end date.

Each facility has a page with its **history** (every approved change with author, approver, date, source and the fields changed) and a form to **edit** or **close** it; the form creates a changeset like an import. **Add a facility by hand** does the same for a new one.

![Facility history](../uat/screenshots/02-hub-onboarding/08-facility-history.png)

## Coverage

![Coverage matrix](../uat/screenshots/02-hub-onboarding/04-coverage-matrix.png)

The **coverage matrix** shows, per municipality and layer, **missing**, **estimated**, **open data** or **verified by the municipality** (the worst quality among the layer's features), with the source version or last changeset and the last update. Filter onboarded or not onboarded municipalities. Public transport and susceptibility indicators stay missing in this version. The same matrix goes into every package.

## Study areas and packages

![Study areas, publishing and updates](../uat/screenshots/02-hub-onboarding/09-study-areas-publish-propagation.png)

A **study area** is registered for each municipal installation: an id (it becomes the package id, for example `study-area-a`), a name, the core municipalities and the buffer rule. Its buffer municipalities are shown.

**Publish** assembles the next version in the background: `1.0.0` first, then a **minor** version (1.1.0) for additions, closures or updates, or a **patch** version (1.0.1) when the changes are only corrections. The package holds core and buffer features, coverage, sources with licences, processing notes, the processing records behind it and a changelog (written in English, as package data); it is checked with the installation's own import checks before it counts as published. Published packages never change. **Download** gives the `.zip` to send to the municipality, or from the terminal:

```bash
make hub-export-package STUDY_AREA=study-area-a VERSION=1.1.0 OUT=exports
```

**Update available** lists the study areas whose next package would differ from their last one, for example when a neighbour in their buffer was onboarded or a facility changed, with a draft changelog. Publishing their new version is always your decision.

## Installations and submissions

![Installations](../uat/screenshots/02-hub-onboarding/46-hub-installations.png)

**Installations** (administrators only) is the registry of municipal installations. **Register an installation** with a name and the one study area it serves; its **installation token** is shown **once**: give it to the installation's administrator over a safe channel ([what they do with it](hub-updates.md#when-the-hub-issues-a-new-token)). The hub keeps only a hash of it. **Issue new token** replaces it at once (the old one stops working); **Revoke** stops it. **Last contact** shows when the installation last called the hub, and from which address.

An installation can submit facility changes only for the **core** municipalities of its study area, and download only that study area's packages. Its submissions arrive under **Submissions received** (and in the municipality's changesets on **Facilities**), already checked again by the hub with the same checks as a file import:

![Review of a submission with a conflict](../uat/screenshots/02-hub-onboarding/48-hub-review-conflict.png)

- **Source** says which municipality, installation, pseudonymous user (`u-…`) and role sent it, the package version it was based on, and whether it came as an **offline file**.
- Reading a submission changes nothing: the municipality can still withdraw it. **Start review** (administrators) records who started it and when; only then do **Approve** and **Reject** appear, and from then on the municipality can no longer withdraw it.
- A **conflict** is a change to a facility that the hub also changed after the municipality's package: the box shows the value in the municipality's package, the value in the hub now and the proposal. Choose **apply the municipality's change** or **keep the hub's value** for each before **Approve**. The municipality sees what you chose and your **comment**.
- A submission whose own checks fail in the hub is **rejected by validation** at once; a reject needs no conflict decisions.

**Offline submission file**: for installations without a network path to the hub, upload the signed `.zip` they exported. It is checked with the installation's key and then treated like a submission sent over the network, marked offline.
