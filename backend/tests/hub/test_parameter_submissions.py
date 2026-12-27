"""Parameter overrides submitted to the hub, reviewed and adopted (ADR 0014 A10; #122).

A real hub app answers the municipal worker, as in ``test_municipal_submissions.py``. The hub's
parameter set is the demo's; the installation overrides rows of the package it published.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import uuid
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.hub.conftest import hub_login, onboard
from tests.hub.test_municipal_submissions import HUB_URL, FakeHub, _login, _sync
from tests.hub.test_parameters import BASE, _body
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

SUBMIT = "/hub/installation/submissions"
SECRET = "request log of our desk"


@pytest.fixture
def linked(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    demo_sources: None,
    hub_admin: TestClient,
    hub_app: Any,
    db: Session,
    settings: Any,
    users: Any,
    engine: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    """A hub that published study-area-a 1.0.0 with the demo parameter set, and its installation."""
    from solidaritynode_backend.services import submissions
    from solidaritynode_backend.services.hub.installations import register_installation
    from solidaritynode_backend.services.packages import import_package, read_package

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    saved = hub_admin.post(BASE, json=_body())
    assert saved.status_code == 201, saved.text
    package = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    inst, token = register_installation(hub_db, "Installation A", "study-area-a", 1)
    hub_db.commit()
    import_package(db, settings, read_package(_package_dir(hub_settings, package)), None)
    db.execute(text("UPDATE hub_link SET packages = '[]', study_area_id = NULL"))
    db.commit()
    fake = FakeHub(hub_app)
    monkeypatch.setattr(submissions, "TRANSPORT", fake)
    municipal = settings.model_copy(
        update={"hub_url": HUB_URL, "hub_token": type(settings.hub_token)(token)}
    )
    return {
        **_installation(municipal, engine),
        "fake": fake,
        "hub_admin": hub_admin,
        "token": token,
        "installation_id": inst["id"],
    }


def _installation(settings: Any, engine: Any) -> dict[str, Any]:
    from solidaritynode_backend.config import get_settings
    from solidaritynode_backend.main import create_app
    from solidaritynode_backend.worker import build_worker

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return {"app": app, "settings": settings, "worker": build_worker(settings, engine)}


def _walk(low: int, most_likely: int, high: int, **extra: Any) -> dict[str, Any]:
    """A walking time limit of all residents (the demo's is 20, 30, 40)."""
    return _values(
        {
            "parameter": "t0",
            "mode": "walk",
            "family": "pert",
            "low": low,
            "most_likely": most_likely,
            "high": high,
            "source": "Municipal walking survey",
        },
        **extra,
    )


def _visits(value: float, **extra: Any) -> dict[str, Any]:
    """How often a resident uses the desk (service S-SD), as an exact number."""
    return _values(
        {
            "parameter": "intensity",
            "group_id": "ALL",
            "service_id": "S-SD",
            "family": "fixed",
            "value": value,
            "source": SECRET,
        },
        **extra,
    )


def _values(row: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"kind": "values", "row": row, **extra}


def _save(client: TestClient, *overrides: dict[str, Any], note: str = "") -> dict[str, Any]:
    r = client.post("/parameter-set/overrides", json={"overrides": list(overrides), "note": note})
    assert r.status_code == 201, r.text
    return dict(r.json())


def _get(client: TestClient, submission: dict[str, Any]) -> dict[str, Any]:
    r = client.get(f"/submissions/{submission['id']}")
    assert r.status_code == 200, r.text
    return dict(r.json())


def _approve(hub: TestClient, number: int, **body: Any) -> Any:
    assert hub.post(f"/hub/parameter-submissions/{number}/review").status_code == 200
    return hub.post(f"/hub/parameter-submissions/{number}/approve", json=body)


def test_an_override_is_sent_reviewed_adopted_published_and_matches_after_the_import(
    linked: dict[str, Any], hub_worker: Any, db: Session, hub_settings: Any
) -> None:
    """The acceptance test of #122, steps 1 to 4."""
    analyst = _login(linked["app"], "analyst")
    admin = _login(linked["app"], "admin")
    hub = linked["hub_admin"]
    # 1. Saving applies the value at once and queues the submission.
    saved = _save(analyst, _walk(10, 15, 20))
    assert saved["version"] == "study-area-a 1.0.0+local.1"
    assert saved["submission"]["status"] == "sent"
    assert linked["fake"].requests == []  # the worker calls the hub, not the request
    _sync(linked)
    sent = linked["fake"].bodies(SUBMIT)[0]
    assert set(sent) == {
        "kind",
        "id",
        "study_area_id",
        "base_package_version",
        "comment",
        "submitted_by",
        "submitter_role",
        "rows",
    }
    assert (sent["kind"], sent["study_area_id"], sent["base_package_version"]) == (
        "parameters",
        "study-area-a",
        "1.0.0",
    )
    assert sent["submitted_by"].startswith("u-")
    assert [(r["row"]["low"], r["row"]["source"]) for r in sent["rows"]] == [
        ("10", "Municipal walking survey")
    ]
    assert sent["rows"][0]["based_on"]["low"] == "20"
    seen = _get(analyst, saved["submission"])
    assert (seen["kind"], seen["status"]) == ("parameters", "pending_review")
    assert (seen["municipality_id"], seen["override_set"], seen["parameter_rows"]) == (None, 1, 1)
    # 2. The hub sees the package's value and the proposed one, both with their intervals.
    listed = hub.get("/hub/parameter-submissions").json()
    assert [(s["installation_name"], s["status"], s["row_count"]) for s in listed] == [
        ("Installation A", "pending", 1)
    ]
    number = listed[0]["id"]
    row = hub.get(f"/hub/parameter-submissions/{number}").json()["proposals"]["rows"][0]
    assert (row["package_row"]["most_likely"], row["row"]["most_likely"]) == ("30", "15")
    assert row["package_range"]["median"] == pytest.approx(30, abs=0.5)
    assert row["range"]["median"] == pytest.approx(15, abs=0.5)
    assert 10 <= row["range"]["low"] < row["range"]["median"] < row["range"]["high"] <= 20
    assert row["conflict"] is False
    early = hub.post(f"/hub/parameter-submissions/{number}/approve", json={})
    assert early.status_code == 409
    assert "Start review" in early.json()["detail"]
    approved = _approve(hub, number, comment="thank you")
    assert approved.status_code == 200, approved.text
    assert (approved.json()["status"], approved.json()["adopted_version"]) == ("approved", 2)
    # The hub's set has a new version with the value and its source; version 1 is unchanged.
    versions = hub.get(BASE).json()
    assert versions[0]["changes"]["changed"] == ["t0 mode=walk"]
    assert versions[0]["changes"]["added"] == versions[0]["changes"]["removed"] == []
    assert versions[0]["comment"] == (
        f"values adopted from Installation A (parameter submission {number})"
    )
    assert [s["name"] for s in versions[0]["adopted_sources"]] == ["Municipal walking survey"]
    assert versions[1]["adopted_sources"] == []
    _sync(linked)
    seen = _get(analyst, saved["submission"])
    assert (seen["status"], seen["hub_comment"]) == ("approved", "thank you")
    # 3. The next package has the value as its default and cites the source.
    assert hub.post("/hub/study-areas/study-area-a/publish", json={}).status_code == 202
    hub_worker.run_until_idle()
    from solidaritynode_backend.services.packages import read_package

    package = read_package(hub_settings.hub_storage_dir / "packages" / "study-area-a" / "1.1.0")
    cited = {s["name"]: s for s in package.manifest["sources"]}
    assert cited["Municipal walking survey"]["layer_type"] == "parameters"
    assert cited["Municipal walking survey"]["attribution"] == (
        "Municipal installation Installation A"
    )
    _sync(linked)
    state = analyst.get("/parameter-set").json()
    assert state["sets"][0]["submission"] == {
        "id": saved["submission"]["id"],
        "status": "published",
        "published_in": "1.1.0",
    }
    # 4. After the import the override matches the default, and nothing was changed for it.
    download = admin.post("/hub-link/downloads", json={"version": "1.1.0"}).json()
    linked["worker"].run_until_idle()
    done = admin.get(f"/hub-link/downloads/{download['id']}").json()
    imported = admin.post("/packages/import", json={"staging_id": done["staging_id"]})
    assert imported.status_code == 200, imported.text
    seen = _get(analyst, saved["submission"])
    assert (seen["status"], seen["imported_in"]) == ("imported", "1.1.0")
    state = analyst.get("/parameter-set").json()
    assert state["version"] == "study-area-a 1.1.0+local.1"
    assert [(r["row"]["low"], r["status"]) for r in state["reconcile"]] == [("10", "matches")]
    # Keeping it saves a set, but there is nothing to propose any more.
    kept = _save(analyst, _walk(10, 15, 20))
    assert kept["submission"] is None
    assert analyst.get("/parameter-set").json()["reconcile"] == []


def test_a_value_from_operation_data_never_leaves(linked: dict[str, Any], hub_db: Session) -> None:
    analyst = _login(linked["app"], "analyst")
    marked = _visits(0.0341, from_operation_data=True)
    # Alone it makes no submission, and the screen says it is local only.
    alone = _save(analyst, marked, note=f"Visits: {SECRET}")
    assert alone["submission"] is None
    assert analyst.get("/submissions").json() == []
    state = analyst.get("/parameter-set").json()
    assert [v["parameter"] for v in state["values"] if v["local_only"]] == ["intensity"]
    assert (state["sets"][0]["local_only"], state["sets"][0]["submission"]) == (1, None)
    # Next to another value only the other one is proposed, without the note of the set.
    both = _save(analyst, marked, _walk(10, 15, 20), note=f"Visits: {SECRET}")
    _sync(linked)
    seen = _get(analyst, both["submission"])
    assert seen["status"] == "pending_review"
    assert [p["row"]["parameter"] for p in seen["proposals"]["rows"]] == ["t0"]
    traffic = b"".join(b or b"" for _, _, b in linked["fake"].requests)
    assert b"walking survey" in traffic
    for private in (SECRET.encode(), b"0.0341", b"from_operation_data"):
        assert private not in traffic
    stored = hub_db.execute(text("SELECT s::text FROM hub_parameter_submissions s")).scalars().all()
    assert len(stored) == 1
    assert SECRET not in stored[0]


def test_a_value_marked_later_takes_its_submission_back(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    # Queued without the mark; marked before the worker sends it: it never leaves.
    first = _save(analyst, _visits(0.0341), _walk(10, 15, 20))
    second = _save(analyst, _visits(0.0341, from_operation_data=True), _walk(10, 15, 20))
    _sync(linked)
    seen = _get(analyst, first["submission"])
    assert seen["status"] == "withdrawn"
    assert "operation data" in seen["events"][-1]["note"]
    bodies = linked["fake"].bodies(SUBMIT)
    # The other value of the same set is proposed again, alone.
    assert [b["id"] for b in bodies] == [second["submission"]["id"]]
    assert [r["row"]["parameter"] for r in bodies[0]["rows"]] == ["t0"]
    # Received by the hub before it was marked: the next sync withdraws it there too.
    _save(analyst, _visits(0.05), _walk(10, 15, 20))
    _sync(linked)
    third = analyst.get("/parameter-set").json()["sets"][0]["submission"]
    assert third["status"] == "pending_review"
    _save(analyst, _visits(0.05, from_operation_data=True), _walk(10, 15, 20))
    assert _get(analyst, third)["withdraw_requested"] is True
    _sync(linked)
    assert _get(analyst, third)["status"] == "withdrawn"
    states = {
        s["id"]: s["status"] for s in linked["hub_admin"].get("/hub/parameter-submissions").json()
    }
    assert sorted(states.values()) == ["pending", "withdrawn"]


def test_neither_the_file_nor_the_network_takes_a_marked_value(
    linked: dict[str, Any], db: Session, engine: Any
) -> None:
    """Even a stored submission that holds a marked value is stopped at the door."""
    offline = _installation(linked["settings"].model_copy(update={"hub_sync": False}), engine)
    analyst = _login(offline["app"], "analyst")
    draft = _save(analyst, _visits(0.0341))["submission"]
    assert draft["status"] == "draft"
    db.execute(text("UPDATE parameter_override_rows SET from_operation_data = true"))
    db.commit()
    refused = analyst.get(f"/submissions/{draft['id']}/export")
    assert refused.status_code == 409
    assert "does not leave this installation" in refused.json()["detail"]
    db.execute(text("UPDATE submissions SET status = 'sent', sent_at = now()"))
    db.commit()
    _sync(linked)
    assert linked["fake"].bodies(SUBMIT) == []
    assert _get(analyst, draft)["status"] == "withdrawn"


def test_only_what_changed_since_the_last_submission_is_proposed(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")

    def proposed(saved: dict[str, Any]) -> list[tuple[str, str]]:
        rows = _get(analyst, saved["submission"])["proposals"]["rows"]
        return [(p["row"]["parameter"], p["row"]["source"]) for p in rows]

    walk = _walk(10, 15, 20)
    assert proposed(_save(analyst, walk)) == [("t0", "Municipal walking survey")]
    assert proposed(_save(analyst, walk, _visits(0.9))) == [("intensity", SECRET)]
    assert _save(analyst, walk)["submission"] is None  # a change taken back is not a proposal
    walk["row"]["source"] = "Survey of 2026"  # a corrected source is told
    assert proposed(_save(analyst, walk)) == [("t0", "Survey of 2026")]
    # The package's own value, saved as an override, changes nothing.
    assert _save(analyst, walk, _visits(1))["submission"] is None


def test_a_service_configuration_goes_with_its_note(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    state = analyst.get("/parameter-set").json()
    desk = next(s["effective"] for s in state["services"] if s["service_id"] == "S-SD")
    change = {"kind": "services", "row": {**desk, "visit_length_min": "45"}}
    _save(analyst, change, note="Desk: annual report 2025")
    _sync(linked)
    hub = linked["hub_admin"]
    seen = hub.get("/hub/parameter-submissions/1").json()
    assert seen["comment"] == "Desk: annual report 2025"
    row = seen["proposals"]["rows"][0]
    assert (row["package_row"]["visit_length_min"], row["row"]["visit_length_min"]) == ("30", "45")
    assert row["range"] is None  # a setting, not an uncertain value
    approved = _approve(hub, 1)
    assert approved.status_code == 200, approved.text
    assert hub.get(BASE).json()[0]["changes"]["changed"] == ["service S-SD"]


def test_the_offline_file_equals_the_online_submission(linked: dict[str, Any], engine: Any) -> None:
    offline = _installation(linked["settings"].model_copy(update={"hub_sync": False}), engine)
    analyst = _login(offline["app"], "analyst")
    saved = _save(analyst, _walk(10, 15, 20), _visits(0.0341, from_operation_data=True))
    assert saved["submission"]["status"] == "draft"  # nothing waits for a worker that never sends
    archive = analyst.get(f"/submissions/{saved['submission']['id']}/export").content
    assert _get(analyst, saved["submission"])["offline"] is True
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert SECRET.encode() not in b"".join(z.read(n) for n in z.namelist())
        body = json.loads(z.read("submission.json"))
    hub = linked["hub_admin"]
    r = hub.post("/hub/submission-files", content=archive)
    assert r.status_code == 201, r.text
    assert (r.json()["kind"], r.json()["offline"], r.json()["status"]) == (
        "parameters",
        True,
        "pending",
    )
    # The same content over the network finds the submission already there.
    online = _client(linked).post(SUBMIT, json=body)
    assert online.status_code == 200, online.text
    assert online.json()["changeset_id"] == r.json()["id"]
    assert len(hub.get("/hub/parameter-submissions").json()) == 1
    # Back online, the installation learns what the hub did with it.
    _sync(linked)
    assert _get(analyst, saved["submission"])["status"] == "pending_review"


def _client(linked: dict[str, Any]) -> TestClient:
    client = TestClient(linked["fake"].client.app)
    client.headers["Authorization"] = f"Bearer {linked['token']}"
    return client


def _payload(row: dict[str, Any], based_on: dict[str, Any] | None = None, **extra: Any) -> Any:
    return {
        "kind": "parameters",
        "id": str(uuid.uuid4()),
        "study_area_id": "study-area-a",
        "base_package_version": "1.0.0",
        "submitted_by": "u-0a1b2c3d",
        "submitter_role": "analyst",
        "rows": [
            {"kind": "values", "row": {k: str(v) for k, v in row.items()}, "based_on": based_on}
        ],
        **extra,
    }


def test_the_token_covers_its_own_study_area_only(linked: dict[str, Any]) -> None:
    client = _client(linked)
    row = _walk(10, 15, 20)["row"]
    other = client.post(SUBMIT, json=_payload(row, study_area_id="study-area-b"))
    assert other.status_code == 403
    assert "study-area-a" in other.json()["detail"]
    assert TestClient(client.app).post(SUBMIT, json=_payload(row)).status_code == 401
    # The hub has no field for a value computed from operation data, online or in a file.
    marked = _payload(row)
    marked["rows"][0]["from_operation_data"] = True
    assert client.post(SUBMIT, json=marked).status_code == 422
    body = json.dumps(marked).encode()
    from solidaritynode_backend.services.hub.installations import offline_key

    key = bytes.fromhex(offline_key(linked["token"]))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("submission.json", body)
        z.writestr(
            "manifest.json",
            json.dumps(
                {
                    "installation_id": str(linked["installation_id"]),
                    "sha256": hashlib.sha256(body).hexdigest(),
                }
            ),
        )
        z.writestr("signature.txt", hmac.new(key, body, hashlib.sha256).hexdigest())
    refused = linked["hub_admin"].post("/hub/submission-files", content=buffer.getvalue())
    assert refused.status_code == 422
    assert "from_operation_data" in refused.json()["detail"]
    assert linked["hub_admin"].get("/hub/parameter-submissions").json() == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"low": 25}, "submitted row 1"),
        ({"area_id": "M-X"}, "area_id M-X"),
        ({"source": ""}, "source is required"),
    ],
)
def test_the_hub_checks_the_rows_again(
    linked: dict[str, Any], change: dict[str, Any], message: str
) -> None:
    row = {**_walk(10, 15, 20)["row"], **change}
    out = _client(linked).post(SUBMIT, json=_payload(row)).json()
    assert out["state"] == "rejected_by_validation"
    assert message in out["comment"]


