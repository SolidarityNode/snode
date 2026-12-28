"""The registered model ``paper1-service-gap`` 0.3.0 on demo package 1.0.0 (Spec 01 §8.2, §9).

Demo known answers: ``scripts/paper1_known_answers.py`` computes every core cell by hand (standard
library, independent of ``core``) at the central values of the parameter set; the model, run on
the same values written as ``fixed`` rows, must give the same table. Also: core units only (R1),
``ALL`` as its own lens (R8), joint draws and reproducibility (R23), a group without its own
row is not computed (ADR 0021), and the run refuses what the first slice does not do. The demand
coverage per mode, the facility coverage (R14; OQ-46) and the nearest facility (checked
against the package's hand-check travel times) are part of the known answers.
"""

from __future__ import annotations

import csv
import dataclasses
import importlib.util
import sqlite3
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solidaritynode_core.model import (
    CellSamples,
    InputDraws,
    ModelResult,
    NetworkDisruption,
    Scenario,
    ScenarioId,
    ScenarioKind,
    SpatialUnit,
    StudyArea,
    TransportMode,
    UnitId,
    get_registry,
)
from solidaritynode_core.model.messages import InputDataError
from solidaritynode_core.service_gap.paper1 import (
    INDICATORS,
    PAPER1_MODEL_ID,
    PAPER1_MODEL_VERSION,
    run_paper1_service_gap,
)
from solidaritynode_core.uncertainty import MissingParameterError, ParameterSetSampler
from tests.fixtures import packages

ROOT = Path(__file__).resolve().parents[2]
TABLE = Path(__file__).parent / "fixtures" / "paper1_known_answers.csv"
FACILITY_TABLE = Path(__file__).parent / "fixtures" / "paper1_known_facility_coverage.csv"
HAND_TIMES = (
    ROOT
    / "data"
    / "synthetic"
    / "packages"
    / "demo-1.0.0"
    / "checks"
    / "hand_check_travel_times.csv"
)
CORE_UNITS = {"A1", "A2", "A3", "A4", "A5", "A6"}
LENSES = {"ALL", "G-OLD", "G-MOB", "G-LOW"}


def _central(row: Mapping[str, str]) -> dict[str, str]:
    """The row as ``fixed`` at its central value (PERT most likely, Beta mean, lognormal median)."""
    family = row["family"]
    if family in ("pert", "triangular"):
        value = float(row["most_likely"])
    elif family == "beta":
        value = float(row["alpha"]) / (float(row["alpha"]) + float(row["beta"]))
    elif family == "lognormal":
        value = float(row["median"])
    else:
        value = float(row["value"])
    return {**row, "family": "fixed", "value": repr(value)}


def _with_rows(area: StudyArea, rows: tuple[Mapping[str, str], ...]) -> StudyArea:
    assert area.paper1 is not None
    return dataclasses.replace(area, paper1=dataclasses.replace(area.paper1, parameter_rows=rows))


def _run(area: StudyArea, n: int = 50, seed: int = 11, **config: object) -> ModelResult:
    return run_paper1_service_gap(area, None, {"n_samples": n, **config}, seed, lambda _: None)


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _central_area(area: StudyArea) -> StudyArea:
    assert area.paper1 is not None
    return _with_rows(area, tuple(_central(r) for r in area.paper1.parameter_rows))


@pytest.fixture(scope="module")
def central_result(area: StudyArea) -> ModelResult:
    return _run(_central_area(area), n=3)


@pytest.fixture(scope="module")
def cutoff_result(area: StudyArea) -> ModelResult:
    """The same central values with the plain cut-off (R10; #81)."""
    return _run(_central_area(area), n=3, w_form="cutoff")


