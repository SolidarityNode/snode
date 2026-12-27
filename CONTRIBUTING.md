# Contributing to SolidarityNode

Thank you for your interest. SolidarityNode is early-stage research software: code, methodological review, documentation and synthetic test data are all welcome.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately as described in [SECURITY.md](SECURITY.md).

## Before you start

Read, in this order:

1. [`AGENTS.md`](AGENTS.md): domain invariants, architecture rules and conventions. They apply to every contributor, human or AI (Claude Code, Codex, Cursor and other coding agents all read this file).
   - Also read the `AGENTS.md` of the folder you work in ([`core/`](core/AGENTS.md), [`backend/`](backend/AGENTS.md), [`frontend/`](frontend/AGENTS.md), [`data-processing/`](data-processing/AGENTS.md)). The root file always applies; if the two conflict, the root wins and the conflict should be reported.
   - The same area rules with short explanations and examples are in [`docs/conventions/`](docs/conventions/README.md).
   - `CLAUDE.md` files only import `AGENTS.md` for Claude Code; they never contain rules.
2. [`docs/specs/README.md`](docs/specs/README.md): how the specification is organised.
3. [`docs/specs/00-domain-model.md`](docs/specs/00-domain-model.md) and [`docs/specs/open-questions.md`](docs/specs/open-questions.md).
4. [`docs/architecture.md`](docs/architecture.md).

## Development setup

