"""The ``travel_time`` buffer rule (Spec 01 R2; OQ-28 decision 1; DP-003, DP-006; #74)
and where its limit comes from (#307).

Hub demo network, car minutes: A3 -E03 3- F4 -E04 1- B1; A6 -E10 1.8- F2; A2 -E07 1- F1;
B2 -E06 4- A6; B1 -E23 4- D1; A4 -E21 4- C1. F4 is a facility of M-B, F1-F3 of M-A.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import hub_login, onboard
from tests.hub.test_parameters import BASE, VALUES, _body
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


def _assert_no_road_without_its_municipality(content: Any) -> None:
    study_area = content.manifest["study_area"]
    listed = {*study_area["core_municipalities"], *study_area["buffer_municipalities"]}
    assert set(content.features["municipalities"]) == listed
    for layer in ("network_nodes", "network_edges"):
        assert {p["municipality_id"] for p, _ in content.features[layer].values()} <= listed


def test_a_study_area_without_any_facility_is_published(
    hub_db: Session, travel_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    """#366: only roads of the neighbours are kept, and their municipalities come with them."""
    from solidaritynode_backend.services.hub.publish import list_study_areas
    from solidaritynode_backend.services.packages import read_package

    onboard(hub_db, travel_settings, hub_worker, "M-A")
    onboard(hub_db, travel_settings, hub_worker, "M-B")
    _area(hub_db, travel_settings, None)
    content = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    assert content.features["facilities"] == {}
    assert sorted(content.features["spatial_units"]) == ["A1", "A2", "A3", "A4", "A5", "A6"]
    # Every demo node is within 45 car minutes of A.
    assert {"N-B1", "N-C1", "N-D1"} <= set(content.features["network_nodes"])
    neighbours = ["M-B", "M-C", "M-D"]
    assert content.manifest["study_area"]["buffer_municipalities"] == neighbours
    assert content.manifest["coverage"]["M-B"]["facilities"]["status"] == "missing"
    _assert_no_road_without_its_municipality(content)
    card = list_study_areas(hub_db, travel_settings)[0]
    assert card["buffer_municipalities"] == neighbours
    assert card["update_available"] is False


