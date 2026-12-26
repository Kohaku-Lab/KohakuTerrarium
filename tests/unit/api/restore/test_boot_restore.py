"""Unit tests for :mod:`kohakuterrarium.api.restore.boot` and the restore-state routes."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import kohakuterrarium.session.run_state as rs
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.restore import boot as boot_restore
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes, _user_session_dir
from kohakuterrarium.api.deps import _session_dir, get_service, get_service_legacy
from kohakuterrarium.api.routes.persistence import restore_state
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.config.words import LANGUAGES
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore

from kohakuterrarium.studio.sessions.live import live_sessions, restore
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.open_folders import closed_message
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


def test_auto_resume_is_on_unless_turned_off(monkeypatch):
    monkeypatch.delenv("KT_AUTO_RESUME", raising=False)
    assert auto_resume_enabled() is True
    for off in ("0", "false", "OFF", " no "):
        monkeypatch.setenv("KT_AUTO_RESUME", off)
        assert auto_resume_enabled() is False
    monkeypatch.setenv("KT_AUTO_RESUME", "1")
    assert auto_resume_enabled() is True


def test_resolver_maps_the_shared_dir_and_rejects_others(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "shared"))
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))
    resolve = boot_restore.service_resolver(app)
    assert resolve(_session_dir()) is get_service_legacy()
    assert resolve(str(tmp_path / "elsewhere")) is None
    assert resolve("") is None


def test_resolver_maps_user_dirs_to_pool_engines_under_isolation(tmp_path):
    pool = Scopes()
    auth = AuthConfig(multi_user="optional")
    app = SimpleNamespace(state=SimpleNamespace(scopes=pool, auth_config=auth))
    resolve = boot_restore.service_resolver(app)
    service = resolve(str(_user_session_dir(7)))
    assert service.engine is pool.get_or_create(7).engine
    assert (
        resolve(str(_user_session_dir(None))).engine is pool.get_or_create(None).engine
    )
    assert resolve(str(tmp_path / "users" / "x" / "sessions")) is None
    asyncio.run(pool.evict_all_async())


async def test_restore_on_boot_records_outcomes_and_survives_errors(monkeypatch):
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))

    async def _boom(_resolver, _refusal_for):
        raise RuntimeError("restore exploded")

    monkeypatch.setattr(boot_restore, "restore_live_sessions", _boom)
    assert await boot_restore.restore_on_boot(app) == []
    assert app.state.restore_outcomes == []

    async def _two(_resolver, _refusal_for):
        return [{"path": "a", "status": "restored"}, {"path": "b", "status": "failed"}]

    monkeypatch.setattr(boot_restore, "restore_live_sessions", _two)
    outcomes = await boot_restore.restore_on_boot(app)
    assert [o["status"] for o in outcomes] == ["restored", "failed"]
    assert app.state.restore_outcomes is outcomes


def _client(tmp_path):
    app = FastAPI()
    app.include_router(restore_state.router, prefix="/api/sessions")
    app.state.scopes = None
    app.state.auth_config = AuthConfig()
    app.state.restore_outcomes = [
        {"path": str(tmp_path / "x.kohakutr"), "status": "failed"}
    ]
    app.state.restore_task = None
    return TestClient(app), app


def test_restore_state_lists_rows_and_dismiss_drops_one(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTO_RESUME", "1")
    registry = live_sessions()
    registry.add(
        tmp_path / "a.kohakutr", session_id="a", session_dir="d", boot_id="earlier"
    )
    registry.update(tmp_path / "a.kohakutr", claimed_by=rs.BOOT_ID)
    registry.add(
        tmp_path / "b.kohakutr", session_id="b", session_dir="d", boot_id="earlier"
    )
    refused = closed_message(["/srv/team"])
    registry.update(tmp_path / "b.kohakutr", claimed_by=rs.BOOT_ID, failed=refused)
    store = SessionStore(tmp_path / "b.kohakutr")
    store.init_meta("b", "agent", "", str(tmp_path), ["b"])
    store.meta["name"] = "March receipts"
    store.close(update_status=False)
    # One that is being brought back into a new file, which has a row already.
    registry.add(
        tmp_path / "c.kohakutr", session_id="c", session_dir="d", boot_id="earlier"
    )
    registry.update(tmp_path / "c.kohakutr", claimed_by=rs.BOOT_ID, coming=rs.BOOT_ID)
    registry.add(
        tmp_path / "c.kohakutr-v4", session_id="c", session_dir="d", boot_id=rs.BOOT_ID
    )
    # That of an account, which waits until accounts are used again.
    theirs = _user_session_dir(7) / "d.kohakutr"
    registry.add(theirs, session_id="d", session_dir=theirs.parent, boot_id="earlier")
    client, _app = _client(tmp_path)
    state = client.get("/api/sessions/restore-state").json()
    assert (state["enabled"], state["running"]) == (True, False)
    assert [
        (r["session_id"], r["restored_this_boot"], r["failed"]) for r in state["rows"]
    ] == [
        ("a", True, None),
        ("b", False, refused),
        ("c", False, None),
        ("c", True, None),
    ]
    failed = state["rows"][1]
    assert failed["title"] == "March receipts"
    assert set(failed["said"]) == set(LANGUAGES)
    assert all("/srv/team" in said for said in failed["said"].values())
    drop = "/api/sessions/restore-state/dismiss"
    assert client.post(drop, json={"path": str(theirs)}).status_code == 404
    assert client.post(
        drop,
        json={"path": str(tmp_path / "b.kohakutr")},
    ).json() == {"removed": True}
    assert [
        r["session_id"]
        for r in client.get("/api/sessions/restore-state").json()["rows"]
    ] == ["a", "c", "c"]


@pytest.mark.parametrize("restoring, says", [(True, "coming"), (False, "crash")])
async def test_a_session_that_waits_to_come_back_is_not_called_cut_off(
    tmp_path, monkeypatch, restoring, says
):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    for name in ("waits", "ended"):
        store = SessionStore(folder / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", str(tmp_path), [name])
        rs.set_lifecycle(store, live=True)
        store.close(update_status=False)
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    live_sessions().add(
        folder / "waits.kohakutr",
        session_id="waits",
        session_dir=str(folder),
        boot_id="earlier",
    )
    app = create_app()
    app.state.restore_task = asyncio.create_task(asyncio.Event().wait())
    if not restoring:
        app.state.restore_task.cancel()
        await asyncio.wait([app.state.restore_task])
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
        rows = (await c.get("/api/sessions", params={"refresh": True})).json()
        index = (await c.get("/api/sessions/waits/history")).json()
        app.state.restore_task.cancel()
    found = {row["name"]: row["stop_reason"] for row in rows["sessions"]}
    assert found == {"waits": says, "ended": "crash"}
    assert index["stop_reason"] == says


@pytest.mark.parametrize("comes_back, status", [(True, 200), (False, 404)])
async def test_a_session_asked_for_while_it_comes_back_is_waited_for(
    tmp_path, monkeypatch, comes_back, status
):
    """The page of a started app asks for the session it showed last."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = create_app()
    async with Terrarium() as engine:
        app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
        goes_on = asyncio.Event()

        async def restore_all():
            await goes_on.wait()
            if comes_back:
                await engine.add_creature(
                    AgentConfig(name="maker"), creature_id="was_open"
                )

        app.state.restore_task = asyncio.create_task(restore_all())
        transport = httpx.ASGITransport(app=app)
        base = "http://127.0.0.1"
        async with httpx.AsyncClient(transport=transport, base_url=base) as client:
            asked = asyncio.create_task(client.get("/api/sessions/active/was_open"))
            done, _ = await asyncio.wait({asked}, timeout=0.3)
            assert not done
            goes_on.set()
            assert (await asyncio.wait_for(asked, 10)).status_code == status


