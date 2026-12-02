# Contribute by team

SolidarityNode needs different kinds of help: researchers, people who prepare data, developers, and the IT staff who run an installation. Every issue says which of these **tracks** it belongs to (label `track:…` and the **Track** field on the [Kintsugi](https://github.com/orgs/SolidarityNode/projects/6) board), and whether it can be picked up now (Kintsugi **Status**):

- **Ready**: everything it needs is decided; you can start.
- **Needs decision**: it waits for a method decision (OQ) or an ADR; you can help with the discussion, not the implementation yet.
- **Blocked**: it waits for another issue (set automatically from its "blocked by" links; it becomes Ready when they close).

**New here?** Start with a [good first issue that is Ready](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=label%3A%22good+first+issue%22+status%3AReady): small, fully specified, with a *How to start* section. Not sure what to take? `make next-issue` lists what can start now, small issues that many others wait on first ([how it ranks](../../CONTRIBUTING.md#choosing-the-next-issue)).

Before you start, read [`CONTRIBUTING.md`](../../CONTRIBUTING.md) and the rules in [`AGENTS.md`](../../AGENTS.md). Comment on the issue to say you are taking it, so nobody else starts the same work.

## Research

Method decisions, method ADRs, validation of results, expert elicitation.

- **Typical work:** compare options for an open question with references, design a validation study, prepare an elicitation protocol, check results against known patterns.
- **Start with:** the [domain model](../specs/00-domain-model.md), the [open questions](../specs/open-questions.md) (each one says what is decided and what is open) and [how a method is proposed](../../CONTRIBUTING.md#proposing-a-method).
- **Note:** decisions are taken by the maintainer; a research issue ends with options and a recommendation, never with code that settles a question.
- **Issues:** [Ready on Kintsugi](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=track%3AResearch+status%3AReady) · [Waiting for a decision](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=track%3AResearch+status%3A%22Needs+decision%22) · [All open research issues](https://github.com/SolidarityNode/snode/issues?q=is%3Aopen+label%3Atrack%3Aresearch)

## Data

Data preparation, processing notes, QGIS, public sources and scraping.

- **Typical work:** prepare a dataset from a public source (for example population, networks, facility places and staff), write its `DP-NNN` processing note, build a QGIS Processing model, check coverage and quality.
- **Start with:** [data processing](../data-processing/README.md) and its [note template](../data-processing/TEMPLATE.md), [data sources](../data-sources.md), and the [facility import format](../data-processing/facility-import.md).
- **Note:** never commit real personal or operational data; keep only counts from sources that contain names; respect each source's licence and terms and record it in `data-sources.md`.
- **Issues:** [Ready on Kintsugi](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=track%3AData+status%3AReady) · [All open data issues](https://github.com/SolidarityNode/snode/issues?q=is%3Aopen+label%3Atrack%3Adata)

## Development

Code in `core` (methods), `backend` (API, worker, hub) and `frontend` (screens, maps), with its documentation.

- **Typical work:** implement a story with a known-answer test on the synthetic demo data, add a screen, fix a bug.
- **Start with:** [development setup](../../CONTRIBUTING.md#development-setup), the [architecture](../architecture.md), the [ticket workflow](workflow.md) and the area conventions ([core](../conventions/core.md), [backend](../conventions/backend.md), [frontend](../conventions/frontend.md)).
- **Note:** `make lint test` must pass; every behaviour change has a `CHANGELOG.md` line and an updated user-guide page.
- **Issues:** [Ready on Kintsugi](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=track%3ADevelopment+status%3AReady) · [All open development issues](https://github.com/SolidarityNode/snode/issues?q=is%3Aopen+label%3Atrack%3Adevelopment) · [`good first issue`](https://github.com/SolidarityNode/snode/issues?q=is%3Aopen+label%3A%22good+first+issue%22)

## Operations

Deployment, security, backups, infrastructure and guides for administrators.

- **Typical work:** run an installation in production, write the backup and restore guide, set up a reverse proxy with HTTPS, harden the containers.
- **Start with:** the [deployment model](../adr/0012-deployment-model.md), [authentication and roles](../adr/0015-authentication-and-roles.md), [run reproducibility and result storage](../adr/0017-run-reproducibility-and-result-storage.md) and the [admin guide](../user-guide/admin.md).
- **Note:** Podman (rootless) is the default engine and Docker must keep working; never hard-code `docker`.
- **Issues:** [Ready on Kintsugi](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=track%3AOperations+status%3AReady) · [All open operations issues](https://github.com/SolidarityNode/snode/issues?q=is%3Aopen+label%3Atrack%3Aoperations)
