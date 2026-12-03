# 0022. News pages on the documentation site

- Status: Accepted (2026-12-03, with #133)
- Date: 2026-12-03
- Deciders: maintainer
- Related: ADR 0018 (documentation site), ADR 0019 (Greek pages); #132

## Context

`CHANGELOG.md` records every change for developers. Municipalities, researchers and contributors also need short, plain news of what changed and what they can now do, in Greek and English. The site is bilingual through `mkdocs-static-i18n` with the suffix layout (`page.md`, `page.el.md`), built with `--strict`.

## Options

1. **Material for MkDocs blog plugin** (MIT, already installed with `mkdocs-material` 9.8.2): dated posts, archive and category pages. Tried on 2026-12-03 with the suffix layout: the year archive pages it generates are not handled by the i18n plugin (warnings, so `--strict` fails), the posts are excluded from the build, and a Greek post gets a different URL from its English twin, which breaks the language switcher. Making it work would mean depending on the internals of two plugins.
2. **Plain pages with a generated index**: each post is an ordinary page `docs/news/YYYY-MM-DD-short-name.md` with its Greek twin `.el.md`; the News page lists them newest first through a generated block of `scripts/docs_indexes.py`, like the ADR index. No new dependency; works with the i18n plugin, the Greek stamps and the strict build as they are. No archive or category pages (not needed at this size), no RSS.

## Decision

Option 2: news posts are plain bilingual pages under `docs/news/`, listed by a generated index; a pull request labelled `news` adds its post in both languages, checked in CI.

## Consequences

- A post has front matter `date` (equal to its file name's date) and a one-sentence `summary`, and a `# Title`; `make lint` checks this and that every post has its Greek twin (`scripts/docs_indexes.py --check`). The Greek post is stamped like any Greek page (`make docs-stamp`).
- The `rules` workflow fails when a pull request labelled `news` adds no post, or only one language (`scripts/check_news.py`).
- Posts are short and plain: what changed and what the reader can now do, with links; no detailed results, no conclusions, and no critique of the papers' texts (AGENTS.md).
- Revisit if the number of posts calls for archives, categories or a feed, or if the blog plugin and the i18n plugin start working together.
