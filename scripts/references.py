#!/usr/bin/env python3
"""Bibliography of the method decisions: docs/references.bib -> docs/specs/references.md (AGENTS.md).

Decisions (open questions, ADRs, specs) cite a source as a link to `references.md#<key>`
(`../specs/references.md#<key>` from an ADR). This script:

- writes the page `docs/specs/references.md`: every source with authors, year, title, journal or
  publisher, DOI, status (proposed: not yet read by the maintainer; verified: read) and, for each
  decision that cites it, what the source supports and where (its `claims` field);
- `--check` (make lint): the page is current, every cited key exists, every source is cited, each
  citing decision has exactly one claim and each claim a citing decision, and a verified source
  has a location (page or section) for every claim;
- `--paper N`: the sources behind the decisions of paper N (those named in the "Paper N" section of
  docs/specs/paper-revisions.md), `--bib` to print them as BibTeX for the paper's draft;
- `--check-doi` (make refs-doi; needs the network): each DOI exists at Crossref with the same year
  and first author;
- `--self-test`: offline check of the parser and the formatting.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "docs" / "references.bib"
PAGE = ROOT / "docs" / "specs" / "references.md"
DOCS = ROOT / "docs"
REVISIONS = ROOT / "docs" / "specs" / "paper-revisions.md"
LINK = re.compile(r"references\.md#([a-z0-9_-]+)\)")
UNKNOWN = "?"  # location of a claim nobody has found in the source yet
OQ_HEAD = re.compile(r"^\*\*(OQ-\d+)\b")


@dataclass
class Entry:
    key: str
    kind: str
    fields: dict[str, str]
    cited_in: list[str] = field(default_factory=list)

    @property
    def claims(self) -> list[tuple[str, str, str]]:
        """(decision, what the source supports, where in the source) from the `claims` field.

        Syntax: ``claims = {OQ-3: what it supports @ pp. 12-14 ;; ADR 0005: … @ ?}``.
        """
        out = []
        for item in filter(None, (c.strip() for c in self.fields.get("claims", "").split(";;"))):
            where, _, rest = item.partition(":")
            text, _, location = rest.rpartition(" @ ")
            out.append((where.strip(), clean(text.strip() or rest.strip()), clean(location.strip()) if text else UNKNOWN))
        return out


def parse_bib(text: str) -> dict[str, Entry]:
    """Parse BibTeX entries with brace-delimited fields (the only form this file uses)."""
    entries: dict[str, Entry] = {}
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("%"))
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        kind, key, i = m.group(1).lower(), m.group(2), m.end()
        fields: dict[str, str] = {}
        while True:
            f = re.compile(r"\s*(\w+)\s*=\s*\{").match(text, i)
            if not f:
                break
            depth, j = 1, f.end()
            while depth:
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                j += 1
            fields[f.group(1).lower()] = " ".join(text[f.end() : j - 1].split())
            i = j
            comma = re.compile(r"\s*,").match(text, i)
            if not comma:
                break
            i = comma.end()
        if key in entries:
            raise ValueError(f"duplicate key {key} in {BIB.name}")
        entries[key] = Entry(key, kind, fields)
    return entries


def clean(value: str) -> str:
    """Drop BibTeX braces and escapes for display."""
    return value.replace("\\&", "&").replace("{", "").replace("}", "").replace("--", "–")


def authors(entry: Entry) -> list[tuple[str, str]]:
    """(family, given) per author."""
    out = []
    for name in clean(entry.fields.get("author", "")).split(" and "):
        family, _, given = name.partition(",")
        out.append((family.strip(), given.strip()))
    return out


def short(entry: Entry) -> str:
    """Author–year label: "Luo & Wang (2003)", "O'Hagan et al. (2006)"."""
    names = [f for f, _ in authors(entry)]
    who = names[0] if len(names) == 1 else " & ".join(names) if len(names) == 2 else f"{names[0]} et al."
    return f"{who} ({entry.fields.get('year', 'n.d.')})"


def reference(entry: Entry) -> str:
    """Full reference in one line, Markdown."""
    f = {k: clean(v) for k, v in entry.fields.items()}
    names = ", ".join(f"{fam}, {''.join(p[0] + '.' for p in given.replace('-', ' ').split() if p)}" for fam, given in authors(entry))
    title = f.get("title", "")
    parts = [f"{names} ({f.get('year', 'n.d.')}). {title}{'' if title.endswith(('.', '?', '!')) else '.'}"]
    if "journal" in f:
        vol = f.get("volume", "") + (f"({f['number']})" if "number" in f else "")
        parts.append(f"*{f['journal']}*" + (f", {vol}" if vol else "") + (f", {f['pages']}" if "pages" in f else "") + ".")
    elif "publisher" in f:
        parts.append(f"{f['publisher']}.")
    elif "institution" in f:
        parts.append(f"{f['institution']}" + (f", report {f['number']}" if "number" in f else "") + ".")
    if "doi" in f:
        parts.append(f"<https://doi.org/{f['doi']}>")
    elif "url" in f:
        parts.append(f"<{f['url']}>")
    return " ".join(parts)


def find_citations(entries: dict[str, Entry]) -> list[str]:
    """Fill `cited_in` from the links in docs/; return errors for unknown keys."""
    errors = []
    for path in sorted(DOCS.rglob("*.md")):
        if path == PAGE:
            continue
        rel = path.relative_to(ROOT).as_posix()
        where = f"ADR {path.name[:4]}" if path.parent.name == "adr" and path.name[:4].isdigit() else rel
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            head = OQ_HEAD.match(line)
            if head and path.name == "open-questions.md":
                where = head.group(1)
            for key in LINK.findall(line):
                if key not in entries:
                    errors.append(f"{rel}:{n}: unknown reference key {key!r} (add it to docs/references.bib)")
                elif where not in entries[key].cited_in:
                    entries[key].cited_in.append(where)
    return errors


def render(entries: dict[str, Entry]) -> str:
    lines = [
        "# References",
        "",
        "<!-- Generated by `make refs` from docs/references.bib; do not edit by hand. -->",
        "",
        "Sources behind the method decisions ([open questions](open-questions.md) and [ADRs](../adr/README.md)), "
        "with the decisions that cite them. **Proposed**: details checked, not yet read by the maintainer; "
        "**verified**: read by the maintainer. Only bibliographic details are kept here; the rule is in "
        "`AGENTS.md` (\"Documentation rules\").",
        "",
    ]
    order = sorted(entries.values(), key=lambda e: (authors(e)[0][0].lower(), e.fields.get("year", ""), e.key))
    for e in order:
        status = e.fields.get("status", "proposed")
        lines += [
            f"### {short(e)} {{ #{e.key} }}",
            "",
            reference(e),
            "",
            f"Status: **{status}**" + (f" · DOI checked {e.fields['doichecked']}" if "doichecked" in e.fields else "")
            + f" · Key: `{e.key}`",
            "",
        ]
        for where, text, location in sorted(e.claims, key=lambda c: order_key(c[0])):
            found = f"*{location}*" if location != UNKNOWN else "*not yet located: find it when reading*"
            lines.append(f"- **{where}**: {text}. Where: {found}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def order_key(where: str) -> tuple[bool, int, str]:
    """OQs first, by number; then ADRs and pages."""
    return (not where.startswith("OQ"), int(where[3:]) if where.startswith("OQ-") else 0, where)


def claim_errors(entries: dict[str, Entry]) -> list[str]:
    """Each citing decision has one claim, each claim a citing decision; verified needs locations."""
    errors = []
    for e in entries.values():
        claimed = [c[0] for c in e.claims]
        for where in sorted(set(e.cited_in) - set(claimed), key=order_key):
            errors.append(f"docs/references.bib: {e.key} is cited by {where} but has no claim for it (add '{where}: what it supports @ ?')")
        for where in sorted(set(claimed) - set(e.cited_in), key=order_key):
            errors.append(f"docs/references.bib: {e.key} has a claim for {where}, which does not cite it")
        for where in {w for w in claimed if claimed.count(w) > 1}:
            errors.append(f"docs/references.bib: {e.key} has more than one claim for {where}")
        if e.fields.get("status") == "verified":
            for where, _, location in e.claims:
                if location == UNKNOWN:
                    errors.append(f"docs/references.bib: {e.key} is verified but its claim for {where} has no location (page or section)")
    return errors


def paper_keys(entries: dict[str, Entry], paper: int) -> list[Entry]:
    """Sources cited by the decisions named in the "Paper N" section of paper-revisions.md."""
    text = REVISIONS.read_text(encoding="utf-8")
    m = re.search(rf"^## Paper {paper}\b.*?(?=^## |\Z)", text, re.S | re.M)
    if not m:
        sys.exit(f"no section 'Paper {paper}' in {REVISIONS.relative_to(ROOT)}")
    decisions = set(re.findall(r"OQ-\d+", m.group(0)))
    return [e for e in entries.values() if decisions & set(e.cited_in)]


def to_bibtex(e: Entry) -> str:
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in e.fields.items())
    return f"@{e.kind}{{{e.key},\n{body}\n}}\n"


def check_doi(entries: dict[str, Entry]) -> int:
    bad = 0
    for e in entries.values():
        doi = e.fields.get("doi")
        if not doi:
            print(f"{e.key}: no DOI (check by hand)")
            continue
        req = urllib.request.Request(f"https://api.crossref.org/works/{doi}", headers={"User-Agent": "solidaritynode-refs"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                msg = json.load(r)["message"]
        except Exception as exc:  # noqa: BLE001 - report every failure the same way
            print(f"{e.key}: DOI {doi} not found ({exc})")
            bad += 1
            continue
        year = str(msg.get("issued", {}).get("date-parts", [[None]])[0][0])
        first = (msg.get("author") or [{}])[0].get("family", "")
        ok = year == e.fields.get("year") and first.lower() == authors(e)[0][0].lower()
        print(f"{e.key}: {'ok' if ok else 'MISMATCH'} (Crossref: {first} {year}, {msg.get('title', [''])[0][:70]})")
        bad += not ok
    return 1 if bad else 0


def self_test() -> None:
    sample = """% comment
