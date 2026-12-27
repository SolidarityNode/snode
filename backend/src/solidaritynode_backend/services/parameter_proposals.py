"""Parameter overrides proposed to the hub, as both roles show them (ADR 0014 A10; #122).

A **proposal** is one changed row of an override set: ``kind`` (``values`` or ``services``),
``row`` (the columns of its file, ADR 0021) and ``based_on`` (the package row it replaces,
``None`` when it adds a key). The installation shows the proposals it sent and the hub those it
reviews with the same words, so both describe a row here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from solidaritynode_core.uncertainty import EXPERT_WIDENING, describe_row

from solidaritynode_backend.services.parameter_set import PARAMETERS

__all__ = ["describe", "names", "parameter_info", "range_of", "show_proposal", "widening_of"]


def widening_of(values: Iterable[Mapping[str, str]]) -> float:
    """The set's factor for expert ranges (OQ-45 point 4): 1 when it has no row."""
    for r in values:
        if r["parameter"] == EXPERT_WIDENING and r.get("family") == "fixed":
            return float(r["value"])
    return 1.0


def describe(
    row: Mapping[str, str], widening: float = 1.0
) -> tuple[float | None, float | None, float | None]:
    """Median and 90 % interval of a values row as it is drawn; three ``None`` if it cannot be."""
    try:
        return describe_row(row, widening=widening)
    except (ValueError, KeyError):
        return None, None, None


def range_of(kind: str, row: Mapping[str, str] | None, widening: float) -> dict[str, Any] | None:
    """``median``, ``low`` and ``high`` of a values row (``None``: no row, or a service row)."""
    if row is None or kind != "values":
        return None
    median, low, high = describe(row, widening)
    if median is None or low is None or high is None:
        return None
    return {"median": median, "low": low, "high": high}


def parameter_info() -> list[dict[str, Any]]:
    """What the schema allows for each parameter code (ADR 0021), for forms and units."""
    return [
        {
            "code": code,
            "required": list(spec.required),
            "optional": list(spec.optional),
            "families": sorted(spec.families),
            "share": spec.share,
            "unit": spec.unit,
        }
        for code, spec in PARAMETERS.items()
    ]


def show_proposal(
    row_no: int,
    proposal: Mapping[str, Any],
    widening: tuple[float, float],
    hub_row: Mapping[str, str] | None = None,
    *,
    conflict: bool = False,
    resolution: str | None = None,
) -> dict[str, Any]:
    """One proposal with the package's value next to it, both with their intervals (R30).

    Args:
        row_no: Its place in the submission, from 1.
        proposal: ``kind``, ``row``, ``based_on`` and the ``source`` of a service row.
        widening: The factor for expert ranges of the set in force and of the set with the
            proposals (they differ when the factor itself is proposed).
        hub_row: The hub's row with the same key now (the hub's review only).
        conflict: Whether the hub changed the row since the municipality's package (A8).
        resolution: How the hub resolved the conflict: ``municipality`` or ``hub``.
    """
    kind = str(proposal["kind"])
    return {
        "row_no": row_no,
        "kind": kind,
        "row": proposal["row"],
        "source": proposal.get("source", ""),
        "range": range_of(kind, proposal["row"], widening[1]),
        "package_row": proposal["based_on"],
        "package_range": range_of(kind, proposal["based_on"], widening[0]),
        "hub_row": hub_row if conflict else None,
        "hub_range": range_of(kind, hub_row, widening[0]) if conflict else None,
        "conflict": conflict,
        "resolution": resolution,
    }


def names(rows: Sequence[Mapping[str, Any]], column: str) -> list[dict[str, str]]:
    """``[{column, name}]`` of a catalogue table (groups or services)."""
    return [{column: str(r.get(column) or ""), "name": str(r.get("name") or "")} for r in rows]
