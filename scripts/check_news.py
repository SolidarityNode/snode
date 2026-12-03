#!/usr/bin/env python3
"""A pull request labelled `news` adds its post, in English and Greek (AGENTS.md, "Documentation rules").

The post is `docs/news/YYYY-MM-DD-short-name.md` with its Greek twin `....el.md`, added in the same
pull request; `make lint` checks their front matter and the News index (scripts/docs_indexes.py).

Usage:
    LABELS="news,documentation" python3 scripts/check_news.py BASE HEAD   # CI, on pull requests
    python3 scripts/check_news.py --self-test                           # offline (make lint)
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

POST = re.compile(r"^docs/news/(\d{4}-\d{2}-\d{2}-[a-z0-9-]+)(\.el)?\.md$")


def posts(changed: list[str]) -> tuple[set[str], set[str]]:
    """Return the English and the Greek post names among the added or changed files."""
    english, greek = set(), set()
    for path in changed:
        m = POST.match(path)
        if m:
            (greek if m.group(2) else english).add(m.group(1))
    return english, greek


def problems(labels: list[str], changed: list[str]) -> list[str]:
    if "news" not in labels:
        return []
    english, greek = posts(changed)
    if not english and not greek:
        return ["label 'news': add a post docs/news/YYYY-MM-DD-short-name.md and its Greek version .el.md"]
    return [f"docs/news/{name}.md: add the Greek version {name}.el.md" for name in sorted(english - greek)] + [
        f"docs/news/{name}.el.md: add the English version {name}.md" for name in sorted(greek - english)
    ]


def self_test() -> None:
    both = ["docs/news/2026-12-03-x.md", "docs/news/2026-12-03-x.el.md", "core/a.py"]
    assert problems(["news"], both) == []
    assert problems(["documentation"], ["core/a.py"]) == []
    assert problems(["news"], ["core/a.py"])[0].startswith("label 'news'")
    assert problems(["news"], both[:1]) == ["docs/news/2026-12-03-x.md: add the Greek version 2026-12-03-x.el.md"]
    assert problems(["news"], ["docs/news/index.md"])[0].startswith("label 'news'")
    print("check_news self-test passed")


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    labels = [x.strip() for x in os.environ.get("LABELS", "").split(",") if x.strip()]
    changed = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=AM", f"{sys.argv[1]}...{sys.argv[2]}"],
        check=True, capture_output=True, text=True,
    ).stdout.split()
    found = problems(labels, changed)
    for p in found:
        print(p, file=sys.stderr)
    if not found:
        print("news: nothing to check" if "news" not in labels else "news: post present in both languages")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
