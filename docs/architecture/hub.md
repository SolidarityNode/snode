# Hub onboarding

The hub (`DEPLOYMENT_MODE=hub`, ADR 0012) keeps national raw sources, onboards municipalities
one by one, curates their facilities and publishes data packages (ADR 0013) that municipal
installations import. Code: `backend/src/solidaritynode_backend/services/hub/`, router
`routers/hub.py`; tables of migration 0011 (they exist only in a hub database). User guide:
[Hub](../user-guide/hub.md); processing notes DP-003 to DP-006.

## Onboarding states

Each municipality has one status. Transitions are stored with who and when
(`hub_onboarding_events`).

```mermaid
stateDiagram-v2
    [*] --> not_started: boundaries source registered
    not_started --> base_ready: base step succeeded (job)
    base_ready --> facilities_in_progress: first facility changeset approved
    base_ready --> in_review: administrator
    facilities_in_progress --> in_review: administrator ("ready for review")
    in_review --> facilities_in_progress: administrator ("send back")
    base_ready --> published: package of a study area with it as core
    facilities_in_progress --> published: package published
    in_review --> published: package published
    published --> published: later changes mark study areas "update available"
```

A municipality onboarded only as **buffer** of a neighbour has base data but stays
`not_started` until it is onboarded itself.

## Facility import and changesets

```mermaid
sequenceDiagram
    actor E as Analyst or administrator
    actor A as Administrator
    participant UI as Hub UI
    participant API as /hub API
    participant DB as hub database
    E->>UI: choose municipality, upload CSV / XLSX / GeoPackage
    UI->>API: POST /hub/facility-imports (file streamed, size and type limits)
    API->>API: parse; drop personal-data columns and values
    API->>DB: read municipality, units, nodes, existing facilities
    API->>API: validate rows, locate points, match by id then external id, find duplicates
    API->>DB: store pending changeset (report, items with field-level diff)
    API-->>UI: validation report and preview (added, updated, closed)
    A->>UI: approve (complete list: type the number of closures) or reject
    UI->>API: POST /hub/changesets/{id}/approve
    API->>DB: check facilities did not change since the preview
    API->>DB: new ids HF-nnnnnn, update, close with valid_to (never delete)
    API->>DB: processing record (DP-004), status facilities_in_progress
    API-->>UI: approved changeset (history of every facility)
```

A manual edit (`POST /hub/facilities/edits`) is turned into template rows and follows the same
path, as changeset kind `manual`.

A correction of a network edge (`POST /hub/edges/edits`, `services/hub/edges.py`, migration 0024;
DP-003 step 5c) is a changeset of kind `edge` with its own checks. Approving it queues the
connectivity check of ADR 0024. The correction stays on the edge, and every base step applies it
again to what the source gives. An advisory lock keeps an approval and a base step apart.

```mermaid
flowchart LR
    F["Form: direction, minutes,<br/>closable"] --> CS["Changeset, kind edge<br/>(pending)"]
    CS -->|reject| X["History of changesets"]
    CS -->|approve| E[("hub_features<br/>edge + its correction")]
    E --> J["Job hub_network_check:<br/>connectivity per mode"] --> R[("processing record<br/>network_check")]
    E --> U["Study areas with the edge:<br/>update available"]
    B["Base step"] -->|"source values,<br/>correction applied again"| E
```

## Publishing and propagation

```mermaid
sequenceDiagram
    actor A as Administrator (hub)
    participant API as /hub API
    participant W as worker
    participant DB as hub database
    participant FS as hub storage volume
    actor M as Administrator (municipality)
    participant I as municipal installation
    A->>API: POST /hub/study-areas/{id}/publish
    API->>DB: next version (1.0.0, then minor or patch), row "building", job
    API-->>A: 202 version and job id
    W->>DB: select core and buffer features valid today plus all of the previous version
    W->>FS: layers.gpkg, tables, manifest (coverage, provenance, changelog, checksums)
    W->>W: validate with the installation's package reader
    W->>FS: directory and .zip
    W->>DB: package "published" (immutable), feature fingerprints, status published
    Note over DB: later: a neighbour is onboarded or a facility changes
    API->>DB: GET /hub/study-areas compares the next package with the last one
    API-->>A: study area listed as "update available" with a draft changelog
    A->>API: publish again (deliberate action)
    M->>I: make import-package PKG=... or Admin screen: upload, preview, confirm
    I->>I: validate, preview changes, import, baseline run, revalidate scenarios
```

The installation always opens the connection (ADR 0012): packages are downloaded from the hub
(by hand, or with **Download** on the municipal Admin screen, see below) and imported after a
preview; nothing is pushed to an installation.

## Submissions from municipal installations (ADR 0014 Part A)

A municipal installation proposes facility changes for the core municipalities of its study
area. Code: municipal `services/submissions.py`, `routers/submissions.py` (tables
`submissions`, `submission_events`, `user_pseudonyms`, `hub_link`, `hub_downloads`); hub
`services/hub/installations.py`, `services/hub/submissions.py`, `routers/hub_installation.py`
(table `hub_installations`; submissions are `hub_changesets` of kind `submission`). Migration
0012. Both roles validate with the same code (`build_changeset` on a `FeatureSource`: the
active package in the installation, the curated features in the hub).

