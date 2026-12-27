"""Find a service (ADR 0025, #239, #241): travel times, opening hours, the less burdened
facility and its default (OQ-57), privacy."""

from __future__ import annotations

import csv
import logging
import math
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from solidaritynode_core.model import WeeklyHours, parse_opening_hours
from solidaritynode_core.model.opening_hours import WEEKDAYS
from sqlalchemy import text

from tests.conftest import CLOSE_E02, import_version, travel_times_run

ROOT = Path(__file__).resolve().parents[2]


def _find(client: Any, **params: str) -> Any:
    query = {"service": "S-HC", "unit": "A3", "mode": "walk", **params}
    return client.get("/find-service", params=query)


def _by_id(response: Any) -> dict[str, dict[str, Any]]:
    assert response.status_code == 200, response.text
    return {f["facility_id"]: f for f in response.json()["facilities"]}


def test_times_equal_the_baseline_run_and_the_hand_check(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    found = _by_id(_find(as_analyst))
    # By hand (checks/hand_check_travel_times.csv): A3 walks 30.28 min to F1 and 52.97 min to F3,
    # with the slope of the way there (OQ-36).
    assert found["F1"]["travel_time_min"] == pytest.approx(30.27984)
    assert found["F3"]["travel_time_min"] == pytest.approx(52.970112)
    assert set(found) == {"F1", "F3"}  # the facilities that offer home care
    # The run's baseline: the shortest of these is the run's travel time for unit A3.
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = travel_times_run(as_analyst, {"scenario_id": sid, "seed": 1})
    worker.run_until_idle()
    rows = as_analyst.get(
        f"/runs/{run['id']}/results",
        params={"group": "G-OLD", "service": "S-HC", "indicator": "travel_time_walk_min"},
    ).json()
    a3 = next(r for r in rows if r["unit_id"] == "A3")
    assert a3["baseline"] == min(f["travel_time_min"] for f in found.values())
    # The route to the suggested facility takes the minutes shown: the flat minutes of its edges
    # in the package, times the slope factor of the direction walked (Spec 01 R13).
    route = _find(as_analyst).json()["route_edge_ids"]
    assert route == ["E02", "E07"]  # A3 to A2 against the drawing of E02, A2 to F1 along E07
    edges = {
        e["properties"]["edge_id"]: e["properties"]
        for e in as_analyst.get("/data-versions/1/layers/network_edges").json()["features"]
    }
    down = -edges["E02"]["slope_pct"] / 100
    up = edges["E07"]["slope_pct"] / 100
    walked = sum(
        edges[e]["travel_time_walk_min"] * math.exp(3.5 * (abs(slope + 0.05) - 0.05))
        for e, slope in (("E02", down), ("E07", up))
    )
    assert walked == pytest.approx(found["F1"]["travel_time_min"])
    car = _by_id(_find(as_analyst, mode="car"))
    assert car["F1"]["travel_time_min"] < found["F1"]["travel_time_min"]


@pytest.mark.parametrize(
    ("day", "at", "f1_open", "suggested"),
    [
        ("mo", "07:59", False, None),  # both closed: nobody suggested
        ("mo", "08:00", True, "F1"),  # F1 opens
        ("mo", "16:00", True, "F1"),
        ("mo", "19:59", True, "F1"),
        ("mo", "20:00", False, "F3"),  # F1 closes: the nearest open one is F3
        ("mo", "21:00", False, None),  # F3 closes too
        ("sa", "12:59", True, "F1"),
        ("sa", "13:00", False, None),  # Saturday afternoon: F3 is closed too
        ("su", "10:00", False, None),
    ],
)
def test_opening_hours_are_respected_at_the_edges(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, day, at, f1_open, suggested
) -> None:
    import_version(as_admin, "1.0.0")
    found = _by_id(_find(as_analyst, day=day, time=at))
    assert found["F1"]["open"] is f1_open
    assert {i for i, f in found.items() if f["suggested"]} == ({suggested} if suggested else set())


def test_without_a_time_every_facility_is_listed_and_the_nearest_suggested(  # type: ignore[no-untyped-def]
    as_admin, as_viewer
) -> None:
    import_version(as_admin, "1.0.0")
    response = _find(as_viewer)  # a viewer may search
    found = _by_id(response)
    assert all(f["open"] is None for f in found.values())
    assert found["F1"]["suggested"]
    assert not found["F3"]["suggested"]
    assert found["F1"]["opening_hours"] == "Mo-Fr 08:00-20:00; Sa 09:00-13:00"
    assert response.json()["facilities"][0]["facility_id"] == "F1"  # nearest first


@pytest.mark.parametrize(
    ("day", "at", "f4_open", "suggested"),
    [
        ("mo", "15:59", True, "F4"),
        ("mo", "16:00", False, "F1"),  # home care ends; F4 stays open for its other service
        ("mo", "17:00", False, "F1"),
        ("sa", "15:59", True, "F4"),
    ],
)
def test_a_service_that_closes_before_its_facility_is_closed_and_not_suggested(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, day, at, f4_open, suggested
) -> None:
    """#367: F4 is open Mo-Fr 08:00-18:00, its home care Mo-Sa 08:00-16:00 (DP-002)."""
    import_version(as_admin, "1.0.0")
    import_version(as_admin, "1.1.0")
    found = _by_id(_find(as_analyst, day=day, time=at))
    assert found["F4"]["open"] is f4_open
    assert found["F4"]["opening_hours"] == "Mo-Sa 08:00-16:00"
    assert [i for i, f in found.items() if f["suggested"]] == [suggested]
    # The other service of F4 keeps its own, longer hours on weekdays.
    desk = _by_id(_find(as_analyst, service="S-SD", day="mo", time="17:00"))
    assert desk["F4"]["open"] is True
    assert desk["F4"]["opening_hours"] == "Mo-Fr 08:00-18:00"


@pytest.mark.parametrize(
    ("facility_hours", "state", "shown"),
    [
        (True, True, "Mo-Fr 08:00-18:00; Sa 08:00-16:00"),  # the facility's hours: open at 17:00
        (False, None, None),  # neither has hours: not known, and not treated as closed
    ],
)
def test_a_service_without_hours_uses_those_of_the_facility(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, db, facility_hours, state, shown
) -> None:
    import_version(as_admin, "1.0.0")
    import_version(as_admin, "1.1.0")
    change = "properties #- '{services,S-HC,opening_hours}'"
    if not facility_hours:
        change = f"({change}) - 'operating_hours' - 'operating_hours_pattern'"
    done = db.execute(
        text(
            f"UPDATE data_features SET properties = {change} "
            "WHERE layer = 'facilities' AND feature_id = 'F4'"
        )
    )
    assert done.rowcount == 1
    db.commit()
    f4 = _by_id(_find(as_analyst, day="mo", time="17:00"))["F4"]
    assert f4["open"] is state
    assert f4["opening_hours"] == shown
    assert f4["suggested"]


#: Unit A6 by car to the desks F2 (1.8 min, the nearest) and F1 (7 min), both open.
DESK_A6 = {"service": "S-SD", "unit": "A6", "mode": "car", "day": "mo", "time": "10:00"}


def _suggested(response: Any) -> tuple[str, bool]:
    chosen = [f for f in _by_id(response).values() if f["suggested"]]
    assert len(chosen) == 1
    assert not any(f["less_burdened"] for f in _by_id(response).values() if not f["suggested"])
    return chosen[0]["facility_id"], chosen[0]["less_burdened"]


def test_the_less_burdened_facility_is_suggested_within_the_accepted_minutes(  # type: ignore[no-untyped-def]
    as_admin, as_viewer, worker, db
) -> None:
    outcome = import_version(as_admin, "1.0.0")
    # The baseline run has not finished: the nearest is suggested, and the answer says why.
    early = _find(as_viewer, **DESK_A6, extra_minutes="10")
    assert _suggested(early) == ("F2", False)
    assert early.json()["burden_unavailable"] == "no_run"

    worker.run_until_idle()
    table = as_viewer.get(f"/runs/{outcome['baseline_run_id']}/tables/facility_coverage").json()
    category = {r["facility_id"]: r["category"] for r in table if r["service_id"] == "S-SD"}
    assert category == {"F1": "at_least_90", "F2": "below_70"}
    found = _by_id(_find(as_viewer, **DESK_A6))
    assert found["F2"]["travel_time_min"] == pytest.approx(1.8)
    assert found["F1"]["travel_time_min"] == pytest.approx(7.0)
    for minutes, expected in (
        ("0", ("F2", False)),
        ("3", ("F2", False)),
        ("5", ("F2", False)),  # F1 is 5.2 minutes further
        ("6", ("F1", True)),
        ("10", ("F1", True)),
    ):
        answer = _find(as_viewer, **DESK_A6, extra_minutes=minutes)
        assert _suggested(answer) == expected
        assert answer.json()["extra_minutes"] == int(minutes)
        assert answer.json()["burden_unavailable"] is None
    # The route shown is the one to the suggested facility, not to the nearest.
    near = _find(as_viewer, **DESK_A6, extra_minutes="0").json()["route_edge_ids"]
    assert _find(as_viewer, **DESK_A6, extra_minutes="10").json()["route_edge_ids"] != near
    # A closed facility is never suggested: at 19:00 F2 is closed and F1 is the nearest left.
    evening = _find(as_viewer, **{**DESK_A6, "time": "19:00"}, extra_minutes="10")
    assert _suggested(evening) == ("F1", False)

    # A facility no demand reaches has no category: it counts as the worst one.
    db.execute(
        text(
            "UPDATE run_tables SET rows = (SELECT jsonb_agg(CASE WHEN r->>'facility_id' = 'F1' "
            'THEN r || \'{"category": null, "reached": false}\' ELSE r END) '
            "FROM jsonb_array_elements(rows::jsonb) r) WHERE table_name = 'facility_coverage'"
        )
    )
    db.commit()
    assert _suggested(_find(as_viewer, **DESK_A6, extra_minutes="10")) == ("F2", False)

    # A finished run of a model version without the table does not give the burden either.
    db.execute(text("DELETE FROM run_tables WHERE table_name = 'facility_coverage'"))
    db.commit()
    older = _find(as_viewer, **DESK_A6, extra_minutes="10")
    assert _suggested(older) == ("F2", False)
    assert older.json()["burden_unavailable"] == "no_run"


def test_only_a_run_of_the_current_situation_on_the_active_data_gives_the_burden(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    import_version(as_admin, "1.0.0")
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])

    def reason() -> str | None:
        answer = _find(as_analyst, **DESK_A6, extra_minutes="10").json()
        return answer["burden_unavailable"]  # type: ignore[no-any-return]

    # The baseline of the import is cancelled; a plain cut-off run and a scenario run finish.
    for run in as_analyst.get("/runs").json():
        assert as_admin.post(f"/runs/{run['id']}/cancel").status_code == 200
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    cutoff = {"scenario_id": baseline["id"], "seed": 1, "config": {"w_form": "cutoff"}}
    for body in (cutoff, {"scenario_id": sid, "seed": 1}):
        assert as_analyst.post("/runs", json=body).status_code == 201
    worker.run_until_idle()
    assert reason() == "no_run"
    assert as_analyst.post("/runs", json={"scenario_id": baseline["id"]}).status_code == 201
    worker.run_until_idle()
    assert reason() is None
    # New data: the runs on the earlier version no longer count until the new baseline finishes.
    import_version(as_admin, "1.1.0")
    assert reason() == "no_run"
    worker.run_until_idle()
    assert reason() is None


