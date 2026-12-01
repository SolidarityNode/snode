# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/) (while 0.x, see [docs/releasing.md](docs/releasing.md)).

Every pull request that changes behaviour adds a line under **Unreleased** (AGENTS.md). Each release section also states known limitations and upgrade notes for installations.

## [Unreleased]

### Added: for users

- **Documentation in Greek**: the home page, the whole user guide (including roles, data updates and the FAQ), concepts and the roadmap are on the documentation site in Greek, under `el/`, with a language switcher in the header that keeps the page and the version. Terms follow `docs/i18n/glossary.md` and button names are those of the Greek UI, with the English label the first time. Technical pages (architecture, ADRs, specs, open questions, paper revisions, data-processing notes, contributing, changelog) stay in English and are marked "(στα αγγλικά)" (ADR 0019).

- **Method notes of the maintainer (2026-11-26)** recorded in the specs: Paper 4 includes **forecasting** (two users, current picture, nowcast and forecast, risk maps from hazard forecasts, scheduled reproducible runs, decision support only, weekly and hourly time scales, one-month and conditional forecasts): OQ-31 to OQ-34, decided; new open questions on spatial dependence and neighbourhoods (OQ-35), group-specific travel time (OQ-36), the spatial unit for large municipalities (OQ-37) and Paper 4 forecasting details (OQ-38 to OQ-41); OQ-30 notes the pending confirmation; `paper-revisions.md` has the Paper 4 entries; ADR 0020 (proposed) on the boundary between Paper 4 forecasting and a future digital twin; the roadmap says Paper 4 includes forecasting.
- **Version banners on the documentation site**, in English and Greek: the `latest` version says it is the latest release (vX.Y from `VERSION`) and links to the development version (dismissible); `dev` says it describes work in progress and links to the latest version (not dismissible); older releases show the outdated-version banner linking to the latest version. Links keep the page and the language. Described in `docs/releasing.md`.
- **Hub onboarding** (`DEPLOYMENT_MODE=hub`, milestone v0.2): register national raw sources (stored with SHA-256, not processed); onboard a municipality with a background **base step** that clips boundaries, spatial units, population and network for it and its buffer, assigns stable ids and runs checks (CRS, geometry, connectivity, population), with progress, cancel and a validation report; onboarding a neighbour later reuses what exists. Status per municipality (`not started → base data ready → facilities in progress → in review → published`) with who and when.
- **Facility import** in the hub from CSV, XLSX (instructions in Greek and English) or GeoPackage: validation report (required fields, services, units, location, unknown ids, likely duplicates), personal-data columns and values dropped and listed, changeset preview with field-level differences, approve or reject, complete-list closures confirmed by their number, manual edits through a form, and the history of every facility. Exports escape spreadsheet formulas.
- **Coverage matrix** per municipality and layer (missing, estimated, open data, verified by the municipality) with version and last update; included in every package.
- **Study areas and publishing**: packages assembled in the background, validated with the installation's own checks and stored immutably; semantic versions (minor for additions or updates, patch for corrections); study areas with an **update available** when a neighbour or a facility changes, with a draft changelog. Packages import into municipal installations with the existing import and preview.
- **Submissions from a municipal installation to the hub** (ADR 0014 Part A, #17): analysts and administrators check a facility file or a form edit **locally** with the hub's own checks on the active package (personal data dropped before anything leaves), send it, and follow its status (draft → sent → received → pending review → approved or rejected with the hub's comment, or rejected by validation → published in a version → imported; withdrawn until a hub administrator presses **Start review**, which is recorded and required before approving or rejecting), including how the hub resolved each conflict. The worker sends and polls (every 300 s by default, **Check now**, at most one sync, backoff while the hub is unreachable, idempotent resend); offline installations export a signed submission file. Viewers see no submissions. Only facility reference data leaves an installation; users travel as pseudonymous ids that only the installation's administrators can resolve.
- **Opening hours as a weekly pattern** (OQ-39, weekly part): the facility template's `operating_hours` follow a documented format (`Mo-Fr 08:00-16:00; Sa 09:00-13:00`, explained in Greek and English in the XLSX instructions), parsed on import in the hub and in the municipal installation into weekdays with open intervals, stored and published in packages as `operating_hours_pattern` next to the text. Greek day abbreviations (`Δε`/`Δευ` … `Κυ`/`Κυρ`, any case, with or without accents) and `κλειστά` are accepted; readable hours are stored, exported and published in the canonical form (`Δευ-Παρ 08:00-16:00` becomes `Mo-Fr 08:00-16:00`). A value in another form is kept as text and reported as a warning that names the unreadable part and gives an example. Holidays, exceptions and duty rotas stay open (OQ-39).
- **Connection to the hub** on the municipal Admin screen: configured, token present (never the token), last contact, **new version available** with **Download** into the existing import preview, and the pseudonym mapping.
- Hub: **Installations** registry (register for one study area, token `sn_inst_<installation id>_<secret>` shown once, issue new, revoke, last contact; an installation that never reached the hub signs offline files with its token alone), submissions received with source, base version and offline flag, **conflicts** shown with the three values and resolved per change before approval, offline file upload (a malformed file is refused as a bad file). Municipal side: withdrawing an exported file the hub never received is immediate; with `SOLIDARITYNODE_HUB_SYNC=false` Send is not offered and Export is; failed downloads always end `failed` with a message; the status check pages through any number of submissions.
- **UAT 02 findings (2026-11-30)**: a package of **another study area** is marked in red at the top of the import preview and imports only after its package id is typed (Admin, API `confirm_package_id`, and `make import-package`); an unreachable hub reads "The hub could not be reached. Try again later." with the technical reason under **Technical details**; dates everywhere as day/month/year with a 24-hour clock in both languages; a submission that changes nothing cannot be sent or exported and the page says why; a withdrawn submission shows no conflict (both sides); changesets and submissions name the municipality with its code (`M-A · Municipality A`); XLSX exports and templates have no fixed font colour (readable on dark themes); the opening-hours instructions give examples on separate lines, in Greek too.
- **Greek terms decided in UAT 02**: «δέσμη αλλαγών» (changeset), «ιστορικό αλλαγών» (changelog), «δήμοι-πυρήνας» (core municipalities), «Εγκαταστάσεις λογισμικού δήμων», «δυναμικότητα εξυπηρέτησης» (throughput), «δομές υπό καταχώριση», «κλειδί πρόσβασης εγκατάστασης» (installation token), «e-mail»; counts read «σφάλματα: 1» instead of «1 σφάλματα».
- **User guide link** in the footer of every page, to the documentation of the running version (`SOLIDARITYNODE_DOCS_BASE_URL`, `dev` in development).
- User guide pages **Hub** and **Working with the hub** (English and Greek); UAT 02.

### Fixed

- Texts the server built in English are now translated in the Greek UI (#13): the comparison label ("Same data version …", "Same scenario across data versions …"), the baseline scenario's name and description, the name of a duplicated scenario ("Copy of …"), the changeset version in the hub coverage matrix and the municipal study-area coverage, and "database unavailable". They come from the message catalogue (`make schemas`); scenarios stored before keep their English text and are translated too. A backend test fails when an API error text is written inline instead of from the catalogue.
- nginx refused request bodies over 1 MB, so large package uploads failed through the frontend proxy (but not on the API port); uploads are now streamed to the API (`NGINX_CLIENT_MAX_BODY_SIZE`, default 4096m).
- `make help` lists the target names again when `.env` exists (it printed `Makefile` on every line, #19); `make lint` (and CI) runs it with a second makefile to catch this.
- Greek UI: *owner* is «κάτοχος» everywhere (four texts said «ιδιοκτήτης»), as in the glossary.

### Added: technical

- Hub: migration 0011 (tables created only in a hub database; features never deleted and published packages never changed, enforced by triggers), `/hub` API (mounted only in the hub; `docs/schemas/openapi-hub.json` and generated frontend types), worker jobs `hub_onboard_base` and `hub_publish`, geoprocessing in PostGIS with streamed reading of sources (no new geospatial library), CLI commands and make targets `hub-up`, `hub-down`, `hub-seed`, `hub-register-source`, `hub-export-package`, `uat-hub`; `make test-e2e` also starts a throw-away hub. Package schema 2.1 (2.0 plus coverage of all layers and provenance; installations read 2.x). Processing notes DP-003 to DP-006; ADR 0013 and 0012 updated, ADR 0006 revisited (kept).
- New dependencies (backend): `openpyxl` 3.1.5 (MIT), `et-xmlfile` 2.0.0 (MIT), `defusedxml` 0.7.1 (PSF-2.0); `types-openpyxl` (Apache-2.0, development).
- New settings: `SOLIDARITYNODE_DOCS_BASE_URL`, `SOLIDARITYNODE_HUB_*` (storage, CRS, buffer rule and distance, duplicate distance, upload limits), `NGINX_CLIENT_MAX_BODY_SIZE`.
- Submissions: migration 0012 (municipal `submissions`, `submission_events`, `user_pseudonyms`, `hub_link`, `hub_downloads`; hub `hub_installations` and submission columns on changesets), `/submissions` and `/hub-link` API (municipality), `/hub/installation` API (installation token) and `/hub/installations`, `/hub/submission-files`, `/hub/changesets/{id}/review` (hub); one facility validator for both roles; worker jobs `hub_sync` and `hub_download` and a periodic tick (ADR 0006); CLI `hub-dev-installation` and `make hub-link-network` (development only); `make uat-hub` and `make test-e2e` connect the municipal installation to the hub over a shared network (`compose.hub-link.*.yaml`). No new dependency.
- New settings: `SOLIDARITYNODE_HUB_URL`, `SOLIDARITYNODE_HUB_TOKEN`, `SOLIDARITYNODE_HUB_SYNC`, `SOLIDARITYNODE_HUB_SYNC_SECONDS` (municipal installation), `SOLIDARITYNODE_DEV_INSTALLATION_TOKEN` (development only).
- Documentation tooling: `mkdocs-static-i18n` 1.3.1 (MIT) in `tools/docs/`. `scripts/docs_i18n.py`, run by `make lint` and the docs workflow, warns about Greek pages whose English source changed (front matter `translated_from_sha256`) and fails if a user-guide page has no Greek version; `make docs-stamp PAGE=…` records an updated translation. New glossary terms are marked *proposed*.

## [0.1.0] - unreleased

<!-- The maintainer replaces "unreleased" with the date of the v0.1.0 tag (docs/releasing.md). -->

First version: the **platform foundation** of a municipal installation, on synthetic data, with the diagnostic model only. Pull requests [#1](https://github.com/SolidarityNode/snode/pull/1) (bootstrap), [#3](https://github.com/SolidarityNode/snode/pull/3) (AGENTS.md), [#4](https://github.com/SolidarityNode/snode/pull/4) (CI), [#5](https://github.com/SolidarityNode/snode/pull/5) (OQ-29), [#6](https://github.com/SolidarityNode/snode/pull/6) (platform mechanics) and the documentation site.

### Added: for users

- **Sign-in and roles**: local accounts (administrator, analyst, viewer); passwords of at least 12 characters, common passwords refused; sign-in throttling with delays and temporary locks; the last active administrator is always kept (ADR 0015).
- **Study area** on a map (Leaflet): core and buffer units, facilities and network; data quality on every feature (verified by the municipality, open data, estimated); coverage per municipality and layer; **edge-effect warnings** for units next to a neighbour without facility data (OQ-28, warning only); keyboard navigation and a text list of every feature.
- **Scenarios**: versioned "what if" overlays built on the map (close an edge per mode, facility disruption severity, capacity changes in percent or absolute amounts), validated against the active data, private or shared; network and population changes accepted as recorded-only placeholders (ADR 0016).
- **Runs** in the background with progress and cancel; every run immutable and reproducible (scenario version, data version, code version, model and version, seed, configuration, environment); identical inputs reuse the earlier run (ADR 0017).
- **Results** by spatial unit, group and service with the median and a 90 % interval everywhere, an optional uncertainty map and data-quality layer; **comparison** with the baseline or across data versions of one scenario (one shared colour scale, difference of medians); **export** to CSV and GeoPackage with the reproducibility metadata.
- **Data packages** (ADR 0013): preview of changes, checksums, import in one transaction, every version kept, rollback to an earlier version (Admin screen, `make import-package`, `make activate-version`); after an update, a baseline run is queued and every scenario revalidated; old runs offer **Rerun on data X**.
- English and Greek interface, with the terms of `docs/i18n/glossary.md`; the footer names the build (backend version and commit, frontend commit, data version).
- `docs/concepts.md` for municipal staff; UAT checklists `docs/uat/00-bootstrap.md` and `docs/uat/01-platform.md` with screenshots.

### Added: technical

- Monorepo: `core` (Python 3.12, typed domain model and module interfaces, no web or database dependencies), `backend` (FastAPI, SQLAlchemy, Alembic, PostGIS), `frontend` (React, TypeScript, Vite), `docs`, synthetic data, Makefile; Podman by default, Docker supported (ADR 0001, 0011).
- `core`: domain model indexed by `spatial unit × social group × service × time` (ADR 0003), uncertain values, variable catalogue, model registry, scenario overlay with the order of application (OQ-30, proposed), summary statistics of samples, and the diagnostic model `diagnostic-v0` 0.2.1 (labelled "Diagnostic model: not a research result").
- `backend`: PostgreSQL job queue and `worker` service with heartbeat lease, cancel and optional maximum runtime (ADR 0006); results summaries in PostGIS and Monte Carlo samples in Parquet with SHA-256 (ADR 0008); deployment role `municipality` | `hub` locked in the database (ADR 0012); anonymous ticket schema with the facility field (OQ-29), nothing stored (ADR 0010); scenario JSON Schema and OpenAPI exported to `docs/schemas/` (`make schemas`); server messages with stable codes translated by the UI.
- Operations: `make setup`, `up`, `uat`, `reset`, `seed`, `check-config` (refuses placeholder secrets in production), `create-admin`, `db-shell`, `clear-login-locks`; `APP_ENV`; `/health`, `/health/ready`, `/version`.
- Synthetic demo dataset (DP-001) and demo packages 1.0.0 and 1.1.0 (DP-002), generated by scripts.
- Quality: ruff, mypy strict, ESLint, Prettier, Vitest, pytest, Playwright end-to-end test in a throw-away stack; CI per component, image builds with Podman and Docker, licence check, DCO check, Dependabot.
- Governance: AGPL-3.0-or-later, `AGENTS.md` rules for every contributor and coding agent, contributing guide, code of conduct, security and trademark policies, ADRs 0001–0017, open questions OQ-1 to OQ-30.

### Documentation

- Documentation site (MkDocs with the Material theme, versioned with mike, published to GitHub Pages): user guide with one page per screen, roles and FAQ; architecture pages per component with Mermaid diagrams of the run lifecycle, run statuses, data update flow, data model and scenario application order; roadmap; release process (`make docs`, `make docs-build`). The README and the docs home show the SN Kintsugi logo with the platform version from `VERSION`; the logo is also the site icon and favicon, and the logo with "SN Kintsugi" replaces the name in the header of the web application, which uses it as favicon too.
- Generated and CI-checked: the ADR index, the specifications index, the open-question counts (`make docs-generate`) and the dependency and licence report `docs/architecture/dependencies.md` (`make deps-report`); link checking of the README and docs.
- The platform version has one source, the file `VERSION` (`make version`, `make version-sync`, checked by `make lint`), and the run reproducibility record names it (`environment.solidaritynode`, not in the input hash).
- README as a short landing page; `CITATION.cff`; milestones per roadmap step and labels `paper:1` … `paper:4`.
- Rules: diagrams are Mermaid and change with the behaviour they describe; every PR that changes behaviour adds a line under **Unreleased** and updates the user guide page it affects.

### Known limitations

- **Diagnostic model only.** No research method is implemented; results check the platform and are not accessibility, need, vulnerability or resilience.
- **No hub onboarding yet.** Only the municipal installation is complete; data packages are imported by hand (roadmap step 2).
- **OpenStreetMap tiles are for development only.** Light interactive use within the OSMF tile usage policy; use `SOLIDARITYNODE_BASEMAP=blank` offline or for any heavier use, until a tile source for production is chosen.
- **No backup guide yet.** The database and the results volume must be backed up together; nothing is deleted automatically.
- Disruption severities, network and population changes are recorded only, with no effect on results.
- No request tickets are stored until the privacy rules are decided (OQ-21, ADR 0010).
- Synthetic data only.

### Upgrade notes

- First release: install from scratch (`make setup`, then `make up` and `make create-admin`, or `make uat` for a test machine). Runs queued before an upgrade fail with "Start the run again".

[Unreleased]: https://github.com/SolidarityNode/snode/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/SolidarityNode/snode/commits/v0.1.0
