"""Postal codes that a municipal boundary crosses (Spec 01 §6; OQ-58; DP-003 step 3a, DP-005).

Known answers, computed by hand from the synthetic example (municipalities M-E and M-F, boundary
at x = 164 km; groups G-OLD, G-MOB, G-LOW):

* **90001**, crossed over fields only (its village lies in M-E): one unit, M-E, 240/60/150.
* **90002**, a village on each side: M-E 130/35/80 and M-F 90/25/60.
* **90003**, one settlement cut, with building blocks. In M-E blocks 1, 2, 4, 5:
  10+12+9+11 = 42, 3+4+2+3 = 12, 6+7+5+6 = 24. In M-F blocks 3, 6: 28+30 = 58, 8+9 = 17,
  17+19 = 36. (By area, 400 m to 200 m, M-F would have 33 of the 100 older people, not 58.)
* **90004**, not crossed: M-F, 70/18/45.
* **90005**, one settlement cut, without blocks: 300 m of its 500 m lie in M-E, so 60 % and
  40 %. Older people 101: 60.6 and 40.4, so 61 and 40 (the person left over goes to the larger
  remainder). Mobility 28: 16.8 and 11.2, so 17 and 11. Low income 55: 33 and 22.

All residents (OQ-6; #309) are given per postal code only, so a split one shares them by
residential area (:data:`TOTALS`): 90002, 1015 people in villages of 400 and 300 m, 580 and 435;
90003, 460 people in 400 and 200 m, 306.67 and 153.33, so 307 and 153; 90005, 465 people in 300
and 200 m, 279 and 186.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.services.hub.split import part_name, share_count, share_residents
from tests.conftest import REPO
from tests.hub.conftest import SOURCES, onboard
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

KNOWN = {
    # unit: (municipality, older, mobility-limited, low income, area in km²)
    "90001": ("M-E", 240, 60, 150, 11.0),
    "90002-M-E": ("M-E", 130, 35, 80, 8.0),
    "90002-M-F": ("M-F", 90, 25, 60, 8.0),
    "90003-M-E": ("M-E", 42, 12, 24, 8.0),
    "90003-M-F": ("M-F", 58, 17, 36, 8.0),
    "90004": ("M-F", 70, 18, 45, 5.0),
    "90005-M-E": ("M-E", 61, 17, 33, 8.0),
    "90005-M-F": ("M-F", 40, 11, 22, 8.0),
}

TOTALS = {
    "90001": 1110,
    "90002-M-E": 580,
    "90002-M-F": 435,
    "90003-M-E": 307,
    "90003-M-F": 153,
    "90004": 320,
    "90005-M-E": 279,
    "90005-M-F": 186,
}


def _totals(db: Session) -> dict[str, int]:
    rows = db.execute(
        text(
            "SELECT feature_id, properties->'total_population' FROM hub_features "
            "WHERE layer = 'spatial_units' AND valid_to IS NULL ORDER BY 1"
        )
    )
    return {str(unit): n for unit, n in rows if n is not None}


def _units(db: Session) -> dict[str, tuple[Any, ...]]:
    out = {}
    for unit, mun, people, km2 in db.execute(
        text(
            "SELECT feature_id, municipality_id, properties->'population', "
            "ST_Area(geom) / 1e6 FROM hub_features "
            "WHERE layer = 'spatial_units' AND valid_to IS NULL ORDER BY 1"
        )
    ):
        counts = (people.get(g) for g in ("G-OLD", "G-MOB", "G-LOW"))
        out[str(unit)] = (str(mun), *counts, round(km2, 6))
    return out


def _codes(record: dict[str, Any], severity: str | None = None) -> list[str]:
    return [c["code"] for c in record["checks"] if severity in (None, c["severity"])]


def _params(record: dict[str, Any], code: str) -> list[dict[str, Any]]:
    return [c["params"] for c in record["checks"] if c["code"] == code]


# --- The rule, without a database ----------------------------------------------------------


def test_people_are_shared_whole_and_none_is_lost() -> None:
    assert share_count(101, {"M-E": 300.0, "M-F": 200.0}) == {"M-E": 61, "M-F": 40}
    assert share_count(28, {"M-E": 300.0, "M-F": 200.0}) == {"M-E": 17, "M-F": 11}
    assert share_count(1, {"M-F": 1.0, "M-E": 1.0}) == {"M-E": 1, "M-F": 0}  # equal: by key
    for n in range(50):
        assert sum(share_count(n, {"a": 1.0, "b": 2.0, "c": 4.0}).values()) == n


def test_the_blocks_decide_before_the_area() -> None:
    rows = {("S", "1"): {"G": 10}, ("S", "2"): {"G": 30}}
    shares = share_residents(
        rows, {"S": {"X": 900.0, "Y": 100.0}}, {("S", "1"): "X", ("S", "2"): "Y"}
    )
    assert shares.population == {"X": {"G": 10}, "Y": {"G": 30}}
    assert (shares.by_block, dict(shares.by_area)) == (("S",), {})


def test_a_side_without_residents_makes_no_unit() -> None:
    # 2 people on 1 % of the area: nobody, as the coordinates of two sources rarely agree.
    shares = share_residents({("S", ""): {"G": 2}}, {"S": {"X": 990.0, "Y": 10.0}}, {})
    assert shares.population == {"X": {"G": 2}}
    # The source says nobody lives there: the side with most of the residential area.
    empty = share_residents({("S", ""): {"G": 0}}, {"S": {"X": 10.0, "Y": 990.0}}, {})
    assert empty.population == {"Y": {"G": 0}}
    # The population is not known: people may live wherever there is residential area.
    unknown = share_residents({}, {"S": {"X": 10.0}, "T": {"Y": 990.0}}, {})
    assert unknown.population == {"X": {}, "Y": {}}


def test_parts_are_named_after_the_postal_code_and_the_municipality() -> None:
    assert part_name("ΤΚ 15125", "Χ") == "ΤΚ 15125, τμήμα του δήμου Χ"
    assert part_name("ΤΚ 15125", "Δήμος Χ") == "ΤΚ 15125, τμήμα του δήμου Χ"
    assert part_name("Postal code 90002", "Municipality E") == (
        "Postal code 90002, part of Municipality E"
    )


# --- The base step on the synthetic example ------------------------------------------------


@pytest.mark.usefixtures("demo_sources")
def test_the_three_cases_known_answer(hub_db: Session, hub_settings: Any, hub_worker: Any) -> None:
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    assert record["outputs"]["area_municipalities"] == ["M-E", "M-F"]
    assert _units(hub_db) == KNOWN
    names, nodes, quality = {}, {}, {}
    for unit, props, q in hub_db.execute(
        text(
            "SELECT feature_id, properties, quality FROM hub_features WHERE layer = 'spatial_units'"
        )
    ):
        names[unit], nodes[unit], quality[unit] = props["name"], props["centroid_node_id"], q
    assert names["90001"] == "Postal code 90001 (fictional)"
    assert names["90002-M-F"] == (
        "Postal code 90002 (fictional), part of Municipality F (fictional)"
    )
    assert nodes["90003-M-E"] == "N-OIK-4E"
    assert nodes["90003-M-F"] == "N-OIK-4F"
    # Residents shared by area are an estimate: all residents (#309) in every split unit.
    assert {u for u, q in quality.items() if q == "estimated"} == {u for u in KNOWN if "-" in u}
    assert _totals(hub_db) == TOTALS
    assert _params(record, "hub.base.total_population_by_area")[1] == {
        "id": "90003",
        "parts": "90003-M-E (307); 90003-M-F (153)",
    }


def test_without_all_residents_only_the_shared_groups_are_an_estimate(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    for code, *_ in generator.POSTAL_CODES:
        generator.TOTAL_POPULATION[code] = None
    register("without")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _totals(hub_db) == {}
    assert _units(hub_db) == KNOWN
    estimated = hub_db.execute(
        text(
            "SELECT feature_id FROM hub_features WHERE layer = 'spatial_units' "
            "AND quality = 'estimated' ORDER BY 1"
        )
    )
    assert list(estimated.scalars()) == ["90005-M-E", "90005-M-F"]
    [missing] = _params(record, "hub.base.total_population_missing")
    assert missing == {"count": 8, "units": ", ".join(KNOWN)}


@pytest.mark.usefixtures("demo_sources")
def test_each_part_gets_its_own_total_whatever_the_order_of_the_database(
    hub_db: Session, hub_settings: Any, hub_worker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database orders the municipalities by its collation, which can differ from Python's."""
    from solidaritynode_backend.services.hub import split

    in_order = split._part_geometries
    monkeypatch.setattr(split, "_part_geometries", lambda *args: reversed(list(in_order(*args))))
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    assert _units(hub_db) == KNOWN
    assert _totals(hub_db) == TOTALS


