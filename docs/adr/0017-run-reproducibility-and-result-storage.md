# 0017. Run reproducibility and result storage

- Status: Accepted for v0.1, to be revisited
- Date: 2026-11-24 (accepted for v0.1: 2026-11-25)
- Amended: 2026-12-26 (#157): previews of changes that are not saved; 2026-12-26 (#43): the effect of a scenario, and differences between runs
- Related: Spec 00 §3 (Run, Result), AGENTS.md invariant 6 (uncertainty); ADR 0006, 0008, 0013, 0016

## Context

Spec 00 §3: a **run** is one **immutable** execution of a scenario and records everything needed to reproduce it: scenario version, data package version, code version (git commit), model and parameter version (CPTs, priors), random seed, configuration. Lifecycle `queued → running → succeeded | failed | cancelled`, with progress. Identical inputs may reuse results. A **result** belongs to one run: summary values per `unit × group × service` (probabilities, intervals) in the database for maps; full Monte Carlo samples in Parquet files. Randomness goes through an explicit seed (AGENTS.md). `/version` already reports the git commit of the running build.

## Options to evaluate

1. **Run record in PostgreSQL** (inputs as foreign keys and hashes, lifecycle, progress) plus **Parquet files** per run in a content-addressed store; the database indexes them (ADR 0008).
2. Experiment-tracking tool (for example MLflow, Apache-2.0) for run metadata and artefacts.
3. Files only (run directory with `run.json` and Parquet), indexed by the database later.

## Questions to answer before deciding

- Exact fingerprint of a run (which inputs are hashed) and when results may be reused.
- How the code version is pinned when the working tree is dirty (refuse to run outside development?).
- Retention and deletion of samples; size limits; backup.
- Model and parameter versioning for CPTs and priors (with ADR 0004, OQ-27).
- How background jobs report progress and cancellation (ADR 0006).

### Answers for v0.1

- *Fingerprint and reuse*: the input hash below; a match is reused only when its results file
  is present and passes its SHA-256 check (see "Cached reuse").
- *Dirty or unknown code*: refused in production; allowed in development with a visible
  warning (see "Code version").
- *Retention, size, backup*: **no automatic deletion** of samples in v0.1; the size of each
  run's samples file is estimated before it starts (ADR 0008) and the **Admin screen shows the
  results disk usage** (samples files, runs, free space; `GET /storage`). The **database and
  the results volume must be backed up together**, at the same point in time, because run rows
  point to files and record their checksums: a note for the future backup guide (production
  operations ADR, see ADR 0012).
- *Parameter versions*: open until models have CPTs and priors (ADR 0004, OQ-27).
- *Progress and cancellation*: ADR 0006.

## Decision

**Accepted for v0.1, to be revisited: option 1, run record in PostgreSQL plus Parquet files.**

- A run is immutable and records: scenario id and version, data package id and version (and the
  data version row), code version (`GIT_COMMIT` of the build), model id and version (from the core
  model registry), random seed and configuration. Lifecycle, progress and error live in its job
  (ADR 0006).
- **Input hash**: SHA-256 of the canonical JSON of scenario id and body, package id,
  version and manifest checksum, code version, model id and version, seed and configuration (no
  timestamps). Starting a run whose hash matches a **succeeded** run returns that run unless the
  user forces a rerun; failed or cancelled runs are never reused. The scenario's version number,
  name and description are recorded on the run but are not in the hash (see "Reuse between
  scenario versions").
- **Code version.** With `APP_ENV=production`, backend and worker refuse to start when
  `GIT_COMMIT` is unknown or ends in `-dirty` (settings validation, so `make check-config` fails
  too). In development such runs are allowed and carry a visible warning on the run page
  (`code_version_dirty`): they are reproducible only on the machine that made them. A worker
  built from a different commit (or with another model version) refuses a run queued for
  another one; the run fails with "This run was queued for code …, but the platform now runs
  code … Start the run again." Starting it again records the new code version.
- **Seed and draws.** When a run is started without a seed, one is drawn (`secrets`,
  `[0, 2^31)`) and recorded (`seed_source: drawn`); the number of draws is recorded in the
  configuration (`n_samples`). The screens always send a seed (default 1), and the baseline run
  of an import uses seed 1, so their reuse is unchanged. Python, NumPy and platform versions of
  the worker are recorded on the run and in `metadata.json` (`environment`), **not** in the
  hash.
- **Cached reuse.** Among succeeded runs with the same hash (newest first), the first whose
  samples file is present and passes its SHA-256 check is reused. If none passes, the new run
  records why (`reuse_refused`, shown on the run page) and computes the results again; from
  then on it is the run that is reused.
- **Result summary schema.** Every result value (`run_results`, per unit × group × service ×
  time × indicator) stores its **mean**, its **median** and two **interval quantiles** (`low`,
  `high`). The quantile levels are configurable (`SOLIDARITYNODE_RESULT_INTERVAL_QUANTILES`,
  default `0.05,0.95`, a 90 % interval, `0 < low < 0.5 < high < 1`), recorded in the run
  configuration as `interval_quantiles` and therefore part of the input hash. The statistics are
  computed from the model's samples by `solidaritynode_core.uncertainty.summarise_result` (linear
  interpolation); deterministic values have mean = median = low = high. A non-deterministic
  indicator without samples is refused. The per-sample values stay in Parquet (ADR 0008).
- **diagnostic-v0** was not changed by this summary schema (its version stayed `0.1.0`; it became
  `0.2.0` later for joint draws, ADR 0008): its mean and its
  own 5 %/95 % bounds equal the stored mean and default quantiles, and the median is computed
  from its existing samples (core test `test_diagnostic_summary_matches_its_samples_…`).
- **Totals** across units or groups are computed from the stored samples, draw by draw
  (`summarise_total`: draw *i* of the total is the sum of draw *i* of each part), then
  summarised. Medians and interval bounds are never added. No screen shows totals yet; any that
  is added must use this.
- Comparison differences are differences of **medians**; the two intervals are shown next to
  them, not combined. Amended 2026-12-26: see "Differences" below.
- Export: CSV and GeoPackage columns `median`, `low`, `high`, `mean`; `metadata.json` states the
  quantile levels and what each column is.
- Runs stored before migration 0005: `value` became `mean`; deterministic rows got `median =
  mean`; sampled rows have no median ("not available") and no recorded levels, because runs are
  immutable and their samples are not re-read. Start such a run again to get them.
- Results: see ADR 0008 (samples are joint draws; the file's SHA-256 is recorded on the run and
  verified on read and export). Comparison is allowed between runs on the same data version (default:
  the baseline run created on import) or between two runs of the same scenario on different data
  versions (labelled); otherwise it is refused. Export: CSV or GeoPackage zipped with
  `metadata.json` holding every reproducibility field.
- The only registered model is `diagnostic-v0`, which is labelled everywhere as "Diagnostic
  model: not a research result".

**Why:** run metadata stays queryable next to scenarios and data versions; files hold the bulk.

## Consequences

- A dirty working tree gives a `-dirty` commit; such runs are reproducible only on that machine
  (development only).
- Parameter versions (CPTs, priors) will join the hash when models have them (ADR 0004, OQ-27).
- **Parameter set (2026-12-02, ADR 0021, #50).** A run of a model that reads the parameter set
  (declared per model in the registry; `paper1-service-gap` does, `diagnostic-v0` does not)
  records `parameter_set_version` (`<package_id> <version>+local.<N>`) and
  `parameter_set_sha256`, and `metadata.json` holds the effective rows. For those models only,
  `parameter_set_sha256` joins the input hash; the hashes and reuse of other models are
  unchanged. The hash covers what is drawn, not sources or notes (ADR 0021). Implemented in #72.
- The comparison shows a **difference of medians** (labelled so in the UI, the API field
  `difference_of_medians` and its description). There is no comparison export yet; the run
  export has no difference column. Replaced by "Differences" below (#43): the fields are
  `difference`, its bounds and `difference_kind`, also in the run export.

### Open for later (from UAT, no code now)

- **Hash the scenario's content, not its identity.** Decided on 2026-12-25 (#118): see "Reuse
  between scenario versions" below.
- **Retention rule for large installations.** Decided on 2026-12-03 (#41): see "Retention of
  samples" below.
- **A "New run" button.** Today a new run of unchanged inputs needs a different seed (or the
  API's `force`). A UI button that forces a new run with the same seed would make repeat runs
  explicit, without suggesting that the seed is a setting to tune.

## Differences: the effect of a scenario, and two runs (decided 2026-12-26, #43)

Decided by the maintainer. Two questions, two answers.

### What does the scenario change?

A run of a scenario answers this by itself, so the answer is always there.

- **Computed in the run.** The run also computes the current situation, with its own data version,
  parameter set, model version, configuration and draws. Only the scenario differs.
- **Draw by draw.** For every result the difference, with the scenario minus without it, is taken
  in each draw. The **median of these differences** and their interval are stored with the run,
  next to the values without the scenario and their interval. All use the quantile levels of the run.
- **Where it is shown.** On the page of the run and in a preview of the same changes, with equal
  numbers. No other run is looked up, so a later change of parameters does not matter.
- **It stays.** Only summary values are stored, so the difference remains when the samples are
  deleted.
- **What the reader is told.** The median of the differences is in general not the difference of
  the two medians next to it. The page says so in one line.
- **Probabilities and shares of draws** (for example of a high service gap) are one number over all
  draws, not a value per draw. Their difference is the difference of the two shares, without an
  interval. A median of draw-by-draw differences of yes or no would be 0 in most cases.
- **Totals** of the municipality are summed in each draw first; the difference is then taken
  between the two totals of the same draw.
- **Special values.** For a deterministic result the difference is exact and has no interval. Where
  a result has no value on one side, it has no difference.
- **Earlier runs** are immutable and keep what they have: the difference of medians against a run
  of the current situation, labelled so. Running the scenario again gives the new difference.

Example (invented), three draws without the scenario 0, 4, 10 and with it 3, 9, 10: the differences
are 3, 5 and 0, with median 3; the medians are 4 and 9, which differ by 5.

### How do two chosen runs differ?

The comparison page accepts the same pairs of runs as before, also runs made many months apart.

- **Same draws.** When the runs share data version, parameter set, model version, seed and
  configuration, only their scenarios differ. Against the current situation, the difference stored
  with the scenario run is shown. Between two scenarios it is computed draw by draw, while the
  samples of both exist.
- **Otherwise** the difference of the two medians is shown, labelled so, with the interval of each
  run and no interval for the difference. One neutral line names what else differs, or says that
  the samples were deleted or that a run was made before this change. Such a difference holds everything that changed between the two runs,
  not one effect.

An interval for the change between two data versions is a separate question and is not decided here.

### Why

- With common random numbers, a draw differs only by the scenario, so the spread of the
  differences is the uncertainty of its effect, with less sampling noise than two separate sets of
  draws ([Law, 2015](../specs/references.md#law2015);
  [Glasserman and Yao, 1992](../specs/references.md#glasserman1992)). A different parameter set or
  model version would add its own effect.
- The median of paired differences and the difference of the medians are two quantities, which can
  differ when the distribution is asymmetric
  ([Hutson and Yu, 2023](../specs/references.md#hutson2023)). The service gap is bounded at zero, so
  its distribution usually is.
- Number and interval then describe the same quantity, as for totals (`summarise_total`) and for
  the causes of a change (OQ-60). This choice is one of consistency; the sources do not prescribe it.
- The run already computes access and capacity of the current situation on its own draws, for the
  causes of a change (OQ-60). The rest of the calculation is added; its cost is measured in #43.

**Implemented in #43** (`paper1-service-gap` 0.16.0). `run_results` and the table
`municipality_totals` hold `baseline`, `difference` (each with its bounds) and `changed_share`;
the tables `effect_shares` and `effect_facilities` hold the shares of draws and the coverage of
the facilities. The API names the kind of each difference (`difference_kind`: `draws`, `medians`
or `exact`), and `not_paired` on a comparison names why it has no interval. Two scenarios are
compared draw by draw in the request, from the two samples files: reading and a vectorised
subtraction, no model.

**Rejected:** the difference of medians with a draw-by-draw interval (the number is not the middle
of its interval and can fall outside it); showing both numbers (two answers to one question);
taking the values without the scenario from another run, with a warning when its settings differ
(the effect of the scenario would then often be missing).

**Not changed:** the edge-effect test (OQ-28, decision 3) compares medians, with a threshold of its
own.

## Reuse between scenario versions (decided 2026-12-25, #118)

Decided by the maintainer.

- **Same scenario, same body: reused.** A run is reused between versions of one scenario when the
  scenario body is the same. The version number, the name and the description do not count,
  because they do not change the results. Taking a change back therefore reuses the earlier run.
- **The run keeps its version.** A run still records the version it was started from, and is
  reproduced from it. When it is reused for another version, `POST /runs` answers with that run
  and `reused_for_version`, and the run page says "Same content as version N; reused."
- **Lookups follow the same rule.** The comparison of two weight forms (Spec 01 R10) and the
  travel-times run accept versions of the same scenario with the same body. The scenario list
  shows the run of the present content before newer runs of other content.
- **Current situation.** Its versions all have the same empty body, so making an earlier data
  version active again (ADR 0013) reuses that data version's finished baseline run when its
  other inputs are the same.
- **A duplicated scenario is computed again.** A run belongs to one scenario, which gives it its
  name, its place in the run list and who may see it. Reuse between scenarios would need a
  separate design.
- **Order counts.** The body is compared as stored, lists in their order, because changes apply
  in the order they are listed.
- Runs made before this change keep their stored hash, so each scenario is computed once more
  and then reused.

## Retention of samples (decided 2026-12-03, #41)

Decided by the maintainer. It replaces the v0.1 answer "no automatic deletion".

- **What is deleted, and what never is.** Only a run's per-sample Parquet file is ever deleted.
  Runs, their summary values (mean, median, interval), scenario versions, data versions and
  the stored parameters of any model are never deleted. A run without samples can no longer be
  exported with samples, re-summarised with other quantiles, shown in charts or maps that need
  the draws, or compared draw by draw.
- **30 days.** Every run keeps its samples for 30 days after they were written. A daily job in
  the worker (never a request handler) deletes the samples of runs past that date. The expiry
  date is shown where the run's results are shown, with a tooltip that explains what expires
  and what stays.
- **Keep.** An administrator can switch **keep** on or off per run. A run with keep on is never
  deleted by the job. Analysts and viewers cannot change it.
- **Locked controls.** After deletion, every control that needs the samples stays visible but
  locked: the samples download, other intervals, and charts or maps that need the draws.
  Pressing one shows a notice: the samples were deleted, and after **Recompute samples** they
  are available for 30 days.
- **Recompute samples** is not a new run. It is a background job that draws the same run again
  with its recorded code, data, scenario version, model, parameter set and seed, and writes the
  file back to the **same run**. The file must match the run's recorded SHA-256; otherwise the
  job fails, nothing is replaced, and the run says so. The 30 days start again. Every role
  can start it, viewers included, with no form: it only restores what the run already had. While
  it is queued or running, a request for the same run joins it instead of starting another.
- **Run reuse** (above) is unchanged: a new run with identical inputs still reuses the earlier
  run, and its samples are recomputed in the same way when they are missing.
- **Implemented in #41.** The run page shows the expiry with a tooltip and a samples download
  (the CSV export plus `samples.parquet`, `GET /runs/{id}/export?samples=true`), locked with a
  notice once deleted; `POST /runs/{id}/samples/recompute`; `PUT /runs/{id}/samples/keep`
  (admin); Admin → Results storage lists runs with size, expiry and keep. The worker checks
  every `SOLIDARITYNODE_SAMPLES_RETENTION_CHECK_SECONDS` (default hourly);
  `make expire-samples` runs the check at once. A recompute does not require the same code
  commit, since the SHA-256 comparison is the guard; it does require the same model version.
- **Exploration that is not saved creates no run.** Interactive what-if queries that a later
  model may offer (for example on a learned Bayesian network, ADR 0004, OQ-50) store nothing;
  a scenario version that the analyst saves is run in full, and this rule applies to it. A
  preview of a scenario follows the rule too: see "Previews" below.

## Previews (decided 2026-12-26, #157)

The scope was decided by the maintainer (OQ-61). Implemented: the job and the API, and the
**Preview** button of the scenario editor.

- **What a preview is.** The calculation of a run for the changes on the screen of the scenario
  editor, saved or not. It uses the active data version, the parameter set in use, and the
  model, seed, number of draws and configuration of a run started from the same screen, through
  the same code, so the preview and the run give equal summary values.
- **What it is not.** It is not a run: it creates no run and no scenario version, and it appears
  in no list, export, comparison or lookup. A report or a decision needs a saved run.
- **What is stored, and where.** One row of the job queue (ADR 0006): the changes, the settings
  and, when it finishes, the summary values with their intervals. The draws are not stored. No
  table or file is added, so deleting the row deletes the whole preview at once.
- **How long it stays.** Until the first of these:
  - a new preview from the same editor replaces it (`editor_id`, a random id the editor makes
    when it opens, so two open editors do not disturb each other);
  - its owner deletes it (`DELETE /previews/{id}`: cancel, or leaving the editor);
  - nobody has read it for **15 minutes**, for example because the browser was closed. Reading
    its status or results starts the time again. From then on it answers 404, and the worker
    deletes the row at its next check, every minute between jobs. A preview whose worker died is
    marked failed like any job and deleted by the same rule.
- **Out of date.** The editor marks a preview when a run started now could give other numbers:
  the changes or the seed on the screen are no longer those of the preview, or the active data
  version or the parameter set changed. It compares the data version and the SHA-256 of the
  parameter set at every reading of a finished preview, once a minute and when the user returns
  to the tab.
- **Who.** Analysts and administrators can start one. Only who started it can read or delete
  it; for everyone else, administrators included, it does not exist.
- **Refusals.** Changes that do not resolve against the active data are refused with the answer
  of `POST /runs`; the earlier preview then stays.
- **Difference from the current situation.** Amended 2026-12-26 (#43): a preview computes its own
  difference, as a run does, so it always has one and it equals that of the run.
- **Updates.** A preview queued before an update of the platform fails and must be started again,
  like a run.

