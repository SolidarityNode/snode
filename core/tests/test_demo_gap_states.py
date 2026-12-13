"""Every gap state occurs on the demo, so a BBN learned from its draws has something to explain.

Spec 01 R25, R26 and §9 (demo known answers); OQ-4, OQ-7; DP-001 (#219). The chain of #66–#70 runs
on the demo with 2,000 joint draws and a fixed seed; each draw's gap ratio of every core unit is
classified with the thresholds 10 % and 30 % (OQ-7, provisional). For each group and service,
Low, Medium and High each occur in at least 10 % of the core-unit draws. Values are placeholders.
"""

from __future__ import annotations

import numpy as np
import pytest

from tests.fixtures.demo_chain import ALL, GROUPS, DemoChain, run_demo_chain

THRESHOLDS = (0.10, 0.30)
MIN_SHARE = 0.10


@pytest.fixture(scope="module")
def chain() -> DemoChain:
    return run_demo_chain(n_samples=2_000, seed=2026)


@pytest.mark.parametrize("group", [ALL, *GROUPS])
@pytest.mark.parametrize("service", ["S-HC", "S-SD"])
def test_every_gap_state_occurs_in_the_demo_draws(
    chain: DemoChain, group: str, service: str
) -> None:
    ratio = chain.gap.gap_ratio.to_dataarray().sel(group=group, service=service).to_numpy()
    assert not np.isnan(ratio).any()  # every core unit has demand for every service
    states = np.digitize(ratio.ravel(), THRESHOLDS)  # 0 Low, 1 Medium, 2 High
    shares = np.bincount(states, minlength=3) / states.size
    assert (shares >= MIN_SHARE).all(), f"{group} {service}: Low/Medium/High = {shares.round(3)}"
