#!/usr/bin/env python3
"""Hand-computed known answers of ``paper1-service-gap`` on demo package 1.0.0 (Spec 01 §9).

Standard library only and independent of ``core``: the arithmetic of Spec 01 written out step
by step, like the hand-check travel-time table. Every parameter takes its **central value**
(PERT and triangular: most likely; Beta: mean; lognormal: median; fixed: the value), as in the
demand check of #67. Walking times come from the package's hand-check table; car times are
searched here on the package's edges with traffic and parking (OQ-53, #204).

Steps (Spec 01 §4.3):

0. Car times (R11; OQ-53): each edge's car minutes times the traffic factor of its zone type,
   the shortest path on those minutes, then the parking minutes of the destination's zone type
   once (the facility for residents' trips, the unit for staff trips). Walking times (R13;
   OQ-36): each edge's minutes on flat ground times ``exp(3.5·(|S + 0.05| − 0.05))`` with the
   slope ``S`` of the direction walked, the shortest path each way, then the mean of the way
   there and the way back, the same for residents and staff.
1. ``w(T) = [exp(-½ (T/T₀)²) - exp(-½)] / [1 - exp(-½)]`` for ``T ≤ T₀``, else 0 (OQ-3).
2. Residents travel: ``car`` class weight = max(car, walk); ``no_car`` = walk (no public
   transport, R11). Staff travel (facility → unit): max over walk and car with the staff ``T₀``,
   the same for every group and class (R12).
3. ``D = Pop · r · k``; ``D^car = D · a``, ``D^no_car = D · (1 - a)`` (R6, R11).
4. ``C = min over components (input · productivity) · availability`` (R15, R17).
5. ``R_f = C_f / Σ_i Σ_κ D_i^{ALL,κ} · w_if^{ALL,κ}`` over all units; supply
   ``S_i^{g,κ} = Σ_f R_f · D_i^{g,κ} · w_if^{g,κ}`` (R19).
6. Gap per class ``max(0, D - S)``, group gap = their sum, ratio = gap / D (R21, R22).
7. Demand coverage ``Σ_f R_f · w_if^{g,m}`` with the weight of mode ``m`` alone for services
   residents travel to, and with the staff weight for staff-travel services; facility coverage
   ``R_f``, empty when no demand reaches the facility (R14, R20; OQ-46).

Origins (R13a, OQ-51; #194): the package's ``origins`` layer gives each unit's demand points
with their shares of its residents. Walking and car times are searched from each origin's
node; an origin's demand is its unit's times its share; all origins compete in step 5; a unit's
supply and gap are the sums over its origins, its demand coverage their share-weighted mean.

Writes ``core/tests/fixtures/paper1_known_answers.csv`` and
``core/tests/fixtures/paper1_known_facility_coverage.csv`` (with the origins), and the same with
one point per unit (``*_one_point.csv``: walking times from the hand-check table, as before
origins), which a package without origins must reproduce. ``*_cutoff.csv`` has the same cells as
the first two with the plain cut-off instead of step 1's curve: ``w(T) = 1`` for ``T ≤ T₀``, else
0 (R10, OQ-3; the comparison form of the run option ``w_form``). ``*_flat.csv`` has the cells of
the first with every slope left out, which a package without slope must reproduce (OQ-36): the
values the model gave before slope existed. ``--check`` exits 1 if any differs.
"""

from __future__ import annotations

