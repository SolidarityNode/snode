# Ticket workflow

> The rules are in [AGENTS.md](../../AGENTS.md#workflow-for-tickets) and the [contributing guide](../../CONTRIBUTING.md#workflow); this page shows how a ticket moves. Live state: the [Kintsugi board](https://github.com/orgs/SolidarityNode/projects/6).

```mermaid
flowchart TB
    I["Issue<br/>acceptance criteria, spec section, OQ-n"] --> Q{"Spec clear and<br/>OQs decided?"}
    Q -- no --> RQ["Comment the question on the issue<br/>label needs-spec; stop"]
    RQ --> DEC["Decision in open-questions.md or an ADR<br/>(paper-revisions.md if the method changes)"]
    DEC --> Q
    Q -- yes --> B["Branch feat/ISSUE-short-name"]
    B --> C["Small signed-off Conventional Commits<br/>tests for every acceptance criterion"]
    C --> D["Docs: user guide page, CHANGELOG Unreleased,<br/>Mermaid diagrams, specs cross-reference"]
    D --> L["make lint test (and make docs-build)"]
    L --> PR["Pull request from the template<br/>Closes #N, How to test (UAT), licences"]
    PR --> CI["CI: lint, tests, e2e, docs, licences, DCO"]
    CI --> U["UAT by the maintainer (make uat)"]
    U -- failed --> F["comment + label uat-failed"] --> C
    U -- passed --> M["Merge by the maintainer<br/>(never by the author)"]
```

## Board columns

| Column | Meaning |
| --- | --- |
| Needs decision | waits for an open question (OQ) or an ADR |
| Blocked | has an open "blocked by" link; set and cleared automatically ([how](../../CONTRIBUTING.md#dependencies-and-the-blocked-status)) |
| Ready | spec clear, nothing blocking: anyone on its track can take it |
| In progress | someone has a branch for it |
| In review | a pull request is open |
| Done | merged; listed under **Unreleased** in the changelog until the next release |

To pick a ticket, run `make next-issue` ([how it ranks](../../CONTRIBUTING.md#choosing-the-next-issue)); newcomers start from the [good first issues that are Ready](https://github.com/orgs/SolidarityNode/projects/6/views/1?filterQuery=label%3A%22good+first+issue%22+status%3AReady).

Every ticket has a track, label `track:…` and Kintsugi field **Track** with the same value (research, data, development, operations), so each team finds its work: [Contribute by team](teams.md). Tickets that wait for a decision also carry `needs-spec` (a ticket that waits for another one has a "blocked by" link, never a label); per-paper work carries the label `paper:N` **and** the Kintsugi field **Paper** with the same value, plus a milestone of that paper (for example `v0.3 Paper 1 Accessibility`, `v0.4 Paper 1 Application`; later papers get theirs when planned) ([roadmap](../roadmap.md), [rule](../../CONTRIBUTING.md#paper-issues)).

## Releases

After merges accumulate, the maintainer cuts a release: [Releasing](../releasing.md).
