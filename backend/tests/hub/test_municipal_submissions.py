"""Municipal side of submissions, against a real hub app in the same test (ADR 0014 Part A).

The municipal worker's transport is replaced by one that calls the hub app directly, so every
request it sends can be inspected, and the hub can be made unreachable.
"""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import login
from tests.hub.conftest import IMPORTS, hub_login, onboard
from tests.hub.test_publish import _area, _import_facilities, _package_dir, _publish

HUB_URL = "http://hub.test/api"


class FakeHub:
    """Transport to the hub app; records requests and can drop the connection."""

    def __init__(self, app: Any) -> None:
        self.client = TestClient(app)
        self.requests: list[tuple[str, str, bytes | None]] = []
        self.down = False
        self.lose_reply = False

    def __call__(
        self, method: str, url: str, headers: Any, body: bytes | None
    ) -> tuple[int, bytes]:
        from solidaritynode_backend.services.submissions import HubUnreachableError

        if self.down:
            raise HubUnreachableError("connection refused")
        path = url.removeprefix(HUB_URL)
        self.requests.append((method, path, body))
        response = self.client.request(
            method, path, content=body, headers={k: v for k, v in headers.items()}
        )
        if self.lose_reply and method == "POST":
            raise HubUnreachableError("connection reset after sending")
        return response.status_code, response.content

    def bodies(self, path: str) -> list[dict[str, Any]]:
        return [json.loads(b) for m, p, b in self.requests if m == "POST" and p == path and b]