def _left_by_an_earlier_boot(folder, *names):
    """Saved sessions that ran, each with its row; the last went on in the first."""
    paths = []
    for name in names:
        store = SessionStore(folder / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", str(folder), [name])
        rs.set_lifecycle(store, live=True)
        if not paths:
            target = {"conversation_id": store.meta.get("conversation_id")}
        elif name == names[-1]:
            store.meta[SUCCESSOR_KEY] = {
                "kind": "merge",
                "state": "ready",
                "targets": [{"path": paths[0], **target}],
                "agents": ["in the other half"],
            }
        store.close(update_status=False)
        paths.append(str(folder / f"{name}.kohakutr"))
        live_sessions().add(
            paths[-1], session_id=name, session_dir=str(folder), boot_id="earlier"
        )
    return paths


@pytest.mark.parametrize("apart", [False, True], ids=["same process", "node process"])
async def test_what_waited_for_the_first_administrator_says_that_it_comes_back(
    tmp_path, monkeypatch, apart
):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    _team, joined = _left_by_an_earlier_boot(folder, "team", "joined")
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    monkeypatch.setattr(boot_restore, "runs_separate", lambda: apart)
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    app.state.restore_task, app.state.restore_outcomes = None, []
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1")
    seen = []

    async def reasons() -> dict:
        listed = await client.get("/api/sessions", params={"refresh": True})
        return {row["name"]: row["stop_reason"] for row in listed.json()["sessions"]}

    async def resume(_service, path, **_options):
        seen.append((path.stem, (await reasons())["team"]))
        raise RuntimeError("not today")

    async def ask_node(service, operation, **body):
        if operation == "sessions.brought_back":
            return []
        row = live_sessions().get(body["path"])
        return await restore.restore_row(service, row)

    monkeypatch.setattr(restore, "resume_session", resume)
    monkeypatch.setattr(boot_restore, "ask_here", ask_node)
    await boot_restore.take_over(app)
    assert seen == [], "nobody has them yet"
    async with client:
        account = {"username": "mira", "password": "x"}
        made = await client.post("/api/auth/first-admin", json=account)
        assert made.status_code == 200, made.text
        await boot_restore.take_over(app)
        assert seen == [("team", "coming")]
        assert (await reasons())["team"] == "crash"
    outcomes = {Path(o["path"]).stem: o["status"] for o in app.state.restore_outcomes}
    assert outcomes == {"joined": "merged", "team": "failed"}
    assert live_sessions().get(joined) is None
    await app.state.scopes.evict_all_async()
    _reset_migration_state_for_tests()


def test_retry_needs_a_row_and_a_hosting_service_then_records_the_outcome(
    tmp_path, monkeypatch
):
    client, app = _client(tmp_path)
    # The folder is there: it has another session.
    (tmp_path / "other.kohakutr").touch()
    missing = client.post(
        "/api/sessions/restore-state/retry",
        json={"path": str(tmp_path / "none.kohakutr")},
    )
    assert missing.status_code == 404
    registry = live_sessions()
    registry.add(
        tmp_path / "x.kohakutr",
        session_id="x",
        session_dir=str(tmp_path / "foreign"),
        boot_id="earlier",
    )
    assert (
        client.post(
            "/api/sessions/restore-state/retry",
            json={"path": str(tmp_path / "x.kohakutr")},
        ).status_code
        == 409
    )
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "foreign"))
    retried = client.post(
        "/api/sessions/restore-state/retry", json={"path": str(tmp_path / "x.kohakutr")}
    ).json()
    assert retried["status"] == "missing"
    assert app.state.restore_outcomes == [retried]