def test_model_is_registered_with_its_id_and_version() -> None:
    model = get_registry().get(PAPER1_MODEL_ID)
    assert (model.id, model.version) == ("paper1-service-gap", "0.15.0")
    assert model.reads_parameter_set
    assert not model.diagnostic
    assert [i.id for i in model.indicators] == [
        "estimated_demand",
        "supply",
        "service_gap",
        "service_gap_ratio",
        "service_gap_car",
        "service_gap_no_car",
        "accessibility_walk",
        "accessibility_car",
        "accessibility_staff",
        "facility_coverage",
    ]
    assert not get_registry().get("diagnostic-v0").reads_parameter_set
    # The Gaussian form is the baseline; the plain cut-off only when a run asks for it (R10).
    assert model.default_config["w_form"] == "gaussian"


def test_known_answer_table_is_current() -> None:
    check = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "paper1_known_answers.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stdout


def _check_known_answers(result: ModelResult, table: Path) -> None:
    with table.open(encoding="utf-8", newline="") as fh:
        expected = {
            (r["unit_id"], r["group_id"], r["service_id"], r["indicator"]): float(r["value"])
            for r in csv.DictReader(fh)
        }
    got = {(str(c.unit), str(c.group), str(c.service), c.indicator): c for c in result.cells}
    assert set(got) == set(expected)
    for key, value in expected.items():
        cell = got[key]
        assert cell.value == pytest.approx(value, abs=1e-6), key
        # Fixed rows: no uncertainty, so the interval is the value.
        assert cell.low == pytest.approx(value, abs=1e-6), key
        assert cell.high == pytest.approx(value, abs=1e-6), key


def test_demo_known_answers(central_result: ModelResult) -> None:
    _check_known_answers(central_result, TABLE)


def test_demo_known_answers_with_the_plain_cutoff(cutoff_result: ModelResult) -> None:
    """R10: the form reaches the allocation, the gap and the coverage per mode (#81)."""
    assert cutoff_result.diagnostics["weight_form"] == "cutoff"
    _check_known_answers(cutoff_result, TABLE.with_name("paper1_known_answers_cutoff.csv"))
    with FACILITY_TABLE.with_name("paper1_known_facility_coverage_cutoff.csv").open(
        encoding="utf-8", newline=""
    ) as fh:
        expected = {(r["facility_id"], r["service_id"]): r["value"] for r in csv.DictReader(fh)}
    got = {
        (r["facility_id"], r["service_id"]): r["median"]
        for r in cutoff_result.tables["facility_coverage"]
    }
    assert set(got) == set(expected)
    for key, value in expected.items():
        assert got[key] == pytest.approx(float(value), abs=1e-6), key


def test_the_forms_differ_at_the_time_limit(area: StudyArea) -> None:
    """On flat roads A1 is 30 min on foot from the desk, exactly the walking T₀ (OQ-3): w is 0 on
    the curve and 1 on the plain cut-off, so residents without a car are served only with the
    cut-off. (With the slopes of the demo the mean of both ways is 30.07 min, beyond T₀.)"""
    flat = _central_area(
        dataclasses.replace(
            area, edges=tuple(dataclasses.replace(e, slope_pct=None) for e in area.edges)
        )
    )
    central, cutoff = _run(flat, n=3), _run(flat, n=3, w_form="cutoff")

    def cell(result: ModelResult, indicator: str) -> float | None:
        return next(
            c.value
            for c in result.cells
            if (c.unit, c.group, c.service, c.indicator) == ("A1", "ALL", "S-SD", indicator)
        )

    assert cell(central, "accessibility_walk") == pytest.approx(0.0)
    assert cell(central, "service_gap_no_car") == pytest.approx(6.525)
    walk = cell(cutoff, "accessibility_walk")
    assert walk is not None
    assert walk > 0
    assert cell(cutoff, "service_gap_no_car") == pytest.approx(6.525 * max(0, 1 - walk))
    # Demand does not depend on the form.
    assert cell(cutoff, "estimated_demand") == cell(central, "estimated_demand")


