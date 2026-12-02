#!/usr/bin/env python3
"""Suggest the next issue to take, so nobody has to choose by hand (CONTRIBUTING.md).

Candidates are open issues that are not epics, not already in progress or in review, and have
no open "blocked by" dependency. They are ranked by:

1. issues that unblock others come first (blockers take priority);
2. then the easiest first, by the Kintsugi Size field (S, M, L);
3. then the one that unblocks more issues (counted transitively);
4. then the oldest (lowest number).

Usage:
    python3 scripts/next_issue.py [--track development] [--milestone "v0.3 …"] [-n 10]
    python3 scripts/next_issue.py --self-test     # offline check of the ranking (make lint)

Needs the GitHub CLI (`gh auth login`); reads only, changes nothing. At the end it warns about
issues that still carry a `blocked` label (not used: AGENTS.md) and about a Kintsugi Status
that does not match the "blocked by" links (fixed by `make sync-status`).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field

from sync_blocked_status import Item, target

REPO_OWNER, REPO_NAME, PROJECT_NUMBER = "SolidarityNode", "snode", 6
SIZE_RANK = {"S": 1, "M": 2, "L": 3}
BUSY = {"In progress", "In review", "Done"}

QUERY = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    issues(states: OPEN, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title
        milestone { title }
        labels(first: 30) { nodes { name } }
        blockedBy(first: 50) { nodes { number state } }
        blocking(first: 50) { nodes { number state } }
        projectItems(first: 5) { nodes {
          project { number }
          size: fieldValueByName(name: "Size") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
          status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
          track: fieldValueByName(name: "Track") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
        } }
      }
    }
  }
}
"""


@dataclass
class Issue:
    number: int
    title: str
    milestone: str = ""
    labels: set[str] = field(default_factory=set)
    blocked_by: set[int] = field(default_factory=set)  # open blockers only
    blocking: set[int] = field(default_factory=set)  # open issues it blocks
    size: str = ""
    status: str = ""
    track: str = ""


def fetch() -> list[Issue]:
    """Return the open issues of the repository with their Kintsugi fields."""
    issues: list[Issue] = []
    after: str | None = None
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-F", f"owner={REPO_OWNER}", "-F", f"name={REPO_NAME}"]
        if after:
            args += ["-F", f"after={after}"]
        data = json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)
        page = data["data"]["repository"]["issues"]
        for n in page["nodes"]:
            item = next((p for p in n["projectItems"]["nodes"] if p["project"]["number"] == PROJECT_NUMBER), {})
            issues.append(
                Issue(
                    number=n["number"],
                    title=n["title"],
                    milestone=(n["milestone"] or {}).get("title", ""),
                    labels={lab["name"] for lab in n["labels"]["nodes"]},
                    blocked_by={b["number"] for b in n["blockedBy"]["nodes"] if b["state"] == "OPEN"},
                    blocking={b["number"] for b in n["blocking"]["nodes"] if b["state"] == "OPEN"},
                    size=(item.get("size") or {}).get("name", ""),
                    status=(item.get("status") or {}).get("name", ""),
                    track=(item.get("track") or {}).get("name", "").lower(),
                )
            )
        if not page["pageInfo"]["hasNextPage"]:
            return issues
        after = page["pageInfo"]["endCursor"]


def unblocks(issue: Issue, by_number: dict[int, Issue]) -> int:
    """Count the open issues that wait on this one, directly or through others."""
    seen: set[int] = set()
    stack = list(issue.blocking)
    while stack:
        n = stack.pop()
        if n in seen or n not in by_number:
            continue
        seen.add(n)
        stack.extend(by_number[n].blocking)
    return len(seen)


def rank(issues: list[Issue], track: str = "", milestone: str = "") -> list[tuple[Issue, int]]:
    """Return startable issues with the number they unblock, best first (see module docstring)."""
    by_number = {i.number: i for i in issues}
    out = []
    for i in issues:
        if "epic" in i.labels or i.status in BUSY or i.blocked_by:
            continue
        if track and i.track != track.lower():
            continue
        if milestone and i.milestone != milestone:
            continue
        out.append((i, unblocks(i, by_number)))
    out.sort(key=lambda p: (0 if p[1] else 1, SIZE_RANK.get(p[0].size, 2), -p[1], p[0].number))
    return out


def warnings(issues: list[Issue]) -> list[str]:
    """Return one line per issue whose labels or Status disagree with its "blocked by" links."""
    out = []
    for i in sorted(issues, key=lambda i: i.number):
        if "blocked" in i.labels:
            out.append(f"#{i.number} has the label `blocked`; remove it (dependencies are links only)")
        new = target(Item("", i.number, i.title, i.status, i.labels, i.blocked_by))
        if new:
            out.append(f"#{i.number} Status {i.status}, should be {new}: run `make sync-status`")
    return out


def self_test() -> None:
    """Offline check of the ranking rules."""
    a = Issue(1, "easy leaf", size="S")
    b = Issue(2, "hard blocker", size="L", blocking={4})
    c = Issue(3, "easy blocker", size="S", blocking={4})
    d = Issue(4, "waits", size="S", blocked_by={2, 3}, blocking={5})
    e = Issue(5, "waits more", size="S", blocked_by={4})
    f = Issue(6, "epic", size="S", labels={"epic"})
    g = Issue(7, "in progress", size="S", blocking={4}, status="In progress")
    got = [i.number for i, _ in rank([a, b, c, d, e, f, g])]
    assert got == [3, 2, 1], got
    assert unblocks(c, {i.number: i for i in [a, b, c, d, e]}) == 2
    h = Issue(8, "labelled", labels={"blocked"}, status="Blocked", blocked_by={2})
    k = Issue(9, "stale", status="Blocked")
    assert warnings([a, h, k]) == [
        "#8 has the label `blocked`; remove it (dependencies are links only)",
        "#9 Status Blocked, should be Ready: run `make sync-status`",
    ], warnings([a, h, k])
    print("next_issue self-test passed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--track", default="", help="research, data, development or operations")
    p.add_argument("--milestone", default="", help="exact milestone title")
    p.add_argument("-n", type=int, default=10, help="how many to list (default 10)")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    issues = fetch()
    ranked = rank(issues, a.track, a.milestone)
    notes = warnings(issues)
    if not ranked:
        print("No startable issue matches.")
        print_warnings(notes)
        return 0
    print("| Rank | Issue | Title | Track | Size | Unblocks | Milestone |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for r, (i, u) in enumerate(ranked[: a.n], 1):
        gfi = " 🌱" if "good first issue" in i.labels else ""
        print(f"| {r} | #{i.number}{gfi} | {i.title} | {i.track or '?'} | {i.size or '?'} | {u} | {i.milestone or '-'} |")
    top = ranked[0][0]
    print(f"\nNext: #{top.number} {top.title}\nhttps://github.com/{REPO_OWNER}/{REPO_NAME}/issues/{top.number}")
    print_warnings(notes)
    return 0


def print_warnings(notes: list[str]) -> None:
    if notes:
        print("\nWarnings:\n" + "\n".join(f"- {n}" for n in notes))


if __name__ == "__main__":
    sys.exit(main())
