#!/usr/bin/env python3
"""How far each milestone is: points done and left, statuses, critical path, decisions waiting.

Uses the same data and points as `make next-issue` (scripts/next_issue.py: Kintsugi Size,
S = 1, M = 3, L = 8; no Size counts as M; epics excluded). For each open milestone, or the one given:

- points and issues done (closed) and left (open), and the share done;
- open issues per Kintsugi Status;
- the critical path among the milestone's open issues (longest chain of waiting work, in points);
- the open `research-question` issues that other open issues wait on, with what they hold up.

Usage:
    python3 scripts/progress.py [--milestone "v0.3 Paper 1 Accessibility"]   # make progress
    python3 scripts/progress.py --summary    # one line: share done per milestone (make progress SUMMARY=1)
    python3 scripts/progress.py --page       # write docs/progress.md and .el.md (make progress-page)
    python3 scripts/progress.py --self-test                                   # offline (make lint)

Needs the GitHub CLI (`gh auth login`); reads only, changes nothing.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path
from collections import Counter
from dataclasses import dataclass, field

from next_issue import (
    PROJECT_NUMBER,
    REPO_NAME,
    REPO_OWNER,
    Issue,
    chain,
    chain_points,
    fetch,
    points,
    waiting,
)

CLOSED_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    milestones(states: OPEN, first: 30) { nodes {
      title
      issues(states: CLOSED, first: 100) {
        pageInfo { hasNextPage }
        nodes {
          number labels(first: 30) { nodes { name } }
          projectItems(first: 5) { nodes {
            project { number }
            size: fieldValueByName(name: "Size") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
          } }
        }
      }
    } }
  }
}
"""
def _n(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


STATUS_ORDER = ["Ready", "Blocked", "Needs decision", "In progress", "In review", "Done", ""]


@dataclass
class Milestone:
    title: str
    open: list[Issue] = field(default_factory=list)
    closed: list[Issue] = field(default_factory=list)
    truncated: bool = False


def fetch_closed() -> dict[str, tuple[list[Issue], bool]]:
    """Closed issues of each open milestone (number, labels, Size)."""
    args = ["gh", "api", "graphql", "-f", f"query={CLOSED_QUERY}", "-F", f"owner={REPO_OWNER}", "-F", f"name={REPO_NAME}"]
    data = json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)
    out = {}
    for m in data["data"]["repository"]["milestones"]["nodes"]:
        issues = []
        for n in m["issues"]["nodes"]:
            item = next((p for p in n["projectItems"]["nodes"] if p["project"]["number"] == PROJECT_NUMBER), {})
            issues.append(
                Issue(
                    number=n["number"],
                    title="",
                    milestone=m["title"],
                    labels={lab["name"] for lab in n["labels"]["nodes"]},
                    size=(item.get("size") or {}).get("name", ""),
                )
            )
        out[m["title"]] = (issues, m["issues"]["pageInfo"]["hasNextPage"])
    return out


def milestones(open_issues: list[Issue], closed: dict[str, tuple[list[Issue], bool]]) -> list[Milestone]:
    titles = sorted({i.milestone for i in open_issues if i.milestone} | set(closed))
    result = []
    for t in titles:
        done, truncated = closed.get(t, ([], False))
        result.append(Milestone(t, [i for i in open_issues if i.milestone == t], done, truncated))
    return result


def report(m: Milestone, by_number: dict[int, Issue]) -> list[str]:
    """Markdown lines for one milestone."""
    work_open = [i for i in m.open if "epic" not in i.labels]
    work_done = [i for i in m.closed if "epic" not in i.labels]
    left, done = sum(points(i) for i in work_open), sum(points(i) for i in work_done)
    share = 100 * done / (done + left) if done + left else 0
    lines = [
        f"## {m.title}",
        "",
        f"Done: {_n(len(work_done), 'issue')}, {_n(done, 'point')} · Left: {_n(len(work_open), 'issue')}, {_n(left, 'point')} · "
        f"{share:.0f} % of points done" + (" (closed issues truncated at 100)" if m.truncated else ""),
        "",
    ]
    statuses = Counter(i.status for i in work_open)
    if statuses:
        parts = [f"{s or 'no status'} {statuses[s]}" for s in STATUS_ORDER if statuses.get(s)]
        lines += ["Open by status: " + " · ".join(parts), ""]
    inside = {i.number: i for i in work_open}
    memo: dict[int, list[int]] = {}
    starts = [i for i in work_open if not (i.blocked_by & inside.keys())]
    paths = [chain(i, inside, memo) for i in sorted(starts, key=lambda i: i.number)]
    path = max(paths, key=lambda c: chain_points(c, inside), default=[])
    if len(path) > 1:
        lines += [f"Critical path ({chain_points(path, inside)} points): " + " → ".join(f"#{n}" for n in path), ""]
    decisions = []
    for i in work_open:
        if "research-question" not in i.labels:
            continue
        held = waiting(i, by_number)
        if held:
            decisions.append((sum(points(by_number[n]) for n in held), i, held))
    if decisions:
        lines.append("Decisions holding up work:")
        for pts, i, held in sorted(decisions, key=lambda d: (-d[0], d[1].number)):
            lines.append(f"- #{i.number} {i.title}: {_n(len(held), 'issue')}, {_n(pts, 'point')} wait on it")
        lines.append("")
    return lines