@article{luo2003,
  author = {Luo, Wei and Wang, Fahui},
  title  = {Measures in a {GIS} Environment},
  journal = {Environment and Planning B},
  year = {2003}, volume = {30}, number = {6}, pages = {865--884},
  doi = {10.1068/b29120}, status = {proposed},
  claims = {OQ-3: the plain-cut-off 2SFCA @ pp. 867-869 ;; OQ-42: capacity as physicians @ ?}
}
@book{ohagan2006,
  author = {O'Hagan, Anthony and Buck, Caitlin E. and Rakow, Tim},
  title = {Uncertain Judgements}, publisher = {Wiley}, year = {2006}
}"""
    e = parse_bib(sample)
    assert set(e) == {"luo2003", "ohagan2006"}, e
    assert short(e["luo2003"]) == "Luo & Wang (2003)"
    assert short(e["ohagan2006"]) == "O'Hagan et al. (2006)"
    assert reference(e["luo2003"]) == (
        "Luo, W., Wang, F. (2003). Measures in a GIS Environment. *Environment and Planning B*, 30(6), "
        "865–884. <https://doi.org/10.1068/b29120>"
    ), reference(e["luo2003"])
    assert reference(e["ohagan2006"]).endswith("Uncertain Judgements. Wiley.")
    q = Entry("q", "article", {"author": "Lucas, Karen", "title": "Where are we now?", "year": "2012"})
    assert reference(q) == "Lucas, K. (2012). Where are we now?", reference(q)
    assert LINK.findall("see [Luo & Wang](references.md#luo2003) and [x](../specs/references.md#dai2010)") == ["luo2003", "dai2010"]
    c = e["luo2003"]
    assert c.claims == [("OQ-3", "the plain-cut-off 2SFCA", "pp. 867-869"), ("OQ-42", "capacity as physicians", "?")], c.claims
    c.cited_in = ["OQ-3", "OQ-7"]
    assert claim_errors({"luo2003": c}) == [
        "docs/references.bib: luo2003 is cited by OQ-7 but has no claim for it (add 'OQ-7: what it supports @ ?')",
        "docs/references.bib: luo2003 has a claim for OQ-42, which does not cite it",
    ], claim_errors({"luo2003": c})
    c.cited_in = ["OQ-3", "OQ-42"]
    c.fields["status"] = "verified"
    assert claim_errors({"luo2003": c}) == [
        "docs/references.bib: luo2003 is verified but its claim for OQ-42 has no location (page or section)"
    ], claim_errors({"luo2003": c})
    print("references self-test passed")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fail if the page is stale or a key is unknown or unused")
    p.add_argument("--paper", type=int, help="list the sources behind the decisions of paper N")
    p.add_argument("--bib", action="store_true", help="with --paper: print BibTeX")
    p.add_argument("--check-doi", action="store_true", help="check each DOI at Crossref (network)")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    entries = parse_bib(BIB.read_text(encoding="utf-8"))
    errors = find_citations(entries)
    if a.check_doi:
        return check_doi(entries)
    if a.paper:
        for e in paper_keys(entries, a.paper):
            if a.bib:
                print(to_bibtex(e))
                continue
            print(f"{short(e)} [{e.fields.get('status', 'proposed')}]\n  {reference(e)}")
            for where, text, location in sorted(e.claims, key=lambda c: order_key(c[0])):
                print(f"  - {where}: {text} (where: {location if location != UNKNOWN else 'not yet located'})")
        return 0
    errors += [f"docs/references.bib: {k} is cited nowhere (remove it, or cite it from a decision)" for k, e in entries.items() if not e.cited_in]
    errors += claim_errors(entries)
    page = render(entries)
    if a.check:
        if PAGE.read_text(encoding="utf-8") != page if PAGE.exists() else True:
            errors.append("docs/specs/references.md is stale: run `make refs`")
        for err in errors:
            print(err, file=sys.stderr)
        if not errors:
            print(f"references checked ({len(entries)} sources)")
        return 1 if errors else 0
    for err in errors:
        print(err, file=sys.stderr)
    PAGE.write_text(page, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)} ({len(entries)} sources)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