def test_a_share_smaller_than_a_group_is_left_out(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    # 150 people of 90003: 100 and 50, but the blocks of M-F alone hold 58 older people.
    generator.TOTAL_POPULATION["90003"] = 150
    register("small")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    assert _totals(hub_db)["90003-M-E"] == 100
    assert "90003-M-F" not in _totals(hub_db)
    assert _params(record, "hub.base.total_population_part_small") == [
        {"id": "90003-M-F", "total": 50, "groups": "G-OLD"}
    ]
    assert _params(record, "hub.base.total_population_missing") == [
        {"count": 1, "units": "90003-M-F"}
    ]


@pytest.mark.usefixtures("demo_sources")
def test_the_report_lists_the_split_and_how_residents_were_shared(
    hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _codes(record, "warning") == []
    split = {p["id"]: p["parts"] for p in _params(record, "hub.base.unit_split")}
    assert split == {
        "90002": "90002-M-E (G-LOW 80, G-MOB 35, G-OLD 130); "
        "90002-M-F (G-LOW 60, G-MOB 25, G-OLD 90)",
        "90003": "90003-M-E (G-LOW 24, G-MOB 12, G-OLD 42); "
        "90003-M-F (G-LOW 36, G-MOB 17, G-OLD 58)",
        "90005": "90005-M-E (G-LOW 33, G-MOB 17, G-OLD 61); "
        "90005-M-F (G-LOW 22, G-MOB 11, G-OLD 40)",
    }
    assert _params(record, "hub.base.residents_by_settlement") == [{"id": "90002"}]
    assert _params(record, "hub.base.residents_by_block") == [
        {"id": "90003", "settlement": "OIK-4"}
    ]
    assert _params(record, "hub.base.residents_by_area") == [
        {"id": "90005", "settlement": "OIK-6", "shares": "M-E 60 %, M-F 40 %"}
    ]
    assert _params(record, "hub.base.boundary_uninhabited") == [{"count": 1, "units": "90001"}]
    # Every resident once: 450+245+78+111 in M-E and 175+111+133+73 in M-F.
    totals = {p["municipality"]: p["total"] for p in _params(record, "hub.base.population_total")}
    assert totals == {"M-E": 884, "M-F": 492}
    assert "settlements" in {i["layer_type"] for i in record["inputs"]}


@pytest.mark.usefixtures("demo_sources")
def test_the_travel_time_rule_gives_the_same_parts(
    hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    settings = hub_settings.model_copy(update={"hub_buffer_rule": "travel_time"})
    record = onboard(hub_db, settings, hub_worker, "M-E")
    # 160 km from the others, so their candidate area (97.5 km) does not reach E and F.
    assert record["outputs"]["area_municipalities"] == ["M-E", "M-F"]
    assert _units(hub_db) == KNOWN


@pytest.mark.usefixtures("demo_sources")
def test_the_neighbour_finds_the_same_parts(
    hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    onboard(hub_db, hub_settings, hub_worker, "M-E")
    for municipality in ("M-E", "M-F"):
        again = onboard(hub_db, hub_settings, hub_worker, municipality)
        assert again["changed"] is False, again["outputs"]["layers"]
    assert _units(hub_db) == KNOWN


@pytest.mark.usefixtures("demo_sources")
def test_the_package_has_the_parts_with_their_municipality(
    hub_db: Session, hub_settings: Any, hub_worker: Any, hub_users: Any
) -> None:
    from solidaritynode_backend.services.packages import read_package

    settings = hub_settings.model_copy(update={"hub_buffer_rule": "travel_time"})
    onboard(hub_db, settings, hub_worker, "M-E")
    # Every spatial unit of M-F reaches this service desk by car within 45 minutes.
    _import_facilities(hub_db, settings, "M-E", "facilities-M-E.csv")
    _area(hub_db, settings, "study-area-e", "M-E")
    row = _publish(hub_db, hub_settings, hub_worker, "study-area-e")
    content = read_package(_package_dir(hub_settings, row))
    units = {u: p for u, (p, _) in content.features["spatial_units"].items()}
    assert {u: (p["municipality_id"], p["role"]) for u, p in units.items()} == {
        u: (mun, "core" if mun == "M-E" else "buffer") for u, (mun, *_) in KNOWN.items()
    }
    assert units["90003-M-F"]["population"] == {"G-OLD": 58, "G-MOB": 17, "G-LOW": 36}
    # The settlements decided the units, so the package cites their source.
    assert "settlements" in {s.get("layer_type") for s in content.manifest["sources"]}


# --- Other sources -------------------------------------------------------------------------


@pytest.fixture
def generator(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The script that writes the synthetic sources (DP-005), to vary its constants."""
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    path = REPO / "scripts" / "generate_hub_sources.py"
    spec = importlib.util.spec_from_file_location("hub_sources_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


type Register = Callable[..., None]


@pytest.fixture
def register(generator: Any, hub_db: Session, hub_settings: Any, tmp_path: Path) -> Register:
    """Write the sources as the generator has them now and register them as ``version``."""
    from solidaritynode_backend.services.hub.sources import register_from_metadata

    def run(version: str, without: str = "") -> None:
        generator.SOURCE_VERSION = generator.UNCHANGED_VERSION = version
        out = tmp_path / version
        generator.write_sources(out)
        if without:
            import json

            listed = json.loads((out / "sources.json").read_text())
            kept = [e for e in listed if e["layer_type"] != without]
            (out / "sources.json").write_text(json.dumps(kept))
        register_from_metadata(hub_db, hub_settings, out, None)
        hub_db.commit()

    return run


def test_the_committed_sources_are_those_the_script_writes(generator: Any, tmp_path: Path) -> None:
    generator.write_sources(tmp_path)
    for path in sorted(SOURCES.iterdir()):
        assert (tmp_path / path.name).read_bytes() == path.read_bytes(), path.name


def test_without_settlements_units_stay_whole_until_they_are_registered(
    hub_db: Session, hub_settings: Any, hub_worker: Any, register: Register, hub_users: Any
) -> None:
    from solidaritynode_backend.services.hub.facilities import (
        ImportRequest,
        approve_changeset,
        create_import,
    )

    register("one", without="settlements")
    before = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert "hub.base.no_settlements" in _codes(before)
    assert _units(hub_db)["90002"] == ("M-E", 220, 60, 140, 16.0)
    assert list(_units(hub_db)) == ["90001", "90002", "90003", "90004", "90005"]
    # A facility of M-F on land of 90002, which is still a unit of M-E.
    onboard(hub_db, hub_settings, hub_worker, "M-F")
    x, y = 130_000 + 166_000, 3_880_000 + 5_000
    rows = (SOURCES.parent / "imports" / "facilities-M-B.csv").read_text().splitlines()
    header, values = rows[0].split(","), rows[1].split(",")
    row = dict(zip(header, values, strict=True)) | {"municipality": "M-F", "x": str(x), "y": str(y)}
    data = f"{rows[0]}\n{','.join(row[h] for h in header)}\n".encode()
    request = ImportRequest("M-F", source="Synthetic municipal register")
    approve_changeset(
        hub_db, hub_settings, create_import(hub_db, hub_settings, request, "f.csv", data, 1), 1
    )
    hub_db.commit()

    def unit_of_facility() -> str:
        return str(
            hub_db.execute(
                text("SELECT properties->>'unit_id' FROM hub_features WHERE layer = 'facilities'")
            ).scalar_one()
        )

    assert unit_of_facility() == "90002"

    register("two")
    after = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert after["status"] == "succeeded", after["checks"]
    assert _units(hub_db) == KNOWN
    layers = after["outputs"]["layers"]["spatial_units"]
    assert sorted(layers["closed"]) == ["90002", "90003", "90005"]  # closed, never deleted
    assert unit_of_facility() == "90002-M-F"
    assert _params(after, "hub.base.facilities_relinked") == [{"count": 1}]


def test_the_settlements_decide_against_the_source_municipality(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    code, _, box = generator.POSTAL_CODES[0]
    generator.POSTAL_CODES[0] = (code, "M-F", box)
    register("moved")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _units(hub_db) == KNOWN
    assert _params(record, "hub.base.unit_municipality") == [
        {"id": "90001", "municipality": "M-E", "source": "M-F"}
    ]


def test_a_population_per_postal_code_is_shared_by_residential_area(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    # Villages of 400 x 200 m and 300 x 200 m: 4/7 and 3/7 of the residential area. 220 older
    # people: 125.71 and 94.29; 60 mobility-limited: 34.29 and 25.71; 140 low income: 80 and 60.
    places = generator.PLACE_POPULATION
    del places[("90002", "OIK-2", "")], places[("90002", "OIK-3", "")]
    places[("90002", "", "")] = (220, 60, 140)
    register("whole")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    units = _units(hub_db)
    assert units["90002-M-E"][1:4] == (126, 34, 80)
    assert units["90002-M-F"][1:4] == (94, 26, 60)
    assert _params(record, "hub.base.residents_unit_by_area") == [
        {"id": "90002", "shares": "M-E 57 %, M-F 43 %"}
    ]


def test_uninhabited_land_of_a_third_municipality_goes_to_the_nearest_part(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    # M-F ends at x = 167 km; the last kilometre of 90002 lies in M-G, where nobody lives.
    generator.MUNICIPALITIES[-1] = ("M-F", "Municipality F", (164, 0, 167, 8))
    generator.MUNICIPALITIES.append(("M-G", "Municipality G", (167, 0, 168, 8)))
    register("third")
    onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _units(hub_db) == KNOWN
    again = onboard(hub_db, hub_settings, hub_worker, "M-F")  # finds the same units
    assert again["outputs"]["layers"]["spatial_units"]["closed"] == []
    assert _units(hub_db) == KNOWN


def test_a_crossed_unit_without_settlements_is_reported(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    generator.SETTLEMENT_AREAS[:] = [s for s in generator.SETTLEMENT_AREAS if s[0] != "OIK-1"]
    places = generator.PLACE_POPULATION
    places[("90001", "", "")] = places.pop(("90001", "OIK-1", ""))
    register("fewer")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _units(hub_db) == KNOWN
    assert _params(record, "hub.base.boundary_no_settlements") == [{"count": 1, "units": "90001"}]


@pytest.mark.parametrize(
    ("place", "code"),
    [
        (("90003", "OIK-9", ""), "hub.base.population_unknown_place"),
        (("90003", "OIK-1", ""), "hub.base.population_unknown_place"),  # not inside it
        (("90003", "OIK-4", "OT-9"), "hub.base.population_unknown_place"),
        (("90003", "OIK-4", ""), "hub.base.population_two_levels"),
        (("90003", "", ""), "hub.base.population_two_levels"),
        (("90003", "", "OT-1"), "hub.base.population_block_alone"),
    ],
)
def test_population_rows_that_do_not_fit_stop_the_step(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    generator: Any,
    register: Register,
    place: tuple[str, str, str],
    code: str,
) -> None:
    generator.PLACE_POPULATION[place] = (1, 1, 1)
    register("wrong")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "failed"
    assert set(_codes(record, "error")) == {code}
    assert _units(hub_db) == {}


# --- Untidy settlements sources ------------------------------------------------------------

BLOCK_1 = (163.62, 2.91, 163.8, 2.99)
"""Inside OT-1 of the example, in M-E."""


def _failure(hub_db: Session, settings: Any, worker: Any) -> list[tuple[str, dict[str, Any]]]:
    """The errors that stopped the onboarding of M-E, which stored nothing."""
    record = onboard(hub_db, settings, worker, "M-E")
    assert record["status"] == "failed"
    assert _units(hub_db) == {}
    return [(c["code"], c["params"]) for c in record["checks"] if c["severity"] == "error"]


def test_blocks_of_two_settlements_may_have_the_same_number(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    # Village 3 (90002, M-F) numbers its blocks from OT-1 too; one more lies in 90003 itself.
    generator.SETTLEMENT_AREAS.append(("OIK-7", "Village 7", (166.0, 2.9, 166.4, 3.1)))
    generator.BLOCKS.append(("OT-1", "OIK-3", (165.86, 4.91, 166.14, 5.09)))
    generator.BLOCKS.append(("OT-1", "OIK-7", (166.01, 2.91, 166.39, 3.09)))
    generator.PLACE_POPULATION[("90003", "OIK-7", "OT-1")] = (5, 2, 3)
    register("numbers")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    # M-F: 58, 17, 36 of OIK-4 and 5, 2, 3 of OIK-7.
    assert _units(hub_db) == KNOWN | {"90003-M-F": ("M-F", 63, 19, 39, 8.0)}


def test_a_block_found_twice_stops_the_step(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    generator.BLOCKS.append(("OT-1", "OIK-4", (164.13, 2.91, 164.19, 2.99)))
    register("twice")
    assert _failure(hub_db, hub_settings, hub_worker) == [
        ("hub.base.duplicate_code", {"layer": "building_blocks", "id": "OIK-4/OT-1", "count": 2})
    ]


def test_blocks_without_a_settlement_are_found_by_their_code(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    generator.BLOCKS[:] = [(code, "", box) for code, _, box in generator.BLOCKS]
    # The same number in another postal code is another block.
    generator.BLOCKS.append(("OT-1", "", (165.86, 4.91, 166.14, 5.09)))
    register("codes")
    assert onboard(hub_db, hub_settings, hub_worker, "M-E")["status"] == "succeeded"
    assert _units(hub_db) == KNOWN
    # Twice in the same postal code, nothing says which one the population row means.
    generator.BLOCKS.append(("OT-1", "", (166.01, 2.91, 166.39, 3.09)))
    register("codes twice")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert _codes(record, "error") == ["hub.base.duplicate_code"]


def test_a_block_without_a_settlement_is_not_shared_by_two(
    hub_db: Session, hub_settings: Any, hub_worker: Any, generator: Any, register: Register
) -> None:
    generator.SETTLEMENT_AREAS.append(("OIK-7", "Village 7", (166.0, 2.9, 166.4, 3.1)))
    generator.BLOCKS[:] = [(code, "", box) for code, _, box in generator.BLOCKS]
    generator.PLACE_POPULATION[("90003", "OIK-7", "OT-1")] = (5, 2, 3)
    register("claimed twice")
    assert _failure(hub_db, hub_settings, hub_worker) == [
        ("hub.base.population_unknown_place", {"unit": "90003", "places": "OIK-4/OT-1, OIK-7/OT-1"})
    ]


@pytest.mark.parametrize(
    "block",
    [
        ("OT-7", "OIK-4", (166.6, 6.92, 166.9, 7.08)),  # in OIK-5, postal code 90004
        ("OT-7", "OIK-6", BLOCK_1),  # inside 90003, but of another settlement
    ],
)
def test_a_block_that_is_not_of_the_place_of_its_residents_stops_the_step(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    generator: Any,
    register: Register,
    block: tuple[Any, ...],
) -> None:
    generator.BLOCKS.append(block)
    generator.PLACE_POPULATION[("90003", "OIK-4", "OT-7")] = (500, 500, 500)
    register("elsewhere")
    assert _failure(hub_db, hub_settings, hub_worker) == [
        ("hub.base.population_unknown_place", {"unit": "90003", "places": "OIK-4/OT-7"})
    ]


def _cross_itself(monkeypatch: pytest.MonkeyPatch, generator: Any, box: tuple[Any, ...]) -> None:
    """Write ``box`` as a polygon whose sides cross (a bow tie)."""
    ring = generator._ring

    def crossed(b: Any) -> Any:
        a, c, d, e, end = ring(b)
        return [a, d, c, e, end] if tuple(b) == box else [a, c, d, e, end]

    monkeypatch.setattr(generator, "_ring", crossed)


@pytest.mark.parametrize("without", ["", "settlements"])
@pytest.mark.parametrize(
    ("box", "layer", "code"),
    [
        ((160, 4, 168, 6), "spatial_units", "90002"),
        ((164, 0, 168, 8), "municipalities", "M-F"),
        ((160, 0, 164, 8), "municipalities", "M-E"),
    ],
)
def test_an_invalid_geometry_is_named(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    generator: Any,
    register: Register,
    monkeypatch: pytest.MonkeyPatch,
    box: tuple[Any, ...],
    layer: str,
    code: str,
    without: str,
) -> None:
    _cross_itself(monkeypatch, generator, box)
    register("bow tie", without=without)
    errors = _failure(hub_db, hub_settings, hub_worker)
    assert ("hub.base.invalid_geometry", {"layer": layer, "id": code}) in errors
    assert {c for c, _ in errors} == {"hub.base.invalid_geometry"}


def test_an_invalid_unit_of_a_neighbour_outside_the_area_is_named_if_it_has_land_in_it(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    generator: Any,
    register: Register,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The source gives 90002 to M-G, which is not selected: left out by its municipality alone,
    # its residents in M-E and M-F would be missing without a message.
    generator.POSTAL_CODES[:] = [
        (c, "M-G" if c == "90002" else m, b) for c, m, b in generator.POSTAL_CODES
    ]
    _cross_itself(monkeypatch, generator, (160, 4, 168, 6))
    register("far")
    assert _failure(hub_db, hub_settings, hub_worker) == [
        ("hub.base.invalid_geometry", {"layer": "spatial_units", "id": "90002"})
    ]


@pytest.fixture
def blocks_first(monkeypatch: pytest.MonkeyPatch, generator: Any) -> Callable[[bool], None]:
    """Write the blocks table before the settlements, with a ``name``; or only that table."""
    write = generator.write_geopackage

    def vary(alone: bool) -> None:
        def changed(path: Path, srs: Any, layers: Any, *args: Any, **kwargs: Any) -> Any:
            if path.name == "settlements.gpkg":
                settlements, (name, kind, srid, title, columns, rows) = layers
                named = [(g, [*values, "Block"]) for g, values in rows]
                blocks = (name, kind, srid, title, (*columns, ("name", "TEXT")), named)
                layers = [blocks] if alone else [blocks, settlements]
            return write(path, srs, layers, *args, **kwargs)

        monkeypatch.setattr(generator, "write_geopackage", changed)

    return vary


def test_a_blocks_table_with_names_is_not_taken_for_the_settlements(
    hub_db: Session, hub_settings: Any, hub_worker: Any, register: Register, blocks_first: Any
) -> None:
    blocks_first(alone=False)
    register("named")
    record = onboard(hub_db, hub_settings, hub_worker, "M-E")
    assert record["status"] == "succeeded", record["checks"]
    assert _units(hub_db) == KNOWN


@pytest.mark.usefixtures("hub_db")
def test_one_table_for_settlements_and_blocks_is_refused(
    register: Register, blocks_first: Any
) -> None:
    from solidaritynode_backend.services.hub.common import HubError

    blocks_first(alone=True)
    with pytest.raises(HubError, match="two tables") as refused:
        register("one table")
    assert refused.value.code == "hub.source.settlements_and_blocks"
