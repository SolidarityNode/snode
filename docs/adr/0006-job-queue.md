# 0006. Background job queue

- Status: Accepted for v0.1, to be revisited
- Date: 2026-11-24 (accepted for v0.1: 2026-11-25)
- Related: AGENTS.md "Long-running simulations run as background jobs"; `backend/src/solidaritynode_backend/jobs/`

## Context

Monte Carlo runs and scenario sweeps can take minutes to hours and must not run inside a request handler. The bootstrap provides a `JobRunner` protocol and an in-process thread-pool runner for development only (jobs are lost on restart, no result storage, no retries).

## Options to evaluate

1. **PostgreSQL-backed queue** (for example `procrastinate`, or `SELECT … FOR UPDATE SKIP LOCKED` by hand): no new infrastructure; check licences (procrastinate is MIT).
2. **RQ** (BSD) or **Dramatiq** (LGPL-3.0) with Redis/Valkey: simple workers; adds a service.
3. **Celery** (BSD): feature-rich, heavier.
4. **Arq** (MIT): asyncio, Redis.
5. Keep jobs as separate **containers/processes** started per run.

## Questions to answer before deciding

- Expected run duration, concurrency and need for cancellation/progress reporting?
- Should job state live in PostGIS with the run metadata?
- How do workers access Parquet outputs (shared volume, object storage)?
- Rootless Podman compatibility of the extra services.

## Decision

**Accepted for v0.1, to be revisited: option 1, a PostgreSQL-backed queue written by hand**
(`SELECT … FOR UPDATE SKIP LOCKED`), consumed by a separate worker process.

- Jobs are rows in table `jobs` (kind, JSON payload, status `queued → running → succeeded |
  failed | cancelled`, progress 0–100, error, `cancel_requested`, worker name, timestamps,
  `heartbeat_at`).
- **Claiming commits before execution.** The worker claims the oldest queued job with
  `SELECT … FOR UPDATE SKIP LOCKED` and sets it `running` in one short transaction, which
  commits before the handler starts. No transaction or row lock is held while a job runs, so the
  API can read and flag the job and a sweep can fail it
  (`backend/tests/test_worker.py::test_claim_commits_before_the_job_runs`).
- The bootstrap `JobRunner` interface is kept but evolved: a job is a `kind` plus a JSON payload
  (not a Python callable, so it can cross processes), and the interface gains `cancel`. The
  in-process thread-pool runner is removed. `PostgresJobRunner` implements it; routers depend
  only on the interface.
- The worker (`python -m solidaritynode_backend.worker`) is its own compose service with the
  backend image. It runs one job at a time, reports progress to the job row, stops a job at its
  next progress step when cancellation is requested, and marks the running job failed with a
  clear message on `SIGTERM`/`SIGINT`.
- **Lease and heartbeat.** While a job runs, a separate thread of its worker sets
  `jobs.heartbeat_at = now()` every `SOLIDARITYNODE_JOB_HEARTBEAT_SECONDS` (default 10). Any
  worker, at start and then every heartbeat interval while idle, marks running jobs whose
  heartbeat is older than `SOLIDARITYNODE_JOB_STALE_SECONDS` (default 120, at least twice the
  heartbeat) as failed ("Interrupted: the worker (…) stopped while this run was running (no
  heartbeat since …). No results were stored. Start the run again."). A worker never overwrites
  a job that is no longer `running`, so a swept job stays failed. The worker name
  (`SOLIDARITYNODE_WORKER_NAME`) is recorded for logs only; recovery no longer depends on it.
