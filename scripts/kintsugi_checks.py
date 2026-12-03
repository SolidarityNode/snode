#!/usr/bin/env python3
"""Daily checks of the issues against the rules on labels and Kintsugi fields (AGENTS.md).

Reported, never changed automatically (the maintainer fixes them):
- an issue not on the Kintsugi board;
- `track:x` label and Kintsugi Track disagree, or either is missing;
- `paper:N` label and Kintsugi Paper ("PN …") disagree;
- no Size (epics excluded);
- a paper issue outside a milestone of its paper ("… Paper N …").

Fixed automatically (unless --dry-run): an open issue whose closing pull request was merged into
`main` is closed, with a comment naming the pull request (GitHub sometimes leaves it open, as
with #65 after #124).

Usage:
    python3 scripts/kintsugi_checks.py [--dry-run]   # make sync-status [DRY_RUN=1]; daily workflow
    python3 scripts/kintsugi_checks.py --self-test   # offline (make lint)

Reading needs `gh` with Projects read access (GH_TOKEN). Closing uses GH_CLOSE_TOKEN if set
(the workflow's own token, which may write issues), else GH_TOKEN.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

from next_issue import REPO_NAME, REPO_OWNER, Issue, fetch

MERGED_QUERY = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    issues(states: OPEN, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { number closedByPullRequestsReferences(first: 10, includeClosedPrs: true) {
        nodes { number merged baseRefName } } }
    }
  }
}
"""


def problems(issues: list[Issue]) -> list[str]:
    """One line per issue that breaks a rule on labels and Kintsugi fields."""
    out = []
    for i in sorted(issues, key=lambda i: i.number):
        if not i.in_project:
            out.append(f"#{i.number} is not on the Kintsugi board")
            continue
        tracks = sorted(lab.split(":", 1)[1] for lab in i.labels if lab.startswith("track:"))
        if not tracks and not i.track:
            out.append(f"#{i.number} has no track (label track:… and field Track)")
        elif tracks != ([i.track] if i.track else []):
            out.append(f"#{i.number} track label {', '.join(tracks) or 'missing'} but Track field {i.track or 'missing'}")
        papers = sorted(lab.split(":", 1)[1] for lab in i.labels if lab.startswith("paper:"))
        field = re.match(r"P(\d)\b", i.paper)
        if papers != ([field.group(1)] if field else []):
            label = ", ".join(f"paper:{p}" for p in papers) or "no paper label"
            out.append(f"#{i.number} {label} but Paper field {i.paper or 'empty'}")
        if not i.size and "epic" not in i.labels:
            out.append(f"#{i.number} has no Size")
        for p in papers:
            if f"Paper {p}" not in i.milestone:
                out.append(f"#{i.number} is a Paper {p} issue in milestone {i.milestone or 'none'}; use a milestone of Paper {p}")
    return out


def merged_closers(data_pages: list[dict]) -> dict[int, int]:
    """{open issue: merged pull request into main that closes it}."""
    found = {}
    for page in data_pages:
        for n in page["nodes"]:
            prs = [p["number"] for p in n["closedByPullRequestsReferences"]["nodes"] if p["merged"] and p["baseRefName"] == "main"]
            if prs:
                found[n["number"]] = prs[0]
    return found


def fetch_merged() -> dict[int, int]:
    pages, after = [], None
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={MERGED_QUERY}", "-F", f"owner={REPO_OWNER}", "-F", f"name={REPO_NAME}"]
        if after:
            args += ["-F", f"after={after}"]
        page = json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)["data"]["repository"]["issues"]
        pages.append(page)
        if not page["pageInfo"]["hasNextPage"]:
            return merged_closers(pages)
        after = page["pageInfo"]["endCursor"]


def close(issue: int, pr: int) -> None:
    env = dict(os.environ)
    if env.get("GH_CLOSE_TOKEN"):
        env["GH_TOKEN"] = env["GH_CLOSE_TOKEN"]
    subprocess.run(
        ["gh", "issue", "close", str(issue), "--repo", f"{REPO_OWNER}/{REPO_NAME}", "--reason", "completed",
         "--comment", f"Closed by #{pr}, which was merged; GitHub had left this issue open."],
        check=True, capture_output=True, text=True, env=env,
    )


def self_test() -> None:
    ok = Issue(1, "ok", size="S", labels={"track:data", "paper:1"}, track="data", paper="P1 Accessibility", milestone="v0.3 Paper 1 Accessibility")
    plat = Issue(2, "platform", size="M", labels={"track:development"}, track="development", paper="Platform")
    bad = Issue(3, "bad", labels={"track:data", "paper:1"}, track="research", paper="P2 Hidden need", milestone="Hot 0.1")
    off = Issue(4, "off board", in_project=False)
    epic = Issue(5, "epic", labels={"epic", "track:research"}, track="research")
    assert problems([ok, plat, epic]) == [], problems([ok, plat, epic])
    assert problems([bad, off]) == [
        "#3 track label data but Track field research",
        "#3 paper:1 but Paper field P2 Hidden need",
        "#3 has no Size",
        "#3 is a Paper 1 issue in milestone Hot 0.1; use a milestone of Paper 1",
        "#4 is not on the Kintsugi board",
    ], problems([bad, off])
    pages = [{"nodes": [
        {"number": 65, "closedByPullRequestsReferences": {"nodes": [{"number": 124, "merged": True, "baseRefName": "main"}]}},
        {"number": 66, "closedByPullRequestsReferences": {"nodes": [{"number": 200, "merged": False, "baseRefName": "main"}]}},
        {"number": 67, "closedByPullRequestsReferences": {"nodes": [{"number": 201, "merged": True, "baseRefName": "other"}]}},
    ]}]
    assert merged_closers(pages) == {65: 124}, merged_closers(pages)
    print("kintsugi_checks self-test passed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true", help="report only; close nothing")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    found = problems(fetch())
    for line in found:
        print(f"check: {line}")
    for issue, pr in sorted(fetch_merged().items()):
        print(f"#{issue}: closing pull request #{pr} was merged: {'would close' if a.dry_run else 'closed'}")
        if not a.dry_run:
            close(issue, pr)
    if not found:
        print("Labels and Kintsugi fields agree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
