"""Several origins per spatial unit (#194; Spec 01 R13a; OQ-51 and its amendment of 2026-12-16).

Demo unit A5 has a central village (80 % of its residents) and a hamlet (20 %) that reaches no
desk on foot. Known answers from ``scripts/paper1_known_answers.py`` (independent of core),
with the origins and with one point per unit.
"""

from __future__ import annotations

import csv
import dataclasses
from pathlib import Path

import pytest

from solidaritynode_core.model import Origin, StudyArea, UnitId
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from tests.fixtures import packages
from tests.test_paper1_model import _central

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _central_area(area: StudyArea) -> StudyArea:
    assert area.paper1 is not None
    rows = tuple(_central(r) for r in area.paper1.parameter_rows)
    return dataclasses.replace(area, paper1=dataclasses.replace(area.paper1, parameter_rows=rows))


def _expected(name: str) -> dict[tuple[str, str, str, str], float]:
    with (FIXTURES / name).open(encoding="utf-8", newline="") as fh:
        return {
            (r["unit_id"], r["group_id"], r["service_id"], r["indicator"]): float(r["value"])
            for r in csv.DictReader(fh)
        }


def _cells(area: StudyArea) -> dict[tuple[str, str, str, str], float | None]:
    result = run_paper1_service_gap(area, None, {"n_samples": 3}, 1, lambda _: None)
    return {(str(c.unit), str(c.group), str(c.service), c.indicator): c.value for c in result.cells}


def test_the_demo_packages_carry_the_origins(area: StudyArea) -> None:
    a5 = sorted((o.id, o.node, o.share) for o in area.origins if o.unit == "A5")
    assert a5 == [("A5-1", "N-A5", 0.8), ("A5-2", "N-A5-H", 0.2)]
    assert {o.unit for o in area.origins} == {u.id for u in area.units}


def test_the_hamlet_adds_to_the_gap_of_its_unit(area: StudyArea) -> None:
    """Known answer: A5's desk gap with its two origins against one point (hand computed)."""
    with_origins = _cells(_central_area(area))
    one_point = _cells(_central_area(dataclasses.replace(area, origins=())))
    key = ("A5", "ALL", "S-SD", "service_gap")
    assert with_origins[key] == pytest.approx(4.645780, abs=1e-6)
    assert one_point[key] == pytest.approx(3.705599, abs=1e-6)


def test_a_package_without_origins_gives_the_results_of_before(area: StudyArea) -> None:
    """R13a, OQ-51 decision 6: one node per unit, the same values as before origins existed."""
    expected = _expected("paper1_known_answers_one_point.csv")
    got = _cells(_central_area(dataclasses.replace(area, origins=())))
    assert set(got) == set(expected)
    for key, value in expected.items():
        assert got[key] == pytest.approx(value, abs=1e-6), key


def test_every_unit_needs_origins_whose_shares_sum_to_one(area: StudyArea) -> None:
    without_b2 = tuple(o for o in area.origins if o.unit != "B2")
    with pytest.raises(ValueError, match="units without an origin"):
        dataclasses.replace(area, origins=without_b2)
    halved = tuple(dataclasses.replace(o, share=0.4) if o.id == "A5-1" else o for o in area.origins)
    with pytest.raises(ValueError, match="do not sum to 1"):
        dataclasses.replace(area, origins=halved)
    with pytest.raises(ValueError, match=r"in \(0, 1\]"):
        Origin("X", UnitId("A1"), "N-A1", 0.0)


def test_the_nearest_facility_is_that_of_most_residents(area: StudyArea) -> None:
    """OQ-51 amended: A5's nearest desk on foot is the village's; the hamlet, 20 % of the
    residents, reaches none within the walking T₀ and widens the range.

    With the slope (OQ-36) the village walks 16.59 min down to F1 and 19.53 back up, the hamlet
    29.40 and 35.71. The hamlet is beyond the 30 min of T₀ by the mean of both ways, 32.56, not by
    the way there alone."""
    result = run_paper1_service_gap(_central_area(area), None, {"n_samples": 3}, 1, lambda _: None)
    row = next(
        r
        for r in result.tables["nearest_facility"]
        if (r["unit_id"], r["service_id"], r["mode"]) == ("A5", "S-SD", "walk")
    )
    assert (row["facility_id"], row["origin_id"]) == ("F1", "A5-1")
    assert row["outward_min"] == pytest.approx(16.588, abs=1e-3)
    assert row["return_min"] == pytest.approx(19.532, abs=1e-3)
    assert row["outward_high_min"] == pytest.approx(29.403, abs=1e-3)
    assert row["return_high_min"] == pytest.approx(35.713, abs=1e-3)
    assert row["beyond_share"] == pytest.approx(0.2)