def summary(ms: list[Milestone]) -> str:
    """One line: the share of points done in each milestone, Hot 0.1 first."""
    parts = []
    for m in sorted(ms, key=lambda m: (m.title != "Hot 0.1", m.title)):
        left = sum(points(i) for i in m.open if "epic" not in i.labels)
        done = sum(points(i) for i in m.closed if "epic" not in i.labels)
        if done + left:
            parts.append(f"{m.title}: {100 * done / (done + left):.0f} %")
    return "Progress: " + " · ".join(parts) if parts else "Progress: no open milestone"


ROOT = Path(__file__).resolve().parent.parent
BOARD = "https://github.com/orgs/SolidarityNode/projects/6"
MONTHS_EL = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου", "Ιουλίου",
             "Αυγούστου", "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"]
TEXT = {
    "en": {
        "title": "# Progress",
        "intro": ("What the project is working on, milestone by milestone: the share of the planned work done and the "
                  "next issues. Titles and counts only; the details are on the [project board]({board}) and in the "
                  "[roadmap](roadmap.md). Updated on **{date}**; regenerated at every release."),
        "done": "**{share} %** of the planned work done ({closed} of {total} issues).",
        "next": "Next:",
        "none": "Nothing open can start now: the remaining issues wait on others.",
        "hot": "Priority work (Hot 0.1)",
    },
    "el": {
        "title": "# Πρόοδος { #progress }",
        "intro": ("Σε τι δουλεύει το έργο, ανά ορόσημο (milestone): πόση από τη δουλειά που έχει σχεδιαστεί έγινε, "
                  "και ποια είναι τα επόμενα θέματα. Μόνο τίτλοι και αριθμοί, στα αγγλικά όπως στο GitHub· οι "
                  "λεπτομέρειες είναι στον [πίνακα του έργου]({board}) και στον [οδικό χάρτη](roadmap.md). "
                  "Ενημέρωση: **{date}**· ξαναφτιάχνεται σε κάθε έκδοση."),
        "done": "**{share} %** της δουλειάς που έχει σχεδιαστεί έγινε ({closed} από {total} θέματα).",
        "next": "Επόμενα:",
        "none": "Τίποτα ανοιχτό δεν μπορεί να ξεκινήσει τώρα: τα υπόλοιπα περιμένουν άλλα.",
        "hot": "Εργασίες προτεραιότητας (Hot 0.1)",
    },
}


