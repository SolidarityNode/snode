"""Warning when a T0 exceeds the package's buffer time limit (Spec 01 R2; OQ-28 decision 1; #74)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import text

from solidaritynode_backend.services.parameter_set import (
    BufferLimitWarning,
    buffer_limit_warning,
    buffer_t0_upper,
)
from tests.conftest import import_version

LIMIT_45 = {"buffer": {"rule": "travel_time", "time_limit_min": 45}}


def _t0(mode: str, high: float, parameter: str = "t0", family: str = "pert") -> dict[str, Any]:
    return {"parameter": parameter, "mode": mode, "family": family, "low": 5, "high": high}


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([_t0("car", 45), _t0("walk", 40)], None),  # the demo: at the limit, no warning
        ([_t0("car", 50)], BufferLimitWarning(45, 50)),
        ([_t0("walk", 60, "t0_staff")], BufferLimitWarning(45, 60)),
        ([_t0("public_transport", 120)], None),  # a round trip by timetable, not compared
        (
            [{"parameter": "t0", "mode": "car", "family": "fixed", "value": 46}],
            BufferLimitWarning(45, 46),
        ),
        (
            [{"parameter": "t0", "mode": "car", "family": "lognormal", "median": 20, "gsd": 1.2}],
            BufferLimitWarning(45, None),
        ),
        ([{"parameter": "demand_rate", "family": "beta", "alpha": 3, "beta": 197}], None),
    ],
)
def test_warning_rule(rows: list[dict[str, Any]], expected: BufferLimitWarning | None) -> None:
    assert buffer_limit_warning(LIMIT_45, rows) == expected


def test_packages_without_a_limit_never_warn() -> None:
    manifest = {"buffer": {"rule": "whole_neighbouring_municipalities"}}
    assert buffer_limit_warning(manifest, [_t0("car", 500)]) is None
    assert buffer_limit_warning({}, [_t0("car", 500)]) is None


def test_the_run_page_shows_the_warning(as_admin, as_analyst, worker, db) -> None:  # type: ignore[no-untyped-def]
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    run = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    assert run["buffer_warning"] is None  # demo: limit 45, largest walking or car T0 45
    # The same package built with a 40-minute limit: the car T0 (up to 45) exceeds it.
    manifest = db.execute(text("SELECT manifest FROM data_versions")).scalar_one()
    manifest["buffer"]["time_limit_min"] = 40
    db.execute(text("UPDATE data_versions SET manifest = :m"), {"m": json.dumps(manifest)})
    db.commit()
    run = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    assert run["buffer_warning"] == {
        "code": "buffer_limit_exceeded",
        "limit_min": 40,
        "t0_max_min": 45,
    }
    diagnostic = next(
        r for r in as_analyst.get("/runs", params={"baseline": True}).json() if r["diagnostic"]
    )
    assert as_analyst.get(f"/runs/{diagnostic['id']}").json()["buffer_warning"] is None


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        # The largest over every group and service, residents and staff, walking and car.
        ([_t0("car", 45), {**_t0("car", 35), "group_id": "G-OLD"}, _t0("walk", 40)], (45, None)),
        ([_t0("car", 45), _t0("walk", 60)], (60, None)),
        ([_t0("car", 40, family="triangular"), _t0("car", 50, "t0_staff")], (50, None)),
        ([_t0("car", 45), _t0("walk", 55, "t0_staff")], (55, None)),
        ([_t0("car", 45), _t0("public_transport", 120)], (45, None)),
        ([{"parameter": "t0", "mode": "car", "family": "fixed", "value": 30}], (30, None)),
        (
            [
                _t0("car", 40),
                {"parameter": "t0", "mode": "car", "family": "lognormal", "median": 20, "gsd": 1.2},
            ],
            (40, "no_upper_bound"),
        ),
        (
            [_t0("car", 45), {**_t0("walk", 0, "t0_staff"), "family": "lognormal"}],
            (45, "no_upper_bound"),
        ),
        ([_t0("car", 0, family="lognormal")], (None, "no_upper_bound")),
        ([_t0("walk", 40)], (40, None)),
        ([_t0("public_transport", 120)], (None, "no_t0")),
        ([{"parameter": "t0", "mode": "car", "family": "fixed", "value": 0}], (None, "no_t0")),
    ],
)
def test_the_limit_a_parameter_set_gives(
    rows: list[dict[str, Any]], expected: tuple[float | None, str | None]
) -> None:
    """Spec 01 R2, OQ-28 decision 1: the largest upper walking or car T0 (#307)."""
    assert buffer_t0_upper(rows) == expected
