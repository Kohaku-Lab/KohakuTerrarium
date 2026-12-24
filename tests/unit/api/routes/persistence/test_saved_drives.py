"""The drives of a session read from its files, without an engine that runs it."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence import saved_drives
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.drives import drives as facade
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.store.store import (
    SqliteDriveRepository,
    drive_sidecar_path,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent
from kohakuterrarium.utils.file.lock import FileLock

OPS = ActorRef("user", "ops")


def _create_req(title: str) -> CreateDriveRequest:
    return CreateDriveRequest(
        kind="generic",
        title=title,
        scope_type="creature",
        scope_id="root",
        owner=OPS,
        owner_scope="creature",
        created_by=OPS,
    )


async def _make_saved_session(session_dir: Path) -> str:
    """Create + persist one Drive, return the saved session file stem."""
    engine = Terrarium(
        session_dir=str(session_dir),
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    root = Creature(
        creature_id="root",
        name="root",
        agent=_FakeAgent(name="root"),
        is_privileged=True,
    )
    await engine.add_creature(root, session=True)
    gid = root.graph_id
    svc = LocalTerrariumService(engine)
    await facade.create_record(
        svc,
        graph_id=gid,
        actor=OPS,
        body={"kind": "generic", "title": "persisted watch", "spec": {"secret": 1}},
        is_privileged=True,
        operator=True,
    )
    await engine.shutdown()
    return gid


@pytest.fixture
def kt(tmp_path, monkeypatch):
    """``kt.drives(name)`` asks for the drives; ``kt.live`` holds the running stores."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    engine = Terrarium()
    app = FastAPI()
    app.include_router(saved_drives.router, prefix="/sessions")
    app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
    client = TestClient(app)
    return SimpleNamespace(
        folder=tmp_path,
        live=engine._session_stores,
        drives=lambda name: client.get(f"/sessions/{name}/drives"),
    )


def _files(folder: Path) -> dict[str, tuple[int, int]]:
    """Every file of a session with its size and time, without the locks."""
    named = [path for path in folder.glob("*.kohakutr*") if path.suffix != ".lock"]
    found = {path.name: path.stat() for path in named}
    return {name: (stat.st_size, stat.st_mtime_ns) for name, stat in found.items()}


async def test_reading_the_drives_changes_no_file_and_shows_no_spec(kt):
    await _make_saved_session(kt.folder)
    [path] = kt.folder.glob("*.kohakutr")
    # A file without drives, not even a database yet.
    (kt.folder / "bare.kohakutr").touch()
    before = _files(kt.folder)
    [row] = kt.drives(path.stem).json()["drives"]
    assert row["title"] == "persisted watch"
    assert row["status_change"]["what"] == "started"
    assert row["allowed_actions"] == []
    assert "spec" not in row
    assert kt.drives("bare").json()["drives"] == []
    assert _files(kt.folder) == before
    assert kt.drives("no-such-session").status_code == 404


async def test_what_is_only_in_the_log_is_read_too(kt):
    """An ``immutable`` open would miss what the last writer committed."""
    await _make_saved_session(kt.folder)
    [path] = kt.folder.glob("*.kohakutr")
    sidecar = str(drive_sidecar_path(str(path)))
    writing = SqliteDriveRepository(sidecar)
    try:
        asked = _create_req("wal-only watch")
        await writing.create_drive(asked, actor=OPS, graph_id="g1")
        assert Path(f"{sidecar}-wal").exists()
        rows = kt.drives(path.stem).json()["drives"]
        assert {row["title"] for row in rows} == {"persisted watch", "wal-only watch"}
    finally:
        writing.close_blocking()


async def test_a_session_somebody_writes_is_refused_unless_it_runs_here(kt):
    """One that runs here is found by its graph and shows its drives elsewhere."""
    await _make_saved_session(kt.folder)
    [path] = kt.folder.glob("*.kohakutr")
    holder = FileLock(f"{path}.lock")
    holder.acquire()
    try:
        refused = kt.drives(path.stem)
        assert refused.status_code == 409
        assert "live writer" in refused.json()["detail"]
    finally:
        holder.release()
    for locked, titles in ((False, ["persisted watch"]), (True, [])):
        store = kt.live["graph_live"] = SessionStore(path, writer_lock=locked)
        try:
            answer = kt.drives("graph_live")
            assert answer.status_code == 200, answer.text
            assert [row["title"] for row in answer.json()["drives"]] == titles
        finally:
            store.close()