def page(ms: list[Milestone], startable: list[Issue], lang: str, today: datetime.date) -> str:
    """The public progress page in ``lang``: share done and next issues per open milestone."""
    t = TEXT[lang]
    date = f"{today.day} {MONTHS_EL[today.month - 1]} {today.year}" if lang == "el" else today.strftime("%d %B %Y").lstrip("0")
    lines = [t["title"], "", "<!-- Generated by `make progress-page` (scripts/progress.py); do not edit by hand. -->", "",
             t["intro"].format(board=BOARD, date=date), ""]
    for m in sorted(ms, key=lambda m: (m.title != "Hot 0.1", m.title)):
        work_open = [i for i in m.open if "epic" not in i.labels]
        work_done = [i for i in m.closed if "epic" not in i.labels]
        left, done = sum(points(i) for i in work_open), sum(points(i) for i in work_done)
        if not work_open:
            continue
        share = round(100 * done / (done + left)) if done + left else 0
        total = len(work_open) + len(work_done)
        lines += [f"## {t['hot'] if m.title == 'Hot 0.1' else m.title}", "",
                  t["done"].format(share=share, closed=len(work_done), total=total), ""]
        nxt = [i for i in startable if i.milestone == m.title][:3]
        if nxt:
            lines.append(t["next"])
            lines += [f"- [#{i.number}](https://github.com/{REPO_OWNER}/{REPO_NAME}/issues/{i.number}) {i.title}" for i in nxt]
        else:
            lines.append(t["none"])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_pages(ms: list[Milestone], startable: list[Issue], today: datetime.date) -> None:
    """Write docs/progress.md and its stamped Greek twin."""
    from docs_i18n import FIELD, sha256

    english, greek = ROOT / "docs" / "progress.md", ROOT / "docs" / "progress.el.md"
    english.write_text(page(ms, startable, "en", today), encoding="utf-8")
    greek.write_text(f"---\n{FIELD}: {sha256(english)}\n---\n\n" + page(ms, startable, "el", today), encoding="utf-8")
    print(f"wrote {english.relative_to(ROOT)} and {greek.relative_to(ROOT)}")


def self_test() -> None:
    d = Issue(1, "OQ-7", size="M", labels={"research-question"}, milestone="v", blocking={2}, status="Needs decision")
    a = Issue(2, "gap states", size="L", milestone="v", blocked_by={1}, blocking={3}, status="Blocked")
    b = Issue(3, "screen", size="S", milestone="v", blocked_by={2}, status="Blocked")
    c = Issue(4, "leaf", size="S", milestone="v", status="Ready")
    e = Issue(5, "epic", size="L", milestone="v", labels={"epic"})
    closed = {"v": ([Issue(9, "", size="M", milestone="v"), Issue(10, "", size="S", milestone="v")], False)}
    ms = milestones([d, a, b, c, e], closed)
    assert [m.title for m in ms] == ["v"]
    lines = report(ms[0], {i.number: i for i in [d, a, b, c, e]})
    text = "\n".join(lines)
    assert "Done: 2 issues, 4 points · Left: 4 issues, 13 points · 24 % of points done" in text, text
    assert "Open by status: Ready 1 · Blocked 2 · Needs decision 1" in text, text
    assert "Critical path (12 points): #1 → #2 → #3" in text, text
    assert "- #1 OQ-7: 2 issues, 9 points wait on it" in text, text
    assert _n(1, "issue") == "1 issue" and _n(0, "point") == "0 points"
    hot = Milestone("Hot 0.1", [Issue(7, "", size="S")], [Issue(8, "", size="S")])
    day = datetime.date(2026, 12, 3)
    en = page([ms[0], hot], [Issue(7, "make progress", size="S", milestone="Hot 0.1"), c], "en", day)
    el = page([ms[0], hot], [Issue(7, "make progress", size="S", milestone="Hot 0.1"), c], "el", day)
    assert "Updated on **3 December 2026**" in en and "## Priority work (Hot 0.1)" in en, en
    assert en.index("Priority work") < en.index("## v"), en
    assert "**24 %** of the planned work done (2 of 6 issues)." in en, en
    assert "- [#4](https://github.com/SolidarityNode/snode/issues/4) leaf" in en, en
    assert "Ενημέρωση: **3 Δεκεμβρίου 2026**" in el and "**50 %** της δουλειάς" in el, el
    assert summary([ms[0], hot]) == "Progress: Hot 0.1: 50 % · v: 24 %", summary([ms[0], hot])
    print("progress self-test passed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--milestone", default="", help="exact milestone title (default: every open milestone)")
    p.add_argument("--summary", action="store_true", help="one line: share done per milestone")
    p.add_argument("--page", action="store_true", help="write docs/progress.md and docs/progress.el.md")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    open_issues = fetch()
    by_number = {i.number: i for i in open_issues}
    all_ms = milestones(open_issues, fetch_closed())
    if a.summary:
        print(summary(all_ms))
        return 0
    if a.page:
        from next_issue import rank

        write_pages(all_ms, [r.issue for r in rank(open_issues)], datetime.date.today())
        return 0
    for m in sorted(all_ms, key=lambda m: (m.title != "Hot 0.1", m.title)):
        if a.milestone and m.title != a.milestone:
            continue
        print("\n".join(report(m, by_number)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