def test_a_conflict_is_resolved_before_approving(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    hub = linked["hub_admin"]
    saved = _save(analyst, _walk(10, 15, 20), _visits(0.9))
    _sync(linked)
    # Meanwhile the hub changes one of the two rows.
    from tests.hub.test_parameters import VALUES

    changed = VALUES.replace("t0,,,walk,,,,,pert,20,30,40,", "t0,,,walk,,,,,pert,20,30,50,")
    assert changed != VALUES
    assert hub.post(BASE, json=_body(changed)).status_code == 201
    rows = hub.get("/hub/parameter-submissions/1").json()["proposals"]["rows"]
    assert [(r["row"]["parameter"], r["conflict"]) for r in rows] == [
        ("t0", True),
        ("intensity", False),
    ]
    assert (rows[0]["package_row"]["high"], rows[0]["hub_row"]["high"]) == ("40", "50")
    unresolved = _approve(hub, 1)
    assert unresolved.status_code == 409
    assert "conflicts" in unresolved.json()["detail"]
    done = hub.post("/hub/parameter-submissions/1/approve", json={"resolutions": {"1": "hub"}})
    assert done.status_code == 200, done.text
    after = done.json()["proposals"]["rows"][0]
    assert (after["conflict"], after["resolution"], after["hub_row"]["high"]) == (True, "hub", "50")
    assert hub.get(BASE).json()[0]["changes"]["changed"] == [
        "intensity group_id=ALL service_id=S-SD"
    ]
    _sync(linked)
    conflicts = _get(analyst, saved["submission"])["hub_conflicts"]
    assert [(c["row_no"], c["resolution"]) for c in conflicts] == [(1, "hub")]


def test_rejecting_adopts_nothing_and_only_administrators_decide(
    linked: dict[str, Any], hub_app: Any
) -> None:
    _save(_login(linked["app"], "analyst"), _walk(10, 15, 20))
    _sync(linked)
    hub_analyst = hub_login(hub_app, "analyst")
    assert hub_analyst.get("/hub/parameter-submissions/1").status_code == 200
    for action in ("review", "approve", "reject"):
        r = hub_analyst.post(f"/hub/parameter-submissions/1/{action}", json={})
        assert r.status_code == 403
    hub = linked["hub_admin"]
    hub.post("/hub/parameter-submissions/1/review")
    out = hub.post("/hub/parameter-submissions/1/reject", json={"comment": "one street only"})
    assert (out.json()["status"], out.json()["adopted_version"]) == ("rejected", None)
    assert len(hub.get(BASE).json()) == 1
    again = hub.post("/hub/parameter-submissions/1/approve", json={})
    assert again.status_code == 409


def test_a_later_upload_may_cite_an_adopted_source(linked: dict[str, Any]) -> None:
    hub = linked["hub_admin"]
    _save(_login(linked["app"], "analyst"), _walk(10, 15, 20))
    _sync(linked)
    assert _approve(hub, 1).status_code == 200
    from tests.hub.test_parameters import SOURCE, VALUES

    demo = f"t0,,,walk,,,,,pert,20,30,40,,,,,,minutes,{SOURCE['name']}"
    assert demo in VALUES
    kept = VALUES.replace(demo, "t0,,,walk,,,,,pert,10,16,20,,,,,,minutes,Municipal walking survey")
    saved = hub.post(BASE, json=_body(kept))
    assert saved.status_code == 201, saved.text
    assert [s["name"] for s in saved.json()["adopted_sources"]] == ["Municipal walking survey"]
    # An upload without it drops it from the sources of the package.
    assert hub.post(BASE, json=_body()).json()["adopted_sources"] == []


def test_a_viewer_does_not_see_submissions(linked: dict[str, Any]) -> None:
    _save(_login(linked["app"], "analyst"), _walk(10, 15, 20))
    viewer = _login(linked["app"], "viewer").get("/parameter-set").json()
    assert viewer["sets"][0]["submission"] is None
