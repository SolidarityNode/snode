#!/usr/bin/env python3
"""A decided open question needs a line in paper-revisions.md (AGENTS.md, invariant 10).

Compares the Summary table of docs/specs/open-questions.md (the single source of each question's
status) between two commits. If an open question's status becomes one that contains "decided"
(decided, partly decided, …), or a question is added already decided, docs/specs/paper-revisions.md must
change in the same range, unless a commit message in the range has the trailer

    Paper-revisions: none (<why the decision changes no paper>)

Usage:
    python3 scripts/check_paper_revisions.py BASE HEAD   # CI, on pull requests
    python3 scripts/check_paper_revisions.py --self-test # offline check (make lint)
"""

from __future__ import annotations

import re
import subprocess
import sys

OQS = "docs/specs/open-questions.md"
REVISIONS = "docs/specs/paper-revisions.md"
ROW = re.compile(r"^\| (OQ-\d+) \|[^|]*\| ([^|]+) \|$", re.M)
TRAILER = re.compile(r"^Paper-revisions:\s*none\b", re.M | re.I)


def statuses(text: str) -> dict[str, str]:
    """Status of each open question, from the Summary table (date dropped)."""
    return {oq: re.sub(r"\s*\(.*$", "", status).strip().lower() for oq, status in ROW.findall(text)}


def newly_decided(before: str, after: str) -> list[str]:
    old, new = statuses(before), statuses(after)
    return sorted(
        (oq for oq, s in new.items() if "decided" in s and old.get(oq) != s),
        key=lambda oq: int(oq[3:]),
    )


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def show(rev: str, path: str) -> str:
    done = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def self_test() -> None:
    before = "| OQ | Topic | Status |\n| --- | --- | --- |\n| OQ-3 | weight | open |\n| OQ-5 | modes | partly decided (2026-11-30) |\n"
    after = (
        "| OQ | Topic | Status |\n| --- | --- | --- |\n| OQ-3 | weight | decided (2026-12-01) |\n"
        "| OQ-5 | modes | decided (2026-12-01) |\n| OQ-50 | BBN | open |\n| OQ-51 | new | decided (2026-12-02) |\n"
    )
    assert statuses(before) == {"OQ-3": "open", "OQ-5": "partly decided"}, statuses(before)
    assert newly_decided(before, after) == ["OQ-3", "OQ-5", "OQ-51"], newly_decided(before, after)
    assert newly_decided(after, after) == []
    assert TRAILER.search("feat: x\n\nPaper-revisions: none (terminology only)\n")
    print("check_paper_revisions self-test passed")


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    base, head = sys.argv[1], sys.argv[2]
    decided = newly_decided(show(base, OQS), show(head, OQS))
    if not decided:
        print("No open question newly decided.")
        return 0
    changed = git("diff", "--name-only", f"{base}...{head}").split()
    if REVISIONS in changed:
        print(f"Newly decided {', '.join(decided)}; {REVISIONS} changed too.")
        return 0
    if TRAILER.search(git("log", "--format=%B", f"{base}..{head}")):
        print(f"Newly decided {', '.join(decided)}; a commit says no paper changes (Paper-revisions: none).")
        return 0
    print(
        f"{', '.join(decided)} decided, but {REVISIONS} did not change. Add one line per decision "
        "(paper section, what changes in the method, why, OQ-n), or, if no paper changes, add the "
        "commit trailer 'Paper-revisions: none (<why>)' (AGENTS.md, invariant 10).",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
