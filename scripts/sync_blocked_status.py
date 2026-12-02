#!/usr/bin/env python3
"""Keep the Kintsugi Status Blocked / Ready in step with the "blocked by" links (AGENTS.md).

The links are the only record of dependencies; Status follows them:

- **Blocked** with no open blocker → **Ready**, or **Needs decision** if the issue carries
  `needs-spec` (it still waits for an OQ or ADR);
- **Ready** with an open blocker → **Blocked**;
- Needs decision, In progress, In review and Done are never changed, nor items without a Status.

Usage:
    python3 scripts/sync_blocked_status.py [--dry-run]   # make sync-status [DRY_RUN=1]
    python3 scripts/sync_blocked_status.py --self-test   # offline check of the rules (make lint)

Needs the GitHub CLI with write access to the organisation project: `gh auth login` locally, or
GH_TOKEN set to a token with Projects read and write (the KINTSUGI_TOKEN secret in CI).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any

OWNER, PROJECT_NUMBER = "SolidarityNode", 6
BLOCKED, READY, NEEDS_DECISION = "Blocked", "Ready", "Needs decision"

QUERY = """
query($owner: String!, $number: Int!, $after: String) {
  organization(login: $owner) {
    projectV2(number: $number) {
      id
      field(name: "Status") { ... on ProjectV2SingleSelectField { id options { id name } } }
      items(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
          content { ... on Issue {
            number title state
            labels(first: 30) { nodes { name } }
            blockedBy(first: 50) { nodes { number state } }
          } }
        }
      }
    }
  }
}
"""

MUTATION = """
mutation($project: ID!, $item: ID!, $field: ID!, $option: String!) {
  updateProjectV2ItemFieldValue(input: {
    projectId: $project, itemId: $item, fieldId: $field, value: { singleSelectOptionId: $option }
  }) { projectV2Item { id } }
}
"""


@dataclass
class Item:
    item_id: str
    number: int
    title: str
    status: str
    labels: set[str] = field(default_factory=set)
    open_blockers: set[int] = field(default_factory=set)


def target(item: Item) -> str | None:
    """Return the Status the item should move to, or None to leave it as it is."""
    if item.status == BLOCKED and not item.open_blockers:
        return NEEDS_DECISION if "needs-spec" in item.labels else READY
    if item.status == READY and item.open_blockers:
        return BLOCKED
    return None


def gh_graphql(query: str, **variables: str | int) -> dict[str, Any]:
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        args += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        # Show GitHub's own message (for example a missing token scope), not only the exit code.
        sys.exit(f"gh api graphql failed: {(done.stderr or done.stdout).strip()}")
    result: dict[str, Any] = json.loads(done.stdout)
    return result


def fetch() -> tuple[str, str, dict[str, str], list[Item]]:
    """Return the project id, the Status field id, its options by name, and the open issues."""
    items: list[Item] = []
    after: str | None = None
    while True:
        variables: dict[str, str | int] = {"owner": OWNER, "number": PROJECT_NUMBER}
        if after:
            variables["after"] = after
        project = gh_graphql(QUERY, **variables)["data"]["organization"]["projectV2"]
        for n in project["items"]["nodes"]:
            issue = n["content"] or {}
            if issue.get("state") != "OPEN":
                continue
            items.append(
                Item(
                    item_id=n["id"],
                    number=issue["number"],
                    title=issue["title"],
                    status=(n["status"] or {}).get("name", ""),
                    labels={lab["name"] for lab in issue["labels"]["nodes"]},
                    open_blockers={b["number"] for b in issue["blockedBy"]["nodes"] if b["state"] == "OPEN"},
                )
            )
        page = project["items"]["pageInfo"]
        if not page["hasNextPage"]:
            options = {o["name"]: o["id"] for o in project["field"]["options"]}
            return project["id"], project["field"]["id"], options, items
        after = page["endCursor"]


def self_test() -> None:
    """Offline check of the rules."""
    cases = [
        (Item("a", 1, "unblocked", BLOCKED), READY),
        (Item("b", 2, "unblocked, waits for an OQ", BLOCKED, {"needs-spec"}), NEEDS_DECISION),
        (Item("c", 3, "still blocked", BLOCKED, open_blockers={9}), None),
        (Item("d", 4, "ready but blocked", READY, open_blockers={9}), BLOCKED),
        (Item("e", 5, "ready", READY), None),
        (Item("f", 6, "in progress, blocked", "In progress", open_blockers={9}), None),
        (Item("g", 7, "needs decision, blocked", NEEDS_DECISION, open_blockers={9}), None),
        (Item("h", 8, "no status", ""), None),
    ]
    for item, expected in cases:
        assert target(item) == expected, (item.title, target(item), expected)
    print("sync_blocked_status self-test passed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true", help="print the changes, change nothing")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    project_id, field_id, options, items = fetch()
    changes = [(i, t) for i in items if (t := target(i))]
    if not changes:
        print("Kintsugi Status matches the blocked-by links; nothing to change.")
        return 0
    for item, new in sorted(changes, key=lambda c: c[0].number):
        print(f"#{item.number} {item.title}: {item.status} -> {new}")
        if not a.dry_run:
            gh_graphql(MUTATION, project=project_id, item=item.item_id, field=field_id, option=options[new])
    print(f"{len(changes)} issue(s) {'would change (dry run)' if a.dry_run else 'changed'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