```mermaid
sequenceDiagram
    actor U as Analyst (municipality)
    participant MI as Municipal API
    participant W as Municipal worker
    participant H as /hub/installation API (token)
    participant DB as Hub database
    actor A as Administrator (hub)
    U->>MI: POST /submissions/upload (or /edits): local validation on the active package
    MI-->>U: draft: report and preview (personal data already dropped)
    U->>MI: POST /submissions/{id}/send
    MI->>MI: status sent, queue hub_sync (no call from the handler)
    loop every SOLIDARITYNODE_HUB_SYNC_SECONDS, or "Check now"
        W->>H: GET /me (installation, study area, published packages)
        W->>H: POST /submissions (sanitised rows, based_on, pseudonym, role; idempotent by id)
        H->>DB: validate again on curated features, mark conflicts, store changeset
        W->>H: GET /submissions?ids=… (status, comment, resolutions, published_in)
    end
    A->>DB: Start review (who and when; withdrawal no longer possible), resolve conflicts, approve
    A->>DB: publish study area (provenance lists the changeset)
    W->>H: GET /me: new version, submission published_in x.y.z
    actor M as Administrator (municipality)
    M->>MI: POST /hub-link/downloads → worker fetches, checks SHA-256, stages
    M->>MI: preview, confirm import (existing import) → submission imported
```

```mermaid
stateDiagram-v2
    [*] --> draft: checked locally
    draft --> sent: Send (queued for the worker; retried with backoff)
    sent --> received: hub stored it
    received --> rejected_by_validation: hub's own checks failed
    received --> pending_review
    pending_review --> approved: hub administrator (conflicts resolved)
    pending_review --> rejected: hub administrator, with a comment
    approved --> published: package manifest lists the changeset
    published --> imported: installation imported that version or a later one
    draft --> withdrawn
    sent --> withdrawn
    received --> withdrawn
    pending_review --> withdrawn: until a hub administrator presses Start review
```

- Authentication: bearer **installation token**; the hub stores its SHA-256 and an HMAC key
  derived from it for offline files (A2, A3). Offline files are zips with `submission.json`,
  `manifest.json` and `signature.txt`, uploaded by a hub administrator.
- At most one `hub_sync` runs at a time (queue check and advisory lock); the worker's periodic
  tick queues it (ADR 0006). Hub unreachable: submissions stay `sent`, next try after 1 min,
  doubling to 1 h; **Check now** tries at once.
- What may leave an installation: facility reference data and parameter overrides only (ADR 0014, "What may leave an
  installation"). Users are sent as pseudonymous ids that only the installation resolves.

### Parameter overrides (ADR 0014 A10)

Saving an override set on the municipal Parameters page makes a submission of kind `parameters`
in the same transaction (`propose_overrides` in `services/submissions.py`), with the statuses
above. The hub keeps it in `hub_parameter_submissions` (migration 0023,
`services/hub/parameter_submissions.py`); approving it saves the next version of the study area's
parameter set. Rows computed from operation data have no path out: `payload`, which builds both
the request and the offline file, refuses them.

```mermaid
flowchart LR
    S["Save on Parameters<br/>(override set N)"] --> Q{"Computed from<br/>operation data?"}
    Q -- yes --> L["Stays local<br/>(local only)"]
    Q -- no --> P["Submission<br/>kind parameters"]
    P -- "worker or offline file" --> R["Hub review: package value<br/>next to proposed"]
    R -- approve --> V["Next version of<br/>hub_parameter_sets"]
    V --> K["Next package:<br/>new default, with its source"]
```

## From raw source to package

```mermaid
flowchart LR
    subgraph REG["Sources (registered, not processed)"]
        B[(boundaries.gpkg)]
        U[(spatial_units.gpkg)]
        N[(network.gpkg)]
        P[(population.csv)]
        C[(groups.csv, services.csv)]
    end
    subgraph BASE["Base step per municipality (job, DP-003)"]
        S["stream with bbox prefilter"] --> SEL["select municipality + buffer<br/>(rule configurable, OQ-28)"]
        SEL --> IDS["stable ids: official codes,<br/>reuse existing, close missing"]
        IDS --> CHK["checks: CRS, validity,<br/>connectivity, population"]
    end
    subgraph FAC["Facilities (DP-004)"]
        F[/CSV, XLSX, GeoPackage/] --> V["validation report"] --> CS["changeset preview"] --> AP["approval"]
    end
    CUR[("hub_features<br/>curated, never deleted")]
    REC[("processing records<br/>inputs, SHA-256, checks")]
    PUB["package assembly (job, DP-006)"]
    PKG[("package x.y.z<br/>layers.gpkg, tables, manifest")]
    B & U & N & P --> S
    CHK --> CUR
    AP --> CUR
    CHK --> REC
    AP --> REC
    CUR --> PUB
    C --> PUB
    REC -->|provenance, changelog| PUB
    PUB --> PKG
    PKG -->|"download, make import-package"| INST["municipal installation"]
```

## Notes

- Long work (base step, connectivity check, package assembly) runs in the worker (ADR 0006) with progress and
  cancellation; a cancelled or failed job stores nothing (one transaction).
- Sources are copied and hashed in 1 MiB chunks; GeoPackages are read row by row with a
  bounding-box prefilter; CSV sources are streamed. Nothing loads a national file whole.
- Geoprocessing uses PostGIS in the hub database (no new Python dependency); QGIS stays a
  manual alternative in `data-processing/qgis/`.
- Roles: viewers read; analysts upload facility files and propose edits; administrators
  register sources, run the base step, approve changesets, create study areas and publish,
  register installations and issue or revoke their tokens.
