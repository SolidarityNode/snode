# UAT 01: Platform mechanics

Manual acceptance test for the platform PR (`feat/platform-mechanics`). It checks that a user
can, in the browser and with synthetic data only, look at the study area, create and save a
scenario, run it in the background, follow it, see and export results, compare them with the
baseline, import a new data package version and find everything again. **No scientific method
exists yet:** every result comes from the *diagnostic model* and carries a banner saying so.

Before you start, complete the one-time setup in [`README.md`](README.md#1-one-time-setup-on-a-fresh-machine-windows-with-wsl2-and-podman).
Tick each step when the result matches. If a step does not match, stop and report it (step
number, what you saw, build commit from the footer) as a comment on the PR.

Screenshots of the main screens, taken on the synthetic data by an automated walk through this
checklist (`make uat-screenshots`, see [`README.md`](README.md#7-regenerating-the-user-guide-screenshots)),
are in [`screenshots/01-platform/`](screenshots/01-platform/), and with the UI in Greek in
[`screenshots/01-platform/el/`](screenshots/01-platform/el/).

Two browsers help: use a normal window for the analyst and a private window for the
administrator or viewer, so both stay logged in.

## A. Start from a clean state

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 1 | In the terminal: `make setup`, then `make uat` and type `yes` | After a few minutes it prints "UAT environment ready", the address `http://127.0.0.1:8080` and two demo accounts: `demo-admin / demo-admin-pass` and `demo-analyst / demo-analyst-pass`. | ☐ |
| 2 | `make ps` | Four containers are `Up`: `db`, `backend`, `worker`, `frontend` (db, backend and frontend say `healthy`). | ☐ |
| 2a | `make check-config APP_ENV=production` | No Python traceback. The first line is "configuration INVALID (APP_ENV=production): N problem(s)", then one line per problem, at least: the session cookie (`SOLIDARITYNODE_SESSION_COOKIE_SECURE=true`) and the placeholder secret ("database_url (password)"), plus the code version if your checkout has local changes. No password or other secret value is printed. The last line is make's "make: *** [Makefile:…: check-config] Error 1" (the check exited with code 1; make itself then exits with 2). `make check-config` without `APP_ENV` says "configuration OK (APP_ENV=development)". | ☐ |

## B. Log in

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 3 | Open http://127.0.0.1:8080 | The **Log in** page opens. The footer shows `no data imported` or the data version, then `backend 0.1.0 (<commit>, development) · frontend <commit>`. The commit matches `git rev-parse --short=12 HEAD`. | ☐ |
| 4 | Log in as `demo-analyst` with the password `wrong-password` | Red message "Wrong username or password." | ☐ |
| 4a | Log in as `uat-nobody` (a user that does not exist) with any password, six times in a row, waiting a few seconds between tries | The first tries say "Wrong username or password." (the same message as for a real user). If you try again at once, or from the sixth try on, the message is "Too many failed sign-in attempts. Wait a few minutes and try again." Nothing says whether the user exists. Logging in as `demo-analyst` right after still works: failed tries for one username never block another. (Behind rootless Podman the platform cannot see browser addresses, so only usernames are counted; `make logs` shows the warning "client addresses are not visible … only per-username limits apply" once.) | ☐ |
| 4b | In the terminal: `curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -d '{"username":"demo-analyst","password":"demo-analyst-pass"}' http://127.0.0.1:8080/api/auth/login` | `200`: the same sign-in through the frontend proxy works. | ☐ |
| 4c | Try `uat-nobody` again: it is refused with "Too many failed sign-in attempts …". In the terminal: `make clear-login-locks USERNAME=uat-nobody` | It prints "Cleared 1 sign-in delay/lock record(s) for username 'uat-nobody'." The next try as `uat-nobody` says "Wrong username or password." again (without it the lock ends by itself 15 minutes after the fifth failure; refused tries do not extend it). | ☐ |
| 5 | Log in as `demo-analyst` / `demo-analyst-pass` | The **Study area** page opens. The header says "Signed in as demo-analyst (analyst)". There is no **Admin** link. The footer shows `data demo-study-area-a 1.0.0`. | ☐ |

## C. Study area

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 6 | Look at the page | "Data package demo-study-area-a, version 1.0.0 (2026-11-24). **Synthetic data.**" An orange warning says "Edge-effect warning for units A3, A6 …". | ☐ |
| 7 | Look at the map | Six squares of municipality A (dark solid outline, dotted = open data) and two squares of B on the right (grey **dashed** outline, **hatched** = estimated). A3 and A6 (next to B) have a thick orange outline. Three blue dots (facilities F1, F2, F3) and lines (network). Without internet, or with `SOLIDARITYNODE_BASEMAP=blank`, the background is empty; otherwise it shows sea and "© OpenStreetMap contributors". The legend below explains every symbol in words. | ☐ |
| 8 | Click the dot **F1** on the map (or open "facilities" in **Features (text list)** and click `F1 · Community centre 1`) | The **Selected feature** panel shows F1: municipality M-A, role core, quality "verified by the municipality", valid from 2026-01-01, and the services with places, staff and throughput. | ☐ |
| 9 | Click unit **A3** | The panel shows A3, role core, quality open data, the edge-effect explanation and population by group. | ☐ |
| 10 | Click the line **E02** (between A2 and A3) | The panel shows edge E02 with length 2000, walking time 24, car time 4 and "Can be closed: true". | ☐ |
| 11 | Look at **Data coverage per municipality and layer** | M-A: facilities `verified`, transit `missing`. M-B: population `estimated`, facilities **`missing`** (in red), transit `missing`. | ☐ |
| 12 | Press **Tab** until the map has a blue focus frame, then press the arrow keys and `+` / `-` | The map pans and zooms with the keyboard. | ☐ |
| 12a | In the terminal: `curl -sI http://127.0.0.1:8080/ \| grep -i referrer` | `Referrer-Policy: strict-origin-when-cross-origin` (map tiles keep a Referer, as the OSMF tile usage policy requires; ADR 0007). | ☐ |
| 13 | Switch **Language** to Ελληνικά, then back to English | All texts change to Greek (menu, titles, legend, table headings) and back, with the terms of `docs/i18n/glossary.md`: "φαινόμενο ορίου" for the edge effect, "ανοιχτά δεδομένα" (not ανοικτά). | ☐ |

## D. Scenarios list

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 14 | Click **Scenarios** | "My scenarios: You have no scenarios yet." Under **Shared scenarios**: "Baseline (no changes)", owner "system", latest run **succeeded** (1.0.0), a link to that run. | ☐ |

## E. Scenario editor

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 15 | Click **New scenario** | The editor opens with a map. Under **Validation** an error about the name; **Save** is greyed out. | ☐ |
| 16 | In **Name** type only `UAT close E02`. Then, in the **Visibility** list, choose **shared** | Below the list: "Shared: visible to every user of this installation, including viewers." (with **private**: "Private: visible to you and to administrators."). Within a second **Validation** says "The scenario is valid for the active data." and **Save** becomes active. | ☐ |
| 17 | Click the line **E02** on the map (or open **Facilities and edges (text list)** and click **Close edge E02**) | E02 turns orange and dashed. **Changes relative to the baseline** shows "Closed edges: E02" with **walking** and **car** ticked. Validation now shows an error "a disruption scenario must state its rationing case (OQ-24)"; **Save** is greyed out. | ☐ |
| 18 | In the text list, try **Close edge E01** | The button is greyed out and says "(cannot be closed)". | ☐ |
| 19 | Set **Rationing case (OQ-24)** to **uniform** | Validation is valid again. | ☐ |
| 20 | Click the dot **F1** (or **Select F1**). In **Selected facility** type `0.5` in **Disruption severity DS** | The list shows "Facility F1: severity 0.5". F1 turns orange on the map. | ☐ |
| 21 | Type `2` in the severity field | Validation shows an error ("less than or equal to 1"); **Save** is greyed out. Change it back to `0.5`. | ☐ |
| 22 | In **Capacity change** choose service `S-HC`, input **staff**, **percent of baseline**, amount `20`, click **Add change** | The list shows "Facility F1, S-HC: staff 20 %". | ☐ |
| 23 | Click **Save** | "Saved as version 1." The title becomes "Scenario: UAT close E02" with "Version 1, created against data 1.0.0, owner demo-analyst". | ☐ |
| 24 | Change the description to `second version` and click **Save as new version** | "Saved as version 2." | ☐ |
| 25 | Go back to **Scenarios**, click **New scenario**, name it `UAT F3 staff`, select **F3**, add a capacity change S-HC staff, **absolute amount** `1`, **Save** | Saved as version 1. (This scenario refers to F3, which data version 1.1.0 closes; see step 47.) | ☐ |

## F. Run, progress and results

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 26 | Open **UAT close E02** from **Scenarios** and click **Run this version** | The run page opens with a yellow banner "**Diagnostic model: not a research result.** …". **Status** goes from **queued** to **running** with a moving progress bar and "… % done", then to **succeeded** (a few seconds). | ☐ |
| 27 | Under **Show** choose **Group** Older people, **Service** Home care, **Indicator** "Walking time to nearest facility (diagnostic)" | The map colours the six A units; B units are grey and dashed ("Not reported"). A3 and A6 have an orange outline. The table row **Unit A3** shows value `66 min (deterministic, no uncertainty)`, **Before the scenario** `30`, **Changed: changed**, and "⚠ edge effect (OQ-28)". | ☐ |
| 28 | Choose **Indicator** "Diagnostic noise (meaningless)" | Each value is shown as the central value with its 90 % interval in brackets, for example `0.05 (-1.6–1.7)`; the column heading says "Median (90 % interval)". Below the map: "Colours show the median; the 90 % interval is in the tooltip and the table." | ☐ |
| 28a | Look at **Map layers** above the map | Two boxes, both **unticked**: "Uncertainty: show a second map of the interval width" and "Data quality: hatching for estimated, dots for open data". The results map has **no** hatching or dots and the legend has no quality entries. A note says how many of these units use estimated or open data, and the **Warnings** column marks them in words ("data quality: open data"). | ☐ |
| 28b | Point at unit **A3** on the map | The tooltip names the statistic: "Unit A3, median (90 % interval): 0.05 (-1.6–1.7)", plus "⚠ edge effect (OQ-28)". The legend title ends with ", median (1)". | ☐ |
| 28c | Tick **Uncertainty** | A second map "Uncertainty (width of the 90 % interval)" appears next to the first, in **blues** (not the value colours, not hatching or dots), with its own legend "Uncertainty of … : width of the 90 % interval". Its tooltips add "interval width …". Switch **Indicator** to the walking time: every unit has the lightest blue and the note says "This indicator is deterministic: its interval has no width." Untick **Uncertainty**: the second map disappears. | ☐ |
| 28d | Tick **Data quality** | Dots (open data) and hatching (estimated) appear on the map, and the legend adds "Quality: estimated (hatched)" and "Quality: open data (dotted)". The note about hidden quality disappears. Untick it again. Open **Study area**: the quality patterns are always shown there. | ☐ |
| 29 | Look below the table | "Hand-check of baseline travel times: 48 of 48 match. With the scenario: 48 of 48 match (walking, car)." **What changed per unit** lists A2 ("F1: S-HC staff 4 -> 4.8; F1: DS = 0.5 (recorded only); edge E02 closed") and A3 ("edge E02 closed"). The severity is recorded only: no method turns it into lost capacity yet. | ☐ |
| 30 | Look at **Reproducibility** | Scenario and version (`UAT close E02 (v2)`), data package `demo-study-area-a 1.0.0`, code version (the commit), model `diagnostic-v0 0.2.1`, seed `1`, configuration (with `n_samples`), input hash, samples file (SHA-256), environment (python, numpy, platform; not in the hash), created and finished times. If the code version ends in `-dirty` (the repository had uncommitted changes when you ran `make up`), an orange note says the run can be reproduced only on this machine; with a clean checkout there is no note. | ☐ |
| 31 | Click **Export CSV** and **Export GeoPackage** | Two zip files download. The CSV zip contains `results.csv` (columns include `median`, `low`, `high`, `mean`), `travel_times.csv`, `unit_changes.csv` and `metadata.json` (with all reproducibility fields, `interval_quantiles` `[0.05, 0.95]`, a `statistics` section saying what each column is, `samples_sha256`, and the diagnostic notice). The GeoPackage opens in QGIS with a `results` layer of unit polygons in EPSG:2100. | ☐ |
| 32 | Go to **Scenarios** | **UAT close E02** shows its latest run **succeeded** (1.0.0). | ☐ |
| 33 | Click **Run** on the row of **UAT close E02** | The **same** run opens again at once (same reproducibility fields and times): identical inputs reuse the existing result. | ☐ |
| 33a | In the terminal (from the repository folder): `curl -s -c /tmp/sn-cookie -H 'Content-Type: application/json' -d '{"username":"demo-analyst","password":"demo-analyst-pass"}' http://127.0.0.1:8080/api/auth/login > /dev/null && curl -s -b /tmp/sn-cookie -H 'Content-Type: application/json' -d @docs/uat/scenarios/placeholders.json http://127.0.0.1:8080/api/scenarios \| grep -o '"latest_version":[0-9]*'` | `"latest_version":1`: the scenario **UAT placeholders** is saved. It has a travel-time change on E01, a new edge E-NEW, a population change in A1, and it closes E-NEW (the editor has no fields for these changes yet, so they are saved through the API). | ☐ |
| 33b | In the browser, **Scenarios** → open **UAT placeholders** | **Changes relative to the baseline** says "3 network or population change(s): recorded only, no effect yet (ADR 0016); kept when you save." and "Closed edges: E-NEW" with **walking** ticked. Validation is green. | ☐ |
| 33c | Change the **Description** to `edited in the editor` and click **Save as new version** | "Saved as version 2." | ☐ |
| 33d | Reload the page | The description is `edited in the editor` and the line "3 network or population change(s): recorded only, no effect yet …" is still there: saving from the editor kept them. | ☐ |
| 33e | Click **Run this version** and wait for **succeeded** | A section **Recorded, no effect yet (ADR 0016)** lists four lines: the E01 travel-time change, the new edge E-NEW, the population change in A1 ("(recorded only)"), and "new edge E-NEW is closed by the same scenario: added, then closed, so no net effect (OQ-30)". With Home care and walking, every unit shows **Changed: no** (nothing was applied). The hand-check says "With the scenario: 24 of 24 match (car). Not checked with the scenario: walking. …": the scenario closes E-NEW for walking, and the package has hand-checked times only for no closure and for E02 closed. **What changed per unit** says "No changes: …". In Ελληνικά the four lines are in Greek (for example "τμήμα E01, πεζή: χρόνος διαδρομής -20 % (καταγράφεται μόνο)"). | ☐ |

## G. Cancel

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 34 | Open **UAT close E02**, set **Random seed** to `2` and **Pause after each step** to `3`, click **Run this version**, then click **Cancel run** while it is running | Within a few seconds the status becomes **cancelled** with "Cancelled by a user while running." No results are shown. | ☐ |

## H. Compare with the baseline

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 35 | Open the succeeded run of step 26 (Scenarios → status link) and click **Compare with baseline** | The **Compare runs** page shows the diagnostic banner, "Same data version 1.0.0", three maps (A: UAT close E02, B: Baseline (no changes), Difference A − B) and a legend. | ☐ |
| 36 | Choose Home care and the walking indicator | Columns "A: median (90 % interval)", "B: median (90 % interval)" and "Difference of medians A − B". Row A3: A `66 min (deterministic, no uncertainty)`, B `30 min (…)`, difference `36`. Units without a change show difference `0`. | ☐ |
| 36a | Look at maps A and B and the legend under them | **One** legend for both maps, titled "Walking time …, median (min): one colour scale for A and B". A unit with the same value has the **same colour** on A and B (for example A1). A3 on map A (66) has the darkest class. | ☐ |
| 36b | Tick **Uncertainty**, then untick it | Maps A and B switch to blues for the interval width, with one legend "… width of the 90 % interval (min), one scale for A and B"; for the deterministic walking time every unit has the lightest blue. Unticking restores the value colours. | ☐ |

## I. Worker stops during a run

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 37 | Start a run of **UAT close E02** with seed `3` and pause `5` (about 30 seconds). While it is **running**, in the terminal: `make stop SERVICE=worker` | Within a few seconds the run page shows **failed** with "The run failed: Interrupted: the worker (worker) stopped while this run was running (…). No results were stored. Start the run again." | ☐ |
| 38 | `make up`, wait for `make ps` to show the worker `Up`, then run **UAT close E02** with seed `3` again | A **new** run is queued (the failed one is not reused) and **succeeds**. | ☐ |

## J. Administration: users and data packages

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 39 | In a private window log in as `demo-admin` / `demo-admin-pass`, click **Admin** | **Data packages** shows "Active data: demo-study-area-a 1.0.0" and one imported version (active). **Users** lists demo-admin and demo-analyst. | ☐ |
| 39a | Under **New user** try `uat-viewer` with the password `qwerty123456`, role **viewer** | Refused: "this password is on the list of commonly used passwords; choose another one". The password field says "at least 12 characters; common passwords are refused". | ☐ |
| 40 | Under **New user** create `uat-viewer`, password `uat-viewer-pass`, role **viewer** | The user appears in the table. | ☐ |
| 40a | In the **Role of demo-admin** and **demo-admin is active** controls of your own row | They are greyed out: an admin cannot demote or disable themselves, and the last active admin can never be. | ☐ |
| 41 | Under **Packages available on the server** click **Preview demo-1.1.0** | A preview appears: status "update", compared with active 1.0.0, schema 2.0. In **Changes per layer**, facilities: added **F4**, changed **F2 (services)**, closed **F3**, unchanged 1; all other layers have no changes. **Coverage changes:** M-B / facilities: missing → verified by the municipality. The changelog shows 1.0.0 and 1.1.0. Nothing is imported yet (footer and active version still 1.0.0). | ☐ |
| 42 | Click **Confirm import** | "Imported as data version 2; it is now active." with a link **Baseline run for the new data**, and "Scenarios that refer to closed or missing features: UAT F3 staff: facility F3: closed or missing …". | ☐ |
| 43 | Click **Preview demo-1.1.0** again | Status "same version already imported"; the button says "Already imported (nothing to do)". | ☐ |
| 44 | In the terminal: `make import-package PKG=data/synthetic/packages/demo-1.1.0` | The preview is printed and the command ends with "This version is already imported: nothing to do." | ☐ |
| 45 | In the terminal: `cp -r data/synthetic/packages/demo-1.1.0 /tmp/broken && echo "x" >> /tmp/broken/tables/groups.csv && make import-package PKG=/tmp/broken` | Refused: "import-package: checksum mismatch for tables/groups.csv: the file is damaged or was changed". Nothing is imported. | ☐ |
| 46 | Back in the browser, under **Imported versions** | Two versions: 1.1.0 **active**, 1.0.0 **kept**. | ☐ |
| 46a | Look at **Results storage** on the Admin screen | "N samples file(s) for N run(s): … MB; free on the results volume: … MB.", the table **Runs with samples** with "Samples kept until …" and a **Keep** box per run, and "Samples are deleted 30 days after they are written, unless kept; results and summaries stay. Back up the database and the results volume together." | ☐ |

## K. After the update (analyst window, reload the page)

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 47 | Open **Scenarios** | **UAT F3 staff** shows "Needs attention with the current data: facility F3: closed or missing …" and has no **Run** button. **UAT close E02** shows "Latest run on data 1.0.0: succeeded", a link to that run (it has no run on 1.1.0 yet). The footer shows data 1.1.0. Opening **UAT close E02** shows "Created against data 1.0.0; active data is 1.1.0. A run uses the active data." next to **Run this version**. | ☐ |
| 48 | Open **Study area** | No edge-effect banner; A3 and A6 have no orange outline. A fourth dot **F4** appears in B. **F3** is white with a grey dashed ring; clicking it shows "Valid to (closed) 2026-12-01" and "Closed true". Coverage: M-B facilities **verified by the municipality**. Below the changelog, **Licences and attribution per layer** lists the five layers, each AGPL-3.0-or-later with its attribution. | ☐ |
| 49 | Open the run of step 26 | An orange note: "This run used data 1.0.0; the active data is 1.1.0." with **Rerun on data 1.1.0**. Its results are unchanged (A3 still 66). | ☐ |
| 50 | Click **Rerun on data 1.1.0** and wait for **succeeded**; choose Home care and walking | A3 now shows `18 min` (F4 across the border) without an edge-effect warning; A1 shows `30 min` (F3 closed, so A1 goes to F1). | ☐ |
| 51 | Under **Runs of this scenario**, next to the 1.0.0 run, click **Compare with this run** | The comparison page says "Same scenario across data versions 1.0.0 → 1.1.0. Only allowed because both runs belong to the same scenario." Row A3: A `18 min (…)`, B `66 min (…)`, difference `-48`. Maps A and B share one legend ("one colour scale for A and B"). | ☐ |
| 52 | Change the address to `/runs/<id of this 1.1.0 run>/compare?with=<id of the Baseline run on 1.0.0>` (ids are in the addresses of those run pages) | Refused with a message: "the runs use different data versions (1.1.0 and 1.0.0); compare runs on the same data version, or two runs of the same scenario". | ☐ |
| 52a | In the **admin** window: **Admin** → **Imported versions**, next to 1.0.0 click **Make 1.0.0 active again** | A question: "Make demo-study-area-a 1.0.0 the active data again? A baseline run is queued on it and every scenario is revalidated; nothing is deleted." Nothing has changed yet. | ☐ |
| 52b | Click **Yes, make it active** | "Data version 1.0.0 is active again." with a link **Baseline run for the new data**. Active data: 1.0.0; 1.1.0 is **kept**. In the analyst window (reload), **Scenarios** no longer flags **UAT F3 staff** (F3 is open in 1.0.0), and the run of step 50 still shows data 1.1.0. | ☐ |
| 52c | In the terminal: `make activate-version VERSION=1.1.0`, then type `yes` | It describes the change ("… 1.1.0 … will become active again instead of 1.0.0 …"), asks, then prints "Data version 1.1.0 is active again." and the baseline run id. The Admin screen shows 1.1.0 active. Running the same command again says "already active: nothing to do". | ☐ |

## L. Viewer

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 53 | In the private window log out, log in as `uat-viewer` / `uat-viewer-pass` | No **Admin** link, no **New scenario** button. **Shared scenarios** lists Baseline and **UAT close E02** (its visibility column says **shared**), but **not** UAT F3 staff or UAT placeholders (private). If **UAT close E02** is missing here, it was saved as private in step 16: check its **Visibility** in the analyst window. A shared scenario that was never run says "Not run yet. Ask an analyst to run it." and has no link. | ☐ |
| 54 | Click the latest-run link of **UAT close E02** | The run opens: results, map, table and exports are visible; there is no **Cancel**, **Run** or **Rerun** button. The table title names the group and service ("… Older people, Home care"), not their codes. | ☐ |
| 54a | Change the address to `/runs/00000000-0000-0000-0000-000000000000`, then switch to Ελληνικά | A page "Run not found" ("Η εκτέλεση δεν βρέθηκε") explains that the run does not exist or belongs to a private scenario of another user, with a button **Back to Scenarios**. No English text in the Greek page. | ☐ |
| 54b | In the **admin** window open **Scenarios** | Below **Shared scenarios**, a table "Private scenarios of other users (visible to you as an administrator)" lists **UAT F3 staff** and **UAT placeholders**, each with "private (owner demo-analyst)". | ☐ |
| 55 | Open http://127.0.0.1:8080/admin | "This page is for administrators." | ☐ |

## M. Clean up

| # | Do | Expected result | ✓ |
| --- | --- | --- | --- |
| 56 | `make down` | All containers stop; `make up` later keeps the data. `make uat` starts again from zero. | ☐ |