def test_the_default_is_kept_apart_from_the_parameter_set(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, as_viewer, worker, db
) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])
    body = {"scenario_id": baseline["id"], "seed": 1}
    run = as_analyst.post("/runs", json=body).json()
    worker.run_until_idle()
    before = as_analyst.get("/parameter-set").json()

    unset = as_viewer.get("/find-service/default").json()
    assert unset == {"extra_minutes": 0, "set_by": None, "set_at": None, "can_edit": False}
    assert _suggested(_find(as_viewer, **DESK_A6)) == ("F2", False)
    refused = as_viewer.put("/find-service/default", json={"extra_minutes": 10})
    assert refused.status_code == 403
    for bad in (-1, 2.5, "x", 1441, None):
        answer = as_analyst.put("/find-service/default", json={"extra_minutes": bad})
        assert answer.status_code == 422, bad

    saved = as_analyst.put("/find-service/default", json={"extra_minutes": 10})
    assert saved.status_code == 200
    assert saved.json()["extra_minutes"] == 10
    assert saved.json()["set_by"] == "analyst"
    assert saved.json()["set_at"]
    assert saved.json()["can_edit"] is True
    # The search starts from the default; the person may ask for another value.
    answer = _find(as_viewer, **DESK_A6)
    assert answer.json()["extra_minutes"] == 10
    assert _suggested(answer) == ("F1", True)
    assert _suggested(_find(as_viewer, **DESK_A6, extra_minutes="0")) == ("F2", False)

    after = as_analyst.get("/parameter-set").json()
    assert (after["version"], after["sha256"]) == (before["version"], before["sha256"])
    assert after["sets"] == before["sets"] == []
    again = as_analyst.post("/runs", json=body)
    assert again.status_code == 200  # the earlier run, not a new one
    assert again.json()["id"] == run["id"]

    # Every change is kept with who made it; saving the same value again is not a change.
    as_admin.put("/find-service/default", json={"extra_minutes": 10})
    as_admin.put("/find-service/default", json={"extra_minutes": 0})
    rows = db.execute(
        text(
            "SELECT d.extra_minutes, u.name FROM service_search_defaults d "
            "JOIN users u ON u.id = d.created_by WHERE d.created_at IS NOT NULL ORDER BY d.id"
        )
    ).all()
    assert [tuple(r) for r in rows] == [(10, "analyst"), (0, "admin")]
    assert as_viewer.get("/find-service/default").json()["extra_minutes"] == 0


