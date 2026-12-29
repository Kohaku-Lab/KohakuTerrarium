"""``/api/app``: what may be installed, and the update itself."""

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.routes.app import update as app_update
from kohakuterrarium.launcher import newer
from kohakuterrarium.launcher import settings as launcher_settings
from kohakuterrarium.launcher.pointer import ActivePointer, note_left
from kohakuterrarium.launcher.update_runner import UpdateResult
from tests.helpers.waiting import wait_until

SOCKET = "/ws/app/update"


@pytest.fixture
def client():
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(app_update.router, prefix="/api/app")
    app.include_router(app_update.ws_router)
    return TestClient(app)


@pytest.mark.parametrize(
    "state, code", [({"desktop_source": True}, 409), ({"lab_mode": "lab-client"}, 404)]
)
def test_an_app_that_does_not_own_its_install_offers_nothing(client, state, code):
    for name, value in state.items():
        setattr(client.app.state, name, value)
    for method, path in (
        ("GET", "settings"),
        ("PUT", "settings"),
        ("GET", "state"),
        ("GET", "runtime"),
        ("GET", "newer"),
        ("POST", "feeds/probe"),
        ("POST", "update"),
        ("POST", "rollback"),
        ("POST", "check"),
    ):
        answer = client.request(
            method, f"/api/app/{path}", json={} if method != "GET" else None
        )
        assert answer.status_code == code, path
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(SOCKET):
            pass
    assert closed.value.code == 4404


def test_an_install_without_the_launcher_has_no_release_and_changes_nothing(client):
    state = client.get("/api/app/state").json()
    assert (state["active"], state["installed"]) == (None, [])
    assert state["launcher_install"] is False
    assert client.get("/api/app/runtime").json()["active"] is None
    assert client.post("/api/app/update").status_code == 409
    assert client.post("/api/app/rollback").status_code == 409


@pytest.mark.parametrize(
    "active, pinned, latest, offered",
    [
        ("2.2.1.dev1", None, "2.2.0", False),
        ("2.2.1.dev1", None, "2.2.1.dev1", False),
        ("2.2.0", None, "2.2.1.dev1", True),
        ("2.2.1.dev1", "2.2.0", "2.3.0", True),
        ("2.2.0", "2.2.0", "2.3.0", False),
        (None, None, "2.2.0", True),
        ("2.2.0", None, None, False),
    ],
)
def test_only_a_newer_or_a_pinned_release_is_offered(
    client, monkeypatch, active, pinned, latest, offered
):
    pointer = None if active is None else SimpleNamespace(version=active)
    releases = [] if latest is None else [{"version": latest}]
    monkeypatch.setattr(app_update, "read_active_pointer", lambda: pointer)
    monkeypatch.setattr(app_update, "fetch_manifest", lambda *_a, **_k: {})
    monkeypatch.setattr(
        app_update, "list_available_releases", lambda *_a, **_k: releases
    )
    client.put("/api/app/settings", json={"pinned_version": pinned})
    probed = client.post("/api/app/feeds/probe").json()
    assert (probed["latest_version"], probed["update_available"]) == (latest, offered)


def _kt_with(monkeypatch, tmp_path, *, runs, app, changed, newest, mode):
    """A desktop app that brought ``app`` and runs ``runs``, which says that the app
    ``changed`` last in that version; ``newest`` is out."""
    if changed:
        (tmp_path / "shell_version.txt").write_text(f"{changed}\n")
    monkeypatch.setattr(newer, "SHELL_VERSION", tmp_path / "shell_version.txt")
    (tmp_path / f"kohakuterrarium-{app}-any.tar.gz").touch()
    monkeypatch.setenv("KT_BUNDLED_RELEASE_DIR", str(tmp_path))
    monkeypatch.setenv("KT_DESKTOP_SHELL", "tauri")
    monkeypatch.setattr(newer, "running_release", lambda: runs)
    monkeypatch.setattr(newer, "is_launcher_install", lambda: True)
    monkeypatch.setattr(newer, "newest_version", lambda _settings: newest)
    active = SimpleNamespace(version=runs)
    monkeypatch.setattr(newer, "read_active_pointer", lambda: active)
    chosen = launcher_settings.load()
    chosen.update.mode = mode
    launcher_settings.save(chosen)


OLD_APP = {"version": "2.2.7", "release": "3.0.0", "changed": "3.0.0"}


