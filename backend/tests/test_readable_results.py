"""Readable run results: differences, direction, unit type and the summary of changes (#162)."""

from __future__ import annotations

from typing import Any

import pytest

from solidaritynode_backend.services.packages import PackageError, read_package
from tests.conftest import CLOSE_E02, PACKAGES, import_version, travel_times_run

WALK = "travel_time_walk_min"


def _run(as_admin: Any, as_analyst: Any, worker: Any) -> dict[str, Any]:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run: dict[str, Any] = travel_times_run(as_analyst, {"scenario_id": sid, "seed": 1})
    worker.run_until_idle()
    return dict(as_analyst.get(f"/runs/{run['id']}").json())


def test_rows_carry_the_difference_and_the_run_its_unit_type(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    run = _run(as_admin, as_analyst, worker)
    assert run["unit_type"] == "postal_code"
    walk = next(i for i in run["indicators"] if i["id"] == WALK)
    assert walk["better"] == "lower"
    noise = next(i for i in run["indicators"] if i["id"] == "diagnostic_noise")
    assert noise["better"] is None
    rows = as_analyst.get(
        f"/runs/{run['id']}/results",
        params={"group": "G-OLD", "service": "S-HC", "indicator": WALK},
    ).json()
    a3 = next(r for r in rows if r["unit_id"] == "A3")
    assert a3["difference"] == pytest.approx(a3["median"] - a3["baseline"])
    assert a3["difference"] > 0


def test_summary_lists_the_units_that_change(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    run = _run(as_admin, as_analyst, worker)
    summary = as_analyst.get(
        f"/runs/{run['id']}/summary",
        params={"group": "G-OLD", "service": "S-HC", "indicator": WALK},
    ).json()
    assert summary["units"] == 6
    assert [c["unit_id"] for c in summary["changed"]] == ["A3"]
    a3 = summary["changed"][0]
    assert a3["difference"] == pytest.approx(a3["after"] - a3["before"])
    assert a3["unit_name"] == "Unit A3 (fictional)"
    assert summary["unchanged"] == 5
    assert summary["without_baseline"] == 0


def test_unknown_spatial_unit_type_is_refused(tmp_path: Any) -> None:
    import json
    import shutil

    pkg = tmp_path / "pkg"
    shutil.copytree(PACKAGES / "demo-1.0.0", pkg)
    manifest = json.loads((pkg / "manifest.json").read_text())
    manifest["spatial_unit_type"] = "district"
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackageError, match="spatial_unit_type 'district' is not one of"):
        read_package(pkg)