def test_errors(as_admin, as_analyst, app) -> None:  # type: ignore[no-untyped-def]
    assert _find(as_analyst).status_code == 404  # no data version yet
    import_version(as_admin, "1.0.0")
    assert _find(as_analyst, service="S-XX").status_code == 404
    assert _find(as_analyst, unit="Z9").status_code == 404
    assert _find(as_analyst, day="mo").status_code == 422  # a day needs a time
    assert _find(as_analyst, time="10:00").status_code == 422
    assert _find(as_analyst, day="mo", time="25:00").status_code == 422
    assert _find(as_analyst, mode="bike").status_code == 422
    for bad in ("-1", "2.5", "x", "1441"):
        assert _find(as_analyst, extra_minutes=bad).status_code == 422
    assert _find(TestClient(app)).status_code in (401, 403)  # signed in only
    assert TestClient(app).get("/find-service/default").status_code in (401, 403)


def test_no_address_is_stored_or_logged(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, db, caplog
) -> None:
    import_version(as_admin, "1.0.0")
    tables = [
        r[0]
        for r in db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
    ]

    def counts() -> dict[str, int]:
        return {t: int(db.scalar(text(f'SELECT count(*) FROM "{t}"')) or 0) for t in tables}

    before = counts()
    with caplog.at_level(logging.DEBUG):
        response = _find(as_analyst, address="Odos 1, Athina", day="mo", time="10:00")
    assert response.status_code == 200
    assert "Odos" not in response.text  # an unknown parameter is ignored, never echoed
    # Nothing the platform logs mentions it (the test client's own request log does, and is not
    # part of the platform).
    logged = [r.getMessage() for r in caplog.records if not r.name.startswith("httpx")]
    assert not any("Odos" in line for line in logged)
    db.rollback()
    assert counts() == before  # nothing is written


