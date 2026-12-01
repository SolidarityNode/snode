#!/usr/bin/env python3
"""Fail if docs/specs/source/ holds anything but README.md.

The paper texts and drafts stay outside the repository (AGENTS.md, "Documentation rules").
Run by ``make lint`` (``lint-repo``) and ``make docs-check``.
"""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "docs" / "specs" / "source"
ALLOWED = {"README.md"}


def main() -> int:
    """Return 1 and list the offending paths if anything besides README.md is present."""
    extra = sorted(
        str(path.relative_to(SOURCE.parent.parent.parent))
        for path in SOURCE.rglob("*")
        if path.is_file() and path.relative_to(SOURCE).as_posix() not in ALLOWED
    )
    if extra:
        print("docs/specs/source/ must hold only README.md: paper texts and drafts stay")
        print("outside the repository (AGENTS.md, Documentation rules). Remove:")
        for item in extra:
            print(f"  {item}")
        return 1
    print("docs/specs/source/ holds only README.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
