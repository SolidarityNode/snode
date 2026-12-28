#!/usr/bin/env python3
"""Hand-computed known answers with several origins per spatial unit (OQ-51, R13a; #193).

Standard library only and independent of ``core``, on the synthetic demo dataset
(``data/synthetic/demo``, all four facilities), at the **central values** of the parameter set
(PERT and triangular: most likely; Beta: mean; lognormal: median; fixed: the value).

The steps of ``paper1_known_answers.py`` (Spec 01 §4.3), with the origins of each unit as the
demand points (R13a, OQ-51 decision):

1. travel times by Dijkstra on the demo network from each origin's node (to the facility for
   services residents travel to; from the facility for staff-travel services); on foot each edge's
   minutes on flat ground times ``exp(3.5·(|S + 0.05| − 0.05))`` with the slope ``S`` of the
   direction walked, and the mean of the way there and the way back (R13; OQ-36);
2. ``w(T)`` per origin, never on a mean time of the unit;
3. demand of an origin = demand of its unit × the origin's share of the unit's residents (the
   same shares for every group);
4. 2SFCA with all residents of all origins competing; supply and gap per origin and class;
5. the unit's gap is the sum of its origins' gaps.

For comparison, each unit's gap is also computed with one point per unit (its node), as before
#193: the column ``gap_one_point`` of the unit rows.

Writes ``core/tests/fixtures/origins_known_answers.csv``; ``--check`` exits 1 if it differs.
"""

from __future__ import annotations

import csv
import heapq
import io
import math
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "synthetic" / "demo"
OUT = ROOT / "core" / "tests" / "fixtures" / "origins_known_answers.csv"
ALL = "ALL"
CLASSES = ("car", "no_car")
MODES = ("walk", "car")
DAYS = {"Mo": 0, "Tu": 1, "We": 2, "Th": 3, "Fr": 4, "Sa": 5, "Su": 6}
KEYS = ("group_id", "service_id", "mode", "component", "area_id", "facility_id")


def rows(name: str) -> list[dict[str, str]]:
    with (DEMO / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def layer(name: str) -> list[dict[str, object]]:
    db = sqlite3.connect(f"file:{DEMO / 'demo.gpkg'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return [{k: r[k] for k in r.keys() if k != "geom"} for r in db.execute(f'SELECT * FROM "{name}"')]  # noqa: SIM118


def central(r: dict[str, str]) -> float:
    family = r["family"]
    if family in ("pert", "triangular"):
        return float(r["most_likely"])
    if family == "beta":
        return float(r["alpha"]) / (float(r["alpha"]) + float(r["beta"]))
    if family == "lognormal":
        return float(r["median"])
    return float(r["value"])


PARAMS = rows("parameters/values.csv")


def param(name: str, *, unit: str = "", municipality: str = "", **cell: str) -> float:
    """The most specific matching row (ADR 0021); ``ALL`` matches only the all-residents cell."""
    best, value = None, None
    for r in PARAMS:
        if r["parameter"] != name:
            continue
        if any(r[k] and r[k] != cell.get(k, "") for k in KEYS if k != "area_id"):
            continue
        area = 2 if r["area_id"] and r["area_id"] == unit else 1 if r["area_id"] and r["area_id"] == municipality else 0
        if r["area_id"] and area == 0:
            continue
        rank = (bool(r["facility_id"]), area, bool(r["service_id"]), bool(r["group_id"]))
        if best is None or rank > best:
            best, value = rank, central(r)
    if value is None:
        raise LookupError(f"{name}: no row for {cell}")
    return value


def weight(t: float, t0: float) -> float:
    if t > t0:
        return 0.0
    edge = math.exp(-0.5)
    return (math.exp(-0.5 * (t / t0) ** 2) - edge) / (1 - edge)


def weekly_hours(text: str) -> float:
    total = 0.0
    for part in text.split("; "):
        days, span = part.split(" ")
        first, last = (days.split("-") + [days])[:2] if "-" in days else (days, days)
        start, end = span.split("-")
        minutes = (int(end[:2]) * 60 + int(end[3:])) - (int(start[:2]) * 60 + int(start[3:]))
        total += (DAYS[last] - DAYS[first] + 1) * minutes / 60
    return total


def graph(mode: str) -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list[tuple[str, float]]] = {}

    def k(slope_pct: float) -> float:
        return math.exp(3.5 * (abs(slope_pct / 100 + 0.05) - 0.05)) if mode == "walk" else 1.0

    for e in rows("network_edges.csv"):
        if e["mode"] != mode:
            continue
        if e["travel_time_min"]:
            out.setdefault(e["from_node_id"], []).append(
                (e["to_node_id"], float(e["travel_time_min"]) * k(float(e["slope_pct"])))
            )
        if e["travel_time_tf_min"]:
            out.setdefault(e["to_node_id"], []).append(
                (e["from_node_id"], float(e["travel_time_tf_min"]) * k(-float(e["slope_pct"])))
            )
    return out


def reverse(g: dict[str, list[tuple[str, float]]]) -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list[tuple[str, float]]] = {}
    for a, nexts in g.items():
        for b, t in nexts:
            out.setdefault(b, []).append((a, t))
    return out


