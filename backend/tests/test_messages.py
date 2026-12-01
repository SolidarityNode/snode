"""Message catalogue: one English template per code, exported for translation (ADR 0007)."""

from __future__ import annotations

import ast
import string
from pathlib import Path

from solidaritynode_core.model.messages import CORE_MESSAGES

from solidaritynode_backend.messages import BACKEND_MESSAGES, all_messages, messages_json

ROOT = Path(__file__).resolve().parents[2]


def test_codes_are_unique_and_templates_parse() -> None:
    assert not set(CORE_MESSAGES) & set(BACKEND_MESSAGES)
    for code, template in all_messages().items():
        fields = [f for _, f, _, _ in string.Formatter().parse(template) if f is not None]
        assert all(f.isidentifier() for f in fields), code


def test_exported_catalogue_is_current() -> None:
    """Run ``make schemas`` after changing a template (the frontend translates by code)."""
    expected = messages_json()
    for path in ("docs/schemas/messages.json", "frontend/src/api/messages.json"):
        assert (ROOT / path).read_text() == expected, f"{path} is stale: run make schemas"


SRC = ROOT / "backend/src/solidaritynode_backend"


def _literal_texts(tree: ast.AST) -> list[tuple[int, str]]:
    """Return (line, text) of each ``HTTPException`` whose detail is a literal or f-string."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", None))
        if name != "HTTPException":
            continue
        details = [*node.args[1:2], *(k.value for k in node.keywords if k.arg == "detail")]
        found += [
            (node.lineno, ast.unparse(d))
            for d in details
            if isinstance(d, ast.Constant | ast.JoinedStr)
        ]
    return found


def test_texts_for_the_ui_come_from_the_catalogue() -> None:
    """Every ``HTTPException`` detail is rendered with ``msg`` (issue #13), never written inline.

    Package validation errors (``PackageError``) are English by design and pass ``str(exc)``.
    """
    inline = [
        f"{path.relative_to(SRC)}:{line}: {text}"
        for path in sorted(SRC.rglob("*.py"))
        for line, text in _literal_texts(ast.parse(path.read_text()))
    ]
    assert not inline, "use msg(code) from messages.py:\n" + "\n".join(inline)


def test_platform_names_and_labels_are_catalogue_texts() -> None:
    """Names and labels render from codes, with the wording of rows stored before (issue #13)."""
    from solidaritynode_core.validation.diagnostic import EMPTY_SCENARIO

    from solidaritynode_backend.messages import msg
    from solidaritynode_backend.services.packages import BASELINE_NAME

    assert BASELINE_NAME == EMPTY_SCENARIO.name == CORE_MESSAGES["scenario.baseline_name"]
    assert msg("scenario.copy_name", name="X") == "Copy of X"
    assert msg("compare.cross_versions", b="1.0.0", a="1.1.0") == (
        "Same scenario across data versions 1.0.0 → 1.1.0"
    )
    assert msg("compare.same_version", version="1.0.0") == "Same data version 1.0.0"
    assert msg("hub.coverage.changeset", id=3) == "changeset 3"
