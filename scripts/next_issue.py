#!/usr/bin/env python3
"""Suggest the next issue to take, so nobody has to choose by hand (CONTRIBUTING.md).

Candidates are open issues that are not epics, not already in progress or in review, and have
no open "blocked by" dependency. Each has a cost in points from the Kintsugi Size field
(SIZE_POINTS: S = 1, M = 3, L = 8; no Size counts as M) and releases the points of every open
issue that waits on it, directly or through others. They are ranked by (CONTRIBUTING.md):

0. issues in the milestone "Hot 0.1", or labelled `hot`, before all others (the maintainer's
   priority; `hot` is for issues that must stay in their paper's milestone);
1. released points per point of cost, highest first (Weighted Shortest Job First);
2. then the longer chain of work waiting behind the issue (critical path);
3. then the smaller issue;
4. then the oldest (lowest number).

The output ends with the critical path: the longest chain of remaining work, in points.

Usage:
    python3 scripts/next_issue.py [--track development] [--milestone "v0.3 …"] [-n 10]
    python3 scripts/next_issue.py --self-test     # offline check of the ranking (make lint)

Needs the GitHub CLI (`gh auth login`); reads only, changes nothing. At the end it warns about
issues that still carry a `blocked` label (not used: AGENTS.md) and about a Kintsugi Status
that does not match the "blocked by" links (fixed by `make sync-status`), and about labels that
disagree with the Kintsugi fields (scripts/kintsugi_checks.py).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field

from sync_blocked_status import Item, target

REPO_OWNER, REPO_NAME, PROJECT_NUMBER = "SolidarityNode", "snode", 6
SIZE_POINTS = {"S": 1, "M": 3, "L": 8}  # CONTRIBUTING.md, "Choosing the next issue"
DEFAULT_POINTS = SIZE_POINTS["M"]
HOT_MILESTONE, HOT_LABEL = "Hot 0.1", "hot"  # CONTRIBUTING.md, "Choosing the next issue"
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
          paper: fieldValueByName(name: "Paper") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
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
    paper: str = ""  # Kintsugi Paper field, e.g. "P1 Accessibility"
    in_project: bool = True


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
                    paper=(item.get("paper") or {}).get("name", ""),
                    in_project=bool(item),
                )
            )
        if not page["pageInfo"]["hasNextPage"]:
            return issues
        after = page["pageInfo"]["endCursor"]


def hot(issue: Issue) -> bool:
    """True for issues the maintainer wants before anything else."""
    return issue.milestone == HOT_MILESTONE or HOT_LABEL in issue.labels


def points(issue: Issue) -> int:
    """Cost of an issue in points, from its Size (no Size counts as M)."""
    return SIZE_POINTS.get(issue.size, DEFAULT_POINTS)


def waiting(issue: Issue, by_number: dict[int, Issue]) -> set[int]:
    """Return the open issues that wait on this one, directly or through others."""
    seen: set[int] = set()
    stack = list(issue.blocking)
    while stack:
        n = stack.pop()
        if n in seen or n not in by_number:
            continue
        seen.add(n)
        stack.extend(by_number[n].blocking)
    return seen


def released(issue: Issue, by_number: dict[int, Issue]) -> int:
    """Points of all the open issues that wait on this one."""
    return sum(points(by_number[n]) for n in waiting(issue, by_number))


def chain(issue: Issue, by_number: dict[int, Issue], memo: dict[int, list[int]] | None = None) -> list[int]:
    """Longest chain of open issues by points, starting at this one (issue numbers, in order)."""
    memo = {} if memo is None else memo
    if issue.number in memo:
        return memo[issue.number]
    memo[issue.number] = [issue.number]  # guards against a cycle in the links
    tails = [chain(by_number[n], by_number, memo) for n in sorted(issue.blocking) if n in by_number]
    best = max(tails, key=lambda t: (sum(points(by_number[n]) for n in t), -t[0]), default=[])
    memo[issue.number] = [issue.number, *best]
    return memo[issue.number]


def chain_points(numbers: list[int], by_number: dict[int, Issue]) -> int:
    return sum(points(by_number[n]) for n in numbers)


@dataclass
class Ranked:
    issue: Issue
    released: int
    ratio: float
    chain: int


def rank(issues: list[Issue], track: str = "", milestone: str = "") -> list[Ranked]:
    """Return startable issues, best first (see module docstring)."""
    by_number = {i.number: i for i in issues}
    memo: dict[int, list[int]] = {}
    out = []
    for i in issues:
        if "epic" in i.labels or i.status in BUSY or i.blocked_by:
            continue
        if track and i.track != track.lower():
            continue
        if milestone and i.milestone != milestone:
            continue
        r = released(i, by_number)
        out.append(Ranked(i, r, r / points(i), chain_points(chain(i, by_number, memo), by_number)))
    out.sort(key=lambda x: (not hot(x.issue), -x.ratio, -(x.chain - points(x.issue)), points(x.issue), x.issue.number))
    return out


def critical_path(issues: list[Issue]) -> list[int]:
    """Longest chain of remaining work that can start now (epics excluded)."""
    by_number = {i.number: i for i in issues if "epic" not in i.labels}
    memo: dict[int, list[int]] = {}
    starts = [i for i in by_number.values() if not i.blocked_by]
    chains = [chain(i, by_number, memo) for i in sorted(starts, key=lambda i: i.number)]
    return max(chains, key=lambda c: chain_points(c, by_number), default=[])


def warnings(issues: list[Issue]) -> list[str]:
    """Return one line per issue whose labels or Status disagree with its "blocked by" links."""
    out = []
    for i in sorted(issues, key=lambda i: i.number):
        if "blocked" in i.labels:
            out.append(f"#{i.number} has the label `blocked`; remove it (dependencies are links only)")
        if not i.size and "epic" not in i.labels:
            out.append(f"#{i.number} has no Size; counted as M ({DEFAULT_POINTS} points)")
        new = target(Item("", i.number, i.title, i.status, i.labels, i.blocked_by))
        if new:
            out.append(f"#{i.number} Status {i.status}, should be {new}: run `make sync-status`")
    return out


def self_test() -> None:
    """Offline check of the ranking rules."""
    a = Issue(1, "easy leaf", size="S")
    b = Issue(2, "hard blocker", size="L", blocking={4})
    c = Issue(3, "easy blocker", size="S", blocking={4})
    d = Issue(4, "waits", size="M", blocked_by={2, 3}, blocking={5})
    e = Issue(5, "waits more", size="L", blocked_by={4})
    f = Issue(6, "epic", size="S", labels={"epic"})
    g = Issue(7, "in progress", size="S", blocking={4}, status="In progress")
    m = Issue(8, "medium big blocker", size="M", blocking={9, 10, 11})
    n9, n10, n11 = (Issue(k, "waits on 8", size="L", blocked_by={8}) for k in (9, 10, 11))
    small = Issue(12, "small, releases little", size="S", blocking={13})
    n13 = Issue(13, "waits on 12", size="S", blocked_by={12})
    everything = [a, b, c, d, e, f, g, m, n9, n10, n11, small, n13]
    by = {i.number: i for i in everything}
    ranked = rank(everything)
    # 3 releases 4 and 5 (3 + 8 = 11 points) for 1 point; 8 releases 24 for 3 (ratio 8): a
    # medium issue that releases much comes before a small one that releases little (12: ratio 1).
    assert [r.issue.number for r in ranked] == [3, 8, 2, 12, 1], [r.issue.number for r in ranked]
    assert [r.released for r in ranked] == [11, 24, 11, 1, 0]
    assert released(c, by) == 11 and waiting(c, by) == {4, 5}
    assert chain(b, by) == [2, 4, 5] and chain_points(chain(b, by), by) == 19
    assert critical_path(everything) == [2, 4, 5]  # 8 + 3 + 8 points
    assert points(Issue(14, "no size")) == 3
    # Hot first (milestone Hot 0.1 or label hot), then the usual order within each group.
    hot_leaf = Issue(20, "hot leaf", size="L", milestone=HOT_MILESTONE)
    hot_label = Issue(21, "hot by label", size="M", labels={HOT_LABEL})
    order = [r.issue.number for r in rank([*everything, hot_leaf, hot_label])]
    # Both hot issues release nothing and have nothing behind them: the smaller (M) goes first.
    assert order == [21, 20, 3, 8, 2, 12, 1], order
    h = Issue(15, "labelled", size="S", labels={"blocked"}, status="Blocked", blocked_by={2})
    k = Issue(16, "stale", size="S", status="Blocked")
    z = Issue(17, "no size", status="Ready")
    assert warnings([a, h, k, z]) == [
        "#15 has the label `blocked`; remove it (dependencies are links only)",
        "#16 Status Blocked, should be Ready: run `make sync-status`",
        "#17 has no Size; counted as M (3 points)",
    ], warnings([a, h, k, z])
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
    from kintsugi_checks import problems  # labels against Kintsugi fields (same rules as the daily check)

    notes = warnings(issues) + [p for p in problems(issues) if "has no Size" not in p]
    if not ranked:
        print("No startable issue matches.")
        print_warnings(notes)
        return 0
    print("| Rank | Issue | Title | Track | Size | Releases | Per point | Milestone |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r, x in enumerate(ranked[: a.n], 1):
        i = x.issue
        gfi = (" 🔥" if hot(i) else "") + (" 🌱" if "good first issue" in i.labels else "")
        print(
            f"| {r} | #{i.number}{gfi} | {i.title} | {i.track or '?'} | {i.size or '?'} | {x.released} "
            f"| {x.ratio:.0f} | {i.milestone or '-'} |"
        )
    top = ranked[0].issue
    print(f"\nNext: #{top.number} {top.title}\nhttps://github.com/{REPO_OWNER}/{REPO_NAME}/issues/{top.number}")
    path = critical_path(issues)
    if path:
        by_number = {i.number: i for i in issues}
        steps = " → ".join(f"#{n}" for n in path)
        print(f"\nCritical path ({chain_points(path, by_number)} points): {steps}")
    print_warnings(notes)
    return 0


def print_warnings(notes: list[str]) -> None:
    if notes:
        print("\nWarnings:\n" + "\n".join(f"- {n}" for n in notes))


if __name__ == "__main__":
    sys.exit(main())
