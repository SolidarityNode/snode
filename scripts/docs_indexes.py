#!/usr/bin/env python3
"""Generate the documentation indexes from their single sources, or check they are current.

Usage:
    python3 scripts/docs_indexes.py           # rewrite the generated blocks
    python3 scripts/docs_indexes.py --check   # exit 1 if a block is out of date (CI, `make lint`)

Generated blocks sit between ``<!-- BEGIN GENERATED: <name> ... -->`` and
``<!-- END GENERATED: <name> -->`` markers; everything outside them is written by hand.

| Block | Written into | Source |
| --- | --- | --- |
| ``adr-index`` | ``docs/adr/README.md`` | the header lines of every ``docs/adr/NNNN-*.md`` |
| ``specs-index`` | ``docs/specs/README.md`` | the title and ``Status:`` line of each spec file |
| ``oq-counts`` | ``README.md``, ``docs/index.md``, ``docs/specs/README.md`` | the summary table of ``docs/specs/open-questions.md`` |
| ``oq-counts-el`` | ``docs/index.el.md`` (Greek home page) | the same table, in Greek |
| ``platform-version`` | ``README.md`` (under the logo) | ``VERSION`` |
| ``news-index`` | ``docs/news/index.md`` | the posts ``docs/news/YYYY-MM-DD-*.md`` (date, title, summary) |
| ``news-index-el`` | ``docs/news/index.el.md`` | the Greek posts ``docs/news/YYYY-MM-DD-*.el.md`` |

``--check`` also checks the news posts (AGENTS.md "Documentation rules"): each English post has a
Greek twin, a ``date`` equal to its file name's date, a ``summary`` and a ``# Title``.

``--check`` also keeps the public method texts neutral (AGENTS.md "Documentation rules"): the specs
and the news posts state the method and its reasons, never judgements on the papers' texts, so
phrases such as "inconsistent", "contradicts", "original formula" or "must be rewritten" fail;
comparisons with a paper's text belong in the maintainer's private notes.

``--check`` also keeps the summary table of ``docs/specs/open-questions.md`` true to its text: every
question has a row, and each row's status group (decided, partly decided, proposed, open) is the
group of the question's own **Status:** line (the first bold one, else the first plain one). The
open-question counts come from the table, so a stale row would publish wrong counts.

``--check`` also enforces the diagram rule (AGENTS.md "Documentation rules"): no diagram files
(``.svg``, ``.drawio``, ``.puml``, ...) and no non-Mermaid diagram code blocks in the docs.
The logo in ``docs/assets/brand/`` is not a diagram and is exempt; ``--check`` also fails when its
copy in ``frontend/public/brand/`` (the frontend image builds from ``frontend/`` only) differs.

Standard library only.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADR_DIR = ROOT / "docs" / "adr"
SPECS_DIR = ROOT / "docs" / "specs"
OPEN_QUESTIONS = SPECS_DIR / "open-questions.md"
VERSION_FILE = ROOT / "VERSION"
BRAND_DIR = ROOT / "docs" / "assets" / "brand"  # logo files, not diagrams
FRONTEND_BRAND_DIR = ROOT / "frontend" / "public" / "brand"  # copy: the image builds from frontend/
NEWS_DIR = ROOT / "docs" / "news"
_POST = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-[a-z0-9-]+$")
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_EL = ["Ιαν", "Φεβ", "Μαρ", "Απρ", "Μαΐ", "Ιουν", "Ιουλ", "Αυγ", "Σεπ", "Οκτ", "Νοε", "Δεκ"]

_BLOCK = re.compile(
    r"(?P<indent>[ \t]*)(?P<begin><!-- BEGIN GENERATED: (?P<name>[a-z-]+)[^>]*-->\n)"
    r"(?P<body>.*?)(?P<end>[ \t]*<!-- END GENERATED: (?P=name) -->)",
    re.DOTALL,
)


def _field(text: str, name: str) -> str:
    match = re.search(rf"^- {name}:\s*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def adr_index() -> str:
    """Return the ADR table: number, title, status, date and the OQ-n each ADR relates to."""
    rows = [
        "| ADR | Title | Status | Date | Related open questions |",
        "| --- | --- | --- | --- | --- |",
    ]
    for path in sorted(ADR_DIR.glob("[0-9][0-9][0-9][0-9]-*.md")):
        text = path.read_text(encoding="utf-8")
        heading = re.search(r"^# (\d{4})\.\s*(.+)$", text, re.MULTILINE)
        if not heading:
            raise SystemExit(f"{path.relative_to(ROOT)}: first heading must be '# NNNN. Title'")
        number, title = heading.groups()
        status = _field(text, "Status") or "(missing)"
        date = _field(text, "Date").split(" ")[0] or "(missing)"
        related = _field(text, "Related")
        oqs = sorted(set(re.findall(r"OQ-\d+", related)), key=lambda q: int(q[3:]))
        rows.append(f"| [{number}]({path.name}) | {title} | {status} | {date} | {', '.join(oqs)} |")
    return "\n".join(rows) + "\n"


def specs_index() -> str:
    """Return the table of specification files with their title and stated status."""
    rows = ["| File | Title | State |", "| --- | --- | --- |"]
    paths = [p for p in sorted(SPECS_DIR.glob("*.md")) if p.name != "README.md"]
    paths.append(SPECS_DIR / "source" / "README.md")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        title = re.search(r"^# (.+)$", text, re.MULTILINE)
        head = "\n".join(text.splitlines()[:8])  # a file's own status is stated at the top
        status = re.search(r"\*\*Status:\s*([^*]+?)\.?\*\*", head) or re.search(
            r"^>\s*Status:\s*(.+?)\.?$", head, re.MULTILINE
        )
        state = status.group(1).strip() if status else "living document"
        if path == OPEN_QUESTIONS:
            state = oq_counts().strip()
        rel = path.relative_to(SPECS_DIR).as_posix()
        rows.append(f"| [`{rel}`]({rel}) | {title.group(1) if title else rel} | {state} |")
    return "\n".join(rows) + "\n"


def _status_group(status: str) -> str:
    """The group of a status text: decided, proposed, open or partly decided."""
    status = status.strip().lower()
    for group in ("decided", "proposed", "open"):
        if status.startswith(group):
            return group
    return "partly decided"  # "partly decided", "approach decided, values open"


def oq_status_counts() -> Counter[str]:
    """Count the open questions by status group, from the summary table (the single source)."""
    text = OPEN_QUESTIONS.read_text(encoding="utf-8")
    counts: Counter[str] = Counter(
        _status_group(status)
        for status in re.findall(r"^\| OQ-\d+ \|[^|]*\| ([^|]+) \|$", text, re.MULTILINE)
    )
    if not counts:
        raise SystemExit("open-questions.md: no summary table rows found")
    return counts


def oq_summary_problems() -> list[str]:
    """Rows of the summary table that disagree with the questions' own status, or are missing."""
    text = OPEN_QUESTIONS.read_text(encoding="utf-8")
    table = {
        m.group(1): m.group(2)
        for m in re.finditer(r"^\| (OQ-\d+) \|[^|]*\| ([^|]+) \|$", text, re.MULTILINE)
    }
    starts = [(m.group(1), m.start()) for m in re.finditer(r"^\*\*(OQ-\d+) \(", text, re.MULTILINE)]
    problems = []
    for i, (oq, start) in enumerate(starts):
        section = text[start : starts[i + 1][1] if i + 1 < len(starts) else len(text)]
        own = re.search(r"\*\*Status:\s*([^*]+?)\.?\*\*", section) or re.search(
            r"Status:\s*([^.*]+)\.", section
        )
        if oq not in table:
            problems.append(f"open-questions.md: {oq} has no row in the summary table")
        elif own and _status_group(table[oq]) != _status_group(own.group(1)):
            problems.append(
                f"open-questions.md: {oq} is '{table[oq].strip()}' in the summary table but "
                f"'{own.group(1).strip()}' in its text"
            )
    return problems


