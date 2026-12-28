"""The synthetic demo dataset is complete, consistent and fits the core model.

Checks the structure required for tests and UAT (two municipalities, 6 + 2 units, 3 groups,
2 services, 4 facilities with one across the border, a walking and car network with a badly
connected unit and a closable edge, the hand-check table and the reference scenario). The
shortest-path search below is test code that re-derives the hand-check table from the edge
list; it is not a method of ``core``.
"""

from __future__ import annotations

import hashlib
import heapq
import math
import re
from collections import Counter
from datetime import timedelta

import pytest

from solidaritynode_core.model import (
    FacilityId,
    NetworkDisruption,
    Rationing,
    Scenario,
    ScenarioId,
    ScenarioKind,
    Service,
    ServiceId,
    ServiceUnit,
    TransportMode,
)
from tests.fixtures import demo

pytestmark = pytest.mark.skipif(not demo.DEMO_DIR.exists(), reason="demo dataset not present")


def test_manifest_checksums_match_files() -> None:
    manifest = demo.read_json("manifest.json")
    assert manifest["synthetic"] is True
    assert manifest["processing_notes"] == ["DP-001"]
    listed = {f["path"] for f in manifest["files"]}
    # hub/ is a separate dataset (synthetic hub sources, DP-005) with its own metadata.
    on_disk = {
        p.relative_to(demo.DEMO_DIR).as_posix()
        for p in demo.DEMO_DIR.rglob("*")
        if p.is_file()
        and p.name not in {"manifest.json", "README.md"}
        and p.relative_to(demo.DEMO_DIR).parts[0] != "hub"
    }
    assert listed == on_disk
    for entry in manifest["files"]:
        data = (demo.DEMO_DIR / entry["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], entry["path"]


def test_study_area_has_core_and_buffer_municipalities() -> None:
    assert demo.gpkg_srs_ids() == {2100}
    municipalities = {m["municipality_id"]: m["role"] for m in demo.read_layer("municipalities")}
    assert municipalities == {"M-A": "core", "M-B": "buffer"}
    units = demo.read_layer("spatial_units")
    assert Counter((u["municipality_id"], u["role"]) for u in units) == {
        ("M-A", "core"): 6,
        ("M-B", "buffer"): 2,
    }
    centroids = demo.read_layer("unit_centroids")
    assert {c["unit_id"] for c in centroids} == {u["unit_id"] for u in units}


def test_population_by_three_groups_for_every_unit() -> None:
    groups = {g["group_id"] for g in demo.read_csv("groups.csv")}
    assert len(groups) == 3
    units = {u["unit_id"] for u in demo.read_layer("spatial_units")}
    rows = demo.read_csv("population.csv")
    assert {(r["unit_id"], r["group_id"]) for r in rows} == {(u, g) for u in units for g in groups}
    assert all(int(r["population"]) >= 0 for r in rows)


def test_total_population_covers_every_group_of_its_unit() -> None:
    """All residents per unit (OQ-6) are at least each group of the unit (Spec 01 R5)."""
    units = {u["unit_id"] for u in demo.read_layer("spatial_units")}
    total = {r["unit_id"]: int(r["population"]) for r in demo.read_csv("total_population.csv")}
    assert set(total) == units
    for r in demo.read_csv("population.csv"):
        assert int(r["population"]) <= total[r["unit_id"]], r


def _iso_days(value: str) -> timedelta:
    match = re.fullmatch(r"P(\d+)D", value)
    assert match, value
    return timedelta(days=int(match.group(1)))


def test_services_fit_the_core_model() -> None:
    rows = demo.read_csv("services.csv")
    assert len(rows) == 2
    services = [
        Service(
            ServiceId(r["service_id"]),
            r["name"],
            ServiceUnit(r["service_unit"]),
            max_acceptable_wait=_iso_days(r["max_acceptable_wait"]),
        )
        for r in rows
    ]
    assert len({s.unit for s in services}) == 2


def test_four_facilities_one_across_the_border() -> None:
    facilities = demo.read_layer("facilities")
    assert len(facilities) == 4
    assert [f["facility_id"] for f in facilities if f["role"] == "buffer"] == ["F4"]
    offered = demo.read_csv("facility_services.csv")
    assert {r["facility_id"] for r in offered} == {f["facility_id"] for f in facilities}
    services = {s["service_id"] for s in demo.read_csv("services.csv")}
    assert {r["service_id"] for r in offered} <= services


def _edges(mode: str) -> list[dict[str, str]]:
    return [e for e in demo.read_csv("network_edges.csv") if e["mode"] == mode]


def test_network_has_walk_and_car_a_closable_edge_and_a_badly_connected_unit() -> None:
    modes = {e["mode"] for e in demo.read_csv("network_edges.csv")}
    assert modes == {TransportMode.WALK.value, TransportMode.CAR.value}
    nodes = {n["node_id"] for n in demo.read_csv("network_nodes.csv")}
    for mode in modes:
        edges = _edges(mode)
        assert {e["from_node_id"] for e in edges} | {e["to_node_id"] for e in edges} <= nodes
        assert [e["edge_id"] for e in edges if e["closable"] == "true"] == ["E02"]
        degree = Counter([e["from_node_id"] for e in edges] + [e["to_node_id"] for e in edges])
        assert degree["N-A4"] == 1


def _slope_factor(slope_pct: float) -> float:
    """``k(S)`` of Spec 01 R13 (Tobler 1993; OQ-36), written out again here."""
    return math.exp(3.5 * (abs(slope_pct / 100 + 0.05) - 0.05))


def _shortest(mode: str, source: str, closed: set[str]) -> dict[str, float]:
    adjacency: dict[str, list[tuple[str, float]]] = {}
    for e in _edges(mode):
        if e["edge_id"] in closed:
            continue
        slope = float(e["slope_pct"]) if mode == "walk" else 0.0  # flat minutes × factor (OQ-36)
        if e["travel_time_min"]:  # ADR 0024: from → to, then to → from; empty = not passable
            there = float(e["travel_time_min"]) * _slope_factor(slope)
            adjacency.setdefault(e["from_node_id"], []).append((e["to_node_id"], there))
        if e["travel_time_tf_min"]:
            back = float(e["travel_time_tf_min"]) * _slope_factor(-slope)
            adjacency.setdefault(e["to_node_id"], []).append((e["from_node_id"], back))
    best: dict[str, float] = {}
    heap = [(0.0, source)]
    while heap:
        dist, node = heapq.heappop(heap)
        if node in best:
            continue
        best[node] = dist
        for nxt, minutes in adjacency.get(node, []):
            heapq.heappush(heap, (dist + minutes, nxt))
    return best


def test_hand_check_table_matches_the_network() -> None:
    scenario = demo.read_json("scenarios/C-DEMO-REF.json")
    closed_by = {
        "baseline": set(),
        scenario["id"]: set(scenario["network_disruption"]["affected_link_ids"]),
        "steps_avoided": {e["edge_id"] for e in _edges("walk") if e["steps"] == "true"},
    }
    node_of_facility = {f["facility_id"]: f["node_id"] for f in demo.read_layer("facilities")}
    rows = demo.read_csv("hand_check_travel_times.csv")
    # directions × (scenarios × modes + steps avoided on foot) × units × facilities
    assert len(rows) == 2 * (2 * 2 + 1) * 8 * 4
    for r in rows:
        unit, facility = f"N-{r['unit_id']}", node_of_facility[r["facility_id"]]
        start, end = (unit, facility) if r["direction"] == "to_facility" else (facility, unit)
        times = _shortest(r["mode"], start, closed_by[r["scenario_id"]])
        assert times[end] == pytest.approx(float(r["travel_time_min"])), r


def test_a_one_way_edge_and_a_slope_give_different_times_per_direction() -> None:
    """In the demo (DP-001): E11 one-way for cars (ADR 0024); E04, 2 % uphill to B1, on foot 6 min
    on flat ground both ways, so 5.59 min down to F4 and 6.44 up (OQ-36, #93)."""
    edges = {(e["edge_id"], e["mode"]): e for e in demo.read_csv("network_edges.csv")}
    assert (edges["E11", "car"]["travel_time_min"], edges["E11", "car"]["travel_time_tf_min"]) == (
        "",
        "4",
    )
    walk = edges["E04", "walk"]
    assert (walk["travel_time_min"], walk["travel_time_tf_min"]) == ("6", "6")
    assert walk["slope_pct"] == "2"
    rows = demo.read_csv("hand_check_travel_times.csv")
    times = {
        (r["scenario_id"], r["mode"], r["direction"], r["unit_id"], r["facility_id"]): float(
            r["travel_time_min"]
        )
        for r in rows
    }
    assert times["baseline", "car", "to_facility", "B2", "F4"] == 5
    assert times["baseline", "car", "from_facility", "B2", "F4"] == pytest.approx(11.8)  # one-way
    assert times["baseline", "walk", "to_facility", "B1", "F4"] == pytest.approx(5.594, abs=1e-3)
    assert times["baseline", "walk", "from_facility", "B1", "F4"] == pytest.approx(6.435, abs=1e-3)


def test_closing_the_edge_lengthens_some_trips() -> None:
    rows = demo.read_csv("hand_check_travel_times.csv")
    key = lambda r: (r["mode"], r["direction"], r["unit_id"], r["facility_id"])  # noqa: E731
    base = {key(r): float(r["travel_time_min"]) for r in rows if r["scenario_id"] == "baseline"}
    ref = {key(r): float(r["travel_time_min"]) for r in rows if r["scenario_id"] == "C-DEMO-REF"}
    assert all(ref[k] >= base[k] for k in base)
    assert any(ref[k] > base[k] for k in base)


def test_reference_scenario_fits_the_core_model() -> None:
    raw = demo.read_json("scenarios/C-DEMO-REF.json")
    scenario = Scenario(
        ScenarioId(raw["id"]),
        raw["name"],
        ScenarioKind(raw["kind"]),
        {FacilityId(k): v for k, v in raw["facility_severities"].items()},
        network_disruption=NetworkDisruption(
            frozenset(TransportMode(m) for m in raw["network_disruption"]["modes"]),
            frozenset(raw["network_disruption"]["affected_link_ids"]),
        ),
        rationing=Rationing(raw["rationing"]),
    )
    assert dict(scenario.facility_severities) == {FacilityId("F1"): 0.5}
    assert scenario.network_disruption is not None
    assert scenario.network_disruption.affected_link_ids == {"E02"}
    assert not scenario.is_reference


def test_parameter_set_covers_every_cell_with_placeholders() -> None:
    """Demo parameter set (ADR 0021, #61): rows for every group and service, all placeholders."""
    values = demo.read_csv("parameters/values.csv")
    config = {r["service_id"]: r for r in demo.read_csv("parameters/services.csv")}
    groups = {"ALL"} | {g["group_id"] for g in demo.read_csv("groups.csv")}
    services = {s["service_id"] for s in demo.read_csv("services.csv")}
    assert set(config) == services
    assert all("placeholder" in r["note"] for r in values)

    def keys(parameter: str, *columns: str) -> set[tuple[str, ...]]:
        rows = [r for r in values if r["parameter"] == parameter]
        return {tuple(r[c] for c in columns) for r in rows}

    for parameter in ("demand_rate", "intensity", "mean_duration"):
        cells = {(g, s) for g in groups for s in services}
        assert keys(parameter, "group_id", "service_id") == cells
    # T0 per mode with no group or service: the fallback every cell can reach (R9).
    general_t0 = {r["mode"] for r in values if r["parameter"] == "t0" and not r["group_id"]}
    assert general_t0 == {"walk", "car", "public_transport"}
    staff = {s for s, r in config.items() if r["who_travels"] == "staff"}
    # Staff T0 per mode: the staff use the fastest of walking, car and public transport (R12,
    # OQ-52).
    assert keys("t0_staff", "service_id", "mode") == {
        (s, m) for s in staff for m in ("walk", "car", "public_transport")
    }
    assert all(float(r["visit_length_min"]) > 0 for r in config.values())
    assert ("ALL", "") in keys("car_access_share", "group_id", "area_id")
    # Every group has a car-access share in the core municipality: a group without one would
    # not be computed (ADR 0021, "Which row applies").
    car_groups = {g for g, _ in keys("car_access_share", "group_id", "area_id")}
    assert car_groups == groups
    used = {
        (s, c)
        for s, r in config.items()
        for c in ("places", "staff_hours", "opening_hours")
        if r[f"uses_{c}"] == "true"
    }
    assert keys("productivity", "service_id", "component") == used
    assert ("", "") in keys("availability", "facility_id", "service_id")


def test_capacity_fields_and_one_facility_over_the_bottleneck_rule() -> None:
    """OQ-42 fields of the demo (#62): every facility and service has staff hours, opening hours
    and source levels; with the most likely productivities only F2 / S-SD delivers more than the
    bottleneck rule allows (the case for the R18 warning)."""
    rows = demo.read_csv("facility_services.csv")
    config = {r["service_id"]: r for r in demo.read_csv("parameters/services.csv")}
    productivity = {
        (r["service_id"], r["component"]): float(r["most_likely"] or r["median"])
        for r in demo.read_csv("parameters/values.csv")
        if r["parameter"] == "productivity"
    }
    levels = {"declared", "facility_data", "regulatory", "expert"}
    weekly_hours = {
        "Mo-Fr 08:00-20:00; Sa 09:00-13:00": 64,
        "Mo-Fr 08:00-20:00": 60,
        "Mo-Fr 14:00-21:00": 35,
        "Mo-Sa 08:00-16:00": 48,
        "Mo-Fr 08:00-18:00": 50,
    }
    over = []
    for r in rows:
        assert float(r["staff_hours_week"]) > 0
        assert {r["places_source"], r["staff_source"], r["hours_source"]} <= levels
        assert r["declared_source"] in levels | {""}
        assert bool(r["declared_source"]) == bool(r["declared_max_week"])
        inputs = {
            "places": float(r["places"]),
            "staff_hours": float(r["staff_hours_week"]),
            "opening_hours": weekly_hours[r["opening_hours"]],
        }
        used = [c for c in inputs if config[r["service_id"]][f"uses_{c}"] == "true"]
        rule = min(inputs[c] * productivity[(r["service_id"], c)] for c in used)
        if float(r["throughput"]) > rule:
            over.append((r["facility_id"], r["service_id"], rule))
    assert over == [("F2", "S-SD", 90.0)]


def test_elevation_on_every_node_and_one_flight_of_steps() -> None:
    """OQ-36, R13 in the demo (DP-001, #63): placeholder elevations and a stairway on foot.

    E10 winds up the slope from F2 to A6 (900 m, cars and people on foot); E14 is a straight
    flight of steps between the same places (500 m), for people on foot only.
    """
    nodes = demo.read_csv("network_nodes.csv")
    assert all(float(n["elevation_m"]) >= 0 for n in nodes)
    elevation = {n["node_id"]: float(n["elevation_m"]) for n in nodes}
    assert elevation["N-A6"] - elevation["N-F2"] == 40
    edges = {(e["edge_id"], e["mode"]): e for e in demo.read_csv("network_edges.csv")}
    assert [k for k, e in edges.items() if e["steps"] == "true"] == [("E14", "walk")]
    car = edges["E14", "car"]
    assert (car["travel_time_min"], car["travel_time_tf_min"]) == ("", "")  # no car on steps
    assert (edges["E10", "walk"]["length_m"], edges["E14", "walk"]["length_m"]) == ("900", "500")


def test_avoiding_the_steps_takes_the_road() -> None:
    """On foot A6 reaches F2 in 5.59 min down the steps; avoiding them, in 9.24 min by the road.

    On flat ground these are 6 and 10.8 min; the road drops 40 m in 900 m, the steps in 500 m
    (OQ-36). Up again: 7.94 and 12.62 min.
    """
    times = {
        (r["scenario_id"], r["mode"], r["direction"], r["unit_id"], r["facility_id"]): float(
            r["travel_time_min"]
        )
        for r in demo.read_csv("hand_check_travel_times.csv")
    }
    assert times["baseline", "walk", "to_facility", "A6", "F2"] == pytest.approx(5.594, abs=1e-3)
    assert times["baseline", "walk", "from_facility", "A6", "F2"] == pytest.approx(7.939, abs=1e-3)
    assert times["steps_avoided", "walk", "to_facility", "A6", "F2"] == pytest.approx(
        9.244, abs=1e-3
    )
    up = times["steps_avoided", "walk", "from_facility", "A6", "F2"]
    assert up == pytest.approx(12.618, abs=1e-3)
    assert times["baseline", "car", "to_facility", "A6", "F2"] == pytest.approx(1.8)
    assert not any(k[0] == "steps_avoided" and k[1] == "car" for k in times)


def test_demo_network_is_physically_possible() -> None:
    """Synthetic data must be realistic (AGENTS.md, Data and privacy rules).

    Two checks a person would otherwise make by eye: a flight of steps carries no cars, and no
    edge is shorter than the straight line between its ends (a winding road may be longer).
    """
    nodes = {
        n["node_id"]: (float(n["x"]), float(n["y"])) for n in demo.read_csv("network_nodes.csv")
    }
    for e in demo.read_csv("network_edges.csv"):
        if e.get("steps") == "true":
            car = [
                c
                for c in demo.read_csv("network_edges.csv")
                if c["edge_id"] == e["edge_id"] and c["mode"] == "car"
            ]
            assert all(not c["travel_time_min"] and not c["travel_time_tf_min"] for c in car), e
        (x0, y0), (x1, y1) = nodes[e["from_node_id"]], nodes[e["to_node_id"]]
        assert float(e["length_m"]) >= math.hypot(x1 - x0, y1 - y0) - 1e-6, e