- **Maximum runtime per job kind** (optional, `SOLIDARITYNODE_JOB_MAX_RUNTIME_SECONDS`, for
  example `run=3600`; default empty, so the diagnostic model's `run` jobs have no limit). A job
  over its limit is stopped at its next progress step, like a cancel, and marked **failed**
  ("Stopped: the job ran longer than the maximum runtime of … s set for '…' jobs …").
- **Lost database connection** (#18). When the worker's connection drops while it polls or
  runs a job (database restart, network blip, connection killed under load), the worker does
  not exit: it logs one warning, retries with exponential backoff (1 s doubling to 30 s,
  constants in `worker.py`; a stop signal ends the wait at once), logs one line when the
  connection is back, and sweeps stale jobs at once, with no traceback, also when a job was
  running. A job that was running when the connection dropped stays `running` and is failed by
  the stale-job rule (no new state). A lost connection is an `OperationalError` raised by the
  client (no SQLSTATE) or with a connection SQLSTATE (class 08, 57P01–57P03, 53300); a statement
  timeout, deadlock or serialization failure is not one and is handled as before. Errors at start
  (role check, first sweep), such as a wrong database URL or password, still end the process,
  so configuration errors are not retried forever. The worker no longer depends on the
  container's restart policy to survive a database restart.
- Outputs are shared through the `results` volume mounted in both containers (ADR 0008).

Maintainer decision (2026-11-25, PR #6): the evolved interface (`submit(kind, payload)` plus
`cancel`) and the removal of the in-process runner are accepted.

**Why:** no new service or dependency, job state lives next to the run metadata in one
transaction, rootless Podman needs nothing extra, and runs are short at this stage. Cancellation
and progress are simple column updates.

## Consequences

- Polling (1 s) adds a little latency; `LISTEN/NOTIFY` can replace it later.
- One worker process, one job at a time. Several workers are possible (`SKIP LOCKED`, and the
  lease does not depend on names).
- A killed worker's job is failed only after `SOLIDARITYNODE_JOB_STALE_SECONDS` (default 2
  minutes), not at the instant of restart; a busy worker sweeps only after its current job.
- Cancellation and the maximum runtime are **cooperative**: they act at the handler's next
  progress step. A handler that never reports progress cannot be stopped this way (the
  diagnostic model reports at every step).
- No retries or scheduling.

### When to revisit

Replace the hand-written queue when any of these happens:

1. a run takes longer than **10 minutes**;
2. **more than one user** regularly waits for runs at the same time;
3. **scheduled jobs** are needed (for example periodic imports or reports);
4. **retries for external calls** are needed (for example downloads from the hub or open data
   services).

First candidate: **procrastinate** (MIT, PostgreSQL only: no new service, keeps job state next to
the run metadata). RQ, Dramatiq or Celery remain options if a broker becomes acceptable. The
`JobRunner` interface keeps the change local to `jobs/` and the worker. The **hub-onboarding
PR** (ADR 0012, 0014) is likely to hit triggers 3 and 4 (scheduled package builds and calls to
external sources), so revisit this ADR there.

**Revisited in the hub onboarding PR (v0.2): kept.** The hub adds two job kinds,
`hub_onboard_base` and `hub_publish`, with progress and cooperative cancellation; each runs in
one transaction, so a cancel or failure stores nothing. None of the triggers was hit: packages
are published by a person (no scheduling), sources are uploaded (no calls to external
services), and on the synthetic data both jobs take seconds. Revisit when national sources
make a base step exceed 10 minutes, or when scheduled builds or downloads are added.

**Municipal submissions (v0.2, ADR 0014 Part A): triggers 3 and 4 hit, queue kept.** A municipal
installation syncs with the hub on a schedule and retries unreachable calls. Instead of a
general scheduler, the worker has a **small periodic tick**: every
`SOLIDARITYNODE_HUB_SYNC_SECONDS` (default 300) it enqueues one `hub_sync` job unless one is
queued or running; at most one sync runs at a time (also guarded by an advisory lock), with the
usual heartbeat; backoff and idempotent resend live in the job. The **Paper 4 scheduled runs**
(OQ-31: daily and crisis updates) will reopen the scheduler question; procrastinate (MIT) stays
the first candidate. No general scheduler now.

**Previews of scenarios (2026-12-26, #157): a new job kind, `preview`.** It computes what a run
would for changes that are not saved (ADR 0017, "Previews"). It differs from the other kinds in
three ways:

- **The row is the preview.** The result is written into the job's own payload, and deleting the
  row deletes the preview. A job whose row is gone stops at its next progress step, like a
  cancelled one, and stores nothing.
- **The lease continues after the job.** `heartbeat_at` is renewed by the worker while the
  preview runs and by its owner's reads before and after that. The worker's periodic tick deletes
  previews without a renewal for 15 minutes, so also those left by a worker that died. A read
  never renews the lease of a running preview, so the stale-job rule still finds a dead worker.
- **Same queue.** A preview waits its turn behind queued runs (status `queued`); it has no
  priority.
