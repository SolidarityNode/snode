# UAT 02: Hub onboarding

Manual acceptance test for the hub onboarding PR (`feat/hub-onboarding`, milestone v0.2). It
checks that the hub team can register national sources, onboard a municipality, import and
extend its facilities (including a file with errors and one with personal data), publish a data
package, onboard a neighbour, see the first study area marked "update available", publish its
new version, and that a municipal installation imports both versions with the existing import
screen. Steps 37–54 check **submissions** (#17, ADR 0014 Part A): the municipal installation
checks corrections locally, sends them to the hub (also while the hub is stopped), the hub
rejects one and approves the other after resolving a conflict, publishes, and the municipal
installation downloads and imports the new version. Steps 55–59 check the **parameter set** of
the study area (#121, ADR 0021): upload, refusal of a broken row, rows the package lacks, the
`parameters/` layer and its import. Step 59d checks the warning for a limit above that of the base step
(#368), and steps 59d-1 and 59d-2 the same warning for a neighbour's base step (#399). Steps 59d-3
to 59d-7 correct a road edge (#188). Step 59e publishes a study area without facilities (#366) on a fresh hub. **Synthetic data only**; no scientific
method is involved.

Steps 59f–59h check postal codes that span two municipalities (OQ-58, #274). Steps 59i–59o check
values of the parameter set proposed by the municipality (#122, ADR 0014 A10).

Before you start, complete the one-time setup in [`README.md`](README.md#1-one-time-setup-on-a-fresh-machine-windows-with-wsl2-and-podman).
Tick each step when the result matches. If a step does not match, stop and report it (step
number, what you saw, build commit from the footer) as a comment on the PR.

Screenshots of the main screens, taken on the synthetic data by an automated walk through this
checklist (`make uat-screenshots-02`, see [`README.md`](README.md#7-regenerating-the-user-guide-screenshots)),
are in [`screenshots/02-hub-onboarding/`](screenshots/02-hub-onboarding/), and with the UI in
Greek in [`screenshots/02-hub-onboarding/el/`](screenshots/02-hub-onboarding/el/).

You use two installations side by side: the **hub** at <http://127.0.0.1:8180> and an empty
**municipal installation** at <http://127.0.0.1:8280>. Use a normal browser window for one and a
private window for the other, so both stay signed in. Your own stack from `make up`
(port 8080) is not touched.

The demo facility files are in `data/synthetic/demo/hub/imports/` of your repository folder
(DP-005).

## A. Start from a clean state

**1.** In the terminal, from the repository folder:

```bash
make setup
make uat-hub
```

Type `yes` when asked. ☐

*Expected:* after a few minutes it prints "Hub UAT ready", the addresses
`http://127.0.0.1:8180` (hub) and `http://127.0.0.1:8280` (municipal installation, "empty: no
data package yet"), the Mailpit addresses of both (hub <http://127.0.0.1:8125>, municipal
installation <http://127.0.0.1:8225>) and the demo accounts `demo-admin@example.invalid` and
`demo-analyst@example.invalid`. To sign in, enter the address, then open the newest e-mail in
that stack's Mailpit and use its link or code.

**2.** Check the containers:

```bash
podman ps --format "{{.Names}} {{.Status}}"
```

☐ *Expected:* five containers whose names start with `solidaritynode-hub_` (`db`, `mailpit`,
`backend`, `worker`, `frontend`) and five starting with `solidaritynode-uat-municipality_`, all
`Up`.

## B. Sources

**3.** Open <http://127.0.0.1:8180> and sign in as `demo-admin@example.invalid` (code from the
hub's Mailpit, <http://127.0.0.1:8125>). ☐

*Expected:* the page **Onboarding of municipalities** opens. A **hub** badge is next to the name
SN Kintsugi. The menu shows **Onboarding, Sources, Facilities, Coverage, Study areas and
packages, Installations, Admin, Health**. The table lists **M-A** to **M-F**, each "not started", each with
a button **Start onboarding of …**. The footer ends with a **User guide** link.

**4.** Point at **User guide** in the footer. ☐

*Expected:* the link goes to `https://solidaritynode.github.io/snode/dev/` (a development
build; a production build links to the platform's `major.minor`, for example `.../0.2/`).

**5.** Click **Sources**. ☐

*Expected:* eight sources, version `2026-12` (the timetable, services and groups `2026-11`), coverage `national`, licence
`AGPL-3.0-or-later`, processing note `DP-005`, quality "open data", each marked "(synthetic)":

| Name | Layer type | SHA-256 starts with |
| --- | --- | --- |
| Synthetic regional bus timetable (GTFS) | public transport | `58f833e32285` |
| Synthetic services | services | `36732e56fd22` |
| Synthetic social groups | social groups | `5c88a39f134f` |
| Synthetic national settlements | settlements | `de792a8dbfb7` |
| Synthetic national population | population | `539f192d350a` |
| Synthetic national road network | network | `d4978e2b129a` |
| Synthetic national spatial units | spatial units | `29f94b9bae0a` |
| Synthetic national boundaries | boundaries | `ef3d9ec13daa` |

**6.** In **Register a source**, choose the file
`data/synthetic/demo/hub/sources/boundaries.gpkg`, name `Synthetic national boundaries`, layer
type **boundaries**, version `2026-12`, coverage `national`, licence `AGPL-3.0-or-later`,
attribution `test`, processing note `DP-005`, and click **Register**. ☐

*Expected:* "Source Synthetic national boundaries 2026-12 was already registered with the same
content: nothing changed." The list still has eight sources.

**7.** Click **Coverage**. ☐

*Expected:* the **Coverage matrix** lists M-A … M-F with all seven layers (boundaries, spatial
units, population, network, facilities, public transport, susceptibility indicators) **missing**
(in red): nothing is processed yet.

## C. Onboard municipality A

**8.** Click **Onboarding**, then **Start onboarding of M-A**. ☐

*Expected:* "Base step of M-A queued." with a link **Follow its progress**.

**9.** Click **Follow its progress**. ☐

*Expected:* the page **Municipality M-A · Municipality A (fictional)** shows a progress bar
going from **queued** through **running** to **succeeded** (a few seconds), then (reload if
needed) "Onboarding status: **base data ready** · 0 open and 0 closed facilities".

**10.** Look at **Validation report of the base step**. ☐

*Expected:* "Record 1: succeeded (DP-003, …)", "M-A: 53 feature(s) added, 0 changed, 0
closed.", **no errors or warnings**, and nine lines under **Information (9)**: "Population of
M-A: 4180 (all groups summed)", the same for M-B (765), M-C (500) and M-D (735): the buffer rule
is travel time with a 45-minute limit, so the base step loads every municipality a car could
reach within it (DP-003); "car: 1 one-way edge(s)." (E11, ADR 0024); "12 spatial unit(s)
were linked to the network node nearest to a point inside them (DP-003)"; per mode,
"walking: the network of the area has 1 strongly connected part(s)" and the same for car; and
"1 edge(s) are flights of steps".
**Inputs** lists the seven sources
with versions and SHA-256.

**11.** Look at **Status history**. ☐

*Expected:* one row: from "not started" to "base data ready", by `demo-admin`, note "base step,
processing record 1".

**12.** Click **Coverage**, set **Show** to "onboarded municipalities". ☐

*Expected:* only **M-A** ("base data ready"): boundaries, spatial units, population and network
"open data", "version 2026-12", updated today; facilities, public transport and susceptibility
indicators **missing**. With **Show** "all municipalities", **M-B**, **M-C** and **M-D** also
have base layers (candidates for A's buffer) but stay "not started".

## D. Facilities of A: errors, personal data, extension

Sign in as `demo-analyst@example.invalid` in the second window for steps 13–15.

**13.** As `demo-analyst`: **Facilities** → choose **M-A**. Under **Import facilities of M-A**
choose `facilities-M-A-errors.csv`, type `Synthetic municipal register` in **Source of the
data**, click **Check the file**. ☐

*Expected:* **Changeset 1 (M-A · Municipality A (fictional))**, "pending · file import ·
facilities-M-A-errors.csv · by demo-analyst", "added: 3 · updated: 0 · closed: 0 · errors: 5",
and under **Errors (5)**:
"Row 2: name is required.", "Row 3: unknown service S-XX.", "Row 4: throughput unit visit does
not match the unit of S-SD (appointment).", "Row 4, staff_source: survey is not a source level
(facility_data, declared, regulatory or expert).", "Row 5: the point is outside municipality M-A."
There is no **Approve** button for the analyst: "Waiting for an administrator to approve or
reject it."

**14.** As `demo-admin`: **Facilities** → **M-A** → in **Changesets** open **Changeset 1
(M-A · Municipality A (fictional))**, type `errors in the file` as comment and click **Reject**. ☐

*Expected:* "rejected by demo-admin · errors in the file". **Approve** is greyed out while the
report has errors.

**15.** As `demo-analyst`: upload `facilities-M-A-personal.csv` the same way. ☐

*Expected:* "added: 3 · updated: 0 · closed: 0 · errors: 0" and **Warnings (3)**: "Column
contact_person looks like personal data and was dropped (facilities are organisations, not
people).", the same for column **mobile**, and "Row 2, public_phone: looks like personal contact
data and was dropped; …". The preview lists three **added** facilities "(new id on approval)":
Community centre 1, Service desk 2, Care office 3 (fictional). Neither the name "Maria Example"
nor any `69…` number appears anywhere on the page.

**16.** Click **Download (CSV)** of the report and open it in a spreadsheet program. ☐

*Expected:* columns `severity, row, column, code, message`; three warning rows. No cell is run as
a formula.

**17.** As `demo-admin`: open that changeset (**Changeset 2**), comment `first import`,
**Approve**. ☐

*Expected:* "approved by demo-admin". The preview now shows ids **HF-000001**, **HF-000002**,
**HF-000003**. The facility list of M-A shows them "open since" today, quality "verified by the
municipality". **Onboarding** → M-A: "facilities in progress"; its status history has a second
row "base data ready → facilities in progress" (note "first approved facility changeset 2").

**18.** As `demo-analyst`: upload `facilities-M-A-update.csv`. ☐

*Expected:* **Changeset 3**: "added: 1 · updated: 1 · closed: 0 · errors: 0". The preview shows
**updated HF-000002** with exactly two changed fields, `notes` (— → "Throughput corrected by the
municipality (100 -> 90).") and `services.S-SD.throughput` (100 → 90), and one **added** "Day
centre 5 (fictional)", quality estimated, spatial unit A5.

**19.** As `demo-admin`: approve changeset 3, then click **HF-000002** in the facility list. ☐

*Expected:* the new facility is **HF-000004**. The page **Facility HF-000002** shows its
**History**: "added in changeset 2, by demo-analyst, approved by demo-admin …" and "updated in
changeset 3, …" with `notes, services.S-SD.throughput`, source "Synthetic municipal register".

(Corrections of a road edge follow the same path: steps 59d-3 to 59d-7.)

**20.** On the **Facilities** page of M-A, download **Current facilities in the template** as
XLSX and open it. ☐

*Expected:* one sheet `facilities` with the template columns and five rows (HF-000001 has two
services), each with its `facility_id`; whole numbers read `20`, not `20.0`, and the opening
hours are in the standard form `Mo-Fr 08:00-16:00` (the files said `Mon-Fri`). Download the
**XLSX template** too: it has a sheet `instructions` with the columns explained in English and
Greek, including the rule on personal data, the capacity columns (`staff_hours_week` to
`declared_source`, #76) and, for `operating_hours`, the Greek day
abbreviations (`Δε`/`Δευ` … `Κυ`/`Κυρ`) and `κλειστά`.

## E. Publish the package of study area A

**21.** As `demo-admin`: **Study areas and packages** → **New study area**: id `study-area-a`,
name `Study area A (fictional)`, core municipality **M-A**, buffer rule "hub default", click
**Create study area**. ☐

*Expected:* the card **Study area A (fictional) (study-area-a)**: "core: M-A · buffer: M-B,
M-C, M-D (travel time) · limit 45 min (hub setting)": within 45 car minutes every demo unit reaches a facility
of A, "not published yet", "Next version: 1.0.0 (first
version)". **Update available** says "No study area has changes since its last package."

**22.** Click **Publish 1.0.0**. ☐

*Expected:* a progress bar until **succeeded**, then **Package versions** lists **1.0.0**
"published" with today's date, a SHA-256 and **Download 1.0.0 (.zip)**. **Build report** opens a
row under it, over the full width of the table (on a phone, of the screen: its text is read without
scrolling sideways; #407), and closes again, also with Tab and Enter. It says "Public transport: 10 stops, 3 lines and 70 trips in the package." (ST-D1 is in: D1
is within the buffer's 45 minutes), lists ST-IND (700 m) as farther than 400 m from the walking
network (no road or path near it; the distance to a junction does not count, OQ-59, #292), and 1 trip that runs only on given dates (#195, DP-007). **Onboarding**: M-A is now "published".

**23.** Click **Publish** again? There is no publish button any more: **Publish 1.x.x** appears
only while the study area has changes not yet published. Check it in the terminal:

```bash
link=$(make -s hub-login-link EMAIL=demo-admin@example.invalid | tail -1)
curl -s -c /tmp/sn-hub -o /dev/null -H 'Content-Type: application/json' -d "{\"token\":\"${link#*#}\"}" http://127.0.0.1:8180/api/auth/link
curl -s -b /tmp/sn-hub -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8180/api/hub/study-areas/study-area-a/publish
```

☐ *Expected:* `{"detail":"nothing changed for study-area-a since version 1.0.0; there is nothing to publish"}`.

## F. Onboard neighbour B and propagate

**24.** **Onboarding** → **Start onboarding of M-B**, follow it until **succeeded**. ☐

*Expected:* M-B "base data ready"; its report says "M-B: 8 feature(s) added, 0 changed, 0
closed." (municipality D, its two units and nodes and three edges: A's and B's features already
existed and were reused). **Study areas and packages**: study-area-a is still "up to date"
(nothing of A's package changed).

**25.** As `demo-analyst`: **Facilities** → **M-B**, upload `facilities-M-B.csv`; as
`demo-admin`, approve it (**Changeset 4**). ☐

*Expected:* one added facility, **HF-000005** (Community centre 4, verified by the
municipality).

**26.** As `demo-admin`: **Study areas and packages**. ☐

*Expected:* **Update available** lists "study-area-a: 1.0.0 → 1.1.0" with the draft changelog
as three lines: "facilities added: HF-000005", "coverage M-B/facilities: missing ->
verified_by_municipality" and "Changeset 4 (M-B): 1 added, 0 updated, 0 closed." The card says
"update available" and "Next version: 1.1.0 (additions or updates)". **Package versions** shows
dates as `29/11/2026, 16:49:39` (the UI language), not in the browser's format.

**27.** Click **Publish 1.1.0** and wait for **succeeded**. ☐

*Expected:* **Package versions** lists 1.1.0 and 1.0.0; **Update available** is empty again.

**28.** Click **Coverage** (all municipalities). ☐

*Expected:* M-A "published", facilities **estimated** (the day centre is estimated: the worst
quality counts), "changeset 3"; M-B "facilities in progress", facilities **verified by
the municipality**, "changeset 4"; M-C to M-F "not started", facilities **missing**. Switch **Language** to Ελληνικά: the matrix reads «Πίνακας
κάλυψης», «λείπει», «επαληθευμένο από τον δήμο», «ανοιχτά δεδομένα», «δέσμη αλλαγών 3», and the
status of M-B «δομές υπό καταχώριση».

## G. Import the packages in the municipal installation

**29.** Export both versions from the hub:

```bash
make hub-export-package STUDY_AREA=study-area-a VERSION=1.0.0 OUT=hub-exports
make hub-export-package STUDY_AREA=study-area-a VERSION=1.1.0 OUT=hub-exports
```

☐ *Expected:* "wrote hub-exports/study-area-a-1.0.0.zip (import it with: make import-package
PKG=…)" and the same for 1.1.0. (Downloading them with **Download … (.zip)** on the hub gives
the same files.)

**30.** Import 1.0.0 into the municipal installation with the existing command:

```bash
make import-package PKG=hub-exports/study-area-a-1.0.0.zip COMPOSE="podman compose -p solidaritynode-uat-municipality" FRONTEND_HOST_PORT=8280 BACKEND_HOST_PORT=8200 DB_HOST_PORT=5434
```

Type `yes` when asked. ☐

*Expected:* the preview "Package study-area-a 1.0.0 (schema 2.1)", "Active data: none",
"Status: new", added: municipalities 4, spatial_units 12 (A1–A6, B1, B2, C1, C2, D1, D2), facilities 4
(HF-000001 … HF-000004), network_nodes 17, network_edges 20 (E01–E15, E21–E25); then "Imported as data
version 1 (now active)." and a baseline run id.

**31.** Open <http://127.0.0.1:8280>, sign in as `demo-admin`. ☐

*Expected:* **Study area**: "Data package study-area-a, version 1.0.0 (…). Synthetic data." and
the orange "Edge-effect warning for units **A3, A4, A5, A6** …": B and C have no facility data
in 1.0.0.

**31a.** On the map of **Study area**, click the facility **HF-000002**. ☐

*Expected:* for S-SD, the capacity inputs of the imported file (#76): 8 places (regulatory data),
2 staff and 45 staff hours per week (facility data), opening hours Mo-Fr 08:00-16:00 (facility
data) and 90 services delivered per week.

**32.** In the municipal installation: **Admin** → **Or upload a package archive** → choose
`hub-exports/study-area-a-1.1.0.zip`. ☐

*Expected:* "Preview of study-area-a 1.1.0": update, compared with active 1.0.0, schema 2.1;
**facilities added HF-000005**; nothing changed or closed in the other layers; "Coverage
changes: M-B / facilities: missing → verified by the municipality"; changelog 1.0.0 and 1.1.0;
no problem in red.

**33.** Click **Confirm import**. ☐

*Expected:* "Imported as data version 2; it is now active." On **Study area** the warning now
names only **A4, A5** (next to C, still without facilities): the warning **disappeared for A3
and A6**, the units next to B. The coverage table shows M-B facilities "verified by the
municipality". The footer shows "data study-area-a 1.1.0" and a **User guide** link.

**34.** **Scenarios** → **Baseline (no changes)**. ☐

*Expected:* its latest run on 1.1.0 is **succeeded** (queued by the import).

## H. Permissions and the proxy

**35.** As `demo-analyst` on the hub: **Study areas and packages** and **Sources**. ☐

*Expected:* no **Publish**, **Create study area** or **Register a source** controls. Through the
proxy, the analyst is refused:

```bash
link=$(make -s hub-login-link EMAIL=demo-analyst@example.invalid | tail -1)
curl -s -c /tmp/sn-an -o /dev/null -H 'Content-Type: application/json' -d "{\"token\":\"${link#*#}\"}" http://127.0.0.1:8180/api/auth/link
curl -s -o /dev/null -w '%{http_code}\n' -b /tmp/sn-an -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8180/api/hub/study-areas/study-area-a/publish
```

☐ *Expected:* `403`.

**36.** The municipal installation has no hub routes:

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8280/api/hub/status
```

☐ *Expected:* `404`.

## I. Submissions from the municipal installation

`make uat-hub` registered the municipal installation in the hub as **Study area A (UAT
municipal installation)** for `study-area-a`, with a development token, and started it with
`SOLIDARITYNODE_HUB_URL=http://sn-hub:8080/api`; it checks with the hub every 30 s (300 s by
default outside the UAT).

**37.** In the municipal installation (<http://127.0.0.1:8280>) as `demo-admin`: **Admin**. ☐

*Expected:* the panel **Connection to the hub**: Configured "yes · `http://sn-hub:8080/api`",
Installation token present "yes" (the token itself appears nowhere), Registered as "Study area A
(UAT municipal installation) · study-area-a", a **Last contact** of the last minute, "every 30
seconds". No **New version available** (1.1.0, the hub's latest, is active).

**38.** In the municipal installation, sign in as `demo-analyst` (second window) and click
**Submissions**. ☐

*Expected:* "Submissions to the hub", the sentence that a submission never changes the data of
this installation, "Last check with the hub: …" with **Check now**, and the form **New
submission from a file** whose **Municipality** offers only **M-A** (the core municipality; M-B,
M-C and M-D are buffer).

**39.** Prepare four small files in the terminal: a correction of the opening hours of
HF-000002 in the template's format (`Mo-Sa 08:00-14:00`, see
[Facility import, "Opening hours"](../data-processing/facility-import.md#opening-hours)), the
same with an error, the same with hours written as free text, the same with Greek days, and a
file that changes nothing (HF-000002 as package 1.1.0 already has it):

```bash
mkdir -p uat-files
head -2 data/synthetic/demo/hub/imports/facilities-M-A-update.csv | sed 's/Mon-Fri 08:00-16:00/Mo-Sa 08:00-14:00/' > uat-files/M-A-hours.csv
sed 's/,90,appointment,/,90,visit,/' uat-files/M-A-hours.csv > uat-files/M-A-hours-error.csv
sed 's/Mo-Sa 08:00-14:00/Mondays to Saturdays 8-2/' uat-files/M-A-hours.csv > uat-files/M-A-hours-text.csv
sed 's/Mo-Sa 08:00-14:00/Δευ-Σάβ 08:00-14:00; Κυ κλειστά/' uat-files/M-A-hours.csv > uat-files/M-A-hours-greek.csv
head -2 data/synthetic/demo/hub/imports/facilities-M-A-update.csv > uat-files/M-A-same.csv
```

☐ *Expected:* five files of two lines each in `uat-files/`.

**40.** As `demo-analyst`: **File** → `uat-files/M-A-hours-error.csv` → **Check locally**. ☐

*Expected:* the submission page, status **draft**, "Validation report (checked locally)",
"added: 0 · updated: 1 · closed: 0 · errors: 1" and under **Errors (1)** "Row 2: throughput unit
visit does not match the unit of S-SD (appointment)". **Send to the hub** is greyed out and "Fix the errors in the file and check it
again; a submission with errors cannot be sent." Nothing reached the hub (step 44 shows it).

**40a.** **← Submissions**, then check `uat-files/M-A-hours-text.csv` the same way (hours as
free text). ☐

*Expected:* "added: 0 · updated: 1 · closed: 0 · errors: 0" and under **Warnings (1)** "Row 2:
opening hours Mondays to Saturdays 8-2 could not be read at Mondays; they are kept as text but
not used. Write them for example as Mo-Fr 08:00-16:00; Sa 09:00-13:00 (days Mo Tu We Th Fr Sa
Su or Δε Τρ Τε Πε Πα Σα Κυ, times HH:MM-HH:MM, rules separated by ;)." In Ελληνικά the example
starts with «Δευ-Παρ 08:00-16:00». **Send to the hub** is **not** greyed out (a
warning does not block). Do not send it; leave it as a **draft**.

![Opening hours that could not be read](screenshots/02-hub-onboarding/40a-opening-hours-not-readable.png)

**41.** **← Submissions**, then check `uat-files/M-A-hours.csv` the same way (the fixed file). ☐

*Expected:* "added: 0 · updated: 1 · closed: 0 · errors: 0" with no warning about the hours, and
in the preview **updated HF-000002** with one field, `operating_hours` (Mo-Fr 08:00-16:00 →
Mo-Sa 08:00-14:00); the weekly pattern read from it follows the text and is not listed
separately. Leave it as a **draft** for now.

**41a.** **← Submissions**, then check `uat-files/M-A-hours-greek.csv` the same way (Greek
days). ☐

*Expected:* "added: 0 · updated: 1 · closed: 0 · errors: 0", no warning about the hours, and the
preview shows `operating_hours` Mo-Fr 08:00-16:00 → **Mo-Sa 08:00-14:00**: the Greek days and
«κλειστά» were read and written in the standard form. Do not send it; leave it as a **draft**.

**41b.** **← Submissions**, then check `uat-files/M-A-same.csv` the same way. ☐

*Expected:* "added: 0 · updated: 0 · closed: 0 · errors: 0", the preview says "Nothing would
change.", and instead of **Send to the hub** and **Export submission file** the page explains
"Nothing would change in the hub, so there is nothing to send or export. …".

**42.** **← Submissions**, check `facilities-M-A-personal.csv` (from
`data/synthetic/demo/hub/imports/`) and click **Send to the hub**. ☐

*Expected:* before sending, "added: 0 · updated: 1 · closed: 0 · errors: 0", **Warnings (3)**
about columns **contact_person** and **mobile** and the personal phone of row 2 ("dropped"),
**Information (3)** "Row 2: matched facility HF-000001 by external id REG-F1." and the same for
HF-000002 and HF-000003, and a preview that would set HF-000002 back (`notes` "Throughput
corrected by the municipality (100 -> 90)." → —, `services.S-SD.throughput` 90 → 100). After
**Send to the hub** the status is **sent**, then within a minute (reload the page) **pending
review**. The history lists draft → sent → received → pending review; "pseudonymous id u-…"
is how the hub sees the analyst.

**43.** On the hub (<http://127.0.0.1:8180>) as `demo-admin`: **Facilities** → **M-A** →
**HF-000002** → set **Opening hours** to `Mo-Fr 08:00-17:00`, comment `hub correction`,
**Create the changeset**; the new changeset opens: **Approve**. ☐

*Expected:* HF-000002 has opening hours "Mo-Fr 08:00-17:00" in the hub; the report of that
changeset has no warning about the hours. (This makes the next
submission conflict with a change made in the hub after package 1.1.0.)

**44.** Stop the hub, then send the opening-hours submission:

```bash
make hub-down
```

In the municipal installation as `demo-analyst`: **Submissions** → open the **draft**
`M-A-hours.csv` → **Send to the hub** → **← Submissions** → **Check now**. ☐

*Expected:* the submission stays **sent**; after a few seconds (reload) the list says "hub not
reachable; next try …" under it, and "Last check with the hub" is followed by "The hub could not
be reached. Try again later." with **Technical details** (closed) that hold "… Name or service
not known". No raw `[Errno …]` text is shown outside **Technical details**. Nothing is lost.

**45.** Start the hub again and check:

```bash
make hub-up
```

When it is up, click **Check now** in the municipal **Submissions** and reload after a few
seconds. ☐

*Expected:* the opening-hours submission is **pending review**; it was received once (its
history has one "sent → received", by "hub (automatically)"). The error file, the free-text
file and the Greek-days file are still **drafts** and were never sent.

**45a.** A package of another study area. In the terminal, pack the demo package of the
platform's own demo (package id `demo-study-area-a`, not `study-area-a`):

```bash
(cd data/synthetic/packages/demo-1.0.0 && python3 -m zipfile -c ../../../../uat-files/demo-1.0.0.zip *)
```

In the municipal installation as `demo-admin`: **Admin** → "Or upload a package archive (.zip,
.tar.gz)" → `uat-files/demo-1.0.0.zip`. ☐

*Expected:* right under the preview title, in red: "This package (demo-study-area-a) is for a
different study area than the active data (study-area-a). Importing it replaces the whole active
data set: …" and a box "To confirm, type the package id demo-study-area-a:". **Confirm import**
stays greyed out until exactly `demo-study-area-a` is typed. In Ελληνικά the same warning reads
«Αυτό το πακέτο (demo-study-area-a) είναι για άλλη περιοχή μελέτης …». Click **Cancel**: do
**not** import it.

**46.** On the hub as `demo-admin`: **Installations**. ☐

*Expected:* the registry lists "Study area A (UAT municipal installation)", study area
`study-area-a`, token "active since …", a recent **Last contact** with the address of the
municipal worker on the development network. No token is shown. **Submissions received** lists
two submissions of M-A (changesets 5 and 7; 6 is your edit of step 43), municipality
"M-A · Municipality A (fictional)", "pending", with source "Submitted by municipality M-A ·
Municipality A (fictional) (installation Study area A (UAT municipal installation), user u-…,
analyst)".

![Installations](screenshots/02-hub-onboarding/46-hub-installations.png)

**47.** Open the **personal-data** submission (the older one). ☐

*Expected:* "Source: Submitted by municipality M-A · Municipality A (fictional) …", "based on
package 1.1.0". The hub
checked it again: its report has only the three **Information** rows of step 42 and **no**
personal-data warnings, because those columns and the personal phone were dropped in the
municipality and never reached the hub; neither "Maria Example" nor any `69…` number appears.
There is **no Approve or Reject** yet, only **Start review** with the note that reading the
submission does not start its review and the municipality can still withdraw it.

**47a.** Click **Start review**. Then, in the municipal installation as `demo-analyst`, open the
personal-data submission, click **Withdraw**, go back to **Submissions**, click **Check now**
and reload after a few seconds. ☐

*Expected:* on the hub, "Review started by demo-admin on …" and the **Approve** and **Reject**
buttons. In the municipal installation, after **Withdraw**: "Withdrawal requested; it reaches the
hub with the next check."; after the check the submission is still **pending review** and its
history has two rows "pending review → pending review": by `demo-analyst` with the note
"Withdrawal requested; it reaches the hub with the next check.", then by "hub (automatically)"
with the note "The hub refused the withdrawal: it has started reviewing the submission.", and
**Withdraw** is no longer offered. Back on the hub, type `this would undo changeset 3` as
comment and click **Reject**.

**48.** Open the **opening-hours** submission and click **Start review**. ☐

*Expected:* "Review started by demo-admin on …"; the note "Changes that conflict with changes made
in the hub after the municipality's package: 1. Choose for each one before approving."; the box **Conflict** for HF-000002 `operating_hours`: in the
municipality's package "Mo-Fr 08:00-16:00", in the hub now "Mo-Fr 08:00-17:00", proposed by
the municipality "Mo-Sa 08:00-14:00". **Approve** is greyed out with "Resolve every conflict
before approving." Choose **apply the municipality's change**, comment `thank you`, **Approve**:
the note now reads "Changes that conflicted with changes made in the hub after the
municipality's package: 1. How each was resolved is shown below."

![Review of a submission with a conflict](screenshots/02-hub-onboarding/48-hub-review-conflict.png)

**49.** **Study areas and packages** → **Publish 1.2.0**, wait for **succeeded**. ☐

*Expected:* before publishing, the draft changelog lists "facilities changed: HF-000002",
"Changeset 6 (M-A): 0 added, 1 updated, 0 closed." and "Changeset 7 (M-A): 0 added, 1 updated,
0 closed." on three lines; package 1.2.0 published (**Update available** is empty again); its
changelog is "facilities changed: HF-000002; changeset 6 (M-A): 0 added, 1 updated, 0 closed;
changeset 7 (M-A): 0 added, 1 updated, 0 closed".

**50.** In the municipal installation as `demo-analyst`: **Submissions** → **Check now**,
reload after a few seconds. ☐

*Expected:* the personal-data submission **rejected**, hub comment "this would undo changeset
3"; the opening-hours one **published** with package version 1.2.0. Its page shows "The hub:
thank you", "published in 1.2.0" and under HF-000002 "Conflict in the hub: apply the
municipality's change"; the history has "pending review → approved" by "hub (demo-admin)" with
the note "thank you", then "approved → published".

![Status of submissions](screenshots/02-hub-onboarding/50-submission-statuses.png)

**51.** In the municipal installation as `demo-admin`: **Admin**. ☐

*Expected:* **New version available.** "Active here: 1.1.0." and "1.2.0 · facilities changed:
HF-000002; …" with **Download**.
Open **Pseudonymous ids sent to the hub** (folded): the id of step 42 stands for
`demo-analyst` (analyst). **Imported versions** shows dates such as `29/11/2026, 16:51:49`.

![New version available](screenshots/02-hub-onboarding/51-new-version-available.png)

**52.** Click **Download**. ☐

*Expected:* after a few seconds the usual "Preview of study-area-a 1.2.0": update compared with
active 1.1.0, facilities changed **HF-000002 (Opening hours, operating_hours_pattern, Services and capacity
inputs)** (its service follows the facility's hours, #76), the
1.2.0 changelog, no problem in red. Click **Confirm import**:
"Imported as data version 3; it is now active." The footer shows "data study-area-a 1.2.0".

**53.** As `demo-analyst`: **Submissions**. ☐

*Expected:* the opening-hours submission is **imported** (package version 1.2.0).

**54.** Analysts cannot download or import, and viewers see no submissions. As `demo-admin` in
the municipal installation: **Admin** → **New user** `uat-viewer@example.invalid`, name
`uat-viewer`, role viewer. Then in the terminal (from the repository folder):

```bash
link=$(make -s uat-muni-login-link EMAIL=demo-analyst@example.invalid | tail -1)
curl -s -c /tmp/sn-man -o /dev/null -H 'Content-Type: application/json' -d "{\"token\":\"${link#*#}\"}" http://127.0.0.1:8280/api/auth/link
curl -s -o /dev/null -w '%{http_code}\n' -b /tmp/sn-man http://127.0.0.1:8280/api/hub-link
curl -s -o /dev/null -w '%{http_code}\n' -b /tmp/sn-man -X POST -H 'Content-Type: application/json' -d '{"version":"1.2.0"}' http://127.0.0.1:8280/api/hub-link/downloads
link=$(make -s uat-muni-login-link EMAIL=uat-viewer@example.invalid | tail -1)
curl -s -c /tmp/sn-mvi -o /dev/null -H 'Content-Type: application/json' -d "{\"token\":\"${link#*#}\"}" http://127.0.0.1:8280/api/auth/link
curl -s -o /dev/null -w '%{http_code}\n' -b /tmp/sn-mvi http://127.0.0.1:8280/api/submissions
```

☐ *Expected:* `403`, `403`, `403`. Signed in as `uat-viewer` in the municipal installation, the
menu has no **Submissions** and <http://127.0.0.1:8280/submissions> says "Submissions are made
by analysts and administrators."

## J. Parameter set of the study area (#121)

**55.** In the hub as `demo-admin`: **Study areas and packages**, card of study-area-a. ☐

*Expected:* **Parameter set** says "No parameter set yet: packages of this study area have no
parameters/ folder, and the accessibility model cannot run on them." The table **Package
versions** shows "—" in the column **Parameter set**.

**56.** Make a copy with a broken row, in the terminal:

```bash
sed '2s/,6,994,/,6,abc,/' data/synthetic/demo/parameters/values.csv > /tmp/values-broken.csv
```

Under **Upload a parameter set**, choose `/tmp/values-broken.csv` as **values.csv** and
`data/synthetic/demo/parameters/services.csv` as **services.csv**. Fill in the source: name
`SolidarityNode synthetic demo dataset`, version `1.0`, licence `AGPL-3.0-or-later`,
attribution `SolidarityNode contributors (synthetic placeholders)`. Click **Check**. ☐

*Expected:* in red: "The parameter set is refused: parameters/values.csv line 2, beta: 'abc' is
not a number". Nothing is saved.

**57.** Choose `data/synthetic/demo/parameters/values.csv` as **values.csv** instead and click
**Check** again. ☐

*Expected:* "The files pass the checks: 48 values, configuration of 2 services; 48 marked as
placeholders." and "Rows naming a facility or area that the package does not have: 1", with the
line "Buffer with these files: limit 45 min (parameter set version 1)." (the largest upper
T₀ of the demo, by car) and the box "Keep line 41: availability facility_id=F2 (facility F2 is not in the package)": `F2` is the
id of the installation demo; the hub calls its facilities `HF-…`. Tick the box and click
**Save as version 1**.

*Expected:* the card says "Version 1, source SolidarityNode synthetic demo dataset: 48 values,
configuration of 2 services; 48 marked as placeholders.", "The next package carries version 1
of the parameter set." and "Rows left out of the package until their facility or area is in it:
1" with `availability facility_id=F2`. **Update available** lists "study-area-a: 1.2.0 → 1.3.0"
with the line "parameter set version 1". Uploading the same files again with the same ticked box
says "The parameter set is the same as version 1; nothing was saved."

**58.** Click **Publish 1.3.0** and wait for **succeeded**. Export it and look into it:

```bash
make hub-export-package STUDY_AREA=study-area-a VERSION=1.3.0 OUT=hub-exports
unzip -l hub-exports/study-area-a-1.3.0.zip | grep parameters/
unzip -p hub-exports/study-area-a-1.3.0.zip manifest.json | grep -A6 '"layer_type": "parameters"'
```

☐ *Expected:* **Package versions** shows 1.3.0 with "Version 1" under **Parameter set**. The
archive lists `parameters/services.csv` and `parameters/values.csv`; the manifest has the
source `SolidarityNode synthetic demo dataset` with `"layer_type": "parameters"`.

**59.** In the municipal installation as `demo-admin`: **Admin** → **Or upload a package
archive** → choose `hub-exports/study-area-a-1.3.0.zip`. ☐

*Expected:* "Preview of study-area-a 1.3.0", compared with active 1.2.0, schema 2.1, and
"Parameter set: 47 values in 12 parameters, configuration of 2 services; 47 marked as
placeholders." (the F2 row stayed out). Click **Confirm import**: "Imported as data version 4;
it is now active." When the baseline run of `paper1-service-gap` in **Runs** ends, it is
**succeeded**: the package has all residents of every spatial unit (#309).

**59a.** The buffer's time limit from the T₀ (#307). Make a copy whose car T₀ goes up to 40
minutes, in the terminal:

```bash
sed 's/^t0,,,car,,,,,pert,20,30,45,/t0,,,car,,,,,pert,20,30,40,/' data/synthetic/demo/parameters/values.csv > /tmp/values-car-40.csv
```

In the hub, upload it as **values.csv** with the same **services.csv** and source, **Check**,
tick the box of `F2` again, **Save as version 2**. ☐

*Expected:* the check says "Buffer with these files: limit 40 min (parameter set version 2)."
After saving, the card says "limit 40 min (parameter set version 2)" and "Buffer of the next
package: limit 40 min (parameter set version 2). The last package has 45 min." **Update
available** lists "study-area-a: 1.3.0 → 1.4.0" with the line "buffer time limit 45 → 40 min".

**59b.** Click **Publish 1.4.0**, wait for **succeeded**, and look into it:

```bash
make hub-export-package STUDY_AREA=study-area-a VERSION=1.4.0 OUT=hub-exports
unzip -p hub-exports/study-area-a-1.4.0.zip manifest.json | grep time_limit_min
```

☐ *Expected:* `"time_limit_min": 40.0`.

**59c.** Make a copy with a lognormal car T₀, upload it the same way and save it as version 3:

```bash
sed 's/^t0,,,car,,,,,pert,20,30,45,,,,,/t0,,,car,,,,,lognormal,,,,,,30,1.2,/' data/synthetic/demo/parameters/values.csv > /tmp/values-car-lognormal.csv
```

☐ *Expected:* the check and the card say "limit 45 min (hub setting)" and "A walking or car T₀ in
version 3 of the parameter set is lognormal, so it has no upper value. The limit is the larger of
the hub setting and the upper values of the other T₀." The other T₀ go up to 40.

**59c-1.** All residents of the spatial units (#309). Make two copies of the spatial units, one
without the column `total_population` and one where A2 has no value:

```bash
python3 - <<'PY'
import shutil, sqlite3

for name, change in {
    "units-no-column": "ALTER TABLE spatial_units DROP COLUMN total_population",
    "units-no-a2": "UPDATE spatial_units SET total_population = NULL WHERE unit_code = 'A2'",
}.items():
    path = f"/tmp/{name}.gpkg"
    shutil.copyfile("data/synthetic/demo/hub/sources/spatial_units.gpkg", path)
    with sqlite3.connect(path) as db:
        db.execute(change)
PY
```

In the hub, **Sources** → **Register a source**: the file `/tmp/units-no-column.gpkg`, name
`Synthetic national spatial units`, layer type **spatial units**, version `no-column`, licence
`AGPL-3.0-or-later`, attribution `test`, processing note `DP-005`. Click **Register**. ☐

*Expected:* "Source Synthetic national spatial units no-column registered." and under
**Warnings (1)**: "The spatial units have no column total_population: data packages will not give
the number of all residents, which the accessibility model needs."

**59c-2.** Register `/tmp/units-no-a2.gpkg` the same way as version `no-a2`: no warning. Then
**Onboarding** → **M-A** → **Run the base step again**, wait for **succeeded**, and open **Study
areas and packages**. ☐

*Expected:* the validation report warns "Spatial units without the number of all
residents (total_population): 1 (A2)." The card of study-area-a warns "Spatial units without the number of all
residents: 1 (A2). The accessibility model cannot run on this package." Click **Publish
1.5.0**: it succeeds, and its **Build report** has the same warning.

**59c-3.** Export 1.5.0 as in step 58 and import it in the municipal installation as in step 59.
Open its baseline run in **Runs**. ☐

*Expected:* the import succeeds and the run is **failed**: "The run failed: Spatial units without the
number of all residents: 1 (A2). The accessibility model needs it for every spatial unit of the data
package (tables/total_population.csv)." With the UI in Greek: "Χωρικές μονάδες χωρίς σύνολο
κατοίκων: 1 (A2). …".

**59d.** Make a copy whose staff T₀ by car goes up to 60 minutes, and click **Check** without saving:

```bash
sed 's/^t0_staff,,S-HC,car,,,,,pert,20,30,40,/t0_staff,,S-HC,car,,,,,pert,20,30,60,/' data/synthetic/demo/parameters/values.csv > /tmp/values-staff-60.csv
```

☐ *Expected:* "Buffer with these files: limit 60 min (parameter set version 4)." and, in a yellow
box, "The limit of 60 min is larger than the limit of the base step (M-A: 45 min, M-B:
45 min). Neighbours between the two limits may be missing from the hub. Set
SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN to 60 or more, restart the hub and run the base step again:
M-A, M-B." M-B is named because its facility F4 is in the buffer (#368, #399).

Choose the demo's `data/synthetic/demo/parameters/values.csv` instead and click **Check**. ☐

*Expected:* "limit 45 min (parameter set version 4)" and no yellow box.

**59d-1.** The base step of a neighbour (#399). Set `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN=60` in
`.env` and restart the hub with `make hub-up`. **Onboarding** → **M-A** → **Run the base step again**,
wait for **succeeded** and read the validation report. Then open **Study areas and packages**. ☐

*Expected:* the report has no warning about facilities. The card says "limit 60 min (hub setting)"
and, in a yellow box, "The limit of 60 min is larger than the limit of the base step (M-B: 45 min)."
In Greek the box says the same.

**59d-2.** Run the base step of **M-B** again in the same way. ☐

*Expected:* the yellow box is gone. Set the limit back to 45 in `.env` and run `make hub-up`.

**59d-3.** Correct a road edge (#188). As `demo-analyst`: **Onboarding** → **M-A** → **Road network of
this municipality**. Click the road between **A4** and **A5** on the map, or type `N-A4` in **Find by
code of the edge or a node** and click **E13**. ☐

*Expected:* the road is highlighted, with its two ends named **N-A4** and **N-A5**. "Drawn from
N-A4 to N-A5 · 5000 m". The form says "both ways" for both modes: 60 and 60 minutes on foot, 10 and 10
by car.

**59d-4.** Under **By car**, type `0` in **Minutes from N-A4 to N-A5** and click **Create the
changeset**. ☐

*Expected:* the report has one error: "Edge E13, car: give the minutes as drawn (first node to
second), a number above 0." As `demo-admin`, the changeset can only be rejected; reject it.

**59d-5.** As `demo-analyst`, on the same road: under **By car**, minutes `10` again and **Direction**
"one-way, from N-A4 to N-A5"; tick **A scenario may close it**; comment `one-way sign`; **Create the
changeset**. ☐

*Expected:* "pending · correction of a road edge · by demo-analyst · corrections" and the preview
"car, from N-A5 to N-A4: 10 min → not passable" and "Can be closed: no → yes". There is no
**Approve** button for the analyst.

**59d-6.** As `demo-admin`: **Facilities** → **M-A** → **Changesets** → open it and **Approve**. ☐

*Expected:* "approved", then under **Connectivity after the correction** a progress bar and, after a
few seconds, "Connectivity check of M-A after a correction: 3 warning(s)." The warnings name A4,
C1 and C2 by car: from their nodes the main network can be reached, but the way back is
missing. The page of M-A shows the same, and **E13** has the correction in its history. **Study areas
and packages**: study-area-a is under **Update available** with "network_edges changed: E13".

**59d-7.** **Onboarding** → **M-A** → **Run the base step again**, wait for **succeeded** and open the
road again. Then switch **Language** to Ελληνικά. ☐

*Expected:* the report says "1 road edge(s) corrected in the hub keep their correction (DP-003)." and has
the three warnings by car. The road is still one-way for cars. In Greek the form says «μονόδρομος, από
N-A4 προς N-A5» and no English text is left except names and the texts of the package history.

**59e.** A study area without facilities (#366). It needs an empty hub: run `make uat-hub` again
(type `yes`). As `demo-admin`, click **Start onboarding of M-A**, wait for **succeeded**, and do
the same for **M-B**. Import no facility. Create the study area of step 21 and click
**Publish 1.0.0**. ☐

*Expected:* the card says "core: M-A · buffer: M-B, M-C, M-D (travel time)": the roads of all
three are within 45 car minutes of M-A. The job ends with **succeeded** and **Package versions**
lists **1.0.0** "published".

**59f.** Postal codes that span two municipalities (OQ-58, #274; the example is in
[DP-005](../data-processing/DP-005-synthetic-hub-sources.md), step 1a). As `demo-admin`: **Onboarding** →
**Start onboarding of M-E**, follow it until **succeeded**, and read the **Validation report of
the base step**. ☐

*Expected:* no errors or warnings. Under **Information (16)**:

- "Spatial unit 90002 has residents in more than one municipality and was split at the boundary:
  90002-M-E (G-LOW 80, G-MOB 35, G-OLD 130); 90002-M-F (G-LOW 60, G-MOB 25, G-OLD 90)." and "every
  settlement lies in one municipality, so each part has the residents of its own settlements";
- 90003 split into 90003-M-E (G-LOW 24, G-MOB 12, G-OLD 42) and 90003-M-F (G-LOW 36, G-MOB 17,
  G-OLD 58): "the boundary cuts settlement OIK-4; each part has the residents of the building blocks
  on its side";
- 90005 split into 90005-M-E (G-LOW 33, G-MOB 17, G-OLD 61) and 90005-M-F (G-LOW 22, G-MOB 11,
  G-OLD 40): "the boundary cuts settlement OIK-6; its residents were shared by residential area
  (M-E 60 %, M-F 40 %), an estimate";
- all residents of each split postal code "were shared among its parts by residential area, an
  estimate" (#309): 90002-M-E (580) and 90002-M-F (435); 90003-M-E (307) and 90003-M-F (153);
  90005-M-E (279) and 90005-M-F (186);
- "1 spatial unit(s) have residents on one side only of a municipal boundary that crosses them and
  stay whole: 90001.";
- "Population of M-E: 884 (all groups summed)" and "Population of M-F: 492 (all groups summed)".

**59g.** **Facilities** → **M-E**: upload `facilities-M-E.csv` (source `Synthetic municipal
register`), **Check the file**, **Approve**. Then **Study areas and packages** → create
`study-area-e`, name `Study area E (fictional)`, core municipality **M-E**, "hub default", and
click **Publish 1.0.0**. When it has **succeeded**, click **Download 1.0.0 (.zip)**. ☐

*Expected:* the preview puts the new facility in spatial unit 90003-M-E. The card says "core: M-E ·
buffer: M-F (travel time)".

**59h.** In the municipal installation, which `make uat-hub` left empty, as `demo-admin`:
**Admin** → **Or upload a package archive** → the downloaded file → **Confirm import**. Open
**Study area** and click the spatial units on the map. ☐

*Expected:* eight spatial units. Those of M-E are 90001 (whole, also over the land beyond the
boundary), 90002-M-E, 90003-M-E and 90005-M-E; those of the neighbouring municipality M-F are
90002-M-F, 90003-M-F, 90004 and 90005-M-F. Each shows its own municipality and the residents of step 59f.
90003-M-F is named "Postal code 90003 (fictional), part of Municipality F (fictional)". The six
parts of the split postal codes have the hatching of an estimate, because all their residents were
shared by area (#309).

**59i.** Values proposed by the municipality (#122), on the hub of step 59e. In the hub, upload the
parameter set of step 57 for study-area-a (source as in step 56, tick the box of line 41), **Save as
version 1** and **Publish 1.1.0**. In the municipal installation as `demo-admin`: **Admin** →
**New version available** → **Download** 1.1.0 → **Confirm import**. ☐

*Expected:* study-area-a 1.1.0 is active; **Parameters** says "Version in use: study-area-a
1.1.0+local.0".

**59j.** As `demo-analyst`: **Parameters** → row "Time limit of the trip (T₀), walking" (for
everyone) → **Change** → lowest `10`, most likely `15`, highest `20`, source `Municipal walking
survey (fictional)`. ☐

*Expected:* above the buttons, "When you save, the value is also proposed to the hub, with its
source. Do not write operation data in the source." After **Save as a new version**: "Saved: study-area-a 1.1.0+local.1." and "The change is
on its way to the hub as a proposal." The row shows 15 min and **local change** at once. **History
of changes** has "submission to the hub: sent", and within a minute (reload) "pending review".

**59k.** Change the demand rate of all residents for the social services desk: **Counted**, `41` of
`1200`, source `Own request log (fictional)`, tick **Computed from our own operation data**. ☐

*Expected:* the note becomes "This value stays in your installation: it is not sent to the hub."
After saving: "Nothing is sent to the hub.", the row has **local only**, and version 2 in the
history says "1 value(s) from operation data, local only". **Submissions** still lists one
submission of parameter values.

**59l.** In the hub as `demo-admin`: **Installations** → **Parameter values received** → `1`. ☐

*Expected:* one row, "Time limit of the trip (T₀)", walking: in the data package "30 min (most
likely 23.8 min–36.3 min)", proposed "15 min (most likely 11.9 min–18.2 min)" with the source. The
demand rate is nowhere. Click **Start review**, then **Approve**: "Adopted in version 2 of the
parameter set of study-area-a. The next package carries it."

**59m.** **Study areas and packages** → **Publish 1.2.0**. ☐

*Expected:* before publishing, the card of study-area-a says that the next package carries version 2
of the parameter set, "Rows changed (1)": `t0 mode=walk`. In the municipal installation the
submission becomes **published** in 1.2.0 within a minute.

**59n.** In the municipal installation as `demo-admin`, download and import 1.2.0 as in step 59i,
then open **Parameters**. ☐

*Expected:* "After the data update": "Time limit of the trip (T₀) (walking): the package now has your
value as its default." The history shows the submission **imported**. The demand rate is still a local
change, **local only**.

**59o.** As `demo-analyst`: **Parameters** → **Social services desk** in the services table →
**Change** → the staff go to the residents, both time limits of the staff's trip `10`, `15`, `20`,
source `Decision of the service (fictional)` → save. Then change its visit length to `45` with the
same source → save. ☐

*Expected:* within a minute **Submissions** lists both as **pending review**, each with 3 parameter
values: the second takes along the two time limits it needs. In the hub, the second can be
approved without the first. Both show the source, "Decision of the service (fictional)", under
the proposed configuration.

**59p.** Origins of the spatial units (#194; R13a, OQ-51). It needs an empty hub: run `make uat-hub`
again (type `yes`). As `demo-admin`: **Sources** → **Register a source**: the file
`data/synthetic/demo/hub/origins/origins-incomplete.gpkg`, name `Synthetic national origins`, layer
type **origins (where residents live)**, version `incomplete`, licence `AGPL-3.0-or-later`,
attribution `test`, processing note `DP-005`, quality **estimated**. Click **Register**. ☐

*Expected:* "Source Synthetic national origins incomplete registered." and a row in the table with
layer type "origins (where residents live)".

**59q.** **Onboarding** → **Start onboarding of M-A**, wait for **succeeded** and read the
**Validation report of the base step**. ☐

*Expected:* no errors. Under **Warnings (1)**: "1 spatial unit(s) have no origin in the origins
source, while others have: B2. A data package needs origins for all its spatial units or for none."

**59r.** Import `facilities-M-A.csv` and approve it (as in section D), create the study area of step
21 and look at its card. Then click **Publish 1.0.0**. ☐

*Expected:* the card has, under **Errors (1)**, "1 spatial unit(s) of the package have no origin,
while others have: B2. Register a version of the origins source with all of them and run the base
step again." Publishing answers with the same sentence, and **Package versions** stays empty. With the UI in Greek:
«Χωρικές μονάδες του πακέτου χωρίς αφετηρία, ενώ άλλες έχουν: 1 (B2). …».

**59s.** Register `data/synthetic/demo/hub/origins/origins.gpkg` as in step 59p, version `2026-12`.
**Onboarding** → **M-A** → **Run the base step again** and wait for **succeeded**. In the study area,
upload the parameter set of step 57, **Save as version 1** and **Publish 1.0.0**. ☐

*Expected:* the report has no warning. The error of the card is gone and the package is published.

**59t.** Click **Download 1.0.0 (.zip)**. In the municipal installation, which `make uat-hub` left
empty, as `demo-admin`: **Admin** → **Or upload a package archive** → the downloaded file →
**Confirm import**. When the baseline run has **succeeded**, open
`http://127.0.0.1:8280/api/runs/<run id>/tables/origin_gaps` in the same browser. ☐

*Expected:* the preview adds 13 origins. The table has rows for A5 only, with `origin_id` `A5-1`
(`population_share` 0.8) and `A5-2` (0.2). For `group_id` `ALL` and `service_id` `S-SD`,
`gap_share_median` of `A5-2` is above 0.2: the hamlet has more of the gap than of the residents.

## K. Finish

**60.** Stop the UAT stacks (their volumes are kept until the next `make uat-hub`):

```bash
make hub-down
podman compose -p solidaritynode-uat-municipality -f compose.yaml -f compose.hub-link.municipality.yaml down
```

☐ *Expected:* the containers are removed; `make up` (port 8080) was never touched.
