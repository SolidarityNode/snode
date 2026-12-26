"""The engine behind ``core.bayes`` for Papers 2 to 4 (ADR 0004): exact and offline.

No model uses it yet (OQ-4, amended 2026-12-26); these are the ADR's two conditions on the pinned
version: its answers equal exact enumeration with NumPy, and it never opens a network connection.
"""

from __future__ import annotations

import socket
import warnings

import numpy as np
import pytest


def test_pgmpy_equals_exact_enumeration_without_a_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``P(a | c)`` in the network a → b, (a, b) → c, against the sum over the joint."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the engine opened a network connection")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    with warnings.catch_warnings():
        # pgmpy 1.1.2 announces a renamed estimator on import; core does not use it.
        warnings.simplefilter("ignore", FutureWarning)
        from pgmpy.factors.discrete import TabularCPD
        from pgmpy.inference import VariableElimination
        from pgmpy.models import DiscreteBayesianNetwork

    rng = np.random.default_rng(1)
    a = rng.dirichlet(np.ones(3))
    b = rng.dirichlet(np.ones(3), size=3).T  # b given a
    c = rng.dirichlet(np.ones(3), size=9).T  # c given (a, b)
    model = DiscreteBayesianNetwork([("a", "b"), ("a", "c"), ("b", "c")])
    model.add_cpds(
        TabularCPD("a", 3, a[:, None]),
        TabularCPD("b", 3, b, evidence=["a"], evidence_card=[3]),
        TabularCPD("c", 3, c, evidence=["a", "b"], evidence_card=[3, 3]),
    )
    assert model.check_model()
    joint = np.einsum("a,ba,cab->cab", a, b, c.reshape(3, 3, 3))
    for state in range(3):
        answer = VariableElimination(model).query(["a"], evidence={"c": state}, show_progress=False)
        expected = joint[state].sum(axis=1) / joint[state].sum()
        assert answer.values == pytest.approx(expected, abs=1e-12)