Requirements: `git`, `make`, [`uv`](https://docs.astral.sh/uv/), Node.js 26 with [`pnpm`](https://pnpm.io/) 12, and Podman (default) or Docker for the full stack.

```bash
make setup        # check tools, create .env if missing, install locked dependencies
make test-db      # once per session: PostGIS for the backend tests (or keep `make up` running)
make lint test    # must pass before every commit (unit and integration tests, no containers)
make test-e2e     # end-to-end test in a throw-away stack; also runs in CI on every PR
make up           # start db, backend and frontend (Podman by default)
make down
```

`make setup` names any missing tool (`uv`, `node`, `pnpm`); install it and open a new login shell so it is on `PATH`. No manual editing of `.env` is needed for development.

With Docker instead of Podman:

```bash
CONTAINER_ENGINE=docker COMPOSE="docker compose" make up
```

### Without containers

Where neither Podman nor Docker runs (for example a cloud development machine), the application can run directly on the machine, on the demo data:

```bash
make local-up     # fresh state: empties the database "uat", imports the demo, starts everything
node scripts/browser-look.cjs /scenarios --lang el --phone --out scenarios.png
make local-down
```

It needs `make setup`, a running PostgreSQL with PostGIS, and [Mailpit](https://mailpit.axllent.org/) on `PATH` (or its path in `MAILPIT_BIN`). `LOCAL_DATABASE_URL` names the database (default `postgresql://solidaritynode:ci-only@127.0.0.1:5432/uat`): it must be on this machine and be called `uat` or end in `_uat`, because `make local-up` **deletes and recreates it**; its user must be allowed to create databases and the `postgis` extension. The ports are `LOCAL_BACKEND_PORT` (8000), `LOCAL_FRONTEND_PORT` (5173), `LOCAL_MAILPIT_PORT` (8025) and `LOCAL_SMTP_PORT` (1025). Development only: it uses the Vite server, not the nginx image.

`scripts/browser-look.cjs` opens a page in Chromium, signed in as a demo user, and reports errors, a screenshot and, with `--phone`, whether the page is wider than the screen. The end-to-end tests stay in `frontend/e2e` (`make test-e2e`).

`make help` lists all targets. Optional local hooks: `uvx pre-commit install`.

## Configuration

All configuration comes from `.env` (git-ignored), created by `make setup` from [`.env.example`](.env.example). `make setup` also warns when `.env` lacks a key that `.env.example` defines. Defaults are safe for local development; secrets are `change-me` placeholders, which the backend **refuses** when `APP_ENV` is anything other than `development` or `test` (check with `make check-config APP_ENV=production`). Production values are never committed.

| Setting | Used by | Default | Meaning |
| --- | --- | --- | --- |
| `POSTGRES_DB` | db, backend | `solidaritynode` | Database name |
| `POSTGRES_USER` | db, backend | `solidaritynode` | Database user |
| `POSTGRES_PASSWORD` | db, backend | `change-me` | Database password (secret) |
| `DB_HOST_PORT` | compose | `5432` | Host port for PostgreSQL, bound to 127.0.0.1 |
| `BACKEND_HOST_PORT` | compose, Makefile | `8000` | Host port for the API, bound to 127.0.0.1 |
| `FRONTEND_HOST_PORT` | compose, Makefile | `8080` | Host port for the frontend, bound to 127.0.0.1 |
| `APP_ENV` | backend | `development` | `development`, `test` (test suite) or `production`; outside development and test, placeholder secrets are refused |
| `SOLIDARITYNODE_LOG_LEVEL` | backend | `info` | `debug`, `info`, `warning` or `error` |
| `SOLIDARITYNODE_DATABASE_URL` | backend on the host | built from `POSTGRES_*` in compose | SQLAlchemy URL (secret) |
| `SOLIDARITYNODE_CORS_ORIGINS` | backend | `["http://localhost:5173"]` | Origins allowed to call the API directly |
| `DEPLOYMENT_MODE` | backend, worker, CLI | `municipality` | `municipality` or `hub` (ADR 0012). Stored in the database at first initialisation; the backend refuses to start if it later differs. The hub (raw sources, onboarding, facility imports, packages) is described in the user guide, "Hub" |
| `SOLIDARITYNODE_BASEMAP` | backend → frontend | `osm` | Map background: `osm` (OpenStreetMap tiles, attributed, needs internet) or `blank` (offline) |
| `SOLIDARITYNODE_DIAGNOSTIC_STEP_DELAY_S` | runs | `0.5` | Pause after each progress step so progress and cancel can be followed; recorded in the run configuration |
| `SOLIDARITYNODE_SESSION_HOURS` | backend | `12` | Login session lifetime |
| `SOLIDARITYNODE_SESSION_COOKIE_SECURE` | backend | `false` | Session cookie only over HTTPS; **must be `true` with `APP_ENV=production`** (the backend and `make check-config` refuse otherwise) |
| `SOLIDARITYNODE_PUBLIC_URL` | backend | `http://127.0.0.1:<FRONTEND_HOST_PORT>` | Address of the web interface; sign-in e-mails link to `<this>/sign-in` (ADR 0023). **Must be `https` with `APP_ENV=production`** |
| `SOLIDARITYNODE_SMTP_HOST`, `SOLIDARITYNODE_SMTP_PORT` | backend | `mailpit`, `1025` | Outgoing mail server for sign-in e-mails; the default is the development catcher Mailpit, which delivers nothing |
| `SOLIDARITYNODE_SMTP_SECURITY` | backend | `none` | `none`, `starttls` or `tls` (implicit TLS, usually port 465) |
| `SOLIDARITYNODE_SMTP_USER`, `SOLIDARITYNODE_SMTP_PASSWORD` | backend | empty | Mail server account; empty for no authentication. The password is a secret (`change-me` is refused outside development and test) |
| `SOLIDARITYNODE_MAIL_FROM` | backend | `SN Kintsugi <no-reply@example.invalid>` | Sender of sign-in e-mails |
| `SOLIDARITYNODE_SIGN_IN_RESEND_SECONDS` | backend | `60` | No new sign-in e-mail to an address within this many seconds of the last one; the code already sent stays valid (ADR 0023, amendment) |
| `SOLIDARITYNODE_SIGN_IN_MAX_PER_HOUR` | backend | `5` | At most this many sign-in e-mails to one address within an hour |
| `SOLIDARITYNODE_SIGN_IN_MAX_REQUESTS_ADDRESS`, `SOLIDARITYNODE_SIGN_IN_REQUEST_WINDOW_MINUTES` | backend | `20`, `10` | Sign-in e-mail requests allowed from one client address per window; then a generic "too many attempts" for any address (only when the client address is visible) |
| `MAILPIT_HOST_PORT` | compose | `8025` | Host port of the Mailpit web view (development) |
| `SOLIDARITYNODE_UPGRADE_USER_EMAILS` | backend | empty | Upgrade to 0.2 only: e-mail addresses of existing users as `name=email` pairs separated by commas (migration 0014); not needed in development |
| `SOLIDARITYNODE_LOGIN_MAX_FAILURES_ACCOUNT` | backend | `5` | Wrong sign-in codes for one e-mail address before it is locked (ADR 0015, ADR 0023) |
| `SOLIDARITYNODE_LOGIN_MAX_FAILURES_ADDRESS` | backend | `20` | Failed sign-ins (wrong codes or links) from one client address before it is locked |
| `SOLIDARITYNODE_LOGIN_LOCK_MINUTES` | backend | `15` | Lock duration; failures older than this are forgotten |
| `SOLIDARITYNODE_LOGIN_DELAY_BASE_S`, `SOLIDARITYNODE_LOGIN_DELAY_MAX_S` | backend | `1`, `30` | After failure n the next attempt for that e-mail address waits base × 2^(n-1) seconds, at most the maximum; an address is delayed the same way from half its limit on |
| `SOLIDARITYNODE_TRUSTED_PROXIES` | backend | loopback and private networks | Reverse proxies whose `X-Real-IP` / `X-Forwarded-For` give the client address for sign-in throttling (the bundled nginx overwrites both); other peers' headers are ignored. A proxy address reported as client means the address is unknown: per-account limits only |
| `SOLIDARITYNODE_RESULTS_DIR` | backend, worker on the host | `var/results` (`/data/results` volume in compose) | Per-sample Parquet results and package uploads |
| `SOLIDARITYNODE_PACKAGES_DIR` | backend | `data/synthetic/packages` | Data packages offered for import on the Admin screen |
| `SOLIDARITYNODE_WORKER_NAME` | worker | `worker` | Worker name, for logs and the job row only |
| `SOLIDARITYNODE_JOB_HEARTBEAT_SECONDS` | worker | `10` | How often the worker renews the lease (`jobs.heartbeat_at`) of the running job |
| `SOLIDARITYNODE_JOB_STALE_SECONDS` | worker | `120` | A running job without a heartbeat for this long is failed by any worker ("Interrupted … Start the run again."); at least twice the heartbeat |
| `SOLIDARITYNODE_RESULT_INTERVAL_QUANTILES` | backend, worker | `0.05,0.95` | Quantile levels of the interval stored with every result (with the mean and the median); recorded in the run configuration and its input hash (ADR 0017) |
| `SOLIDARITYNODE_SAMPLES_WARN_MB` | backend | `500` | Warn when a run's samples file is estimated, before the run starts, above this many megabytes (ADR 0008); the run is still queued |
| `SOLIDARITYNODE_SAMPLES_RETENTION_DAYS` | backend, worker | `30` | Days a run keeps its samples file; then the worker deletes it unless an administrator set keep. Summaries stay; anyone who can see the run can recompute the samples (ADR 0017) |
| `SOLIDARITYNODE_SAMPLES_RETENTION_CHECK_SECONDS` | worker | `3600` | How often the worker looks for expired samples |
| `SOLIDARITYNODE_JOB_MAX_RUNTIME_SECONDS` | worker | empty (no limit) | Optional maximum runtime per job kind, as `kind=seconds` pairs (for example `run=3600,preview=600`; a limit for `run` does not cover the previews of the scenario editor); a job over it is stopped at its next progress step and marked failed |
| `SOLIDARITYNODE_DOCS_BASE_URL` | backend → frontend | `https://solidaritynode.github.io/snode/` | Documentation site; the footer's **User guide** opens `<base><major.minor>/` of the running version, or `<base>dev/` in development. Point it to a local mirror for offline installations |
| `SOLIDARITYNODE_HUB_STORAGE_DIR` | hub backend, worker | `var/hub` (`/data/hub` volume in compose) | Registered raw sources, uploaded facility files and published packages |
| `SOLIDARITYNODE_HUB_CRS` | hub | `EPSG:2100` | Projected CRS of curated features and packages; sources in another CRS are reprojected (and the report says so) |
| `SOLIDARITYNODE_HUB_BUFFER_RULE` | hub | `travel_time` | Default buffer of onboarding and new study areas: `travel_time` (OQ-28), or the alternatives `whole_neighbouring_municipalities` and `distance` |
| `SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN` | hub | `45` | Time limit of the `travel_time` buffer, in minutes, for the base step and for study areas with no limit of their own and no upper value of `T₀` in their parameter set; the limit is recorded in the package manifest, and installations warn when a `T₀` exceeds it (OQ-28) |
| `SOLIDARITYNODE_HUB_BUFFER_DISTANCE_M` | hub | `1000` | Distance of the `distance` buffer rule, in metres |
| `SOLIDARITYNODE_HUB_TRANSIT_MAX_LINK_M` | hub | `400` | A public transport stop farther than this from the walking network is reported and left out of packages, in metres (DP-007) |
| `SOLIDARITYNODE_HUB_DUPLICATE_DISTANCE_M` | hub | `25` | Facilities closer than this (or with the same name in the municipality) are reported as likely duplicates |
| `SOLIDARITYNODE_HUB_MAX_SOURCE_MB` | hub | `4096` | Largest raw source file accepted by upload (streamed to disk, never loaded whole) |
| `SOLIDARITYNODE_HUB_MAX_FACILITY_FILE_MB`, `SOLIDARITYNODE_HUB_MAX_FACILITY_ROWS` | hub | `5`, `5000` | Largest facility import file and most rows in one file |
| `SOLIDARITYNODE_HUB_URL` | municipal backend, worker | empty (not connected) | Address of the hub API, for example `https://hub.example.org/api`; production refuses `http://` except to localhost (ADR 0014 Part A) |
| `SOLIDARITYNODE_HUB_TOKEN` | municipal backend, worker | empty (secret) | Installation token issued once on the hub's **Installations** screen, `sn_inst_<installation id>_<secret>` (`make check-config` refuses another form); never shown by the API; a new token takes effect after restarting the worker and the backend |
| `SOLIDARITYNODE_HUB_SYNC` | municipal worker | `true` | Let the worker contact the hub; `false` for installations without a network path (offline submission files only) |
| `SOLIDARITYNODE_HUB_SYNC_SECONDS` | municipal worker | `300` | Seconds between automatic syncs (at least 10); **Check now** syncs at once |
| `SOLIDARITYNODE_DEV_INSTALLATION_TOKEN` | hub CLI, development only | set by `make uat-hub` and `make test-e2e` | Token that `hub-dev-installation` registers, so the two development stacks connect without copying a token |
| `NGINX_CLIENT_MAX_BODY_SIZE` | frontend (nginx) | `4096m` | Largest request body the `/api` proxy passes on (package uploads, hub sources); the backend applies its own limits |
| `SOLIDARITYNODE_TEST_DATABASE_URL` | backend tests | compose `db` on 127.0.0.1:5432 | PostGIS server on which the tests create a throw-away database |
| `GIT_COMMIT` | image builds | set by `make up` | Build identity shown by `/version` and the footer, recorded on every run; with `APP_ENV=production` it must be known and not end in `-dirty` (backend and worker refuse to start otherwise) |
| `CONTAINER_ENGINE`, `COMPOSE` | Makefile | `podman`, `podman compose` | Container engine and compose command |

**Adding a setting:** add it to `.env.example` in the same PR with a safe development default (secrets as `change-me`) and a one-line comment, and add a row to this table (AGENTS.md, "Configuration").

## Testing by hand (UAT)

The maintainer tests every PR by hand before merging. `make uat` gives a fresh, seeded environment and prints the URLs to open; see [`docs/uat/README.md`](docs/uat/README.md). Every PR fills in the **"How to test (UAT)"** section of the template with numbered steps and expected results, and every feature ticket has an **"Acceptance test (UAT)"** section. Failed UAT is reported as a PR comment and the `uat-failed` label.

## Workflow

1. **One ticket, one branch, one PR.** Branch name: `feat/<issue-number>-short-name` (or `fix/…`, `docs/…`, `chore/…`).
2. Read the issue fully, including acceptance criteria and the linked spec section.
3. If anything is ambiguous or the spec is silent, **do not invent methodology**: comment on the issue with the question and stop (see below).
4. Implement in small commits and add tests that cover every acceptance criterion. Use synthetic data only.
5. Update docs and the spec cross-reference if behaviour changed.
6. Run `make lint test`, open a PR with the template and reference the issue (`Closes #N`). Do not merge your own PR.

### Paper issues

Every issue that belongs to a paper carries **both** the label `paper:N` and the field **Paper** of the [Kintsugi](https://github.com/orgs/SolidarityNode/projects/6) project with the **same value** (for example `paper:2` and Paper = P2 Hidden need), and a milestone of that paper (for example `v0.3 Paper 1 Accessibility` or `v0.4 Paper 1 Application`). A paper may have several milestones, and a paper's milestone is created only when its work is planned ([roadmap](docs/roadmap.md)), so later papers have none yet. Reason: labels make the issue search links in the README and the roadmap work; the field drives the project views. If they disagree, fix the one that is wrong.

### Choosing the next issue

Run `make next-issue` (optionally `TRACK=development`, `MILESTONE="v0.3 Paper 1 Accessibility"`, `N=20`). It reads GitHub and Kintsugi (it changes nothing) and lists the issues that can start now (open, not an epic, not in progress or in review, no open "blocked by").

Each issue costs points from its Kintsugi **Size**, and **releases** the points of every open issue that waits on it, directly or through others. The list is ordered by:

1. released points per point of cost, highest first: small issues that many others wait on come first, then larger ones that release a lot, and last the issues nobody waits on (Weighted Shortest Job First);
2. then the longer chain of work waiting behind the issue;
3. then the smaller issue;
4. then the oldest.

**Before all of them**, issues in the milestone **Hot 0.1**, or labelled `hot`, come first (marked 🔥), in the same order among themselves. Hot 0.1 is the maintainer's "before anything else"; the label `hot` does the same for an issue that must keep its paper's milestone (paper issues always stay in a milestone of their paper).

The table shows, for each issue, its size, the points it releases and that number per point of cost. Below it, `make next-issue` prints the **critical path**: the longest chain of remaining work, in points; delaying any issue on it delays the end of the work. Reason: a small blocker that frees one small issue should not come before a medium one that frees thirty; and the issue that holds up the most work should never wait.

Give every issue a **Size** when you write it (an issue without one counts as M, and `make next-issue` warns). The points live only in `scripts/next_issue.py` (`SIZE_POINTS`):

| Size | Points | Means |
| --- | --- | --- |
| **S** | 1 | one area (for example only `core`, or only data), no open decision, up to about a day |
| **M** | 3 | a few days, or two areas (for example backend and frontend), or an ADR or OQ to decide |
| **L** | 8 | more than a week, a new external tool (for example an identity provider), or many areas; split it if you can |

**One issue at a time per person**: start the next one when the current one is in review. To work in parallel, each team takes the top of its own list (`make next-issue TRACK=data`, `TRACK=research`, …); the ranking is the same within a track.

For a `research-question` issue, status **Needs decision** is the work itself (options and a recommendation), so it can be listed. In Claude Code, `/next-issue` runs the same list and opens the first issue. The order is computed from GitHub every time, so it needs the **Size** field and the "blocked by" links on every issue.

### Progress of a milestone

`make progress` (optionally `MILESTONE="v0.3 Paper 1 Accessibility"`) shows, for each open milestone: the issues and points done and left (points as above, epics excluded) with the share done, the open issues per Kintsugi Status, the critical path among its open issues, and the open research questions that other issues wait on, with how much work each holds up. `SUMMARY=1` prints one line instead, the share done per milestone, which `/next-issue` in Claude Code shows after its list. `make progress-page` writes the same picture, for the public, to the site's **Progress** page (`docs/progress.md` and `.el.md`, titles and counts only): it is regenerated at every release and whenever wanted, and the page shows its date. `make progress` itself reads only, like `make next-issue`. Reason: one view of how far a milestone is and which decision to take next.

### Dependencies and the Blocked status

Record a dependency only as a "blocked by" link (the issue's **Relationships** panel), never as a `blocked` label, and never set the Kintsugi Status **Blocked** or move it back to **Ready** by hand. `make sync-status` sets it from the links: **Blocked** with no open blocker becomes **Ready** (or **Needs decision** when the issue carries `needs-spec`), and **Ready** with an open blocker becomes **Blocked**; other statuses are left alone. The `kintsugi-status` workflow runs it when an issue closes or reopens and once a day (adding a link raises no event); the same run reports issues whose labels disagree with their Kintsugi fields (track, Paper, a missing Size, a paper issue outside its paper's milestones, an issue not on the board) and closes issues whose closing pull request was merged but stayed open (`scripts/kintsugi_checks.py`; mismatches are reported, never changed); `make next-issue` warns about any `blocked` label or a Status that disagrees with the links. Reason: a label or a hand-set status copies the links and goes stale when a blocker closes (#61 stayed Blocked after #50 closed); the links are what `make next-issue` reads, and GitHub shows the blocked state from them.

The workflow needs the repository secret `KINTSUGI_TOKEN`, because the token GitHub gives a workflow cannot write to an organisation project. A maintainer creates it once:

1. GitHub → your avatar → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. **Resource owner**: `SolidarityNode`; an expiry (for example one year; put the date in your calendar); **Repository access**: only `SolidarityNode/snode`.
3. **Permissions**: Repository → **Issues**: Read-only (Metadata: Read-only is added by itself); Organization → **Projects**: Read and write.
4. **Generate token** and copy it. If the organisation requires approval of fine-grained tokens, an owner approves it under Organization settings → Personal access tokens → Pending requests.
5. Repository `snode` → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**: name `KINTSUGI_TOKEN`, value the token. Or from a terminal: `gh secret set KINTSUGI_TOKEN --repo SolidarityNode/snode` and paste it.
6. Check: Actions → **kintsugi-status** → **Run workflow**; the log lists the issues it changed. Without the secret the workflow only warns and changes nothing.

### Good first issues

An issue gets the label `good first issue` only when it:

- is size **S**;
- needs no open decision (the formula or rule is already in the spec);
- is checked by a known answer or a simple UAT;
- touches one area, without a database migration;
- has a **How to start** section: the files to open, the command to run and the test that must pass.

The label may stay on a blocked issue; newcomers start from [good first issues that are Ready](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=label%3A%22good+first+issue%22+status%3AReady).

### Tracks and readiness

Every issue carries a **track**, as both the label and the Kintsugi field **Track**, with the same value:

| Track | Work |
| --- | --- |
| `track:research` | method decisions (OQ), method ADRs, validation, expert elicitation |
| `track:data` | data preparation, `DP-NNN` notes, QGIS, public sources and scraping |
| `track:development` | code in `core`, `backend`, `frontend`, with its docs |
| `track:operations` | deployment, security, backups, infrastructure, admin guides |

Documentation follows the track of what it documents. An issue that needs two tracks is usually two issues. The Kintsugi **Status** says whether it can be picked up: **Needs decision** (waits for an OQ or ADR), **Blocked** (has an open "blocked by" link; set automatically, see [Dependencies and the Blocked status](#dependencies-and-the-blocked-status)), **Ready** (everything it needs is decided), then In progress, In review, Done. Each track has a section with where to start and links to its issues in [Contribute by team](docs/contributing/teams.md). Reason: different teams (researchers, GIS and data people, developers, a municipality's IT staff) can each open one view, for example "Track = Data, Status = Ready", or the label search, and find work they can take without knowing the whole project.

**Issues belong to their paper.** Issues are created for the paper being worked on, not ahead for later papers. A story may prepare for a later paper (for example store an output that Paper 2 will read, or accept an argument that Paper 3 will pass) only if skipping it now would force rework; it says "prepares Paper N" and why. It never implements another paper's method or decides its open questions. Reason: each paper's spec decides its own method; issues written earlier would guess at decisions not yet taken.

### Commits and DCO sign-off

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`), and sign off every commit:

```bash
git commit -s -m "feat(core): add travel time interface"
```

The sign-off certifies the [Developer Certificate of Origin](https://developercertificate.org/): you wrote the change or have the right to submit it under the project licence (AGPL-3.0). The `dco` CI check rejects PRs with unsigned commits. Commits by Dependabot are exempt, since it cannot sign off. To fix the last commit: `git commit --amend -s --no-edit`; for several: `git rebase --signoff main`.

### Documentation and changelog

- Every PR that changes behaviour adds a line under **Unreleased** in [`CHANGELOG.md`](CHANGELOG.md) and updates the user guide page it affects ([`docs/user-guide/`](docs/user-guide/index.md)). Reason: users read the guide and the release notes, not the diff.
- Diagrams are Mermaid code blocks, updated in the same PR as the change they describe. Reason: they render on GitHub and on the site, and they can be reviewed as text.
- Link instead of copying: issues and plans live in GitHub ([Kintsugi](https://github.com/orgs/SolidarityNode/projects/6)), decisions in `docs/adr/`, open questions in `docs/specs/open-questions.md`.
- Generated blocks and files (ADR index, specs index, open-question counts, `docs/architecture/dependencies.md`) are rebuilt with `make docs-generate` and `make deps-report`; CI fails when they are stale.
- Preview the site with `make docs` (http://127.0.0.1:8001); `make docs-build` builds it with `--strict`. Navigation is in [`mkdocs.yml`](mkdocs.yml); never move a file only for the site.
- The site is bilingual ([ADR 0019](docs/adr/0019-bilingual-documentation-site.md)): the home page, the user guide, concepts and the roadmap have a Greek file `page.el.md` next to the English `page.md`; everything else is in English only. When you change one of these English pages, update the Greek page with the terms of the [glossary](docs/i18n/glossary.md) and the button names of the Greek UI, then record it with `make docs-stamp PAGE=docs/user-guide/run.el.md` (this writes the SHA-256 of the English page into the Greek page's front matter). If you cannot translate it, say in the PR that the Greek page is stale. `make lint` lists stale Greek pages as a warning and fails if a user-guide page has no Greek version. Reason: municipal staff read the Greek pages, and a Greek page that silently disagrees with the English one is worse than a known stale one.
- Site pages say what is, briefly: the home page, user guide, concepts, For municipalities and News posts say what the platform does now and what it does not do. What is pending, and what a next version will bring, is only on the [roadmap](docs/roadmap.md); the other pages link to it instead of announcing plans. No history of decisions, no arguments for them, no comments on them, and no detail the reader does not need to use the page (operating details go to the administrator and operations pages, method to the specs, reasons to the ADRs and OQs). One idea per paragraph; when in doubt, cut. Reason: readers come to find out what they can do now; plans change and belong in one place, and a long page hides what matters. Example: "Cancel run stops the run at its next step; no results are kept." rather than a paragraph on why runs are immutable, and "Public transport is not used yet ([roadmap](docs/roadmap.md))." rather than when and how it will come. There is no automatic check; reviewers judge the quality.
- Releases: [`docs/releasing.md`](docs/releasing.md).

### Pull requests

- Fill in every section of the PR template, including the acceptance-criteria checklist, the dependency/licence table and the data/privacy checklist.
- New dependencies must have an AGPL-compatible licence (MIT, BSD, Apache-2.0, ISC, MPL-2.0, LGPL, GPL-3.0, AGPL-3.0). The `licenses` CI check fails otherwise. State each new dependency's licence in the PR.
- CI runs only the workflows affected by your change (`core`, `backend`, `frontend`, `containers`, `licenses`, plus `dco`).
- When an agent opens a PR at a maintainer's request, it assigns that maintainer (`gh pr create --assignee <login>`, or `@me` when `gh` runs as their account; step 5 of "Workflow for tickets" in [`AGENTS.md`](AGENTS.md)). Why: the PR then appears in their assigned list, ready for review and UAT. A bot account must name the maintainer's login, not `@me`.

### Dependabot

Dependabot (`.github/dependabot.yml`) opens weekly PRs for `core`, `backend`, `frontend` and the GitHub Actions. It updates the lock files but not what is generated from them, so two workflows complete its PRs:

- `dependabot-report` (read-only, no secrets) runs `uv lock` in `backend/` (the backend lock records `core`'s dependencies through the path dependency) and `make deps-report`, and uploads the files that changed.
- `dependabot-report-push` (write token, never runs code from the PR) checks that the artifacts hold only `backend/uv.lock` and `docs/architecture/dependencies.md`, and pushes one signed-off commit by `github-actions[bot]` to the PR. Review that commit like the rest of the PR.

Pushes with the default `GITHUB_TOKEN` do not start CI on the new commit. Add a repository secret `DEPENDABOT_REPORT_TOKEN` (a fine-grained token with *Contents: read and write* on this repository only) to have CI run on it; without the secret, close and reopen the PR to run CI. Once the bot has pushed, Dependabot no longer rebases the PR on its own: comment `@dependabot rebase` (it drops the bot's commit, and the workflows add it again).

## Changing the rules

Rules live only in `AGENTS.md` files (root and area folders). To add, change or remove one:

1. Open an issue or a PR on a branch `docs/rule-<short-name>`, titled `docs(rules): <summary>`, and list each rule added, changed or removed.
2. Put the rule in the right file: the root `AGENTS.md` if it applies everywhere, otherwise the area `AGENTS.md`, in short imperative wording. Add the same rule with a one-line reason (and an example if useful) to `docs/conventions/<area>.md`.
3. If the rule can be enforced automatically (lint, type check, formatter, test, CI check), add that check instead or as well.
4. Point out any conflict or overlap with existing rules in the PR instead of silently overriding them. Rules that change the method or a technical choice need an ADR or a decision in `docs/specs/open-questions.md` first.

The full procedure is in "Maintaining these instructions" in [`AGENTS.md`](AGENTS.md). Claude Code users can run `/add-rule <area>: <rule>`, which follows it and asks for confirmation before editing.

## Proposing a method

Scientific methods (formulas, CPTs, thresholds, inference schemes) are **specification first, code second**:

1. Open a **Research question** issue (template provided) citing the paper section and the relevant `OQ-n`, if any.
2. Describe the options, their consequences, and references, each with its DOI where it has one ([Sources and references](#sources-and-references)).
3. Once agreed, the decision is recorded in `docs/specs/open-questions.md` (status `decided`, with reasoning and rejected options), one line per paper change in `docs/specs/paper-revisions.md` (section, what changes in the method, why in one line, `OQ-n`; the `rules` workflow fails without it, unless a commit carries the trailer `Paper-revisions: none (<why>)`), and the model in `docs/specs/00-domain-model.md`. Technical choices go into an ADR under `docs/adr/`.
4. Only then is an implementation ticket opened, referencing the decision.

### News

The site's **News** page tells users, municipalities and researchers what changed and what they can now do, in Greek and English ([ADR 0022](docs/adr/0022-news-pages.md)).

- **The decision is taken on the issue.** When an issue is written, it gets the label `news` if its result changes what users see or can do (a new screen, a new guide), shows a step of a paper's method, or brings real data. Internal steps of the code, tooling, repository rules, open-question decisions before they are implemented and dependency updates get no post; the changelog covers them.
- The `rules` workflow copies the label to the pull request that closes the issue (`Closes #N`), and the pull request adds its post in the same PR, so the post is reviewed in the UAT and published with the merge. A pull request without an issue can carry the label itself.
- A post is `docs/news/YYYY-MM-DD-short-name.md` (the merge date) with front matter `date` and a one-sentence `summary`, a `# Title` in plain words, a few lines on what changed, "What you can do now" (or "Next") with links, and the pull requests at the end. Its Greek twin `.el.md` follows the glossary and is stamped (`make docs-stamp`). `make docs-generate` updates the News list.
- Keep it short and plain: no detailed results, no conclusions, and no critique of the papers' texts or of earlier versions of the method; say what the platform does now.
- `make lint` checks the posts (date, summary, title, Greek twin); the `rules` workflow fails when a `news` pull request adds no post or only one language.

Reason: the changelog is written for developers; the people the project serves need a short answer to "what is new and what can I do with it", in their language.

### Sources and references

Every source a decision relies on is an entry in [`docs/references.bib`](docs/references.bib) (BibTeX: authors, year, title, journal or publisher, volume, pages, DOI). The decision cites it as a link to the generated page, for example `[Dai (2010)](references.md#dai2010)` from an open question or `[Dai (2010)](../specs/references.md#dai2010)` from an ADR. The page [References](docs/specs/references.md) shows each source in full with the decisions that cite it.

- `status = {proposed}`: the details are checked but the maintainer has not read the source yet; `status = {verified}`: read by the maintainer. A proposed source can support a discussion; only verified sources go into a paper.
- `claims`: one line for each decision that cites the source, separated by `;;`: `OQ-3: what the source supports @ pp. 1040-1041`. The location (page, section, equation or table) is where the claim can be checked in the source; write `@ ?` until someone has actually found it there, and never a page from memory. The References page lists each claim with its location, so reading a source to verify it means checking one place, not the whole text. `make lint` fails if a citing decision has no claim, a claim has no citing decision, or a `verified` source still has a `?`.
- `make refs` regenerates the page after you change the `.bib` or a citation; `make lint` fails if the page is stale, a link names an unknown key, or an entry is cited nowhere.
- `make refs-doi` checks every DOI at Crossref (same year and first author); run it when you add a source and record the date in `doichecked`.
- `make refs PAPER=1` lists the sources behind the decisions of Paper 1 (those named in its section of `paper-revisions.md`); `BIB=1` prints them as BibTeX for the paper's draft.
- Only bibliographic details go into the repository: summaries, comments and quotations belong with the drafts ([Paper texts and drafts](#paper-texts-and-drafts)).

Reason: a reader of a decision can check its sources, the paper reuses the same entries without copying them, and an agent that suggests a source cannot slip an unchecked one into a paper (`proposed` until a person has read it); the location turns "this source says so" into something a reader can check in a minute.

### Neutral method texts

The public texts state the method and its reasons; they never judge the papers' texts. Write "the shares of a facility sum to its capacity, so supply is counted once", not "the original formula counted capacity twice"; write "which edges the network has is open (OQ-50)", not "the §9 diagram contradicts §2". An open question still says what a paper leaves unspecified, as a question. When you notice a difference between a paper's text and a decision, tell the maintainer, who keeps such comparisons in private notes. `make lint` fails on phrases such as "inconsistent", "contradicts", "original formula" or "must be rewritten" in `docs/specs/` and `docs/news/` (`scripts/docs_indexes.py`). Reason: the papers are unpublished work; the repository documents the method, not a review of its drafts.

### Paper texts and drafts

The texts of Papers 1–4 and any draft wording for them (arguments written for the papers, commented literature, limitations "to discuss") stay **outside the repository**, with the maintainer. Specs restate the method in their own words and cite sections as `Paper N §n`; they never quote the text. `paper-revisions.md` keeps one line per change; the full reasoning is in the OQ or ADR. Reason: the papers are unpublished work whose text belongs to the maintainer and to the journals that will publish them; the repository needs the method, not the prose. `make lint` fails if a file other than `README.md` appears in `docs/specs/source/`.

## How open questions are handled

- Open questions are listed in `docs/specs/open-questions.md` as `OQ-n` with status `open`, `partly decided` or `decided`.
- **Code never resolves an open question.** Where code touches one, it references `OQ-n` in a docstring and leaves the behaviour undefined (abstract interface or `NotImplementedError`).
- Tickets that depend on an open question carry the `needs-spec` label and wait for the decision.
- If you need a modelling decision to proceed, write an ADR stub (status `Proposed`) or a research question; do not encode the choice silently.

## Data and privacy

- Never commit real personal or operational data. Synthetic data only, under `core/tests/fixtures/` and `data/synthetic/`.
- Synthetic data must be realistic: demo data and examples are realistic, simple and at a small spatial scale, so they stay light. Never model a feature that could not exist on the ground; model separate ways for separate uses, with lengths that fit their geometry, even if known answers must be regenerated. *Why:* the demo shows the method on situations a municipality would recognise, and a convenient but impossible shortcut misleads readers and reviewers. *Example:* the steps between F2 and A6 are a separate walking way (E14) next to the winding road (E10), not a road that is steps on foot (#63). Two checks run as core tests (`test_demo_dataset.py`): an edge with steps has no car times, and no edge is shorter than the straight line between its ends.
- Request tickets are anonymous by design: spatial unit of origin, social group, service, facility (OQ-29) and timestamps only (see OQ-21).
- No secrets in the repository. Use `.env` (gitignored) and keep `.env.example` current.
- Attribute third-party data and record it in [`docs/data-sources.md`](docs/data-sources.md).
- Real open data (OpenStreetMap, ELSTAT, DEM, GTFS) is downloaded to `data/local/` (git-ignored) by scripts, never committed.
- Every processed dataset has a processing note `DP-NNN` in [`docs/data-processing/`](docs/data-processing/README.md), copied from its `TEMPLATE.md`. Reusable QGIS models, scripts and projects go in `data-processing/qgis/`; QGIS is never a runtime dependency.
- The synthetic demo dataset (`data/synthetic/demo/`, DP-001) is generated by `scripts/generate_demo_data.py`; regenerate it rather than editing files by hand.

## Licence

By contributing you agree that your contributions are licensed under the [AGPL-3.0](LICENSE). The project name is covered by [TRADEMARK.md](TRADEMARK.md), not by the licence.
