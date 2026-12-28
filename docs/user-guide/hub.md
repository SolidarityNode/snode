# Hub

> Describes platform version **0.2**. For the hub team, which prepares data for all municipalities. Screenshots: [UAT 02](../uat/02-hub-onboarding.md), synthetic data.

The **hub** (κεντρική εγκατάσταση) keeps national **raw sources**, **onboards** municipalities, curates their **facilities** and **publishes data packages** that municipal installations import ([Working with the hub](hub-updates.md) is the municipality's side). A "hub" badge next to the name shows the role.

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
| **Viewer** | see everything |
| **Analyst** | also upload facility files and propose edits of facilities and roads (they wait for approval) |
| **Administrator** | also register sources, run the base step, change the onboarding status, approve or reject changesets and submissions, create study areas, publish packages, register installations, manage users |

## Sources

![Sources](../uat/screenshots/02-hub-onboarding/03-sources.png)

A **raw source** is a versioned file: boundaries, spatial units, network, population, settlements, origins, groups, services or public transport (DEM and other files are stored but not processed). Registering it **stores** it and checks its structure; nothing is processed. Give name, layer type, version, coverage, licence, attribution and the processing note (`DP-NNN`). The same name and version with other content is refused: register a new version.

The spatial units may have a column `total_population` with **all residents** of each unit, not only those of the groups. The accessibility model needs it, because all residents compete for the same places. A source without the column is accepted with a warning.

An **origins** source is optional. It says where the residents of each spatial unit live, for example in a village and a hamlet, so that travel times start from there and not from one point per spatial unit. It is a GeoPackage of points, one per place, with these columns:

| Column | Content |
| --- | --- |
| `origin_id` | a code of its own, the same in every version |
| `unit_id` | the spatial unit, by its code in the hub |
| `node_id` | the node of the road network next to the place |
| `population_share` | the share of the spatial unit's residents who live there, above 0 and up to 1; the shares of a spatial unit sum to 1 |
| `name` (optional) | the name of the place |

A network may mark **one-way edges**, as times per direction or as a direction field ([Networks in QGIS](../data-processing/network-qgis.md)); without them, every edge has the same time both ways. **Walking times are for flat ground**: the platform adds the slope, from the elevation of the nodes. Large files can be registered from the terminal:

```bash
make hub-register-source FILE=/path/boundaries.gpkg NAME="National boundaries" LAYER=boundaries SOURCE_VERSION=2026-11 LICENCE=CC-BY-4.0 ATTRIBUTION="Source agency" NOTE=DP-003
```

## Onboarding

![Onboarding list](../uat/screenshots/02-hub-onboarding/01-onboarding-list.png)

| Status | Meaning |
| --- | --- |
| not started | nothing done yet (base data may exist as a neighbour's buffer) |
| base data ready | the base step succeeded |
| facilities in progress | at least one facility changeset was approved |
| in review | an administrator marked it ready for review |
| published | a package with it as core municipality was published |

**Start onboarding** runs the **base step** in the background: for the municipality and its buffer it clips boundaries, spatial units, population and network from the latest sources, gives every feature its permanent id and runs the checks. **Cancel** stores nothing. A rerun with the same sources changes nothing; onboarding a neighbour adds only new features.

![Municipality page with the base-step report](../uat/screenshots/02-hub-onboarding/02-municipality-base-report.png)

The municipality page shows the **validation report** (errors, warnings, information), the sources used, the status history and the buttons **ready for review** and back. The report lists, among others, one-way edges and network parts per mode, and spatial units that reach the network but cannot come back, or the reverse: check the one-way edges there. A warning names edges that have a slope and different walking times per direction, because their slope may count twice: give their walking times for flat ground.

It also warns about **facilities linked to a far node**: another node of the road network is now nearer than the one the facility was linked to when it was imported, for example because its roads were missing then. The warning gives the distance to both. The base step does not change the facility: download the **current facilities** of its municipality and import them again.

A **postal code that spans two municipalities** is split at the boundary when people live on both sides: each part is a spatial unit of its own municipality, with its own residents. When the boundary crosses only uninhabited land, the postal code stays whole, in the municipality of its settlements. This needs a **settlements** source, with building blocks where there are any. The report lists the postal codes that were split and how their residents were shared; a share by residential area is an estimate ([DP-003](../data-processing/DP-003-hub-base-step.md), step 3a).

With an **origins** source, the base step checks the origins and stores them. It stops when the shares of a spatial unit do not sum to 1 or when a node is not in the network. It warns about spatial units without an origin: a data package needs origins for all its spatial units or for none, and **Study areas and packages** shows as an error which ones are missing. After a postal code is split, give the origins of each part, by the code of the part. To go back to one point per spatial unit, register a version of the source without rows and run the base step again ([DP-003](../data-processing/DP-003-hub-base-step.md), step 6a).

### Correcting a road

**Road network of this municipality**, on the municipality page, shows its road edges on a map and in a list. Choose one to see how it is drawn, its history and a form. For walking and for car, the form takes:

- the **direction**: both ways, one-way from one node to the other, or not usable;
- the **minutes** in each open direction, above 0.

A tick says whether **a scenario may close it**. **Create the changeset** shows the old and new values, and an administrator approves or rejects them, as for facilities. This is for corrections of the data, for example a road that really is one-way. To try a closure, use a [scenario](scenario-editor.md).

After the approval, the hub checks again whether every spatial unit can reach the network and come back, on foot and by car. The warnings appear in the changeset and on the municipality page. The study areas with this road show **Update available**.

A correction stays when the base step runs again, also with a new version of the network. The two directions of a mode stay together as you corrected them. The report warns in two cases:

- **The new version changed the direction or the minutes of a mode you corrected**, or whether the edge may be closed. The correction stays. Check the road, then correct it again. If the correction is still right, choose **Create the changeset** without changing a value: once it is approved, the warning stops.
- **The correction could not be kept**, because the new version draws the edge differently or no longer has it, or because nobody could use the road any more.

New roads, split edges and moved nodes come with a new version of the network source ([Networks in QGIS](../data-processing/network-qgis.md)).

## Facilities

Choose an onboarded municipality. Download the **import template** (XLSX with instructions in Greek and English, CSV or GeoPackage) or the **current facilities**, to extend or correct them ([Facility import](../data-processing/facility-import.md)). **Facilities are organisations, not people**: never enter names, personal phones or personal e-mails.

For each service the template takes the **places**, **staff**, **staff hours per week**, opening hours when they differ from the facility's, an optional **declared maximum per week** and the **services delivered per week**. Next to each capacity value goes its **source level**: facility data, declared by the municipality, regulatory data or expert estimate. Services delivered per week are what the facility actually gave in a typical week: a check, not its capacity.

1. Choose the file, give its source, tick **corrections** if it only fixes errors and **complete list** if missing facilities must close. Click **Check the file**.
2. Read the **validation report**. Errors block approval and name the row and the wrong value; a value without its source level is a warning; personal-data columns are dropped and listed.

   ![Validation report with errors](../uat/screenshots/02-hub-onboarding/05-validation-report-errors.png)

3. Read the **preview of changes**: added, updated (old and new value per field) and closed facilities.

   ![Changeset preview](../uat/screenshots/02-hub-onboarding/07-changeset-preview.png)

4. An administrator **approves** or **rejects** it. Nothing is deleted: a closed facility keeps an end date.

Each facility has a page with its **history** and a form to **edit** or **close** it; **Add a facility by hand** creates a new one. What you leave empty in the form keeps its value. Both make a changeset like an import.

![Facility history](../uat/screenshots/02-hub-onboarding/08-facility-history.png)

## Coverage

![Coverage matrix](../uat/screenshots/02-hub-onboarding/04-coverage-matrix.png)

The **coverage matrix** shows, per municipality and layer, **missing**, **estimated**, **open data** or **verified by the municipality**, with the version and last update. Public transport and susceptibility indicators are missing. The matrix goes into every package.

## Study areas and packages

![Study areas, publishing and updates](../uat/screenshots/02-hub-onboarding/09-study-areas-publish-propagation.png)

A **study area** is registered for each municipal installation: an id (the package id, for example `study-area-a`), a name, the core municipalities and the buffer rule.

The buffer rule **travel time** is the default. The package gets the facilities that the municipality's residents reach within the **time limit**, on foot or by car, and the spatial units of neighbouring municipalities that reach those facilities. Anything farther away does not change the municipality's results. The package also has the roads within the limit, so a neighbouring municipality may be listed in the buffer only for its roads. The limit is the largest upper value of the T₀ in the study area's **parameter set** (below), for residents and staff, on foot and by car. The hub setting (45 minutes unless changed) applies when there is no parameter set. When one of these T₀ is lognormal, it has no upper value: the limit is then the larger of the hub setting and the upper values of the other T₀. A limit given when the study area is created comes before both. The study area shows the limit and where it comes from, for example "limit 40 min (parameter set version 2)". It is written in the package, and the municipal installation warns when a T₀ exceeds it. The other two rules, whole neighbouring municipalities and spatial units within a distance, are alternatives.

The base step loads the area around a municipality with the time limit of the hub setting. When the limit of a study area is larger than the one the base step ran with, neighbours between the two may be missing from the hub. This holds for the study area's own municipalities and for every neighbour with a facility in the buffer. The study area then shows a **warning**, and so does the check of a parameter set. Set `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN` to the larger limit, restart the hub and click **Run the base step again** on the page of each municipality the warning names. Then look at the warning again: the new roads may bring facilities of one more neighbour into the buffer.

**Publish** assembles the next version in the background: `1.0.0` first, then a **minor** version (1.1.0) for additions, closures or updates, or a **patch** version (1.0.1) for corrections only. A package is checked with the installation's own import checks and never changes after publication. **Download** gives the `.zip` for the municipality, or from the terminal:

```bash
make hub-export-package STUDY_AREA=study-area-a VERSION=1.1.0 OUT=exports
```

**All residents.** Under the next version, the study area lists the spatial units without a number of all residents. The package can still be published, and its **Build report** lists them too, but a run with the accessibility model on it stops with a message. To add them, register a new version of the spatial units with the column `total_population` and run the base step again.

**Public transport.** Register a public transport feed in GTFS (a `.zip`) as a source of type **public transport**. It needs `stops.txt`, `routes.txt`, `trips.txt`, `stop_times.txt` and `calendar.txt`; a feed with dates only (`calendar_dates.txt` without `calendar.txt`) is refused, because it gives no typical week. When you publish, the latest feed is cut to the study area: stops outside the area are left out, and so are stops more than 400 m from the nearest road or path that can be walked. **Build report** under the package lists what was left out. A new feed version makes the study area **Update available**.

**Parameter set.** Each study area has its own parameter set: the values of the model's uncertain parameters (`values.csv`) and the service configuration (`services.csv`), in the format of [ADR 0021](../adr/0021-paper-1-parameter-sets.md). Under the study area, administrators choose both files and fill in the source their rows cite: name, version, licence and attribution. The `source` column of each row must be that name or the name of a source registered in the hub.

**Check** reads the files with the same rules as the import in a municipal installation. A wrong row is refused with a message that names its line. Nothing is saved yet.

Some rows may name a facility or area that the package does not have, for example a facility of another dataset. The check lists them, each with a **Keep line** box. A kept row is saved, but it enters a package only once its facility or area is in it; the study area lists the rows left out. Rows you do not tick are not saved.

**Save as version N** stores the set as a new version, which never changes. The next package carries the latest version in its `parameters/` folder, and its source is listed in the package. A new version makes the study area **Update available**, with the rows added, removed or changed. If it changes the buffer's time limit, the study area shows the new limit next to the last package's; the check of the files shows it too. Publishing it gives a minor version. **Versions of the parameter set** lists every version with its changes.

**Update available** lists study areas whose next package would differ, for example after a neighbour was onboarded, with a draft changelog. Publishing is always your decision.

## Installations and submissions

![Installations](../uat/screenshots/02-hub-onboarding/46-hub-installations.png)

**Installations** (administrators) registers municipal installations. **Register an installation** with a name and its study area; its **installation token** is shown **once**: give it to the installation's administrator over a safe channel ([what they do with it](hub-updates.md#when-the-hub-issues-a-new-token)). **Issue new token** replaces it at once; **Revoke** stops it. **Last contact** shows when and from where the installation last called.

An installation submits facility changes only for the **core** municipalities of its study area. Its submissions appear under **Submissions received**, checked again by the hub:

![Review of a submission with a conflict](../uat/screenshots/02-hub-onboarding/48-hub-review-conflict.png)

- **Source** names the municipality, installation, pseudonymous user (`u-…`), the package version it was based on, and whether it came as an **offline file**.
- **Start review** (administrators) records who started it; only then do **Approve** and **Reject** appear, and the municipality can no longer withdraw it.
- A **conflict** is a facility the hub also changed after the municipality's package: choose **apply the municipality's change** or **keep the hub's value** for each, then **Approve**. The municipality sees your choices and **comment**.
- A submission that fails the hub's checks is **rejected by validation** at once.

**Parameter values received** lists the values of the parameter set that installations changed for their study area ([what they send](hub-updates.md#parameter-values)). Open a submission to see each proposed value next to the package's, both with their range and source. After **Start review**, **Approve** saves them as the next version of the study area's [parameter set](#study-areas-and-packages), so the next package has them as defaults and lists their source. A value the hub changed after the municipality's package is a conflict, resolved as above. The installation's own values never change from here.

**Offline submission file**: upload the signed `.zip` an installation without a network path exported; it is then handled like any submission, marked offline.