@pytest.mark.parametrize(
    "mode, app, changed, newest, release, shell",
    [
        ("notify-on-launch", "2.2.7", "3.0.0", "3.0.1", "3.0.1", OLD_APP),
        ("notify-on-launch", "2.2.7", "2.2.7", "3.0.0", None, None),
        ("notify-on-launch", "2.2.7", "2.2.6", "3.0.0", None, None),
        ("notify-on-launch", "2.2.7", "", "3.0.0", None, None),
        ("notify-on-launch", "3.0.1", "3.0.0", "3.0.0", None, None),
        ("auto-on-launch", "2.2.7", "3.0.0", "3.0.1", None, OLD_APP),
        ("manual", "2.2.7", "3.0.0", "3.0.1", None, OLD_APP),
    ],
)
def test_the_page_is_told_of_a_newer_release_and_of_an_app_that_changed(
    client, monkeypatch, tmp_path, mode, app, changed, newest, release, shell
):
    kt = {"runs": "3.0.0", "app": app, "changed": changed, "newest": newest}
    _kt_with(monkeypatch, tmp_path, mode=mode, **kt)
    told = client.get("/api/app/newer").json()
    assert told == {"mode": mode, "release": release, "shell": shell}


@pytest.mark.parametrize(
    "app, left, pinned, returns",
    [
        ("2.2.7", "3.0.0", None, "3.0.0"),
        ("2.2.7", "", None, None),
        ("2.2.7", "3.0.0", "2.2.7", None),
        ("3.0.0rc1", "3.0.0", None, None),
        ("3.0.0", "3.0.1", None, None),
    ],
)
def test_the_page_is_told_what_an_old_desktop_app_installs_again(
    client, monkeypatch, tmp_path, app, left, pinned, returns
):
    kt = {"runs": "3.0.0", "app": app, "changed": "", "newest": "3.0.0"}
    _kt_with(monkeypatch, tmp_path, mode="auto-on-launch", **kt)
    if left:
        note_left(ActivePointer(version=left, build_id="", installed_at=""))
    client.put("/api/app/settings", json={"pinned_version": pinned})
    assert client.get("/api/app/state").json()["returns"] == returns
    monkeypatch.delenv("KT_DESKTOP_SHELL")
    assert client.get("/api/app/state").json()["returns"] is None


class _Page:
    """The page's end of the socket; ``at_frame`` runs for every frame that arrives."""

    def __init__(self, at_frame=lambda _frame: None):
        self.frames, self.at_frame = [], at_frame

    async def send_text(self, text):
        frame = json.loads(text)
        self.at_frame(frame)
        self.frames.append(frame)


@pytest.mark.parametrize("ok", [True, False])
async def test_progress_arrives_while_the_update_still_runs(monkeypatch, ok):
    arrived = threading.Event()

    def update(push, *, ahead):
        push("download", 10, "first")
        assert arrived.wait(10), "progress must arrive while the update runs"
        push("extract", 80, "second")
        return UpdateResult(ok=ok, version="1.2.3", error=None if ok else "smoke")

    monkeypatch.setattr(app_update, "run_update", update)
    page = _Page(lambda _frame: arrived.set())
    await asyncio.wait_for(app_update._stream_update(page), 20)
    assert [f["message"] for f in page.frames[:-1]] == ["first", "second"]
    assert page.frames[-1]["status"] == ("ok" if ok else "failed")


@pytest.mark.parametrize("end", ["success", "failure", "disconnect", "cancel"])
async def test_nothing_is_left_waiting_however_the_update_ends(monkeypatch, end):
    started, release = threading.Event(), threading.Event()
    before = asyncio.all_tasks()

    def update(push, *, ahead):
        started.set()
        assert release.wait(10)
        push("extract", 90, "late")
        if end == "failure":
            raise RuntimeError("updater failed")
        return UpdateResult(ok=True, version="1.2.3")

    def leave(_frame):
        if end == "disconnect":
            raise WebSocketDisconnect()

    monkeypatch.setattr(app_update, "run_update", update)
    page = _Page(leave)
    task = asyncio.create_task(app_update._stream_update(page))
    try:
        await wait_until(started.is_set, timeout=10)
        if end == "cancel":
            task.cancel()
        release.set()
        done, _ = await asyncio.wait({task}, timeout=10)
        assert done
        if end == "success":
            assert [f["message"] for f in page.frames[:-1]] == ["late"]
        elif end == "cancel":
            assert task.cancelled()
        else:
            wanted = {"failure": RuntimeError, "disconnect": WebSocketDisconnect}
            assert isinstance(task.exception(), wanted[end])
        await asyncio.sleep(0)
        assert asyncio.all_tasks() - before == set()
    finally:
        release.set()
        for left in asyncio.all_tasks() - before:
            left.cancel()
