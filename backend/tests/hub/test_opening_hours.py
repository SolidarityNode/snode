"""Opening hours in the facility import: weekly pattern, warnings, packages, conflicts (OQ-39)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import IMPORTS, hub_login, onboard
from tests.hub.test_publish import _area, _package_dir, _publish

WEEKDAY = [["08:00", "12:00"], ["17:00", "20:00"]]


def _file(hours: dict[str, str]) -> bytes:
    """facilities-M-A.csv with the opening hours of some external ids replaced."""
    lines = (IMPORTS / "facilities-M-A.csv").read_text(encoding="utf-8").splitlines()
    out = [lines[0]]
    for line in lines[1:]:
        external = line.split(",")[1]
        if external in hours:
            line = line.replace("Mon-Fri 08:00-16:00", f'"{hours[external]}"')
        out.append(line)
    return ("\n".join(out) + "\n").encode()


def _import(db: Session, settings: Any, data: bytes) -> int:
    from solidaritynode_backend.services.hub.facilities import ImportRequest, create_import

    request = ImportRequest("M-A", source="Synthetic municipal register")
    changeset = create_import(db, settings, request, "hours.csv", data, 1)
    db.commit()
    return changeset


def _hours(db: Session, fid: str) -> tuple[str | None, Any]:
    row = db.execute(
        text(
            "SELECT properties->>'operating_hours', properties->'operating_hours_pattern' "
            "FROM hub_features WHERE feature_id = :f"
        ),
        {"f": fid},
    ).one()
    return row[0], json.loads(row[1]) if isinstance(row[1], str) else row[1]


def test_unreadable_hours_are_reported_but_do_not_block(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    from solidaritynode_backend.services.hub.facilities import approve_changeset, changeset_detail

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    data = _file(
        {
            "REG-F1": "Mo-Fr 08:00-12:00,17:00-20:00; Sa 09:00-13:00",
            "REG-F2": "weekdays 8 to 4",
        }
    )
    changeset = _import(hub_db, hub_settings, data)
    detail = changeset_detail(hub_db, changeset)
    warnings = [
        e for e in detail["report"]["entries"] if e["code"] == "hub.import.hours_unreadable"
    ]
    assert [(w["severity"], w["params"]["row"]) for w in warnings] == [("warning", 4)]
    assert warnings[0]["params"]["part"] == "weekdays"
    assert "Mo-Fr 08:00-16:00; Sa 09:00-13:00" in warnings[0]["message"]
    assert detail["errors"] == 0
    approve_changeset(hub_db, hub_settings, changeset, 1)
    hub_db.commit()
    readable = _hours(hub_db, "HF-000001")
    assert readable[0] == "Mo-Fr 08:00-12:00,17:00-20:00; Sa 09:00-13:00"
    assert readable[1]["mo"] == WEEKDAY
    assert readable[1]["sa"] == [["09:00", "13:00"]]
    assert readable[1]["su"] == []
    unreadable = _hours(hub_db, "HF-000002")
    assert unreadable == ("weekdays 8 to 4", None)  # text kept for display, no pattern


def test_pattern_round_trip_through_a_package(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    demo_sources: None,
    hub_users: Any,
    db: Session,
    settings: Any,
) -> None:
    from solidaritynode_core.model import FacilityId, parse_opening_hours

    from solidaritynode_backend.services.hub.facilities import approve_changeset
    from solidaritynode_backend.services.packages import import_package, read_package
    from solidaritynode_backend.services.study_area import load_study_area

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    hours = "Mo-Fr 08:00-12:00,17:00-20:00; Sa 09:00-13:00"
    changeset = _import(hub_db, hub_settings, _file({"REG-F1": hours, "REG-F3": "by appointment"}))
    approve_changeset(hub_db, hub_settings, changeset, 1)
    hub_db.commit()
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    package = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    content = read_package(_package_dir(hub_settings, package))
    facilities = content.features["facilities"]
    f1 = facilities["HF-000001"][0]
    assert f1["operating_hours"] == hours
    assert f1["operating_hours_pattern"] == parse_opening_hours(hours).to_json()
    assert facilities["HF-000003"][0]["operating_hours"] == "by appointment"
    assert facilities["HF-000003"][0]["operating_hours_pattern"] is None
    # Facilities kept in older form are published with a pattern too (derived from the text).
    assert json.loads(facilities["HF-000002"][0]["operating_hours_pattern"])["fr"] == [
        ["08:00", "16:00"]
    ]

    outcome = import_package(db, settings, content, None)
    db.commit()
    area = load_study_area(db, outcome.data_version_id)
    by_id = {f.id: f for f in area.facilities}
    assert by_id[FacilityId("HF-000001")].weekly_hours == parse_opening_hours(hours)
    assert by_id[FacilityId("HF-000001")].operating_hours == hours
    assert by_id[FacilityId("HF-000003")].weekly_hours is None
    assert by_id[FacilityId("HF-000003")].operating_hours == "by appointment"


def test_conflict_on_hours_follows_the_resolution(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    demo_sources: None,
    hub_users: Any,
    hub_app: Any,
) -> None:
    from fastapi.testclient import TestClient

    from solidaritynode_backend.services.hub.facilities import (
        HubFeatureSource,
        approve_changeset,
        manual_changeset,
    )
    from solidaritynode_backend.services.hub.installations import register_installation

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    approve_changeset(hub_db, hub_settings, _import(hub_db, hub_settings, _file({})), 1)
    hub_db.commit()
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    _, token = register_installation(hub_db, "Municipality A installation", "study-area-a", 1)
    hub_db.commit()
    based_on = {
        fid: {k: v for k, v in state.items() if k not in ("facility_id", "valid_to")}
        for fid, state in HubFeatureSource(hub_db, hub_settings).existing("M-A").items()
    }
    # The hub changes the hours of HF-000002 after the package.
    edit = manual_changeset(
        hub_db,
        hub_settings,
        "M-A",
        "HF-000002",
        {"operating_hours": "Mo-Fr 08:00-17:00"},
        [],
        False,
        "hub correction",
        1,
    )
    approve_changeset(hub_db, hub_settings, edit, 1)
    hub_db.commit()
    assert _hours(hub_db, "HF-000002")[1]["mo"] == [["08:00", "17:00"]]
    # The municipality proposes other hours for the same facility.
    lines = (IMPORTS / "facilities-M-A-update.csv").read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    values = dict(zip(header, lines[1].split(","), strict=True))
    values["operating_hours"] = "Mo-Sa 08:00-14:00"
    installation = TestClient(hub_app, headers={"Authorization": f"Bearer {token}"})
    sent = installation.post(
        "/hub/installation/submissions",
        json={
            "id": "6f1c2a4e-0000-4000-8000-000000000039",
            "municipality_id": "M-A",
            "base_package_version": "1.0.0",
            "file_name": "hours.csv",
            "comment": "",
            "submitted_by": "u-0a1b2c3d",
            "submitter_role": "analyst",
            "rows": [{"row": 2, "values": values}],
            "based_on": based_on,
        },
    )
    assert sent.status_code in (200, 201), sent.text
    admin = hub_login(hub_app, "admin")
    cs = admin.get(f"/hub/changesets/{sent.json()['changeset_id']}").json()
    item = next(i for i in cs["items"] if i["conflict"])
    assert item["conflict"]["fields"] == ["operating_hours"]
    assert item["conflict"]["municipality"]["operating_hours"] == "Mo-Fr 08:00-16:00"  # canonical
    assert item["conflict"]["hub"]["operating_hours"] == "Mo-Fr 08:00-17:00"
    assert item["conflict"]["proposed"]["operating_hours"] == "Mo-Sa 08:00-14:00"
    admin.post(f"/hub/changesets/{cs['id']}/review")
    approved = admin.post(
        f"/hub/changesets/{cs['id']}/approve",
        json={"comment": "", "resolutions": {str(item["item_no"]): "municipality"}},
    )
    assert approved.status_code == 200, approved.text
    hours, pattern = _hours(hub_db, "HF-000002")
    assert hours == "Mo-Sa 08:00-14:00"
    assert pattern["sa"] == [["08:00", "14:00"]]  # the pattern follows the chosen text
    assert pattern["su"] == []


def test_greek_days_are_stored_exported_and_published_in_the_canonical_form(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    """Δευ-Παρ … is read, stored and written as Mo-Fr …; the same hours again are no change."""
    from solidaritynode_backend.services.hub.facilities import (
        approve_changeset,
        changeset_detail,
        facilities_export,
    )
    from solidaritynode_backend.services.packages import read_package

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    greek = "Δευ-Παρ 08:00-16:00; Σάβ 09:00-13:00; Κυ κλειστά"
    changeset = _import(hub_db, hub_settings, _file({"REG-F1": greek}))
    detail = changeset_detail(hub_db, changeset)
    assert not [
        e for e in detail["report"]["entries"] if e["code"] == "hub.import.hours_unreadable"
    ]
    approve_changeset(hub_db, hub_settings, changeset, 1)
    hub_db.commit()
    assert _hours(hub_db, "HF-000001")[0] == "Mo-Fr 08:00-16:00; Sa 09:00-13:00"
    # The same hours written in another accepted form are not a change.
    again = changeset_detail(
        hub_db,
        _import(hub_db, hub_settings, _file({"REG-F1": "ΔΕ-ΠΑ 08:00-16:00; σα 09:00-13:00"})),
    )
    assert [i for i in again["items"] if i["action"] != "unchanged"] == []
    # A facility stored earlier in another form is exported and published canonically.
    hub_db.execute(
        text(
            "UPDATE hub_features SET properties = jsonb_set(properties, '{operating_hours}', "
            "'\"Δε-Πα 08:00-14:00\"') WHERE feature_id = 'HF-000002'"
        )
    )
    hub_db.commit()
    exported = facilities_export(hub_db, "M-A", "csv")[0].decode()
    assert "Mo-Fr 08:00-14:00" in exported
    assert "Δε" not in exported
    assert "Mon-Fri" not in exported
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    package = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    facilities = read_package(_package_dir(hub_settings, package)).features["facilities"]
    assert facilities["HF-000002"][0]["operating_hours"] == "Mo-Fr 08:00-14:00"
    assert facilities["HF-000001"][0]["operating_hours"] == "Mo-Fr 08:00-16:00; Sa 09:00-13:00"


def test_a_facility_without_hours_gets_a_warning_that_does_not_block(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    from solidaritynode_backend.services.hub.facilities import approve_changeset, changeset_detail

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    # A new facility (REG-F1 emptied) is warned about; the other rows keep their hours.
    detail = changeset_detail(hub_db, _import(hub_db, hub_settings, _file({"REG-F1": ""})))
    missing = [e for e in detail["report"]["entries"] if e["code"] == "hub.import.hours_missing"]
    assert {w["severity"] for w in missing} == {"warning"}
    rows = [w["params"]["row"] for w in missing]
    assert 2 in rows
    assert len(rows) == len(set(rows))
    assert "Mo-Fr 08:00-16:00; Sa 09:00-13:00" in missing[0]["message"]
    assert detail["errors"] == 0
    # A facility that had hours and now has none is warned about too: the file replaces them.
    first = _import(hub_db, hub_settings, _file({}))
    approve_changeset(hub_db, hub_settings, first, 1)
    hub_db.commit()
    again = changeset_detail(hub_db, _import(hub_db, hub_settings, _file({"REG-F1": ""})))
    warned = [e for e in again["report"]["entries"] if e["code"] == "hub.import.hours_missing"]
    assert 2 in [w["params"]["row"] for w in warned]
    assert [i for i in again["items"] if i["label"] and i["action"] == "update"]