def oq_counts() -> str:
    """Return one sentence with the open-question counts."""
    c = oq_status_counts()
    total = sum(c.values())
    return (
        f"{total} questions: **{c['decided']} decided**, {c['partly decided']} partly decided, "
        f"{c['proposed']} proposed, **{c['open']} open**.\n"
    )


def _el(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def oq_counts_el() -> str:
    """Return the open-question counts in Greek (terms: docs/i18n/glossary.md)."""
    c = oq_status_counts()
    total = sum(c.values())
    return (
        f"{_el(total, 'ζήτημα', 'ζητήματα')}: "
        f"**{_el(c['decided'], 'αποφασισμένο', 'αποφασισμένα')}**, "
        f"{_el(c['partly decided'], 'εν μέρει αποφασισμένο', 'εν μέρει αποφασισμένα')}, "
        f"{_el(c['proposed'], 'προτεινόμενο', 'προτεινόμενα')}, "
        f"**{_el(c['open'], 'ανοιχτό', 'ανοιχτά')}**.\n"
    )


def platform_version() -> str:
    """Return the product name and the platform version from VERSION (HTML: it sits in a <p>)."""
    version = VERSION_FILE.read_text(encoding="utf-8").strip()
    return f"<strong>SN Kintsugi</strong> · version {version}\n"


def _front_matter(text: str) -> dict[str, str]:
    """Return the ``key: value`` lines of a page's YAML front matter (flat values only)."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        return {}
    pairs = (line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
    return {key.strip(): value.strip().strip('"') for key, value in pairs}


def news_posts(lang: str = "en") -> list[tuple[str, str, str, str]]:
    """Return (date, title, summary, file name) of the news posts in ``lang``, newest first."""
    posts = []
    for path in NEWS_DIR.glob("*.md"):
        stem = path.name.removesuffix(".md")
        greek = stem.endswith(".el")
        stem = stem.removesuffix(".el")
        if not _POST.match(stem) or greek != (lang == "el"):
            continue
        text = path.read_text(encoding="utf-8")
        meta = _front_matter(text)
        title = re.search(r"^# (.+)$", text, re.MULTILINE)
        posts.append((meta.get("date", ""), title.group(1).strip() if title else stem, meta.get("summary", ""), stem + ".md"))
    return sorted(posts, key=lambda p: (p[0], p[3]), reverse=True)


def _news_index(lang: str) -> str:
    months = MONTHS_EL if lang == "el" else MONTHS_EN
    lines = []
    for date, title, summary, name in news_posts(lang):
        year, month, day = date.split("-")
        lines.append(f"- **{int(day)} {months[int(month) - 1]} {year}** · [{title}]({name}): {summary}")
    return "\n".join(lines) + "\n" if lines else ("_Δεν υπάρχουν νέα ακόμη._\n" if lang == "el" else "_No news yet._\n")


def news_index() -> str:
    """Return the list of English news posts, newest first."""
    return _news_index("en")


def news_index_el() -> str:
    """Return the list of Greek news posts, newest first."""
    return _news_index("el")


def news_problems() -> list[str]:
    """Return news posts without a Greek twin, a matching date, a summary or a title."""
    problems = []
    for path in sorted(NEWS_DIR.glob("*.md")):
        stem = path.name.removesuffix(".md").removesuffix(".el")
        if path.name in ("index.md", "index.el.md"):
            continue
        rel = path.relative_to(ROOT)
        match = _POST.match(stem)
        if not match:
            problems.append(f"{rel}: news posts are named YYYY-MM-DD-short-name.md")
            continue
        text = path.read_text(encoding="utf-8")
        meta = _front_matter(text)
        if meta.get("date") != "-".join(match.groups()):
            problems.append(f"{rel}: front matter 'date' must be {'-'.join(match.groups())}, as in the file name")
        if not meta.get("summary"):
            problems.append(f"{rel}: front matter needs a one-sentence 'summary'")
        if not re.search(r"^# .+$", text, re.MULTILINE):
            problems.append(f"{rel}: needs a '# Title'")
        if not path.name.endswith(".el.md") and not (NEWS_DIR / f"{stem}.el.md").is_file():
            problems.append(f"{rel}: needs its Greek version {stem}.el.md")
        if path.name.endswith(".el.md") and not (NEWS_DIR / f"{stem}.md").is_file():
            problems.append(f"{rel}: needs its English version {stem}.md")
    return problems


GENERATORS: dict[str, Callable[[], str]] = {
    "adr-index": adr_index,
    "specs-index": specs_index,
    "oq-counts": oq_counts,
    "oq-counts-el": oq_counts_el,
    "platform-version": platform_version,
    "news-index": news_index,
    "news-index-el": news_index_el,
}
TARGETS = [
    ROOT / "README.md",
    ROOT / "docs" / "index.md",
    ROOT / "docs" / "index.el.md",
    ADR_DIR / "README.md",
    SPECS_DIR / "README.md",
    NEWS_DIR / "index.md",
    NEWS_DIR / "index.el.md",
]


def render(text: str) -> str:
    """Return ``text`` with every generated block replaced by its current content."""

    def replace(match: re.Match[str]) -> str:
        name = match.group("name")
        if name not in GENERATORS:
            raise SystemExit(f"unknown generated block {name!r}")
        indent = match.group("indent")
        body = "".join(
            indent + line if line.strip() else line for line in GENERATORS[name]().splitlines(True)
        )
        return indent + match.group("begin") + body + indent + match.group("end").lstrip()

    return _BLOCK.sub(replace, text)


DIAGRAM_FILES = (".svg", ".drawio", ".dio", ".puml", ".plantuml", ".mmd", ".excalidraw", ".vsdx")
_OTHER_DIAGRAM_FENCE = re.compile(
    r"^\s*(```|~~~)\s*(plantuml|puml|dot|graphviz|ditaa|d2|svgbob)\b", re.M
)


_JUDGEMENT = re.compile(
    r"inconsisten|contradict|original formula|paper's formula|must be rewritten|not adopted", re.IGNORECASE
)


def neutral_problems() -> list[str]:
    """Return lines of the specs and news posts that judge the papers' texts instead of stating the method."""
    problems = []
    for path in [*sorted(SPECS_DIR.glob("*.md")), *sorted(NEWS_DIR.glob("*.md"))]:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = _JUDGEMENT.search(line)
            if match:
                problems.append(
                    f"{path.relative_to(ROOT)}:{n}: '{match.group(0)}': state the method and its reasons; "
                    "comparisons with a paper's text go to the maintainer's private notes"
                )
    return problems


def diagram_problems() -> list[str]:
    """Return violations of the Mermaid-only diagram rule in README.md and docs/."""
    problems = [
        f"{p.relative_to(ROOT)}: diagram file; write diagrams as Mermaid code blocks"
        for p in sorted((ROOT / "docs").rglob("*"))
        if p.suffix.lower() in DIAGRAM_FILES and BRAND_DIR not in p.parents
    ]
    for path in [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]:
        if _OTHER_DIAGRAM_FENCE.search(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(ROOT)}: non-Mermaid diagram block; use Mermaid")
    return problems


def brand_problems() -> list[str]:
    """Return logo files whose frontend copy differs from docs/assets/brand/."""
    return [
        f"{(FRONTEND_BRAND_DIR / p.name).relative_to(ROOT)}: differs from {p.relative_to(ROOT)}; "
        "copy it again"
        for p in sorted(BRAND_DIR.glob("*.svg"))
        if not (FRONTEND_BRAND_DIR / p.name).is_file()
        or (FRONTEND_BRAND_DIR / p.name).read_bytes() != p.read_bytes()
    ]


def main(argv: list[str]) -> int:
    """Rewrite or check every target file; return the exit code."""
    check = "--check" in argv
    stale = []
    for path in TARGETS:
        text = path.read_text(encoding="utf-8")
        new = render(text)
        if new != text:
            stale.append(path.relative_to(ROOT))
            if not check:
                path.write_text(new, encoding="utf-8")
    problems = (
        diagram_problems()
        + brand_problems()
        + news_problems()
        + neutral_problems()
        + oq_summary_problems()
        if check
        else []
    )
    for problem in problems:
        print(problem)
    if check and (stale or problems):
        for path in stale:
            print(f"out of date: {path}")
        if stale:
            print("Run `make docs-generate` and commit the result.")
        return 1
    print("generated indexes " + ("checked" if check else "written") + f" ({len(TARGETS)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
