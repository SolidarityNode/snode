"""Capacity fields of the hub template: import, checks, edits, package (#76; OQ-42, R15-R18)."""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest
from solidaritynode_core.capacity import (
    CapacityComponent,
    FacilityServiceInputs,
    SourceLevel,
    capacity_from_inputs,
)
from sqlalchemy.orm import Session

from tests.hub.conftest import IMPORTS, onboard
from tests.hub.test_facilities import _approve, _import
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

LEVELS = ("places_source", "staff_source", "hours_source", "declared_source")


@pytest.fixture
def onboarded_a(
    hub_db: Session, hub_settings: Any, hub_worker: Any, demo_sources: None, hub_users: Any
) -> None:
    onboard(hub_db, hub_settings, hub_worker, "M-A")


def _file(
    changes: dict[tuple[str, str], dict[str, str]], drop: tuple[str, ...] = (), file: str = "M-A"
) -> bytes:
    """The demo file with cells replaced per external id and service, and columns left out."""
    source = (IMPORTS / f"facilities-{file}.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(source)))
    for row in rows:
        row.update(changes.get((row["external_id"], row["service_id"]), {}))
    out = io.StringIO()
    writer = csv.DictWriter(out, [c for c in rows[0] if c not in drop], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def _found(cs: dict[str, Any], code: str) -> list[dict[str, Any]]:
    return [e for e in cs["report"]["entries"] if e["code"] == f"hub.import.{code}"]


def _services(db: Session, settings: Any, fid: str) -> dict[str, Any]:
    from solidaritynode_backend.services.hub.facilities import HubFeatureSource

    return dict(HubFeatureSource(db, settings).existing("M-A")[fid]["services"])


@pytest.mark.usefixtures("onboarded_a")
def test_a_file_with_the_capacity_columns_is_accepted(hub_db: Session, hub_settings: Any) -> None:
    data = _file({("REG-F1", "S-HC"): {"declared_max_week": "140", "declared_source": "declared"}})
    cs = _import(hub_db, hub_settings, "capacity.csv", data=data)
    assert [e for e in cs["report"]["entries"] if e["severity"] != "info"] == []
    _approve(hub_db, hub_settings, cs["id"])
    home_care = _services(hub_db, hub_settings, "HF-000001")["S-HC"]
    assert (home_care["staff_hours_week"], home_care["declared_max_week"]) == (130.0, 140.0)
    assert [home_care[c] for c in LEVELS] == [*["facility_data"] * 3, "declared"]


@pytest.mark.usefixtures("onboarded_a")
@pytest.mark.parametrize(
    ("cells", "code", "column", "named"),
    [
        ({"staff_hours_week": "-5"}, "negative", "staff_hours_week", "-5"),
        ({"staff_hours_week": "37,5"}, "comma_decimal", "staff_hours_week", "37,5"),
        (
            {"declared_max_week": "many", "declared_source": "declared"},
            "not_number",
            "declared_max_week",
            "many",
        ),
        ({"places_source": "survey"}, "bad_source_level", "places_source", "survey"),
        ({"hours_source": "Expert"}, "bad_source_level", "hours_source", "Expert"),
        (
            {"declared_source": "declared"},
            "source_without_value",
            "declared_source",
            "declared_max_week",
        ),
        ({"opening_hours": "mornings"}, "service_hours_unreadable", None, "mornings"),
    ],
)
def test_an_invalid_value_is_named_and_blocks(
    cells: dict[str, str],
    code: str,
    column: str | None,
    named: str,
    hub_db: Session,
    hub_settings: Any,
) -> None:
    from solidaritynode_backend.services.hub.common import HubError

    data = _file({("REG-F2", "S-SD"): cells})
    cs = _import(hub_db, hub_settings, "bad.csv", data=data)
    (entry,) = _found(cs, code)
    assert (entry["severity"], entry["params"]["row"]) == ("error", 4)
    assert entry["params"].get("column") == column
    assert named in entry["message"]
    assert cs["report"]["errors"] == 1
    with pytest.raises(HubError, match="has errors"):
        _approve(hub_db, hub_settings, cs["id"])


@pytest.mark.usefixtures("onboarded_a")
def test_a_file_in_the_earlier_template_is_still_accepted_with_a_warning(
    hub_db: Session, hub_settings: Any
) -> None:
    drop = ("staff_hours_week", "opening_hours", "declared_max_week", *LEVELS)
    cs = _import(hub_db, hub_settings, "earlier.csv", data=_file({}, drop))
    assert cs["report"]["errors"] == 0
    missing = _found(cs, "source_missing")
    assert [(e["severity"], e["params"]["row"]) for e in missing] == [
        ("warning", n) for n in (2, 3, 4, 5)
    ]
    assert missing[0]["params"]["columns"] == "places_source, staff_source, hours_source"
    assert _approve(hub_db, hub_settings, cs["id"])["added"]


@pytest.mark.usefixtures("onboarded_a")
def test_a_level_for_missing_or_unreadable_facility_hours_does_not_block(
    hub_db: Session, hub_settings: Any
) -> None:
    """OQ-39: such hours are a warning; their level is not stored, since they are not used."""
    data = _file(
        {
            ("REG-F2", "S-SD"): {"operating_hours": ""},
            ("REG-F3", "S-HC"): {"operating_hours": "weekdays 8 to 4"},
        }
    )
    cs = _import(hub_db, hub_settings, "hours.csv", data=data)
    assert cs["report"]["errors"] == 0
    _approve(hub_db, hub_settings, cs["id"])
    assert _services(hub_db, hub_settings, "HF-000002")["S-SD"]["hours_source"] is None
    assert _services(hub_db, hub_settings, "HF-000003")["S-HC"]["hours_source"] is None


@pytest.mark.usefixtures("onboarded_a")
def test_a_form_edit_keeps_the_inputs_it_leaves_out(hub_db: Session, hub_settings: Any) -> None:
    from solidaritynode_backend.services.hub.facilities import changeset_detail, manual_changeset

    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    service = {"service_id": "S-SD", "staff_hours_week": 50}
    cs_id = manual_changeset(
        hub_db, hub_settings, "M-A", "HF-000002", {}, [service], False, "more hours", 1
    )
    hub_db.commit()
    cs = changeset_detail(hub_db, cs_id)
    assert cs["report"]["errors"] == 0
    assert [i["fields"] for i in cs["items"]] == [["services.S-SD.staff_hours_week"]]
    # A facility with two services: changing one keeps the other.
    cs_id = manual_changeset(hub_db, hub_settings, "M-A", "HF-000001", {}, [service], False, "", 1)
    hub_db.commit()
    (item,) = changeset_detail(hub_db, cs_id)["items"]
    assert item["fields"] == ["services.S-SD.staff_hours_week"]


def test_the_fields_reach_the_capacity_rule_through_a_package(
    onboarded_a: None,
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    db: Session,
    settings: Any,
) -> None:
    """Hub file -> package -> installation, and back as an unchanged export (both roles)."""
    from solidaritynode_backend.services.hub.facilities import (
        DataVersionFeatureSource,
        HubFeatureSource,
        facilities_export,
    )
    from solidaritynode_backend.services.packages import import_package, read_package

    data = _file(
        {
            ("REG-F1", "S-SD"): {
                "opening_hours": "Δευ-Παρ 08:00-14:00",
                "declared_max_week": "90.5",
                "declared_source": "declared",
            },
            # The facility's own hours, typed again: the same as an empty cell.
            ("REG-F2", "S-SD"): {"opening_hours": "Mo-Fr 08:00-16:00"},
        }
    )
    _approve(hub_db, hub_settings, _import(hub_db, hub_settings, "m-a.csv", data=data)["id"])
    assert _services(hub_db, hub_settings, "HF-000002")["S-SD"]["opening_hours"] is None
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    package = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    directory = _package_dir(hub_settings, package)
    table = (directory / "tables" / "facility_services.csv").read_text(encoding="utf-8")
    assert table.splitlines() == [
        "facility_id,service_id,places,staff,throughput,staff_hours_week,opening_hours,"
        "declared_max_week,places_source,staff_source,hours_source,declared_source",
        "HF-000001,S-HC,20,4,100,130,Mo-Fr 08:00-16:00,,facility_data,facility_data,facility_data,",
        "HF-000001,S-SD,10,2,120,70,Mo-Fr 08:00-14:00,90.5,"
        "facility_data,facility_data,facility_data,declared",
        "HF-000002,S-SD,8,2,100,45,Mo-Fr 08:00-16:00,,regulatory,facility_data,facility_data,",
        "HF-000003,S-HC,12,3,70,90,Mo-Fr 08:00-16:00,,expert,regulatory,facility_data,",
    ]

    content = read_package(directory)
    desk = content.features["facilities"]["HF-000001"][0]["services"]["S-SD"]
    assert desk["opening_hours_week"] == 30.0  # 5 days of 6 hours
    assert desk["sources"]["declared_max_week"] == "declared"
    # The bottleneck rule by hand, 2 appointments per staff hour and per opening hour:
    # min(70 x 2, 30 x 2) = 60, limited by the opening hours. The rule (facility data) comes
    # before the declared 90.5, and 120 delivered is above it: the R18 warning.
    result = capacity_from_inputs(
        [
            FacilityServiceInputs(
                "HF-000001",
                "S-SD",
                inputs={
                    CapacityComponent.STAFF_HOURS: desk["staff_hours_week"],
                    CapacityComponent.OPENING_HOURS: desk["opening_hours_week"],
                },
                levels={
                    CapacityComponent.STAFF_HOURS: SourceLevel(desk["sources"]["staff"]),
                    CapacityComponent.OPENING_HOURS: SourceLevel(desk["sources"]["opening_hours"]),
                },
                declared_max_week=desk["declared_max_week"],
                declared_level=SourceLevel(desk["sources"]["declared_max_week"]),
                throughput_week=desk["throughput"],
            )
        ],
        components={
            "S-SD": [CapacityComponent.STAFF_HOURS, CapacityComponent.OPENING_HOURS],
        },
        productivity={
            ("S-SD", CapacityComponent.STAFF_HOURS): 2.0,
            ("S-SD", CapacityComponent.OPENING_HOURS): 2.0,
        },
        availability={("HF-000001", "S-SD"): 1.0},
    )
    assert result.functional.to_dataarray().item() == 60.0
    assert result.explanations[0].bottleneck is CapacityComponent.OPENING_HOURS
    assert [w.throughput_week for w in result.warnings] == [120.0]

    outcome = import_package(db, settings, content, None)
    db.commit()

    # The municipality sees the hub's state, so its unedited export proposes no change.
    municipal = DataVersionFeatureSource(db, outcome.data_version_id).existing("M-A")
    hub = HubFeatureSource(hub_db, hub_settings).existing("M-A")
    assert {f: s["services"] for f, s in municipal.items()} == {
        f: s["services"] for f, s in hub.items()
    }
    export, _, name = facilities_export(hub_db, "M-A", "csv")
    assert _import(hub_db, hub_settings, name, data=export)["items"] == []