@pytest.fixture
def linked(
    hub_db: Session,
    hub_settings: Any,
    hub_worker: Any,
    demo_sources: None,
    hub_users: Any,
    hub_app: Any,
    db: Session,
    settings: Any,
    users: Any,
    engine: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    """A hub that published study-area-a 1.0.0, and a municipal installation linked to it."""
    from solidaritynode_backend.config import get_settings
    from solidaritynode_backend.main import create_app
    from solidaritynode_backend.services import submissions
    from solidaritynode_backend.services.hub.installations import register_installation
    from solidaritynode_backend.services.packages import import_package, read_package
    from solidaritynode_backend.worker import build_worker

    onboard(hub_db, hub_settings, hub_worker, "M-A")
    _import_facilities(hub_db, hub_settings, "M-A", "facilities-M-A.csv")
    _area(hub_db, hub_settings, "study-area-a", "M-A")
    package = _publish(hub_db, hub_settings, hub_worker, "study-area-a")
    _, token = register_installation(hub_db, "Municipality A installation", "study-area-a", 1)
    hub_db.commit()
    import_package(db, settings, read_package(_package_dir(hub_settings, package)), None)
    db.execute(
        text(
            "UPDATE hub_link SET study_area_id = NULL, installation_id = NULL, "
            "installation_name = NULL, packages = '[]', last_error = NULL, last_sync_at = NULL, "
            "last_contact_at = NULL"
        )
    )
    db.commit()
    municipal = settings.model_copy(
        update={"hub_url": HUB_URL, "hub_token": type(settings.hub_token)(token)}
    )
    fake = FakeHub(hub_app)
    monkeypatch.setattr(submissions, "TRANSPORT", fake)
    app = create_app(municipal)
    app.dependency_overrides[get_settings] = lambda: municipal
    return {
        "app": app,
        "settings": municipal,
        "worker": build_worker(municipal, engine),
        "fake": fake,
        "hub_app": hub_app,
        "token": token,
    }


def _login(app: Any, name: str) -> TestClient:
    return login(app, name)


def _upload(client: TestClient, file: str, **params: Any) -> dict[str, Any]:
    response = client.post(
        "/submissions/upload",
        params={"municipality": "M-A", "file_name": file, **params},
        content=(IMPORTS / file).read_bytes(),
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


def _sync(linked: dict[str, Any]) -> None:
    from solidaritynode_backend.services.submissions import SYNC_JOB_KIND

    with Session(linked["worker"].engine) as db:
        db.execute(text("UPDATE submissions SET next_attempt_at = now() WHERE status = 'sent'"))
        busy = db.execute(
            text("SELECT 1 FROM jobs WHERE kind = :k AND status = 'queued'"), {"k": SYNC_JOB_KIND}
        ).first()
        if not busy:
            from solidaritynode_backend.jobs import PostgresJobRunner

            PostgresJobRunner(db).submit(SYNC_JOB_KIND, {})
        db.commit()
    linked["worker"].run_until_idle()


def test_personal_data_never_leaves_the_installation(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    # The published data plus personal columns, and one real change (an empty one is not sent).
    content = (
        (IMPORTS / "facilities-M-A-personal.csv")
        .read_text()
        .replace("Service desk 2 (fictional)", "Service desk two (fictional)")
    )
    response = analyst.post(
        "/submissions/upload",
        params={"municipality": "M-A", "file_name": "facilities-M-A-personal.csv"},
        content=content.encode(),
    )
    assert response.status_code == 201, response.text
    draft = dict(response.json())
    assert len(draft["items"]) == 1
    codes = [e["code"] for e in draft["report"]["entries"]]
    assert codes.count("hub.import.personal_column") == 2
    assert "hub.import.personal_value" in codes
    assert draft["status"] == "draft"
    assert linked["fake"].requests == []  # nothing sent while checking locally
    sent = analyst.post(f"/submissions/{draft['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"
    _sync(linked)
    bodies = linked["fake"].bodies("/hub/installation/submissions")
    assert len(bodies) == 1
    raw = json.dumps(bodies[0])
    for personal in ("Maria", "contact_person", "mobile", "6900000000", "6912345678"):
        assert personal not in raw
    assert bodies[0]["submitted_by"].startswith("u-")
    assert "analyst" not in bodies[0]["submitted_by"]
    done = analyst.get(f"/submissions/{draft['id']}").json()
    assert done["status"] == "pending_review"
    assert [e["to_status"] for e in done["events"]] == [
        "draft",
        "sent",
        "received",
        "pending_review",
    ]


def test_hub_unreachable_retries_and_arrives_once(linked: dict[str, Any], hub_db: Session) -> None:
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    analyst.post(f"/submissions/{draft['id']}/send", json={})
    linked["fake"].down = True
    _sync(linked)
    after = analyst.get(f"/submissions/{draft['id']}").json()
    assert after["status"] == "sent"
    assert after["attempts"] == 1
    assert "could not be reached" in after["last_error"]
    # The hub receives the next try but the reply is lost: still "sent", tried again.
    linked["fake"].down = False
    linked["fake"].lose_reply = True
    _sync(linked)
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "sent"
    linked["fake"].lose_reply = False
    _sync(linked)
    final = analyst.get(f"/submissions/{draft['id']}").json()
    assert final["status"] == "pending_review"
    assert len(linked["fake"].bodies("/hub/installation/submissions")) == 2
    count = hub_db.execute(
        text("SELECT count(*) FROM hub_changesets WHERE submission_uuid = :u"),
        {"u": draft["id"]},
    ).scalar_one()
    assert count == 1  # the resend did not create a duplicate


def test_check_now_ends_the_backoff_wait(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    analyst.post(f"/submissions/{draft['id']}/send", json={})
    linked["fake"].down = True
    _sync(linked)
    waiting = analyst.get(f"/submissions/{draft['id']}").json()
    assert waiting["next_attempt_at"] is not None
    linked["fake"].down = False
    linked["worker"].run_until_idle()  # nothing queued: still waiting
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "sent"
    assert analyst.post("/submissions/sync").json() == {"queued": True}
    linked["worker"].run_until_idle()  # no manual reset of next_attempt_at here
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "pending_review"


def test_whole_flow_to_imported(
    linked: dict[str, Any], hub_db: Session, hub_settings: Any, hub_worker: Any
) -> None:
    analyst = _login(linked["app"], "analyst")
    admin = _login(linked["app"], "admin")
    draft = _upload(analyst, "facilities-M-A-update.csv", comment="corrected throughput")
    assert draft["report"]["summary"] == {"add": 1, "update": 1, "close": 0}
    analyst.post(f"/submissions/{draft['id']}/send", json={})
    _sync(linked)
    changeset_id = analyst.get(f"/submissions/{draft['id']}").json()["hub_changeset_id"]
    hub_admin = hub_login(linked["hub_app"], "admin")
    cs = hub_admin.get(f"/hub/changesets/{changeset_id}").json()
    assert cs["source"].startswith("submitted by municipality M-A (installation Municipality A")
    assert hub_admin.post(f"/hub/changesets/{changeset_id}/review").status_code == 200
    assert (
        hub_admin.post(
            f"/hub/changesets/{changeset_id}/approve", json={"comment": "thanks"}
        ).status_code
        == 200
    )
    _sync(linked)
    approved = analyst.get(f"/submissions/{draft['id']}").json()
    assert approved["status"] == "approved"
    assert approved["hub_comment"] == "thanks"
    assert hub_admin.post("/hub/study-areas/study-area-a/publish", json={}).status_code == 202
    hub_worker.run_until_idle()
    _sync(linked)
    assert analyst.get(f"/submissions/{draft['id']}").json()["published_in"] == "1.1.0"
    link = admin.get("/hub-link").json()
    assert [v["version"] for v in link["new_versions"]] == ["1.1.0"]
    assert link["token_present"] is True
    assert linked["token"] not in json.dumps(link)
    download = admin.post("/hub-link/downloads", json={"version": "1.1.0"}).json()
    linked["worker"].run_until_idle()
    done = admin.get(f"/hub-link/downloads/{download['id']}").json()
    assert done["status"] == "done", done
    preview = admin.get(f"/hub-link/downloads/{download['id']}/preview").json()
    assert preview["version"] == "1.1.0"
    assert preview["layers"]["facilities"]["added"] == ["HF-000004"]
    imported = admin.post("/packages/import", json={"staging_id": done["staging_id"]})
    assert imported.status_code == 200, imported.text
    final = analyst.get(f"/submissions/{draft['id']}").json()
    assert (final["status"], final["imported_in"]) == ("imported", "1.1.0")


def test_withdraw_before_review(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    assert analyst.post(f"/submissions/{draft['id']}/withdraw").json()["status"] == "withdrawn"
    other = _upload(analyst, "facilities-M-A-update.csv")
    analyst.post(f"/submissions/{other['id']}/send", json={})
    _sync(linked)
    asked = analyst.post(f"/submissions/{other['id']}/withdraw").json()
    assert asked["withdraw_requested"] is True
    _sync(linked)
    assert analyst.get(f"/submissions/{other['id']}").json()["status"] == "withdrawn"
    # Another analyst cannot withdraw someone else's submission.
    third = _upload(analyst, "facilities-M-A-update.csv")
    refused = _login(linked["app"], "analyst2").post(f"/submissions/{third['id']}/withdraw")
    assert refused.status_code == 403


def test_conflict_resolution_is_visible_to_the_submitter(
    linked: dict[str, Any], hub_db: Session, hub_settings: Any
) -> None:
    from solidaritynode_backend.services.hub.facilities import approve_changeset, manual_changeset

    edit = manual_changeset(
        hub_db,
        hub_settings,
        "M-A",
        "HF-000002",
        {"notes": "changed by the hub"},
        [],
        False,
        "hub",
        1,
    )
    approve_changeset(hub_db, hub_settings, edit, 1)
    hub_db.commit()
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    analyst.post(f"/submissions/{draft['id']}/send", json={})
    _sync(linked)
    changeset_id = analyst.get(f"/submissions/{draft['id']}").json()["hub_changeset_id"]
    hub_admin = hub_login(linked["hub_app"], "admin")
    items = hub_admin.get(f"/hub/changesets/{changeset_id}").json()["items"]
    conflicted = [i for i in items if i["conflict"]]
    assert [i["facility_id"] for i in conflicted] == ["HF-000002"]
    assert "notes" in conflicted[0]["conflict"]["fields"]
    hub_admin.post(f"/hub/changesets/{changeset_id}/review")
    hub_admin.post(
        f"/hub/changesets/{changeset_id}/approve",
        json={"resolutions": {str(conflicted[0]["item_no"]): "municipality"}},
    )
    _sync(linked)
    seen = analyst.get(f"/submissions/{draft['id']}").json()
    assert seen["hub_conflicts"][0]["facility_id"] == "HF-000002"
    assert seen["hub_conflicts"][0]["resolution"] == "municipality"


def test_offline_file_matches_the_online_submission(linked: dict[str, Any]) -> None:
    analyst = _login(linked["app"], "analyst")
    online = _upload(analyst, "facilities-M-A-update.csv")
    analyst.post(f"/submissions/{online['id']}/send", json={})
    _sync(linked)
    offline = _upload(analyst, "facilities-M-A-update.csv")
    exported = analyst.get(f"/submissions/{offline['id']}/export")
    assert exported.status_code == 200, exported.text
    assert analyst.get(f"/submissions/{offline['id']}").json()["offline"] is True
    hub_admin = hub_login(linked["hub_app"], "admin")
    uploaded = hub_admin.post("/hub/submission-files", content=exported.content)
    assert uploaded.status_code == 201, uploaded.text
    on_id = analyst.get(f"/submissions/{online['id']}").json()["hub_changeset_id"]
    on = hub_admin.get(f"/hub/changesets/{on_id}").json()

    def strip(cs: dict[str, Any]) -> list[Any]:
        return [(i["action"], i["facility_id"], i["fields"], i["after"]) for i in cs["items"]]

    assert strip(on) == strip(uploaded.json())
    _sync(linked)
    assert analyst.get(f"/submissions/{offline['id']}").json()["status"] == "pending_review"


MUNICIPAL_ENDPOINTS = {
    ("GET", "/submissions"): "analyst",
    ("POST", "/submissions/upload"): "analyst",
    ("POST", "/submissions/edits"): "analyst",
    ("POST", "/submissions/sync"): "analyst",
    ("GET", "/submissions/sync"): "analyst",
    ("GET", "/submissions/{submission_id}"): "analyst",
    ("POST", "/submissions/{submission_id}/send"): "analyst",
    ("POST", "/submissions/{submission_id}/withdraw"): "analyst",
    ("GET", "/submissions/{submission_id}/export"): "analyst",
    ("GET", "/hub-link"): "admin",
    ("GET", "/hub-link/pseudonyms"): "admin",
    ("POST", "/hub-link/downloads"): "admin",
    ("GET", "/hub-link/downloads/{download_id}"): "admin",
    ("GET", "/hub-link/downloads/{download_id}/preview"): "admin",
}


def test_every_municipal_endpoint_per_role(linked: dict[str, Any]) -> None:
    app = linked["app"]
    routes = {
        (m.upper(), p)
        for p, ops in app.openapi()["paths"].items()
        if p.startswith(("/submissions", "/hub-link"))
        for m in ops
    }
    assert routes == set(MUNICIPAL_ENDPOINTS)
    roles = ("viewer", "analyst", "admin")
    zero = "00000000-0000-0000-0000-000000000000"
    for (method, path), lowest in MUNICIPAL_ENDPOINTS.items():
        url = path.replace("{submission_id}", zero).replace("{download_id}", zero)
        assert TestClient(app).request(method, url, json={}).status_code == 401
        for role in roles:
            code = _login(app, role).request(method, url, json={}).status_code
            if roles.index(role) < roles.index(lowest):
                assert code == 403, (role, method, path, code)
            else:
                assert code not in (401, 403), (role, method, path, code)
    # The hub has no such routes, and a municipal installation has no /hub routes.
    assert TestClient(linked["hub_app"]).get("/submissions").status_code == 404
    assert _login(app, "admin").get("/hub/installations").status_code == 404


def test_an_offline_complete_list_needs_the_closure_count(linked: dict[str, Any]) -> None:
    """Exporting a complete list asks for the number of closures, as sending does."""
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv", complete_list="true")
    closing = sum(1 for i in draft["items"] if i["action"] == "close")
    assert closing > 0
    url = f"/submissions/{draft['id']}/export"
    assert analyst.get(url).status_code == 409
    assert analyst.get(url, params={"confirm_close": closing + 1}).status_code == 409
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "draft"
    exported = analyst.get(url, params={"confirm_close": closing})
    assert exported.status_code == 200, exported.text
    # Exporting the same file again later needs no new confirmation.
    assert analyst.get(url).status_code == 200


def test_an_installation_that_never_reached_the_hub_exports_a_signed_file(
    linked: dict[str, Any],
) -> None:
    """The token carries the installation id: no sync is needed to sign (ADR 0014 A3)."""
    with Session(linked["worker"].engine) as db:
        assert db.execute(text("SELECT installation_id FROM hub_link")).scalar() is None
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    exported = analyst.get(f"/submissions/{draft['id']}/export")
    assert exported.status_code == 200, exported.text
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(exported.content)).read("manifest.json"))
    assert manifest["installation_id"] in linked["token"]
    uploaded = hub_login(linked["hub_app"], "admin").post(
        "/hub/submission-files", content=exported.content
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["offline"] is True


def test_withdrawing_an_offline_file_the_hub_never_received_is_immediate(
    linked: dict[str, Any],
) -> None:
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A-update.csv")
    assert analyst.get(f"/submissions/{draft['id']}/export").status_code == 200
    sent = analyst.get(f"/submissions/{draft['id']}").json()
    assert (sent["status"], sent["offline"]) == ("sent", True)
    withdrawn = analyst.post(f"/submissions/{draft['id']}/withdraw").json()
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["withdraw_requested"] is False
    _sync(linked)  # nothing is asked of the hub for it
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "withdrawn"
    assert not [p for _, p, _ in linked["fake"].requests if p.endswith("/withdraw")]


def test_with_sync_off_send_is_refused_and_export_offered(linked: dict[str, Any]) -> None:
    from solidaritynode_backend.config import get_settings
    from solidaritynode_backend.main import create_app

    off = linked["settings"].model_copy(update={"hub_sync": False})
    app = create_app(off)
    app.dependency_overrides[get_settings] = lambda: off
    analyst = _login(app, "analyst")
    assert analyst.get("/submissions/sync").json()["sync_enabled"] is False
    draft = _upload(analyst, "facilities-M-A-update.csv")
    refused = analyst.post(f"/submissions/{draft['id']}/send", json={})
    assert refused.status_code == 409
    assert "switched off" in refused.json()["detail"]
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "draft"
    assert analyst.get(f"/submissions/{draft['id']}/export").status_code == 200


@pytest.mark.parametrize(
    "failure", ["ValueError: unknown url type", "OSError: No space left on device"]
)
def test_a_download_that_fails_in_any_way_ends_failed(
    linked: dict[str, Any], monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    from solidaritynode_backend.services import submissions

    _sync(linked)  # the hub lists 1.0.0
    kind, text_ = failure.split(": ", 1)
    error = {"ValueError": ValueError, "OSError": OSError}[kind](text_)

    def fail(*_: Any, **__: Any) -> Any:
        raise error

    if kind == "ValueError":
        monkeypatch.setattr(submissions, "TRANSPORT", fail)
    else:
        monkeypatch.setattr(submissions, "stage_upload", fail)
    admin = _login(linked["app"], "admin")
    download = admin.post("/hub-link/downloads", json={"version": "1.0.0"}).json()
    linked["worker"].run_until_idle()
    done = admin.get(f"/hub-link/downloads/{download['id']}").json()
    assert done["status"] == "failed", done
    assert text_ in done["error"]


def test_a_download_the_hub_refuses_says_why(
    linked: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from solidaritynode_backend.services import submissions

    _sync(linked)
    monkeypatch.setattr(submissions, "TRANSPORT", lambda *_: (500, b"Internal Server Error"))
    admin = _login(linked["app"], "admin")
    download = admin.post("/hub-link/downloads", json={"version": "1.0.0"}).json()
    linked["worker"].run_until_idle()
    done = admin.get(f"/hub-link/downloads/{download['id']}").json()
    assert (done["status"], done["error"]) == ("failed", "the hub answered with status 500")


def test_status_poll_pages_through_many_submissions(
    linked: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hub answers for at most POLL_PAGE ids; every page is asked, none is dropped."""
    from solidaritynode_backend.services import submissions

    monkeypatch.setattr(submissions, "POLL_PAGE", 2)
    analyst = _login(linked["app"], "analyst")
    ids = []
    for _ in range(5):
        draft = _upload(analyst, "facilities-M-A-update.csv")
        assert analyst.post(f"/submissions/{draft['id']}/send", json={}).status_code == 200
        ids.append(draft["id"])
    _sync(linked)  # sends them: received, pending review
    hub_admin = hub_login(linked["hub_app"], "admin")
    for sid in ids:
        cs = analyst.get(f"/submissions/{sid}").json()["hub_changeset_id"]
        assert hub_admin.post(f"/hub/changesets/{cs}/review").status_code == 200
        assert (
            hub_admin.post(f"/hub/changesets/{cs}/reject", json={"comment": "no"}).status_code
            == 200
        )
    linked["fake"].requests.clear()
    _sync(linked)
    polls = [p for m, p, _ in linked["fake"].requests if m == "GET" and "submissions?" in p]
    assert len(polls) == 3  # 5 ids in pages of 2
    assert {analyst.get(f"/submissions/{sid}").json()["status"] for sid in ids} == {"rejected"}


def test_a_submission_that_changes_nothing_cannot_be_sent_or_exported(
    linked: dict[str, Any],
) -> None:
    analyst = _login(linked["app"], "analyst")
    draft = _upload(analyst, "facilities-M-A.csv")  # the published data again
    assert draft["items"] == []
    for refused in (
        analyst.post(f"/submissions/{draft['id']}/send", json={}),
        analyst.get(f"/submissions/{draft['id']}/export"),
    ):
        assert refused.status_code == 409
        assert "nothing to send" in refused.json()["detail"]
    assert analyst.get(f"/submissions/{draft['id']}").json()["status"] == "draft"
