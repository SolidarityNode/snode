"""The ``travel_time`` buffer rule (Spec 01 R2; OQ-28 decision 1; DP-003, DP-006; #74).

Hub demo network, car minutes: A3 -E03 3- F4 -E04 1- B1; A6 -E10 1.8- F2; A2 -E07 1- F1;
B2 -E06 4- A6; B1 -E23 4- D1; A4 -E21 4- C1. F4 is a facility of M-B, F1-F3 of M-A.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import onboard
from tests.hub.test_publish import _import_facilities, _package_dir, _publish


@pytest.fixture
def travel_settings(hub_settings: Any) -> Any:
    return hub_settings.model_copy(update={"hub_buffer_rule": "travel_time"})


def _area(db: Session, settings: Any, limit: float | None) -> None:
    from solidaritynode_backend.services.hub.publish import create_study_area

    create_study_area(db, settings, "study-area-a", "Study area A", ["M-A"], None, None, 1, limit)
    db.commit()


@pytest.fixture
def onboarded(
    hub_db: Session, travel_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> dict[str, Any]:
    record = onboard(hub_db, travel_settings, hub_worker, "M-A")
    onboard(hub_db, travel_settings, hub_worker, "M-B")
    _import_facilities(hub_db, travel_settings, "M-A", "facilities-M-A.csv")
    _import_facilities(hub_db, travel_settings, "M-B", "facilities-M-B.csv")
    return record


def test_base_step_loads_the_candidate_area(onboarded: dict[str, Any]) -> None:
    # 45 min at 130 km/h is 97.5 km: every demo municipality is a candidate.
    assert onboarded["status"] == "succeeded", onboarded["checks"]
    assert onboarded["parameters"]["buffer_time_limit_min"] == 45
    assert onboarded["outputs"]["area_municipalities"] == ["M-A", "M-B", "M-C", "M-D"]


def test_default_limit_keeps_b1_b2_and_f4(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    from solidaritynode_backend.services.packages import read_package

    _area(hub_db, travel_settings, None)
    content = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    m = content.manifest
    assert m["buffer"]["rule"] == "travel_time"
    assert m["buffer"]["time_limit_min"] == 45
    units = {u: p["role"] for u, (p, _) in content.features["spatial_units"].items()}
    assert {units["B1"], units["B2"]} == {"buffer"}
    f4 = content.features["facilities"]["HF-000004"][0]
    assert (f4["municipality_id"], f4["role"]) == ("M-B", "buffer")
    # Within 45 car minutes everything in the demo interacts: C and D compete too.
    assert m["study_area"]["buffer_municipalities"] == ["M-B", "M-C", "M-D"]


def test_short_limit_keeps_only_what_interacts(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    from solidaritynode_backend.services.packages import read_package

    # By hand, limit 3: A3 reaches F4 in 3, B1 reaches F4 in 1; B2 is 5.8 from F2 and 5 from
    # F4, D1 is 5 from F4, C1 is 4 from A4 where there is no facility: all out.
    _area(hub_db, travel_settings, 3)
    content = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    m = content.manifest
    assert m["buffer"]["time_limit_min"] == 3
    assert m["study_area"]["buffer_municipalities"] == ["M-B"]
    assert sorted(content.features["spatial_units"]) == [
        "A1",
        "A2",
        "A3",
        "A4",
        "A5",
        "A6",
        "B1",
    ]
    assert "HF-000004" in content.features["facilities"]
    # The route A3 -> F4 -> B1 is in the package network.
    assert {"E03", "E04"} <= set(content.features["network_edges"])
    assert "E06" not in content.features["network_edges"]  # A6-B2: B2 is out


def test_study_area_stores_its_limit_and_refuses_unknown_rules(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    from solidaritynode_backend.services.hub.common import HubError
    from solidaritynode_backend.services.hub.publish import create_study_area

    _area(hub_db, travel_settings, 30)
    row = hub_db.execute(
        text("SELECT buffer_rule, buffer_time_limit_min, buffer_distance_m FROM hub_study_areas")
    ).one()
    assert tuple(row) == ("travel_time", 30, None)
    with pytest.raises(HubError):
        create_study_area(hub_db, travel_settings, "x-1", "X", ["M-A"], "radius", None, 1)
    hub_db.rollback()