def test_a_road_into_a_neighbour_brings_its_municipality_only(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    """#366, by hand with limit 4: C1 is 4 car minutes from A4 (E21), so its node is on a route
    within the limit; A4 has no facility, so C1 is farther than 4 from every facility: out."""
    from solidaritynode_backend.services.packages import read_package

    _area(hub_db, travel_settings, 4)
    content = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    assert "N-C1" in content.features["network_nodes"]
    assert "E21" in content.features["network_edges"]  # the route A4-C1 stays complete
    owners = {
        p["municipality_id"]
        for layer in ("spatial_units", "facilities")
        for p, _ in content.features[layer].values()
    }
    assert owners == {"M-A", "M-B"}
    assert content.manifest["study_area"]["buffer_municipalities"] == ["M-B", "M-C"]
    assert content.features["municipalities"]["M-C"][0]["role"] == "buffer"
    _assert_no_road_without_its_municipality(content)


@pytest.mark.parametrize("rule", ["whole_neighbouring_municipalities", "distance"])
def test_the_other_rules_keep_the_municipality_of_a_node_too(
    hub_db: Session,
    travel_settings: Any,
    hub_worker: Any,
    onboarded: dict[str, Any],
    rule: str,
) -> None:
    """#366: a node inside a kept unit may belong to a municipality the rule does not choose."""
    from solidaritynode_backend.services.hub.publish import create_study_area
    from solidaritynode_backend.services.packages import read_package

    hub_db.execute(
        text(
            "UPDATE hub_features SET municipality_id = 'M-D' "
            "WHERE layer = 'network_nodes' AND feature_id = 'N-A1'"
        )
    )
    create_study_area(hub_db, travel_settings, "study-area-a", "A", ["M-A"], rule, 1, 1)
    hub_db.commit()
    content = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    assert "M-D" in content.manifest["study_area"]["buffer_municipalities"]
    units = content.features["spatial_units"].values()
    assert "M-D" not in {p["municipality_id"] for p, _ in units}
    _assert_no_road_without_its_municipality(content)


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


# --- Where the limit comes from (#307) ------------------------------------------------------

CAR_T0 = "t0,,,car,,,,,pert,20,30,45,,,,,"
ALL_UNITS = ["A1", "A2", "A3", "A4", "A5", "A6", "B1", "B2", "C1", "C2", "D1", "D2"]


def _car_t0(row: str) -> str:
    """The demo parameter set with another car ``t0`` row for all residents."""
    assert VALUES.count(CAR_T0) == 1
    return VALUES.replace(CAR_T0, row)


HIGH_40 = _car_t0("t0,,,car,,,,,pert,20,30,40,,,,,")
HIGH_3 = re.sub(  # every walking and car T0, of residents and staff
    r"^(t0(?:_staff)?,[^,]*,[^,]*,(?:walk|car),,,,,pert),\d+,\d+,\d+,",
    r"\1,1,2,3,",
    VALUES,
    flags=re.M,
)
WALK_50 = VALUES.replace("t0,,,walk,,,,,pert,20,30,40,", "t0,,,walk,,,,,pert,20,30,50,")
STAFF_50 = VALUES.replace(
    "t0_staff,,S-HC,car,,,,,pert,20,30,40,", "t0_staff,,S-HC,car,,,,,pert,20,30,50,"
)
LOGNORMAL = _car_t0("t0,,,car,,,,,lognormal,,,,,,30,1.2,")


@pytest.fixture
def travel_admin(hub_app: Any, travel_settings: Any, onboarded: dict[str, Any]) -> TestClient:
    from solidaritynode_backend.config import get_settings

    hub_app.dependency_overrides[get_settings] = lambda: travel_settings
    return hub_login(hub_app, "admin")


def _card(client: TestClient) -> dict[str, Any]:
    areas: list[dict[str, Any]] = client.get("/hub/study-areas").json()
    return next(a for a in areas if a["id"] == "study-area-a")


def test_the_limit_is_the_largest_upper_t0_of_the_parameter_set(
    hub_db: Session, travel_settings: Any, hub_worker: Any, travel_admin: TestClient
) -> None:
    """UAT 1. Known answers: every demo unit lies within 40 (and so 45) car minutes of A's
    facilities, so both limits keep the whole demo; only the recorded limit changes."""
    from solidaritynode_backend.services.packages import read_package

    _area(hub_db, travel_settings, None)
    card = _card(travel_admin)
    assert card["buffer_time_limit_min"] is None
    assert card["buffer_limit"] == {
        "limit_min": 45,
        "source": "hub_setting",
        "parameter_set_version": None,
        "fallback": None,
    }
    travel_admin.post(BASE, json=_body()).raise_for_status()  # the demo set: car T0 up to 45
    first = read_package(
        _package_dir(travel_settings, _publish(hub_db, travel_settings, hub_worker, "study-area-a"))
    )
    assert first.manifest["buffer"]["time_limit_min"] == 45
    assert sorted(first.features["spatial_units"]) == ALL_UNITS
    assert _card(travel_admin)["update_available"] is False

    checked = travel_admin.post(f"{BASE}/check", json=_body(HIGH_40)).json()
    expected = {
        "limit_min": 40,
        "source": "parameter_set",
        "parameter_set_version": 2,
        "fallback": None,
    }
    assert checked["buffer_limit"] == expected
    travel_admin.post(BASE, json=_body(HIGH_40)).raise_for_status()
    card = _card(travel_admin)
    assert card["buffer_limit"] == card["pending"]["buffer_limit"] == expected
    assert card["pending"]["buffer_limit_previous_min"] == 45
    assert card["update_available"] is True
    assert "buffer time limit 45 -> 40 min" in card["pending"]["changelog"]

    row = _publish(hub_db, travel_settings, hub_worker, "study-area-a")
    assert row["version"] == "1.1.0"
    second = read_package(_package_dir(travel_settings, row))
    assert second.manifest["buffer"]["time_limit_min"] == 40
    assert sorted(second.features["spatial_units"]) == ALL_UNITS
    assert _card(travel_admin)["update_available"] is False


@pytest.mark.parametrize("values", [WALK_50, STAFF_50], ids=["walking", "staff by car"])
def test_walking_and_staff_t0_set_the_limit_too(
    hub_db: Session, travel_settings: Any, travel_admin: TestClient, values: str
) -> None:
    """OQ-28, amendment of 2026-12-25: up to 50 there, against 45 for residents by car."""
    assert values != VALUES
    _area(hub_db, travel_settings, None)
    checked = travel_admin.post(f"{BASE}/check", json=_body(values)).json()
    assert checked["buffer_limit"] == {
        "limit_min": 50,
        "source": "parameter_set",
        "parameter_set_version": 1,
        "fallback": None,
    }


def test_the_parameter_sets_limit_chooses_the_buffer(
    hub_db: Session, travel_settings: Any, travel_admin: TestClient
) -> None:
    """With every walking and car T0 up to 3 the buffer is the one computed by hand for limit 3."""
    _area(hub_db, travel_settings, None)
    assert _card(travel_admin)["buffer_municipalities"] == ["M-B", "M-C", "M-D"]
    # A row for area M-D: in the package at 45, out of it with this set's own limit.
    values = HIGH_3.replace("demand_rate,ALL,S-HC,,,,", "demand_rate,ALL,S-HC,,,M-D,", 1)
    assert values != HIGH_3
    checked = travel_admin.post(f"{BASE}/check", json=_body(values)).json()
    assert {"column": "area_id", "id": "M-D"} in [
        m for u in checked["unmatched"] for m in u["missing"]
    ]
    travel_admin.post(BASE, json=_body(HIGH_3)).raise_for_status()
    card = _card(travel_admin)
    assert card["buffer_limit"]["limit_min"] == 3
    assert card["buffer_municipalities"] == ["M-B"]


def test_a_t0_without_upper_bound_keeps_the_hub_setting(
    hub_db: Session, travel_settings: Any, hub_worker: Any, travel_admin: TestClient
) -> None:
    """UAT 2: a lognormal car T0 falls back to the setting, and the preview says why."""
    _area(hub_db, travel_settings, None)
    travel_admin.post(BASE, json=_body(HIGH_40)).raise_for_status()
    _publish(hub_db, travel_settings, hub_worker, "study-area-a")
    checked = travel_admin.post(f"{BASE}/check", json=_body(LOGNORMAL)).json()
    travel_admin.post(BASE, json=_body(LOGNORMAL)).raise_for_status()
    card = _card(travel_admin)
    assert card["pending"]["buffer_limit"] == checked["buffer_limit"]
    assert checked["buffer_limit"] == {
        "limit_min": 45,
        "source": "hub_setting",
        "parameter_set_version": 2,
        "fallback": "no_upper_bound",
    }
    assert "buffer time limit 40 -> 45 min" in card["pending"]["changelog"]


def test_a_larger_upper_t0_beats_the_setting_next_to_a_lognormal_one(
    hub_db: Session, travel_settings: Any, travel_admin: TestClient
) -> None:
    """OQ-28, amendment of 2026-12-25: setting 45, residents lognormal, staff up to 60 give 60."""
    staff = "t0_staff,,S-HC,car,,,,,pert,20,30,"
    values = LOGNORMAL.replace(f"{staff}40,", f"{staff}60,")
    assert values != LOGNORMAL
    _area(hub_db, travel_settings, None)
    checked = travel_admin.post(f"{BASE}/check", json=_body(values)).json()
    assert checked["buffer_limit"] == {
        "limit_min": 60,
        "source": "parameter_set",
        "parameter_set_version": 1,
        "fallback": "no_upper_bound",
    }


def test_the_study_areas_own_limit_comes_first(
    hub_db: Session, travel_settings: Any, travel_admin: TestClient
) -> None:
    _area(hub_db, travel_settings, 30)
    travel_admin.post(BASE, json=_body(HIGH_40)).raise_for_status()
    card = _card(travel_admin)
    assert card["buffer_time_limit_min"] == 30
    assert card["buffer_limit"] == {
        "limit_min": 30,
        "source": "study_area",
        "parameter_set_version": None,
        "fallback": None,
    }


def test_a_changed_hub_setting_is_an_update(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    """The recorded limit is part of the package: a new setting alone makes an update."""
    from solidaritynode_backend.services.hub.publish import pending_changes

    _area(hub_db, travel_settings, None)
    _publish(hub_db, travel_settings, hub_worker, "study-area-a")
    raised = travel_settings.model_copy(update={"hub_buffer_time_limit_min": 60.0})
    pending = pending_changes(hub_db, raised, "study-area-a")
    assert (pending["changed"], pending["bump"]) == (True, "minor")
    assert pending["changelog"] == "buffer time limit 45 -> 60 min"


def test_a_broken_car_t0_row_is_refused_by_the_check(
    hub_db: Session, travel_settings: Any, travel_admin: TestClient
) -> None:
    _area(hub_db, travel_settings, None)
    broken = _car_t0("t0,,,car,,,,,pert,20,30,,,,,,")
    r = travel_admin.post(f"{BASE}/check", json=_body(broken))
    assert r.status_code == 422
    assert "family pert needs high" in r.json()["detail"]


def test_migration_0020_clears_only_the_copies_of_the_setting(
    hub_db: Session, travel_settings: Any, hub_url: str, onboarded: dict[str, Any]
) -> None:
    from alembic import command
    from alembic.config import Config

    from solidaritynode_backend.config import get_settings
    from solidaritynode_backend.services.hub.publish import create_study_area
    from tests.conftest import BACKEND

    def limits() -> dict[str, float | None]:
        rows = hub_db.execute(text("SELECT id, buffer_time_limit_min FROM hub_study_areas")).all()
        hub_db.commit()
        return {str(i): limit for i, limit in rows}

    for area, rule, limit in (
        ("own", "travel_time", 30.0),
        ("copy", "travel_time", None),
        ("other", "distance", None),
    ):
        create_study_area(hub_db, travel_settings, area, area, ["M-A"], rule, None, 1, limit)
    hub_db.commit()
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    with pytest.MonkeyPatch.context() as env:
        env.setenv("SOLIDARITYNODE_DATABASE_URL", hub_url)
        env.setenv("DEPLOYMENT_MODE", "hub")
        get_settings.cache_clear()
        command.downgrade(cfg, "0019")
        before = limits()
        command.upgrade(cfg, "head")
    get_settings.cache_clear()
    assert before == {"own": 30, "copy": 45, "other": None}
    assert limits() == {"own": 30, "copy": None, "other": None}


# --- The limit against that of the base step (#368) ----------------------------------------


STAFF_60 = VALUES.replace(
    "t0_staff,,S-HC,car,,,,,pert,20,30,40,", "t0_staff,,S-HC,car,,,,,pert,20,30,60,"
)
SHORT_45 = [{"municipality_id": "M-A", "limit_min": 45}]
SHORT_B = [{"municipality_id": "M-B", "limit_min": 45}]  # its facility F4 is in the buffer (#399)


@pytest.mark.parametrize(
    ("values", "limit", "below"),
    [(STAFF_60, 60, SHORT_45 + SHORT_B), (VALUES, 45, []), (HIGH_40, 40, [])],
    ids=["above", "equal", "below"],
)
def test_the_check_and_the_card_compare_the_limit_with_the_base_step(
    hub_db: Session,
    travel_settings: Any,
    travel_admin: TestClient,
    values: str,
    limit: float,
    below: list[dict[str, Any]],
) -> None:
    """#368, UAT 1 and 2, and #399: the base steps of M-A and M-B ran with 45."""
    _area(hub_db, travel_settings, None)
    checked = travel_admin.post(f"{BASE}/check", json=_body(values)).json()
    assert (checked["buffer_limit"]["limit_min"], checked["base_steps_below"]) == (limit, below)
    assert _card(travel_admin)["base_steps_below"] == []  # nothing saved yet: 45 from the setting
    travel_admin.post(BASE, json=_body(values)).raise_for_status()
    card = _card(travel_admin)
    assert (card["buffer_limit"]["limit_min"], card["base_steps_below"]) == (limit, below)


def _below(db: Session, settings: Any) -> list[dict[str, Any]]:
    from solidaritynode_backend.services.hub.publish import list_study_areas

    below: list[dict[str, Any]] = list_study_areas(db, settings)[0]["base_steps_below"]
    return below


def test_only_a_new_base_step_with_the_larger_limit_ends_the_warning(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    """#368: raising the setting is not enough, and lowering it later changes nothing."""
    _area(hub_db, travel_settings, 60)
    assert _below(hub_db, travel_settings) == SHORT_45 + SHORT_B
    raised = travel_settings.model_copy(update={"hub_buffer_time_limit_min": 60.0})
    assert _below(hub_db, raised) == SHORT_45 + SHORT_B
    onboard(hub_db, raised, hub_worker, "M-C")  # it has no facility: its base step does not count
    assert _below(hub_db, raised) == SHORT_45 + SHORT_B
    onboard(hub_db, raised, hub_worker, "M-A")
    assert _below(hub_db, raised) == SHORT_B  # UAT 2 of #399: the core alone is not enough
    onboard(hub_db, raised, hub_worker, "M-B")
    assert _below(hub_db, raised) == _below(hub_db, travel_settings) == []
    # A failed run loads nothing, so it does not count; the latest succeeded one does.
    hub_db.execute(
        text(
            "INSERT INTO hub_processing_records (kind, municipality_id, status, processing_note, "
            "parameters, finished_at) VALUES ('onboarding_base', 'M-A', 'failed', 'DP-003', "
            "'{\"buffer_time_limit_min\": 10}', now())"
        )
    )
    assert _below(hub_db, raised) == []


def test_every_core_municipality_is_compared_with_its_own_base_step(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    from solidaritynode_backend.services.hub.publish import create_study_area

    raised = travel_settings.model_copy(update={"hub_buffer_time_limit_min": 60.0})
    onboard(hub_db, raised, hub_worker, "M-B")
    create_study_area(hub_db, raised, "both", "Both", ["M-A", "M-B"], None, None, 1)
    assert _below(hub_db, raised) == SHORT_45


def test_a_base_step_without_a_time_limit_is_reported(
    hub_db: Session, travel_settings: Any, hub_worker: Any, onboarded: dict[str, Any]
) -> None:
    """A base step with another buffer rule has no limit; the other rules have no warning."""
    from solidaritynode_backend.services.hub.publish import create_study_area

    distance = travel_settings.model_copy(update={"hub_buffer_rule": "distance"})
    onboard(hub_db, distance, hub_worker, "M-A")
    _area(hub_db, travel_settings, None)
    assert _below(hub_db, travel_settings) == [{"municipality_id": "M-A", "limit_min": None}]
    hub_db.execute(text("DELETE FROM hub_study_areas"))
    create_study_area(hub_db, distance, "other", "Other", ["M-A"], None, None, 1)
    assert _below(hub_db, distance) == []