def test_the_form_changes_neither_the_draws_nor_the_default(area: StudyArea) -> None:
    """Two runs with one seed differ by the form alone (OQ-43); no option means Gaussian."""
    default, gaussian, cutoff = (
        _run(area),
        _run(area, w_form="gaussian"),
        _run(area, w_form="cutoff"),
    )
    assert default.cells == gaussian.cells
    assert default.cells != cutoff.cells
    for a, b in zip(default.input_draws, cutoff.input_draws, strict=True):
        assert (a.parameter, a.key) == (b.parameter, b.key)
        np.testing.assert_array_equal(a.values, b.values)
    with pytest.raises(ValueError, match="w_form must be one of"):
        _run(area, w_form="step")


def test_known_answers_cover_a_gap_and_its_classes(central_result: ModelResult) -> None:
    """A1 cannot walk to the desk (30.07 min, walking T₀ 30): those without a car get nothing."""
    cell = {
        c.indicator: c.value
        for c in central_result.cells
        if (c.unit, c.group, c.service) == ("A1", "ALL", "S-SD")
    }
    assert cell["estimated_demand"] == pytest.approx(1450 * 0.015)  # 21.75 appointments a week
    assert cell["service_gap_no_car"] == pytest.approx(1450 * 0.015 * (1 - 0.7))  # 6.525
    assert cell["service_gap_car"] == pytest.approx(0.0)
    assert cell["service_gap_ratio"] == pytest.approx(0.3)


def test_coverage_reads_like_the_service_gap(central_result: ModelResult) -> None:
    """A1 is 30.07 min on foot from the desk (walking T₀ 30): nothing covered on foot (OQ-46)."""
    cell = {
        c.indicator: c.value
        for c in central_result.cells
        if (c.unit, c.group, c.service) == ("A1", "ALL", "S-SD")
    }
    assert cell["accessibility_walk"] == pytest.approx(0.0)
    assert cell["accessibility_car"] is not None
    assert cell["accessibility_car"] > 1  # spare capacity within reach by car


def test_demo_facility_coverage(central_result: ModelResult) -> None:
    """R_{f,s} per facility and service, as the hand computation (R14, R20)."""
    with FACILITY_TABLE.open(encoding="utf-8", newline="") as fh:
        expected = {(r["facility_id"], r["service_id"]): r["value"] for r in csv.DictReader(fh)}
    got = {
        (r["facility_id"], r["service_id"]): r for r in central_result.tables["facility_coverage"]
    }
    assert set(got) == set(expected)
    for key, value in expected.items():
        row = got[key]
        assert row["reached"] is (value != "")
        for stat in ("mean", "median", "low", "high"):
            assert row[stat] == pytest.approx(float(value), abs=1e-6), (key, stat)
        assert row["unit"] == "coverage"


def _category(value: float) -> str:
    """The category of a coverage value (OQ-46 decision 6; OQ-7 provisional 10 % and 30 %)."""
    return "below_70" if value < 0.7 else "70_to_90" if value < 0.9 else "at_least_90"


def test_demo_coverage_categories(central_result: ModelResult) -> None:
    """At the central values every draw is the same, so one category holds them all."""
    with TABLE.open(encoding="utf-8", newline="") as fh:
        expected = {
            (r["unit_id"], r["group_id"], r["service_id"], r["indicator"]): float(r["value"])
            for r in csv.DictReader(fh)
            if r["indicator"].startswith("accessibility_")
        }
    rows = central_result.tables["coverage_categories"]
    got = {(r["unit_id"], r["group_id"], r["service_id"], r["indicator"]): r for r in rows}
    assert set(got) == set(expected)
    for key, value in expected.items():
        row = got[key]
        assert row["category"] == _category(value), key
        assert row[f"p_{row['category']}"] == 1.0
    a1 = got[("A1", "ALL", "S-SD", "accessibility_walk")]
    assert (a1["category"], a1["p_below_70"]) == ("below_70", 1.0)  # 30 min = walking T₀
    assert got[("A1", "ALL", "S-SD", "accessibility_car")]["category"] == "at_least_90"
    facilities = {
        (r["facility_id"], r["service_id"]): r["category"]
        for r in central_result.tables["facility_coverage"]
    }
    # Traffic and parking lengthen car trips, so less demand reaches each facility (#204).
    assert facilities == {
        ("F1", "S-SD"): "at_least_90",  # 0.99
        ("F2", "S-SD"): "below_70",  # 0.62
        ("F1", "S-HC"): "below_70",  # 0.54
        ("F3", "S-HC"): "below_70",  # 0.47
    }
    assert central_result.diagnostics["coverage_categories"]["thresholds"] == [0.7, 0.9]