import csv
import heapq
import io
import math
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "data" / "synthetic" / "packages" / "demo-1.0.0"
OUT = ROOT / "core" / "tests" / "fixtures" / "paper1_known_answers.csv"
OUT_FACILITY = ROOT / "core" / "tests" / "fixtures" / "paper1_known_facility_coverage.csv"
OUT_ONE = ROOT / "core" / "tests" / "fixtures" / "paper1_known_answers_one_point.csv"
OUT_FACILITY_ONE = ROOT / "core" / "tests" / "fixtures" / "paper1_known_facility_coverage_one_point.csv"
OUT_CUTOFF = ROOT / "core" / "tests" / "fixtures" / "paper1_known_answers_cutoff.csv"
OUT_FLAT = ROOT / "core" / "tests" / "fixtures" / "paper1_known_answers_flat.csv"
OUT_FACILITY_CUTOFF = ROOT / "core" / "tests" / "fixtures" / "paper1_known_facility_coverage_cutoff.csv"
ALL = "ALL"
CLASSES = ("car", "no_car")
DAYS = {"Mo": 0, "Tu": 1, "We": 2, "Th": 3, "Fr": 4, "Sa": 5, "Su": 6}


def rows(name: str) -> list[dict[str, str]]:
    with (PKG / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def central(r: dict[str, str]) -> float:
    family = r["family"]
    if family in ("pert", "triangular"):
        return float(r["most_likely"])
    if family == "beta":
        return float(r["alpha"]) / (float(r["alpha"]) + float(r["beta"]))
    if family == "lognormal":
        return float(r["median"])
    return float(r["value"])


KEYS = ("group_id", "service_id", "mode", "component", "area_id", "facility_id", "zone_type")
PARAMS = rows("parameters/values.csv")


def param(name: str, *, unit: str = "", municipality: str = "", **cell: str) -> float:
    """The most specific matching row (ADR 0021): facility, area (unit 2, municipality 1),
    service, group. ``ALL`` matches only the all-residents cell."""
    best, value = None, None
    for r in PARAMS:
        if r["parameter"] != name:
            continue
        if any(r.get(k) and r[k] != cell.get(k, "") for k in KEYS if k != "area_id"):
            continue
        area = 2 if r["area_id"] and r["area_id"] == unit else 1 if r["area_id"] and r["area_id"] == municipality else 0
        if r["area_id"] and area == 0:
            continue
        rank = (bool(r["facility_id"]), area, bool(r["service_id"]), bool(r["group_id"]), bool(r.get("zone_type")))
        if best is None or rank > best:
            best, value = rank, central(r)
    if value is None:
        raise LookupError(f"{name}: no row for {cell}")
    return value


def zone_param(name: str, zone: str | None, default: float) -> float:
    """Traffic factor or parking minutes of a zone type (OQ-53): its row, else the row for the
    whole area, else ``default`` (factor 1, 0 minutes)."""
    try:
        return param(name, zone_type=zone or "")
    except LookupError:
        return default


def car_times(
    db: sqlite3.Connection,
    direction: str,
    units: list[str],
    facilities: list[str],
    *,
    park: bool = True,
    nodes: dict[str, str] | None = None,
    zones: dict[str, str] | None = None,
) -> dict[tuple[str, str], float]:
    """Car minutes with traffic between every unit and facility, with parking at the
    destination unless ``park`` is false (the way back of the nearest-facility table; step 0)."""
    graph: dict[str, list[tuple[str, float]]] = {}
    for a, b, there, back, zone in db.execute(
        "SELECT from_node_id, to_node_id, travel_time_car_min, travel_time_car_tf_min, zone_type FROM network_edges"
    ):
        k = zone_param("traffic_factor", zone, 1.0)
        for start, end, minutes in ((a, b, there), (b, a, back)):
            if minutes is None:
                continue
            if direction == "to_facility":  # search from the facility on the reversed graph
                start, end = end, start
            graph.setdefault(start, []).append((end, minutes * k))
    unit_node = nodes or dict(db.execute("SELECT unit_id, centroid_node_id FROM spatial_units"))
    unit_zone = zones or dict(db.execute("SELECT unit_id, zone_type FROM spatial_units"))
    facility_node = dict(db.execute("SELECT facility_id, node_id FROM facilities"))
    facility_zone = dict(db.execute("SELECT facility_id, zone_type FROM facilities"))
    out = {}
    for f in facilities:
        best: dict[str, float] = {}
        heap = [(0.0, facility_node[f])]
        while heap:
            d, node = heapq.heappop(heap)
            if node in best:
                continue
            best[node] = d
            for nxt, minutes in graph.get(node, []):
                if nxt not in best:
                    heapq.heappush(heap, (d + minutes, nxt))
        for u in units:
            if unit_node[u] in best:
                zone = facility_zone[f] if direction == "to_facility" else unit_zone[u]
                out[(u, f)] = best[unit_node[u]] + (zone_param("parking_min", zone, 0.0) if park else 0.0)
    return out


def walk_times(
    db: sqlite3.Connection,
    direction: str,
    nodes: dict[str, str],
    facilities: list[str],
    *,
    flat: bool = False,
) -> dict[tuple[str, str], float]:
    """Walking minutes one way between every point and facility, with the slope (step 0)
    unless ``flat``."""
    graph: dict[str, list[tuple[str, float]]] = {}
    for a, b, there, back, slope in db.execute(
        "SELECT from_node_id, to_node_id, travel_time_walk_min, travel_time_walk_tf_min, slope_pct FROM network_edges"
    ):
        for start, end, minutes, s in ((a, b, there, slope), (b, a, back, -slope)):
            if minutes is None:
                continue
            if not flat:
                minutes *= math.exp(3.5 * (abs(s / 100 + 0.05) - 0.05))
            if direction == "to_facility":
                start, end = end, start
            graph.setdefault(start, []).append((end, minutes))
    facility_node = dict(db.execute("SELECT facility_id, node_id FROM facilities"))
    out = {}
    for f in facilities:
        best: dict[str, float] = {}
        heap = [(0.0, facility_node[f])]
        while heap:
            d, node = heapq.heappop(heap)
            if node in best:
                continue
            best[node] = d
            for nxt, minutes in graph.get(node, []):
                if nxt not in best:
                    heapq.heappush(heap, (d + minutes, nxt))
        for p, node in nodes.items():
            if node in best:
                out[(p, f)] = best[node]
    return out


def gaussian(t: float, t0: float) -> float:
    if t > t0:
        return 0.0
    edge = math.exp(-0.5)
    return (math.exp(-0.5 * (t / t0) ** 2) - edge) / (1 - edge)


def plain_cutoff(t: float, t0: float) -> float:
    return 1.0 if t <= t0 else 0.0


def weekly_hours(text: str) -> float:
    """Hours per week of patterns like ``Mo-Fr 08:00-20:00; Sa 09:00-13:00``."""
    total = 0.0
    for rule in text.split("; "):
        days, span = rule.split(" ")
        first, _, last = days.partition("-")
        start, end = span.split("-")
        minutes = (int(end[:2]) * 60 + int(end[3:])) - (int(start[:2]) * 60 + int(start[3:]))
        total += (DAYS[last or first] - DAYS[first] + 1) * minutes / 60
    return total


def compute(
    use_origins: bool = True, weight: Callable[[float, float], float] = gaussian, flat: bool = False
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    db = sqlite3.connect(f"file:{PKG / 'layers.gpkg'}?mode=ro", uri=True)
    unit_rows = db.execute("SELECT unit_id, municipality_id, role FROM spatial_units ORDER BY unit_id").fetchall()
    created = __import__("json").loads((PKG / "manifest.json").read_text("utf-8"))["created"]
    open_facilities = sorted(
        f for f, valid_to in db.execute("SELECT facility_id, valid_to FROM facilities")
        if valid_to is None or valid_to > created
    )
    units = [u for u, _, _ in unit_rows]
    municipality = {u: m for u, m, _ in unit_rows}
    core = [u for u, _, role in unit_rows if role == "core"]
    groups = sorted(r["group_id"] for r in rows("tables/groups.csv"))
    lenses = [ALL, *groups]
    services = sorted(r["service_id"] for r in rows("tables/services.csv"))
    config = {r["service_id"]: r for r in rows("parameters/services.csv")}
    total = {r["unit_id"]: float(r["population"]) for r in rows("tables/total_population.csv")}
    by_group = {(r["unit_id"], r["group_id"]): float(r["population"]) for r in rows("tables/population.csv")}
    # Demand points: the origins of each unit, or the unit itself with share 1 (R13a).
    has_layer = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'origins'").fetchone()
    if use_origins and has_layer:
        origin_rows = db.execute(
            "SELECT origin_id, unit_id, node_id, population_share FROM origins ORDER BY unit_id, origin_id"
        ).fetchall()
        point_unit = {o: u for o, u, _, _ in origin_rows}
        point_node = {o: n for o, _, n, _ in origin_rows}
        point_share = {o: float(sh) for o, _, _, sh in origin_rows}
    else:
        node_of = dict(db.execute("SELECT unit_id, centroid_node_id FROM spatial_units"))
        point_unit = {u: u for u in units}
        point_node = {u: node_of[u] for u in units}
        point_share = {u: 1.0 for u in units}
    unit_zone = dict(db.execute("SELECT unit_id, zone_type FROM spatial_units"))
    point_zone = {p: unit_zone[u] for p, u in point_unit.items()}
    points = list(point_unit)
    times: dict[tuple[str, str, str, str], float] = {}
    for direction in ("to_facility", "from_facility"):
        if use_origins and has_layer:
            for (p, f), minutes in walk_times(
                db, direction, point_node, open_facilities, flat=flat
            ).items():
                times[(direction, "walk", p, f)] = minutes
        found = car_times(db, direction, points, open_facilities, nodes=point_node, zones=point_zone)
        for (p, f), minutes in found.items():
            times[(direction, "car", p, f)] = minutes
    if not (use_origins and has_layer):
        for r in rows("checks/hand_check_travel_times.csv"):
            if r["closed_edges"] == "" and r["mode"] == "walk":
                times[(r["direction"], r["mode"], r["unit_id"], r["facility_id"])] = float(r["travel_time_min"])
    # On foot the mean of the way there and the way back, for residents and staff (step 0).
    for p in points:
        for f in open_facilities:
            ways = [("to_facility", "walk", p, f), ("from_facility", "walk", p, f)]
            mean = sum(times[w] for w in ways) / 2
            times.update(dict.fromkeys(ways, mean))

    # Capacity per facility and service (step 4).
    capacity: dict[tuple[str, str], float] = {}
    for r in rows("tables/facility_services.csv"):
        f, s = r["facility_id"], r["service_id"]
        if f not in open_facilities:
            continue
        inputs = {
            "places": float(r["places"]),
            "staff_hours": float(r["staff_hours_week"]),
            "opening_hours": weekly_hours(r["opening_hours"]),
        }
        used = [c for c in inputs if config[s][f"uses_{c}"] == "true"]
        rule = min(inputs[c] * param("productivity", service_id=s, component=c) for c in used)
        capacity[(f, s)] = rule * param("availability", facility_id=f, service_id=s)

    def w(u: str, f: str, g: str, s: str, k: str) -> float:
        if config[s]["who_travels"] == "staff":
            return max(
                weight(times.get(("from_facility", m, u, f), math.inf), param("t0_staff", mode=m, service_id=s))
                for m in ("walk", "car")
            )
        walk = weight(times.get(("to_facility", "walk", u, f), math.inf), param("t0", mode="walk", group_id=g, service_id=s))
        car = weight(times.get(("to_facility", "car", u, f), math.inf), param("t0", mode="car", group_id=g, service_id=s))
        return max(car, walk) if k == "car" else walk

    def w_mode(u: str, f: str, g: str, s: str, m: str) -> float:
        """Weight of residents by one mode alone (R14)."""
        return weight(times.get(("to_facility", m, u, f), math.inf), param("t0", mode=m, group_id=g, service_id=s))

    def demand(point: str, g: str, s: str, k: str) -> float:
        u = point_unit[point]
        where = {"unit": u, "municipality": municipality[u]}
        pop = point_share[point] * (total[u] if g == ALL else by_group[(u, g)])
        d = pop * param("demand_rate", group_id=g, service_id=s, **where) * param("intensity", group_id=g, service_id=s)
        a = param("car_access_share", group_id=g, **where)
        return d * a if k == "car" else d * (1 - a)

    out = []
    facility_out = []
    for s in services:
        offering = [f for f in open_facilities if (f, s) in capacity]
        ratio = {}
        for f in offering:  # step 5, step 1 of 2SFCA: all residents of all units
            load = sum(demand(p, ALL, s, k) * w(p, f, ALL, s, k) for p in points for k in CLASSES)
            ratio[f] = capacity[(f, s)] / load if load > 0 else 0.0
            facility_out.append({"facility_id": f, "service_id": s, "value": f"{ratio[f]:.6f}" if load > 0 else ""})
        for u in core:
            own = [p for p in points if point_unit[p] == u]
            for g in lenses:
                d = {k: 0.0 for k in CLASSES}
                sup = {k: 0.0 for k in CLASSES}
                gap = {k: 0.0 for k in CLASSES}
                for p in own:  # supply and gap per origin and class, summed to the unit
                    for k in CLASSES:
                        dp = demand(p, g, s, k)
                        sp = sum(ratio[f] * dp * w(p, f, g, s, k) for f in offering)
                        d[k] += dp
                        sup[k] += sp
                        gap[k] += max(0.0, dp - sp)
                total_d = sum(d.values())
                values = {
                    "estimated_demand": total_d,
                    "supply": sum(sup.values()),
                    "service_gap": sum(gap.values()),
                    "service_gap_ratio": sum(gap.values()) / total_d if total_d > 0 else float("nan"),
                    "service_gap_car": gap["car"],
                    "service_gap_no_car": gap["no_car"],
                }
                # Demand coverage: the share-weighted mean over the origins (OQ-46 decision 4).
                if config[s]["who_travels"] == "staff":  # the same weight in both classes
                    values["accessibility_staff"] = sum(
                        point_share[p] * sum(ratio[f] * w(p, f, g, s, "car") for f in offering) for p in own
                    )
                else:
                    for m in ("walk", "car"):
                        values[f"accessibility_{m}"] = sum(
                            point_share[p] * sum(ratio[f] * w_mode(p, f, g, s, m) for f in offering)
                            for p in own
                        )
                for indicator, v in values.items():
                    out.append({"unit_id": u, "group_id": g, "service_id": s, "indicator": indicator, "value": f"{v:.6f}"})
    return out, facility_out


def render(table: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(table[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    return buf.getvalue()


def main() -> int:
    cells, facilities = compute()
    one_cells, one_facilities = compute(use_origins=False)
    cut_cells, cut_facilities = compute(weight=plain_cutoff)
    flat_cells, _ = compute(flat=True)
    outputs = {
        OUT: render(cells),
        OUT_FACILITY: render(facilities),
        OUT_ONE: render(one_cells),
        OUT_FACILITY_ONE: render(one_facilities),
        OUT_CUTOFF: render(cut_cells),
        OUT_FACILITY_CUTOFF: render(cut_facilities),
        OUT_FLAT: render(flat_cells),
    }
    if "--check" in sys.argv[1:]:
        stale = [p for p, text in outputs.items() if not p.exists() or p.read_text("utf-8") != text]
        for p in stale:
            print(f"{p.relative_to(ROOT)} is stale: run python3 scripts/paper1_known_answers.py")
        return 1 if stale else 0
    for p, text in outputs.items():
        p.write_text(text, "utf-8")
        print(f"wrote {p.relative_to(ROOT)} ({text.count(chr(10)) - 1} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
