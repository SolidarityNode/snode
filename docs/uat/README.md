# User acceptance testing (UAT)

Every pull request is tested by hand by the maintainer before it is merged. This page explains
how to get a clean, repeatable test environment. Each PR has its own checklist: the
**"How to test (UAT)"** section of the PR, and for larger changes a file in this folder
(for example [`00-bootstrap.md`](00-bootstrap.md)).

Everything runs on your own machine and listens on `127.0.0.1` only. The database contains
**synthetic data only** ([`data/synthetic/packages/`](../../data/synthetic/packages/README.md)).

New to the platform? [`docs/concepts.md`](../concepts.md) explains in plain language what a
data package, a scenario, a run and a data version are, and who does what.

## 1. One-time setup on a fresh machine (Windows with WSL2 and Podman)

1. Install WSL2 with Ubuntu (PowerShell as administrator: `wsl --install -d Ubuntu`), restart,
   and open the **Ubuntu** terminal. All commands below run there.
2. Install the tools:
   ```bash
   sudo apt update && sudo apt install -y git make podman podman-compose python3
   curl -LsSf https://astral.sh/uv/install.sh | sh          # uv (Python)
   curl -fsSL https://fnm.vercel.app/install | bash         # fnm (Node.js versions)
   ```
   Open a **new** terminal, then:
   ```bash
   fnm install 26 && fnm default 26
   curl -fsSL https://get.pnpm.io/install.sh | sh -          # pnpm
   ```
   Open a new terminal again so all tools are on `PATH`.
3. Get the code:
   ```bash
   git clone https://github.com/SolidarityNode/snode.git && cd snode
   ```
4. Check the tools and install dependencies: `make setup`. If a tool is missing, the message
   names it. `make setup` also creates `.env` from `.env.example`; you do not need to edit it.

Docker works too: prefix commands with `CONTAINER_ENGINE=docker COMPOSE="docker compose"`.

## 2. Testing a pull request

```bash
git fetch origin
git switch <branch-of-the-PR>      # shown at the top of the PR
git pull
make setup                          # dependencies may have changed
make uat
```

`make uat` asks you to type `yes` because it **deletes the local database** and starts from a
clean state. It then builds and starts everything, applies database migrations, imports the
synthetic demo data package 1.0.0 (which also runs the baseline), creates the demo accounts and
prints the addresses to open:

| What | Address |
| --- | --- |
| Frontend (the application) | http://127.0.0.1:8080 |
| Frontend health page | http://127.0.0.1:8080/health |
| Backend API documentation | http://127.0.0.1:8000/docs |
| Backend health | http://127.0.0.1:8000/health |
| Backend version | http://127.0.0.1:8000/version |
| E-mails (Mailpit) | http://127.0.0.1:8025 |

### Demo accounts (development only)

