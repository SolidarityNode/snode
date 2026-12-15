"""The parameter set layer of a data package (ADR 0021 schema, #61)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from solidaritynode_backend.services.parameter_set import (
    ParameterSetError,
    check_parameter_set,
)

DEMO = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "packages" / "demo-1.0.0"
SOURCE = "SolidarityNode synthetic demo dataset"


def _read(name: str) -> list[dict[str, str]]:
    with (DEMO / "parameters" / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _check(values: list[dict[str, str]], services: list[dict[str, str]] | None = None) -> None:
    check_parameter_set(
        values,
        _read("services.csv") if services is None else services,
        groups={"G-OLD", "G-MOB", "G-LOW"},
        package_services={"S-HC", "S-SD"},
        areas={"M-A", "M-B", "A1"},
        facilities={"F1", "F2", "F3"},
        sources={SOURCE},
    )


def _edit(code: str, match: dict[str, str], **changes: str) -> list[dict[str, str]]:
    rows = _read("values.csv")
    for row in rows:
        if row["parameter"] == code and all(row[k] == v for k, v in match.items()):
            row.update(changes)
            return rows
    raise AssertionError(f"no {code} row {match}")


def test_demo_parameter_set_is_accepted_and_all_placeholders() -> None:
    values = _read("values.csv")
    summary = check_parameter_set(
        values,
        _read("services.csv"),
        groups={"G-OLD", "G-MOB", "G-LOW"},
        package_services={"S-HC", "S-SD"},
        areas={"M-A", "M-B"},
        facilities={"F1", "F2", "F3"},
        sources={SOURCE},
    )
    assert summary.values == len(values) == 48
    assert summary.services == 2
    assert summary.placeholders == summary.values
    assert summary.per_parameter["demand_rate"] == 8


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (_edit("t0", {"mode": "car"}, parameter="speed"), "unknown parameter 'speed'"),
        (_edit("t0", {"mode": "car"}, mode=""), "t0 needs mode"),
        (_edit("t0_staff", {"mode": "car"}, mode=""), "t0_staff needs mode"),
        (_edit("t0_staff", {"mode": "car"}, group_id="G-OLD"), "t0_staff takes no group_id"),
        (_edit("demand_rate", {"group_id": "G-OLD"}, group_id="G-X"), "unknown group_id 'G-X'"),
        (_edit("t0", {"mode": "car"}, family="normal"), "unknown family 'normal'"),
        (
            _edit("demand_rate", {"group_id": "ALL", "service_id": "S-HC"}, family="lognormal"),
            "family lognormal is not allowed for demand_rate",
        ),
        (_edit("t0", {"mode": "car"}, high=""), "family pert needs high"),
        (_edit("t0", {"mode": "car"}, value="3"), "leave value empty"),
        (_edit("t0", {"mode": "car"}, low="50"), "low <= most_likely <= high"),
        (
            _edit("demand_rate", {"group_id": "ALL", "service_id": "S-HC"}, alpha="0"),
            "alpha and beta must be > 0",
        ),
        (_edit("productivity", {"component": "opening_hours"}, gsd="1"), "gsd > 1"),
        (_edit("availability", {"facility_id": ""}, high="1.2"), r"is a share, values in \[0, 1\]"),
        (_edit("t0", {"mode": "car"}, unit="hours"), "unit of t0 is 'minutes'"),
        (_edit("t0", {"mode": "car"}, source=""), "source is required"),
        (_edit("t0", {"mode": "car"}, source="Somewhere"), "not a name in the manifest's sources"),
        (_edit("t0", {"mode": "car"}, source_level="expert"), "leave it empty"),
        (_edit("t0", {"mode": "car"}, mode="walk"), "a row with the same key"),
    ],
)
def test_broken_rows_are_refused(rows: list[dict[str, str]], message: str) -> None:
    with pytest.raises(ParameterSetError, match=message):
        _check(rows)


def test_service_configuration_rules() -> None:
    values = _read("values.csv")
    services = _read("services.csv")
    with pytest.raises(ParameterSetError, match="no row for S-SD"):
        _check(values, services[:1])
    with pytest.raises(ParameterSetError, match="configured twice"):
        _check(values, [*services, services[0]])
    for length in ("", "0", "-5", "1441", "an hour"):
        no_visit = [services[0], {**services[1], "visit_length_min": length}]
        with pytest.raises(ParameterSetError, match="visit_length_min must be"):
            _check(values, no_visit)
    residents_with_staff_t0 = [{**services[0], "who_travels": "residents"}, services[1]]
    with pytest.raises(ParameterSetError, match="t0_staff rows only for staff-travel services"):
        _check(values, residents_with_staff_t0)
    places = [services[0], {**services[1], "uses_places": "true"}]
    with pytest.raises(ParameterSetError, match="uses places, but no productivity row"):
        _check(values, places)
    none = [
        services[0],
        {**services[1], "uses_staff_hours": "false", "uses_opening_hours": "false"},
    ]
    with pytest.raises(ParameterSetError, match="at least one capacity component"):
        _check(values, none)
    no_staff_t0 = [r for r in values if r["parameter"] != "t0_staff"]
    with pytest.raises(ParameterSetError, match="needs a t0_staff row for S-HC and mode walk, car"):
        _check(no_staff_t0, services)
    no_staff_walk = [r for r in values if (r["parameter"], r["mode"]) != ("t0_staff", "walk")]
    with pytest.raises(ParameterSetError, match="for S-HC and mode walk "):
        _check(no_staff_walk, services)


def test_all_is_never_a_package_group() -> None:
    with pytest.raises(ParameterSetError, match="ALL is reserved"):
        check_parameter_set(
            [],
            [],
            groups={"ALL"},
            package_services=set(),
            areas=set(),
            facilities=set(),
            sources=set(),
        )


def test_marking_a_row_as_an_experts_changes_the_hash_only_for_that_row() -> None:
    """OQ-45: an expert's range is widened at the draw, so its mark is part of the hash."""
    from solidaritynode_backend.services.parameter_set import parameter_set_sha256

    services = _read("services.csv")
    base = parameter_set_sha256(_read("values.csv"), services)
    relabelled = _edit("productivity", {"service_id": "S-HC"}, source_level="regulatory")
    assert parameter_set_sha256(relabelled, services) != base
    # The source text and a non-expert level stay out of the hash (ADR 0021).
    source_only = _edit("availability", {"facility_id": "F2"}, source="another source")
    assert parameter_set_sha256(source_only, services) == base


def test_the_new_rows_of_oq45_are_checked() -> None:
    _check(_read("values.csv"))  # the demo has expert_widening and width_expert
    with pytest.raises(ParameterSetError, match="not allowed for expert_widening"):
        _check(_edit("expert_widening", {}, family="pert", low="2", most_likely="2.4", high="3"))
