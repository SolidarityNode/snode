#!/usr/bin/env python3
"""Time and memory of ``paper1-service-gap`` with many origins per unit (#194; OQ-51 amended).

Synthetic only: demo package 1.0.0 with every unit split into ``K`` origins of equal share on
the demo's few unit nodes. The model merges a unit's origins on the same node (OQ-51 amended),
so on the demo the number of distinct points stays small; to measure memory per distinct
point, run it on a checkout before that merge or on a larger network. Measured on 2026-12-16
before the merge (3 facilities, 4 lenses, 2 services): about 2.8 MB per point at 1,000 draws
(800 points: 24 s, 2.3 GB). Prints seconds and peak memory (MB). Not part of the test suite.

Run: ``cd core && uv run python ../scripts/bench_origins.py [K ...]``.
"""

from __future__ import annotations

import dataclasses
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from solidaritynode_core.model import Origin  # noqa: E402
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap  # noqa: E402
from tests.fixtures import packages  # noqa: E402


def main() -> None:
    ks = [int(k) for k in sys.argv[1:]] or [1, 10, 50]
    area = packages.load("1.0.0")
    nodes = sorted({n for n in area.unit_nodes.values()})
    for k in ks:
        origins = tuple(
            Origin(f"{u.id}-{i}", u.id, nodes[(i + j) % len(nodes)], 1.0 / k)
            for j, u in enumerate(area.units)
            for i in range(k)
        )
        many = dataclasses.replace(area, origins=origins)
        for n in (200, 1000):
            start = time.perf_counter()
            run_paper1_service_gap(many, None, {"n_samples": n}, 1, lambda _: None)
            seconds = time.perf_counter() - start
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            print(f"K={k:4d} points={len(origins):5d} draws={n:5d}: {seconds:6.1f} s, peak {peak:7.0f} MB")


if __name__ == "__main__":
    main()