def dijkstra(g: dict[str, list[tuple[str, float]]], source: str) -> dict[str, float]:
    best: dict[str, float] = {}
    heap = [(0.0, source)]
    while heap:
        d, n = heapq.heappop(heap)
        if n in best:
            continue
        best[n] = d
        for m, t in g.get(n, []):
            if m not in best:
                heapq.heappush(heap, (d + t, m))
    return best


def compute() -> list[dict[str, str]]:
    units = {str(u["unit_id"]): u for u in layer("spatial_units")}
    core = sorted(u for u, p in units.items() if p["role"] == "core")
    facility_node = {str(f["facility_id"]): str(f["node_id"]) for f in layer("facilities")}
    origins_by_unit: dict[str, list[tuple[str, str, float]]] = {}
    for o in layer("origins"):
        origins_by_unit.setdefault(str(o["unit_id"]), []).append(
            (str(o["origin_id"]), str(o["node_id"]), float(o["population_share"]))  # type: ignore[arg-type]
        )
    one_point = {u: [(u, f"N-{u}", 1.0)] for u in units}
    groups = sorted(r["group_id"] for r in rows("groups.csv"))
    lenses = [ALL, *groups]
    services = sorted(r["service_id"] for r in rows("services.csv"))
    config = {r["service_id"]: r for r in rows("parameters/services.csv")}
    total = {r["unit_id"]: float(r["population"]) for r in rows("total_population.csv")}
    by_group = {(r["unit_id"], r["group_id"]): float(r["population"]) for r in rows("population.csv")}

    capacity: dict[tuple[str, str], float] = {}
    for r in rows("facility_services.csv"):
        f, s = r["facility_id"], r["service_id"]
        inputs = {
            "places": float(r["places"]),
            "staff_hours": float(r["staff_hours_week"]),
            "opening_hours": weekly_hours(r["opening_hours"]),
        }
        used = [c for c in inputs if config[s][f"uses_{c}"] == "true"]
        rule = min(inputs[c] * param("productivity", service_id=s, component=c) for c in used)
        capacity[(f, s)] = rule * param("availability", facility_id=f, service_id=s)

    to_facility = {m: reverse(graph(m)) for m in MODES}  # search from the facility backwards
    from_facility = {m: graph(m) for m in MODES}
    times: dict[tuple[str, str, str, str], float] = {}  # (direction, mode, node, facility)
    for f, fnode in facility_node.items():
        for m in MODES:
            for node, t in dijkstra(to_facility[m], fnode).items():
                times[("to", m, node, f)] = t
            for node, t in dijkstra(from_facility[m], fnode).items():
                times[("from", m, node, f)] = t
    for direction, m, node, f in list(times):  # on foot the mean of both ways
        if (direction, m) == ("to", "walk"):
            there, back = times[("to", m, node, f)], times[("from", m, node, f)]
            times[("to", m, node, f)] = times[("from", m, node, f)] = (there + back) / 2

    def w(node: str, f: str, g: str, s: str, k: str) -> float:
        if config[s]["who_travels"] == "staff":
            return max(
                weight(times.get(("from", m, node, f), math.inf), param("t0_staff", mode=m, service_id=s))
                for m in MODES
            )
        walk = weight(times.get(("to", "walk", node, f), math.inf), param("t0", mode="walk", group_id=g, service_id=s))
        car = weight(times.get(("to", "car", node, f), math.inf), param("t0", mode="car", group_id=g, service_id=s))
        return max(car, walk) if k == "car" else walk

    def demand(u: str, share: float, g: str, s: str, k: str) -> float:
        mun = str(units[u]["municipality_id"])
        where = {"unit": u, "municipality": mun}
        pop = total[u] if g == ALL else by_group[(u, g)]
        d = share * pop * param("demand_rate", group_id=g, service_id=s, **where) * param("intensity", group_id=g, service_id=s)
        if g != ALL and u not in core:
            return 0.0  # buffer units have no group results and only all residents compete (R1)
        a = param("car_access_share", group_id=g, **where)
        return d * a if k == "car" else d * (1 - a)

    def run(points: dict[str, list[tuple[str, str, float]]]) -> dict[tuple[str, str, str, str], tuple[float, float, float]]:
        """(point id, unit, lens, service) → (demand, supply, gap), gap summed over classes."""
        out = {}
        for s in services:
            offering = [f for f in sorted(facility_node) if (f, s) in capacity]
            ratio = {}
            for f in offering:
                load = sum(
                    demand(u, share, ALL, s, k) * w(node, f, ALL, s, k)
                    for u, pts in points.items()
                    for _, node, share in pts
                    for k in CLASSES
                )
                ratio[f] = capacity[(f, s)] / load if load > 0 else 0.0
            for u in core:
                for pid, node, share in points[u]:
                    for g in lenses:
                        d = {k: demand(u, share, g, s, k) for k in CLASSES}
                        sup = {k: sum(ratio[f] * d[k] * w(node, f, g, s, k) for f in offering) for k in CLASSES}
                        gap = sum(max(0.0, d[k] - sup[k]) for k in CLASSES)
                        out[(pid, u, g, s)] = (sum(d.values()), sum(sup.values()), gap)
        return out

    by_origin = run(origins_by_unit)
    by_unit = run(one_point)
    table = []
    for (pid, u, g, s), (d, sup, gap) in sorted(by_origin.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2], kv[0][3])):
        table.append({"unit_id": u, "origin_id": pid, "group_id": g, "service_id": s, "demand": f"{d:.6f}", "supply": f"{sup:.6f}", "gap": f"{gap:.6f}", "gap_one_point": ""})
    for u in core:
        for g in lenses:
            for s in services:
                parts = [v for (pid, uu, gg, ss), v in by_origin.items() if (uu, gg, ss) == (u, g, s)]
                one = by_unit[(u, u, g, s)]
                table.append({
                    "unit_id": u, "origin_id": "", "group_id": g, "service_id": s,
                    "demand": f"{sum(p[0] for p in parts):.6f}", "supply": f"{sum(p[1] for p in parts):.6f}",
                    "gap": f"{sum(p[2] for p in parts):.6f}", "gap_one_point": f"{one[2]:.6f}",
                })
    return table


def render(table: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["unit_id", "origin_id", "group_id", "service_id", "demand", "supply", "gap", "gap_one_point"],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(table)
    return buf.getvalue()


def main() -> int:
    text = render(compute())
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text("utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python3 scripts/origins_known_answers.py")
            return 1
        return 0
    OUT.write_text(text, "utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({text.count(chr(10)) - 1} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