`make uat` and `make seed` create two accounts, **only when `APP_ENV=development`** (the default
of `.env`). There are no passwords (ADR 0023): sign in with the address, then open the sign-in
e-mail in **Mailpit** (http://127.0.0.1:8025), which keeps every e-mail of the test machine and
delivers nothing. Use its link, or type its 6-digit code.

| E-mail address | Role | Can |
| --- | --- | --- |
| `demo-admin@example.invalid` | admin | everything, plus users and data package import |
| `demo-analyst@example.invalid` | analyst | create, edit, run and share own scenarios |

Without the browser: `make login-link EMAIL=demo-analyst@example.invalid` prints a one-time
sign-in link.

A viewer (sees shared scenarios and results only) is created by the admin during the checklist.
For a real installation create the first administrator with `make create-admin` instead.

**Which build am I testing?** The footer of every page shows the backend version, the git
commit and `APP_ENV`, plus the commit the frontend was built from. They must match the last
commit of the PR (`git rev-parse --short=12 HEAD`). A `-dirty` suffix means the code on your machine
has local changes.

**Automated tests first.** `make lint test` (unit and integration tests) is run by the author;
the end-to-end test runs in CI (job `e2e`) and locally with `make test-e2e`. Check that every
CI job of the PR is green before starting UAT.

Then follow the PR's "How to test (UAT)" steps. Checklists so far:

- [`00-bootstrap.md`](00-bootstrap.md): the skeleton (partly superseded).
- [`01-platform.md`](01-platform.md): the platform mechanics (data packages, scenarios, runs,
  results, comparison, users).
- [`02-hub-onboarding.md`](02-hub-onboarding.md): the hub (sources, onboarding, facility imports,
  coverage, publishing, propagation) and importing its packages; start with `make uat-hub`.

## 3. Looking inside the database

```bash
make db-shell
```

opens `psql` in the database container. Useful commands:

| Command | Shows |
| --- | --- |
| `\dt` | tables |
| `SELECT id, package_id, version, active FROM data_versions;` | imported data package versions |
| `SELECT feature_id, properties->>'role' FROM data_features WHERE layer = 'spatial_units' AND data_version_id = 1;` | the 8 fictional spatial units |
| `SELECT r.id, j.status, j.progress, j.error FROM runs r JOIN jobs j ON j.id = r.job_id;` | runs and their status |
| `\q` | quit |

The database is also reachable from desktop tools (for example QGIS or DBeaver) at
`127.0.0.1:5432`, with the user, password and database name from `.env`.

## 4. Logs and status

| Command | Use |
| --- | --- |
| `make ps` | are the containers (`db`, `backend`, `worker`, `frontend`) running and `healthy`? |
| `make logs` | follow all logs (Ctrl+C to stop following) |
| `make wait` | wait until the backend is ready |
| `make check-config APP_ENV=production` | would the backend accept this configuration in production? Lists every problem at once (exit code 1), never secret values |

### Sign-in locks

After repeated wrong sign-in codes an e-mail address is delayed, then locked for 15 minutes
(ADR 0015, ADR 0023). Behind rootless Podman the platform cannot see browser addresses, so
only e-mail addresses are counted: wrong codes for one address never lock out another. To clear
locks before they expire:

| Command | Effect |
| --- | --- |
| `make clear-login-locks EMAIL=demo-analyst@example.invalid` | clear the delay or lock of one address |
| `make clear-login-locks` | clear every address and client address |

## 5. Starting again

| Command | Effect |
| --- | --- |
| `make down` | stop everything; the database is kept |
| `make stop SERVICE=backend` | stop one service, keep the others running |
| `make up` | start again with the same database |
| `make seed` | import demo package 1.0.0 and the demo accounts (safe to repeat) |
| `make import-package PKG=…` | validate, preview and import a data package (directory or archive) |
| `make stop SERVICE=worker` | stop the background worker (a running run fails with a clear message) |
| `make reset` | **delete the database**, start, migrate and seed (asks for `yes`; `FORCE=1` skips the question) |
| `make uat` | `reset`, then `up`, then print the addresses |

## 6. Reporting a problem

- **About a PR:** comment on the PR with the step number, what you expected, what you saw, a
  screenshot if useful, the build commit from the footer, and the relevant part of
  `make logs`. The maintainer adds the `uat-failed` label.
- **Anything else:** open a **Bug report** issue.
- Never paste real personal data, passwords or the contents of `.env` into issues or comments.

## 7. Regenerating the user-guide screenshots

The user guide shows the screens of UAT 01 ([`screenshots/01-platform/`](screenshots/01-platform/))
and UAT 02 ([`screenshots/02-hub-onboarding/`](screenshots/02-hub-onboarding/)), in English, and
in Greek in their `el/` folders. After a UI change, regenerate them with one command:

```bash
make uat-screenshots                    # UAT 01 and UAT 02, English and Greek
make uat-screenshots-01                 # UAT 01 only (about 10 minutes)
make uat-screenshots-02                 # UAT 02 only (about 8 minutes)
make uat-screenshots SHOTS_LANGS=el     # one language only
```

For each language each walk starts **fresh, throw-away stacks** with their own volumes, walks
the states of its checklist with Playwright and removes the stacks:

| Walk | Stacks (compose project, ports) | What it does |
| --- | --- | --- |
| UAT 01, [`uat-01.shots.ts`](../../frontend/e2e/uat-01.shots.ts) | `solidaritynode-shots` (18280, 18200, 15434) | imports demo package 1.0.0, walks UAT 01, imports 1.1.0 on the way |
| UAT 02, [`uat-02.shots.ts`](../../frontend/e2e/uat-02.shots.ts) | hub `solidaritynode-shots-hub` (18380, 18300, 15436) and an empty municipal installation `solidaritynode-shots-municipality` (18480, 18400, 15437), linked on the network `solidaritynode-shots-hub-link` | registers the synthetic sources (DP-005), then follows UAT 02: onboarding, facility files, packages 1.0.0 to 1.2.0, submissions with a conflict; the data is set up through the API in the checklist's order, so changeset and facility numbers match it |

They never touch the stacks of `make up` (project `solidaritynode`, ports 8080/8000/5432),
`make uat-hub` (8180, 8280) or `make test-e2e`, or their data. They need the Playwright image
(`PLAYWRIGHT_IMAGE`).

| Setting | Value |
| --- | --- |
| Browser | Chromium in the Playwright image, so fonts are the same on every machine |
| Size | 1400 px wide, scale 1, full page (the height follows the page); the hub-connection panel of UAT 02 (`51-new-version-available`) is captured alone |
| Language | set before the page loads (`sn-lang` in localStorage), not with the language menu |
| Runs | seed 1 (results), seed 2 with a 60 s pause per step ("running", then cancelled) |
| Map | blank basemap, so no tiles are fetched (`SHOTS_BASEMAP=osm` for OpenStreetMap) |
| Hub link | development installation token, sync every 10 s, as `make uat-hub` (30 s there) |
| Compression | lossless, with oxipng (MIT) in its own image (`OXIPNG_IMAGE`, pinned by tag and digest), `--opt 4 --strip safe`: same pixels and size, about 27% smaller, same bytes on every run |

The compression step is also a target of its own, for any screenshots folder:
`make compress-screenshots SCREENSHOTS_DIR=docs/uat/screenshots/02-hub-onboarding`
(default: every folder under `docs/uat/screenshots/`). Running it again on compressed files
changes nothing.

On a Greek screen the walks **fail** if a fixed English UI or server text is left (a message
of `frontend/src/i18n/en.json` whose Greek text differs). Texts written in a data package or a
source (names of groups, services, units, municipalities and facilities, changelog,
attribution) are shown as written, in any UI language (maintainer decision, 2026-12-01): the
demo data are written in English, so the Greek screenshots show them in English. Dates, run ids,
pseudonymous ids, package checksums and the commit in the footer change from one run to the
next; everything else is the same. Commit first: with uncommitted changes the footer says
`-dirty`.
