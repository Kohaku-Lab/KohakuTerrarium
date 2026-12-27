"""The check before a resume when the file of the session is in use or cannot be read."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.routes.persistence.resume.preflight_metadata import (
    local_metadata_reader,
)
from kohakuterrarium.session.occupancy.gate import GATE, ResourceReleaseError
from kohakuterrarium.session.readonly.candidate import MetadataReadError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    path = tmp_path / "saved.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("saved", "agent", "", str(tmp_path), ["alice"])
    return path


def _check(app):
    client = TestClient(app, raise_server_exceptions=False)
    return client.post("/api/sessions/saved/resume/preflight")


@pytest.mark.parametrize("opened", [SessionStore, HistoryIndex])
def test_a_session_that_kt_has_open_is_checked_too(path, opened):
    app = create_app()
    with closing(opened(str(path))):
        answer = _check(app)
        assert answer.status_code == 200 and answer.json()["ready"]
    answer = _check(app)
    assert answer.status_code == 200 and answer.json()["ready"]
    assert not GATE.snapshot(path).registered


@pytest.mark.parametrize("fail_on", [1, 2])
@pytest.mark.parametrize(
    "error, status, code",
    [
        (
            MetadataReadError("resource", OSError("secret")),
            503,
            "session_metadata_resource_unavailable",
        ),
        (
            ResourceReleaseError("secret"),
            503,
            "session_metadata_resource_unavailable",
        ),
        (
            MetadataReadError("sql", OSError("secret")),
            500,
            "session_metadata_read_failed",
        ),
    ],
)
def test_a_read_that_fails_is_told_by_its_kind_and_never_as_ready(
    path, error, status, code, fail_on
):
    reads = []

    def read(path):
        reads.append(path)
        if len(reads) < fail_on:
            return read_session_meta(path)
        raise error

    app = create_app()
    app.dependency_overrides[local_metadata_reader] = lambda: read
    answer = _check(app)
    assert answer.status_code == status
    assert answer.json()["detail"]["code"] == code
    assert "secret" not in answer.text and "ready" not in answer.json()