def test_demo_hours_text_and_pattern_agree() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_demo_packages as build

    for fid in ("F1", "F2", "F3", "F4"):
        text, pattern = build._opening_hours(fid)
        assert parse_opening_hours(text).to_json() == pattern
        assert parse_opening_hours(text).to_text() == text  # the canonical form


def test_demo_dataset_facility_hours_are_the_union_of_their_services_hours() -> None:
    """#278: each service of the dataset lies within its facility's hours, and no more is open."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_demo_packages as build

    services: dict[str, list[WeeklyHours]] = {}
    with (ROOT / "data/synthetic/demo/facility_services.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            hours = parse_opening_hours(row["opening_hours"])
            services.setdefault(row["facility_id"], []).append(hours)
    assert set(services) == {"F1", "F2", "F3", "F4"}
    for fid, offered in services.items():
        facility = parse_opening_hours(build._opening_hours(fid)[0])
        assert all(facility.covers(hours) for hours in offered)
        for day in WEEKDAYS:
            for start, end in facility.days[day]:
                assert any(hours.is_open_at(day, start) for hours in offered)
                assert any(end == e for hours in offered for _, e in hours.days[day])


def test_a_package_facility_without_hours_gets_a_warning_not_an_error() -> None:
    from solidaritynode_backend.services.packages import _hours_warnings

    facilities: dict[str, Any] = {
        "F1": ({"operating_hours_pattern": '{"mo":[]}'}, None),
        "F2": ({"operating_hours_pattern": None}, None),
        "F3": ({}, None),
    }
    warnings = _hours_warnings(facilities)
    assert [w.split(":")[0] for w in warnings] == ["facilities/F2", "facilities/F3"]
    assert all("Find a service" in w for w in warnings)
