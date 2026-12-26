"""The explanation of the service gap in a run (#391; Spec 01 §4.4, R26; OQ-4, OQ-50).

The baseline run of demo package 1.0.0 stores the counts per core unit and area and the
statements about each unit, writes the per-draw values of the causes next to the samples and
exports the tables. The tables of an earlier run, which learned a network, still open.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import Any

from sqlalchemy import text

from solidaritynode_backend.services.samples import read_samples
from tests.conftest import import_version


def _paper1(as_admin: Any, as_analyst: Any, worker: Any) -> dict[str, Any]:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    runs = as_analyst.get("/runs", params={"baseline": True}).json()
    run: dict[str, Any] = next(r for r in runs if r["model_id"] == "paper1-service-gap")
    return run


def _export(client: Any, run_id: str) -> dict[str, list[dict[str, str]]]:
    """The tables of **Export CSV**, by name without the extension."""
    response = client.get(f"/runs/{run_id}/export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return {
            name.removesuffix(".csv"): list(
                csv.DictReader(io.StringIO(archive.read(name).decode()))
            )
            for name in archive.namelist()
            if name.endswith(".csv")
        }


def test_a4_high_gap_is_explained_by_counts(as_admin: Any, as_analyst: Any, worker: Any) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    cell = ("A4", "ALL", "S-SD")

    def rows(table: str) -> list[dict[str, Any]]:
        stored = as_analyst.get(f"/runs/{run['id']}/tables/{table}").json()
        return [r for r in stored if (r["unit_id"], r["group_id"], r["service_id"]) == cell]

    (low,) = (
        r
        for r in rows("gap_explanations")
        if (r["gap_state"], r["cause"], r["cause_state"]) == ("High", "access_no_car", "low")
    )
    # A4 has no facility of its own: low in all its draws, and often in the area's High draws.
    assert (low["unit"], low["unit_all"]) == (1.0, 1.0)
    assert 0.5 < low["area"] < 0.8
    statements = {r["cause"]: r for r in rows("gap_statements")}
    assert [c for c, r in statements.items() if r["standing_difficulty"]] == [
        "access_no_car",
        "access_car",
        "capacity_in_reach",
    ]
    assert [c for c, r in statements.items() if r["depends_on"]] == ["demand"]
    diagnostics = as_analyst.get(f"/runs/{run['id']}").json()["diagnostics"]
    assert diagnostics["explanation"]["statement_limits"]["version"] == "2026-12-26"
    assert diagnostics["explanation"]["gap_thresholds"] == [0.1, 0.3]
    assert "bbn" not in diagnostics


def test_the_export_has_the_explanations_and_no_network(
    as_admin: Any, as_analyst: Any, worker: Any
) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    tables = _export(as_analyst, run["id"])
    assert {"unit", "unit_all", "area", "area_all"} <= set(tables["gap_explanations"][0])
    assert {"standing_difficulty", "separation", "depends_on"} <= set(tables["gap_statements"][0])
    assert not [name for name in tables if "bbn" in name]


def test_the_what_if_guide_is_served_and_exported(
    as_admin: Any, as_analyst: Any, worker: Any
) -> None:
    """#322, OQ-61: per cause and state, the three gap states with the cause set and as it is."""
    run = _paper1(as_admin, as_analyst, worker)
    rows = as_analyst.get(f"/runs/{run['id']}/tables/gap_what_if").json()

    def answer(service: str, cause: str, state: str) -> dict[str, dict[str, Any]]:
        key = ("ALL", service, cause, state)
        names = ("group_id", "service_id", "cause", "cause_state")
        return {r["gap_state"]: r for r in rows if tuple(r[n] for n in names) == key}

    high = answer("S-SD", "capacity_in_reach", "high")
    assert set(high) == {"Low", "Medium", "High"}
    assert abs(sum(r["probability_set"] for r in high.values()) - 1) < 1e-9
    assert high["High"]["probability_set"] < high["High"]["probability_as_is"]
    assert (high["High"]["not_accurate"], high["High"]["cannot_be_set"]) == (False, None)
    # Home care: the staff travel, so access with a car has a reason instead of a probability.
    staff = answer("S-HC", "access_car", "high")["High"]
    assert (staff["probability_set"], staff["cannot_be_set"]) == (None, "staff_travel")

    exported = _export(as_analyst, run["id"])["gap_what_if"]
    assert len(exported) == len(rows)
    assert exported[0].keys() == rows[0].keys()
    assert {r["probability_set"] for r in exported if r["cannot_be_set"]} == {""}


def test_an_earlier_run_still_opens_and_exports_its_tables(
    as_admin: Any, as_analyst: Any, worker: Any, engine: Any
) -> None:
    """A run of ``paper1-service-gap`` 0.12.0 as it was stored: network tables, no explanations."""
    run = _paper1(as_admin, as_analyst, worker)
    cpts = [{"group_id": "ALL", "service_id": "S-SD", "node": "demand", "probability": 0.25}]
    old = {"unit_id": "A4", "cause": "demand", "unit": 0.5, "network": 0.4, "most_likely": True}
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM run_tables WHERE run_id = :r "
                "AND table_name IN ('gap_explanations', 'gap_statements', 'gap_what_if')"
            ),
            {"r": run["id"]},
        )
        for name, rows in (("bbn_cpts", cpts), ("bbn_explanations", [old])):
            conn.execute(
                text("INSERT INTO run_tables (run_id, table_name, rows) VALUES (:r, :n, :rows)"),
                {"r": run["id"], "n": name, "rows": json.dumps(rows)},
            )
        conn.execute(
            text("UPDATE runs SET model_version = '0.12.0' WHERE id = :r"), {"r": run["id"]}
        )
    assert as_analyst.get(f"/runs/{run['id']}").json()["model_version"] == "0.12.0"
    assert as_analyst.get(f"/runs/{run['id']}/tables/bbn_cpts").json() == cpts
    assert as_analyst.get(f"/runs/{run['id']}/tables/bbn_explanations").json() == [old]
    assert as_analyst.get(f"/runs/{run['id']}/tables/gap_explanations").json() == []
    tables = _export(as_analyst, run["id"])
    assert tables["bbn_cpts"][0]["probability"] == "0.25"
    assert tables["bbn_explanations"][0]["network"] == "0.4"


def test_the_causes_are_stored_per_draw(
    as_admin: Any, as_analyst: Any, worker: Any, engine: Any
) -> None:
    """R26: the per-draw values of the causes and the gap state are next to the samples."""
    run = _paper1(as_admin, as_analyst, worker)
    with engine.connect() as conn:
        path = conn.scalar(text("SELECT samples_path FROM runs WHERE id = :id"), {"id": run["id"]})
    frame = read_samples(path, run["samples_sha256"], run["id"]).to_pandas()
    stored = set(frame.indicator.astype(str))
    assert {
        "cause_access_no_car",
        "cause_access_car",
        "cause_capacity_in_reach",
        "gap_state",
    } <= stored
    states = frame[frame.indicator == "gap_state"]["value"].dropna()
    assert set(states.unique()) == {0.0, 1.0, 2.0}
    # The explanation can be counted again from the stored draws.
    high = frame[(frame.indicator == "gap_state") & (frame["value"] == 2)]
    rows = as_analyst.get(f"/runs/{run['id']}/tables/gap_statements").json()
    for r in rows:
        if r["cause"] == "demand":
            cell = high[
                (high.unit_id == r["unit_id"])
                & (high.group_id == r["group_id"])
                & (high.service_id == r["service_id"])
            ]
            assert len(cell) == r["high_draws"]
    assert rows[0]["draws"] == run["config"]["n_samples"]