def test_coverage_categories_follow_the_draws(area: StudyArea) -> None:
    result = _run(area, n=200, seed=3)
    samples = {
        (s.unit, s.group, s.service, s.indicator): s.values
        for s in result.samples
        if s.indicator.startswith("accessibility_")
    }
    for row in result.tables["coverage_categories"]:
        draws = samples[(row["unit_id"], row["group_id"], row["service_id"], row["indicator"])]
        shares = [row["p_below_70"], row["p_70_to_90"], row["p_at_least_90"]]
        assert sum(shares) == pytest.approx(1.0)
        assert row["p_below_70"] == pytest.approx(float(np.mean(draws < 0.7)))
        assert row[f"p_{row['category']}"] == max(shares)


def _known_answers_script() -> Any:
    """The known-answers script as a module (independent of ``core``; its car-time search)."""
    path = ROOT / "scripts" / "paper1_known_answers.py"
    spec = importlib.util.spec_from_file_location("paper1_known_answers", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_nearest_facility_matches_the_hand_check_times(central_result: ModelResult) -> None:
    """Nearest facility per unit, service and mode, both ways (R14; OQ-46 decision 2).

    Walking times from the hand-check table; car times from the known-answers script, with
    traffic, and parking on the way there only (OQ-53, #204). At the central values every draw
    is the same: the facility is nearest in all of them and its interval is one value.
    """
    with HAND_TIMES.open(encoding="utf-8", newline="") as fh:
        times = {
            (r["direction"], r["mode"], r["unit_id"], r["facility_id"]): float(r["travel_time_min"])
            for r in csv.DictReader(fh)
            if r["closed_edges"] == "" and r["mode"] == "walk"
        }
    script = _known_answers_script()
    db = sqlite3.connect(f"file:{script.PKG / 'layers.gpkg'}?mode=ro", uri=True)
    units = sorted(CORE_UNITS)
    facilities = sorted({str(r["facility_id"]) for r in central_result.tables["facility_coverage"]})
    car: dict[tuple[str, str, str, str], float] = {}
    for direction in ("to_facility", "from_facility"):
        for park in (True, False):
            found = script.car_times(db, direction, units, facilities, park=park)
            for (u, f), minutes in found.items():
                car[(direction, "car" if park else "car-back", u, f)] = minutes
    offered = {
        (r["facility_id"], r["service_id"]) for r in central_result.tables["facility_coverage"]
    }
    who = {"S-SD": ("to_facility", "from_facility"), "S-HC": ("from_facility", "to_facility")}
    rows = central_result.tables["nearest_facility"]
    assert len(rows) == len(CORE_UNITS) * 2 * 2
    for row in rows:
        if row["unit_id"] == "A5":  # two origins: the facility of most residents (OQ-51)
            continue
        there, back = who[row["service_id"]]
        table = {**times, **car}
        back_mode = "car-back" if row["mode"] == "car" else "walk"
        candidates = {
            f: table[(there, row["mode"], row["unit_id"], f)]
            for f, s in offered
            if s == row["service_id"] and (there, row["mode"], row["unit_id"], f) in table
        }
        best = min(candidates.values())
        assert row["outward_min"] == pytest.approx(best), row
        assert row["outward_low_min"] == row["outward_high_min"] == pytest.approx(best)
        assert row["nearest_share"] == 1.0
        assert candidates[row["facility_id"]] == pytest.approx(best)
        assert row["return_min"] == pytest.approx(
            table[(back, back_mode, row["unit_id"], row["facility_id"])]
        )


def test_only_core_units_and_all_lenses(area: StudyArea) -> None:
    result = _run(area)
    assert {str(c.unit) for c in result.cells} == CORE_UNITS
    assert {str(c.group) for c in result.cells} == LENSES
    assert {c.indicator for c in result.cells} == {i.id for i in INDICATORS}
    # Six gap indicators per service; S-SD (residents travel) on foot and by car, S-HC (staff).
    assert len(result.cells) == len(CORE_UNITS) * len(LENSES) * (6 * 2 + 2 + 1)
    assert {(c.service, c.indicator) for c in result.cells if "accessibility" in c.indicator} == {
        ("S-SD", "accessibility_walk"),
        ("S-SD", "accessibility_car"),
        ("S-HC", "accessibility_staff"),
    }
    assert result.model_id == PAPER1_MODEL_ID
    assert result.model_version == PAPER1_MODEL_VERSION


def test_draws_are_joint_reproducible_and_carry_intervals(area: StudyArea) -> None:
    first, again, other = _run(area, seed=5), _run(area, seed=5), _run(area, seed=6)
    a = {(s.unit, s.group, s.service, s.indicator): s.values for s in first.samples}
    b = {(s.unit, s.group, s.service, s.indicator): s.values for s in again.samples}
    assert a.keys() == b.keys()
    assert all(np.array_equal(a[k], b[k]) for k in a)
    assert any(
        not np.array_equal(a[k], s.values)
        for s in other.samples
        for k in [(s.unit, s.group, s.service, s.indicator)]
    )
    assert {len(v) for v in a.values()} == {50}
    gap = next(
        c
        for c in first.cells
        if (c.unit, c.group, c.service, c.indicator) == ("A1", "ALL", "S-SD", "service_gap")
    )
    assert gap.low is not None
    assert gap.high is not None
    assert gap.low < gap.high


def test_group_gap_is_the_sum_of_its_class_gaps(area: StudyArea) -> None:
    samples = {(s.unit, s.group, s.service, s.indicator): s.values for s in _run(area).samples}
    for unit, group, service, indicator in samples:
        if indicator == "service_gap":
            car = samples[(unit, group, service, "service_gap_car")]
            no_car = samples[(unit, group, service, "service_gap_no_car")]
            assert np.allclose(samples[(unit, group, service, indicator)], car + no_car)


def test_diagnostics_record_the_run(area: StudyArea) -> None:
    diagnostics = _run(area).diagnostics
    assert diagnostics["parameter_set_version"] == "demo-study-area-a 1.0.0+local.0"
    assert diagnostics["reference_period"] == "P1W"
    assert diagnostics["weight_form"] == "gaussian"
    assert diagnostics["public_transport"] == "no public transport data"
    assert diagnostics["not_computed"] == []
    assert ("F2", "S-SD") in {
        (w["facility_id"], w["service_id"]) for w in diagnostics["throughput_warnings"]
    }


def test_a_group_without_its_own_row_is_not_computed(area: StudyArea) -> None:
    """ADR 0021: ``ALL`` is never a fallback; the group's cells are left out and listed."""
    assert area.paper1 is not None
    rows = tuple(
        r
        for r in area.paper1.parameter_rows
        if not (r["parameter"] == "car_access_share" and r["group_id"] == "G-OLD")
    )
    result = _run(_with_rows(area, rows))
    assert "G-OLD" not in {str(c.group) for c in result.cells}
    missing = result.diagnostics["not_computed"]
    assert {(m["unit_id"], m["parameter"]) for m in missing if m["group_id"] == "G-OLD"} == {
        (u, "car_access_share") for u in CORE_UNITS
    }


def test_all_residents_need_every_row(area: StudyArea) -> None:
    assert area.paper1 is not None
    rows = tuple(
        r
        for r in area.paper1.parameter_rows
        if not (r["parameter"] == "demand_rate" and r["group_id"] == "ALL")
    )
    with pytest.raises(MissingParameterError, match="demand_rate"):
        _run(_with_rows(area, rows))


def test_refuses_what_the_first_slice_does_not_do(area: StudyArea) -> None:
    with pytest.raises(ValueError, match="parameter set"):
        _run(dataclasses.replace(area, paper1=None))
    with pytest.raises(ValueError, match="n_samples"):
        run_paper1_service_gap(area, None, {"n_samples": 0}, 1, lambda _: None)


def test_a_missing_number_of_all_residents_is_refused_in_words(area: StudyArea) -> None:
    """#309: the message names the units and the table, also for a unit of the buffer."""
    assert area.paper1 is not None

    def lacking(*units: str) -> StudyArea:
        assert area.paper1 is not None
        totals = {u: n for u, n in area.paper1.total_population.items() if str(u) not in units}
        return dataclasses.replace(
            area, paper1=dataclasses.replace(area.paper1, total_population=totals)
        )

    with pytest.raises(InputDataError) as one:
        _run(lacking("A1"))
    assert str(one.value) == (
        "spatial units without the number of all residents: 1 (A1). The accessibility model "
        "needs it for every spatial unit of the data package (tables/total_population.csv)"
    )
    assert one.value.code == "input.no_total_population"
    with pytest.raises(InputDataError, match=r"residents: 2 \(A3, B2\)\. "):
        _run(lacking("B2", "A3"))


def test_a_long_list_of_units_without_all_residents_is_cut(area: StudyArea) -> None:
    assert area.paper1 is not None
    more = tuple(SpatialUnit(UnitId(f"X{n:02d}")) for n in range(12))
    larger = dataclasses.replace(
        area,
        units=(*area.units, *more),
        unit_roles={**area.unit_roles, **{u.id: "buffer" for u in more}},
        unit_nodes={**area.unit_nodes, **{u.id: "N-A1" for u in more}},
        origins=(),
    )
    with pytest.raises(InputDataError, match=r"residents: 12 \(X00, .*X09, …\)\. The"):
        _run(larger)


def test_a_scenario_without_changes_is_the_baseline(area: StudyArea) -> None:
    """The backend always passes a scenario; one without changes gives the baseline results."""
    empty = run_paper1_service_gap(area, _closing(), {"n_samples": 20}, 3, lambda _: None)
    none = run_paper1_service_gap(area, None, {"n_samples": 20}, 3, lambda _: None)
    assert empty.cells == none.cells


def _closing(*edges: str) -> Scenario:
    return Scenario(
        ScenarioId("test"),
        "test",
        ScenarioKind.COUNTERFACTUAL,
        network_disruption=(
            NetworkDisruption(frozenset(TransportMode), frozenset(edges)) if edges else None
        ),
    )


def test_the_result_carries_the_draws_of_every_input(area: StudyArea) -> None:
    """R26 (#75): draw i of every parameter row, the same index as the samples."""
    assert area.paper1 is not None
    result = _run(area, n=30, seed=4)
    expected = ParameterSetSampler.from_csv(area.paper1.parameter_rows).sample(30, 4)
    assert len(result.input_draws) == len(expected.rows) == len(area.paper1.parameter_rows)
    for got, row in zip(result.input_draws, expected.rows, strict=True):
        assert (got.parameter, dict(got.key)) == (row.parameter, dict(row.key))
        assert np.array_equal(got.values, expected.draws[row.label])
    assert {len(d.values) for d in result.input_draws} == {len(result.samples[0].values)}


def test_input_draws_and_samples_must_line_up() -> None:
    with pytest.raises(ValueError, match="same number of draws"):
        ModelResult(
            "m",
            "0",
            (),
            (),
            samples=(CellSamples("A", "G", "S", "static", "x", np.zeros(3)),),
            input_draws=(InputDraws("t0", {"mode": "walk"}, np.zeros(2)),),
        )
