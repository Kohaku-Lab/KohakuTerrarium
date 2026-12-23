"""Project moves through the persistence and live-session HTTP routes."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.errors import kt_error_handler
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence import (
    open_sessions,
    projects,
    saved,
    workspace_move,
)
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2.creatures import chat, command
from kohakuterrarium.builtins.plugins.sandbox.plugin import UNLOCK_ENV, SandboxPlugin
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.errors import KTError, WorkspaceMoveError
from kohakuterrarium.llm.anthropic.format import prepare_messages
from kohakuterrarium.llm.codex.format import to_responses_input
from kohakuterrarium.llm.openai.sanitize import strip_internal_message_fields
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.tool.function import tool
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.input_ops import _handle_pending_op
from kohakuterrarium.studio.attach.io import attach_io
from kohakuterrarium.studio.node.attach.chat import _handle_ui_reply
from kohakuterrarium.studio.persistence.projects import (
    normalize_path,
    project_id,
    projects_path,
)
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.external.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    GraphManifest,
    ManifestCreature,
    load_manifest,
    manifest_to_dict,
)
from kohakuterrarium.terrarium.resume.workspace_move import workspace_notice
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from kohakuterrarium.testing.llm import ScriptEntry


@pytest.fixture
async def env(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    a = tmp_path / "first"
    b = tmp_path / "second"
    (a / "nested").mkdir(parents=True)
    b.mkdir()
    engine = Terrarium(session_dir=sessions)
    service = LocalTerrariumService(engine)
    app = FastAPI()
    app.add_exception_handler(KTError, kt_error_handler)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[resolve_request_session_dir] = lambda: sessions
    for mod in (open_sessions, saved, workspace_move, resume):
        app.include_router(mod.router, prefix="/api/sessions")
    for mod in (chat, command):
        app.include_router(mod.router, prefix="/api/sessions/active")
    app.include_router(projects.router, prefix="/api/projects")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        p1 = (await client.post("/api/projects", json={"path": str(a)})).json()["id"]
        p2 = (await client.post("/api/projects", json={"path": str(b)})).json()["id"]
        try:
            yield engine, client, sessions, a, b, p1, p2
        finally:
            await engine.shutdown()
            close_session_index()


async def test_stopped_move_updates_listing_and_persists_notice(env):
    _, client, sessions, a, b, p1, p2 = env
    store = SessionStore(sessions / "saved.kohakutr")
    store.init_meta("saved", "agent", "", str(a / "nested"), ["alice"])
    store.meta["config_snapshot"] = pack_agent_config(AgentConfig(name="alice"))
    store.set_conversation_open(True)
    store.close(update_status=False)
    for url in ("/api/sessions/open", "/api/sessions"):
        payload = (await client.get(url)).json()
        rows = payload if isinstance(payload, list) else payload["sessions"]
        assert not {"movable", "move_block_reason"}.intersection(rows[0])
    move = await client.put("/api/sessions/saved/project", json={"project_id": p2})
    assert move.status_code == 200, move.text
    row = (await client.get("/api/sessions/open")).json()[0]
    assert row["pwd"] == str(b)
    assert row["project"]["id"] == p2
    assert not (await client.get("/api/sessions", params={"project": p1})).json()[
        "sessions"
    ]
    assert (await client.get("/api/sessions", params={"project": p2})).json()[
        "sessions"
    ][0]["pwd"] == str(b)
    store = SessionStore.open_readonly(sessions / "saved.kohakutr")
    try:
        assert store.meta["pwd"] == str(b)
        notice = f"[system] 工作目录已从 {a / 'nested'} 改为 {b}"
        assert "workspace_move_notice" not in store.meta
        moves = [
            event
            for _, event in store.events.items()
            if event["type"] == "workspace_moved"
        ]
        assert len(moves) == 1
        assert moves[0]["notice"] == notice
        assert moves[0]["pwd"] == str(b)
    finally:
        store.close(update_status=False)
    noop = await client.put("/api/sessions/saved/project", json={"project_id": p2})
    assert noop.status_code == 409
    assert noop.json()["code"] == "pwd_unchanged"


async def test_live_move_rejects_missing_and_cross_node_destinations(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    url = f"/api/sessions/{creature.graph_id}/project"
    remote = (
        await client.post("/api/projects", json={"path": "/srv/app", "node": "worker"})
    ).json()
    response = await client.put(url, json={"project_id": remote["id"]})
    assert response.status_code == 409
    assert response.json()["code"] == "cross_node_move"
    worker = await engine.add_creature(
        AgentConfig(name="worker"),
        pwd=a / "nested",
        io="headless",
        graph=creature.graph_id,
        parent_creature_id=creature.creature_id,
    )
    before = load_manifest(engine._session_stores[creature.graph_id])
    response = await client.put(url, json={"project_id": p2})
    assert response.status_code == 409
    assert response.json() == {
        "code": "mixed_workspace_unsupported",
        "detail": "The session spans multiple working directories",
    }
    assert load_manifest(engine._session_stores[creature.graph_id]) == before
    assert worker.agent.workspace.get() == str(a / "nested")
    assert not worker.agent.workspace.move_pending
    assert creature.graph_id not in getattr(engine, "_workspace_moves", {})
    b.rmdir()
    response = await client.put(url, json={"project_id": p2})
    assert response.status_code == 409
    assert response.json()["code"] == "target_missing"
    assert creature.agent.workspace.get() == str(a)
    assert not creature.agent.workspace.move_pending


@pytest.mark.parametrize(
    "code",
    [
        "sandbox_pinned",
        "external_creature_unsupported",
        "remote_node_unsupported",
        "mixed_node_unsupported",
        "mixed_workspace_unsupported",
    ],
)
async def test_stopped_ineligible_workspaces_are_unchanged(env, code):
    _, client, sessions, a, _, _, p2 = env
    path = sessions / "saved.kohakutr"
    store = SessionStore(path)
    store.init_meta("saved", "agent", "", str(a), ["alice"])
    store.set_conversation_open(True)
    config = AgentConfig(name="alice")
    if code == "sandbox_pinned":
        config.plugins = [{"name": "sandbox", "options": {"locked": True}}]
    if code == "external_creature_unsupported":
        store.state[f"alice:{HARNESS_STATE_SUFFIX}"] = {"opaque": True}
    if code == "remote_node_unsupported":
        store.meta["on_node"] = "remote"
    if code == "mixed_node_unsupported":
        store.meta["cluster_members"] = ["_host", "remote"]
    store.meta["config_snapshot"] = pack_agent_config(config)
    if code == "mixed_workspace_unsupported":
        store.meta[MANIFEST_KEY] = manifest_to_dict(
            GraphManifest(
                graph_id="saved",
                channels=(),
                listen=(),
                send=(),
                creatures=tuple(
                    ManifestCreature(
                        creature_id=name,
                        name=name,
                        config_snapshot=pack_agent_config(AgentConfig(name=name)),
                        source_ref=None,
                        pwd=str(pwd),
                        is_privileged=name == "alice",
                        parent_creature_id=None if name == "alice" else "alice",
                    )
                    for name, pwd in (("alice", a), ("worker", a / "nested"))
                ),
            )
        )
    before = store.meta.get(MANIFEST_KEY)
    store.close(update_status=False)
    response = await client.put("/api/sessions/saved/project", json={"project_id": p2})
    assert response.status_code == 409, response.text
    assert response.json()["code"] == code
    saved_store = SessionStore.open_readonly(path)
    try:
        assert saved_store.meta["pwd"] == str(a)
        assert saved_store.meta.get(MANIFEST_KEY) == before
        assert "workspace_move_notice" not in saved_store.meta
    finally:
        saved_store.close(update_status=False)


async def test_failed_move_retains_actual_directory_when_source_disappears(
    env, monkeypatch
):
    monkeypatch.delenv(UNLOCK_ENV, raising=False)
    engine, client, _, a, b, _, p2 = env
    first = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a / "nested",
        io="headless",
        start=True,
    )
    second = await engine.add_creature(
        AgentConfig(name="bob"),
        llm="codex/gpt-6-astra",
        pwd=a / "nested",
        io="headless",
        start=True,
        graph=first.graph_id,
    )
    graph_id = first.graph_id
    store = engine._session_stores[graph_id]
    async with second.agent._processing_lock:
        response = await client.put(
            f"/api/sessions/{graph_id}/project", json={"project_id": p2}
        )
        assert response.status_code == 202
        async with asyncio.timeout(3):
            while first.agent.workspace.get() != str(b):
                await asyncio.sleep(0.01)
        (a / "nested").rmdir()
        await second.agent.add_plugin(SandboxPlugin(backend="audit", locked=True))
    with pytest.raises(WorkspaceMoveError) as error:
        await asyncio.wait_for(engine._workspace_moves[graph_id].task, timeout=5)
    assert error.value.code == "rollback_old_path_missing"
    assert first.agent.workspace.get() == str(b)
    assert second.agent.workspace.get() == str(a / "nested")
    assert {member.name: member.pwd for member in load_manifest(store).creatures} == {
        "alice": str(b),
        "bob": str(a / "nested"),
    }
    assert "workspace_move_notice" not in store.meta
    (row,) = (await client.get("/api/sessions/open")).json()
    assert row["project"]["id"] == p2
    assert row["pwd_change_error"]["code"] == "rollback_old_path_missing"
    assert not row["pwd_change_pending"]


async def test_live_move_updates_manifest_and_runtime(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a / "nested",
        io="headless",
        start=True,
    )
    graph_id = creature.graph_id
    store = engine._session_stores[graph_id]
    old = creature.agent.workspace.get()
    move = await client.put(
        f"/api/sessions/{graph_id}/project", json={"project_id": p2}
    )
    assert move.status_code == 200, move.text
    assert creature.agent.workspace.get() == str(b)
    assert load_manifest(store).creatures[0].pwd == str(b)
    notice = f"[system] 工作目录已从 {old} 改为 {b}"
    assert [
        m.content
        for m in creature.agent.controller.conversation.get_messages()
        if m.role == "user"
    ].count(notice) == 1


async def test_move_keeps_the_working_directory_of_an_already_running_job(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    started, release = asyncio.Event(), asyncio.Event()

    @tool
    async def report_pwd(context: ToolContext) -> str:
        started.set()
        await release.wait()
        return str(context.working_dir)

    executor = creature.agent.executor
    creature.agent.add_tool(report_pwd)
    job = await executor.submit("report_pwd", {})
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        response = await client.put(
            f"/api/sessions/{creature.graph_id}/project", json={"project_id": p2}
        )
        assert response.status_code == 200, response.text
        assert creature.agent.workspace.get() == str(b)
        assert executor.get_result(job) is None
    finally:
        release.set()
    assert (await executor.wait_for(job, timeout=5)).output == str(a)
    recent_job = await executor.submit("report_pwd", {}, is_direct=True)
    assert (await executor.wait_for(recent_job, timeout=5)).output == str(b)


async def test_deferred_move_blocks_chat_until_all_creatures_are_idle(env):
    engine, client, _, a, b, _, p2 = env
    first = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    second = await engine.add_creature(
        AgentConfig(name="bob"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
        graph=first.graph_id,
    )
    graph_id = first.graph_id
    async with second.agent._processing_lock:
        move = await client.put(
            f"/api/sessions/{graph_id}/project", json={"project_id": p2}
        )
        assert move.status_code == 202, move.text
        open_row = (await client.get("/api/sessions/open")).json()[0]
        assert open_row["pwd"] == str(b)
        assert open_row["project"]["id"] == p2
        assert open_row["pwd_change_pending"]
        creature_url = f"/api/sessions/active/{graph_id}/creatures/{first.creature_id}"
        for suffix, body in (
            ("/chat", {"message": "blocked"}),
            ("/regenerate", {"turn_index": 1}),
            ("/messages/1/edit", {"content": "replacement"}),
            ("/command", {"command": "retry", "args": ""}),
            ("/command", {"command": "/edit 1 replacement"}),
        ):
            denied = await client.post(f"{creature_url}{suffix}", json=body)
            assert denied.status_code == 409, denied.text
            assert denied.json()["code"] == "pwd_change_pending"
        queue = asyncio.Queue()
        _handle_pending_op(
            {"event_id": "queued", "content": "replacement"},
            "input_edit",
            engine,
            first,
            graph_id,
            queue,
        )
        assert queue.get_nowait()["type"] == "input_edit_ack"
        _handle_pending_op(
            {"event_id": "queued"},
            "input_cancel",
            engine,
            first,
            graph_id,
            queue,
        )
        assert queue.get_nowait()["type"] == "input_cancel_ack"
        assert first.agent.workspace.get() == str(b)
        assert second.agent.workspace.get() == str(a)
        target_rows = (
            await client.get("/api/sessions", params={"project": p2})
        ).json()["sessions"]
        assert target_rows[0]["pwd_change_pending"]
        queued = asyncio.create_task(
            first.agent.run_event(
                TriggerEvent(
                    type=EventType.CHANNEL_MESSAGE, content="queued channel message"
                )
            )
        )
        await asyncio.sleep(0)
        assert not queued.done()
    await asyncio.wait_for(engine._workspace_moves[graph_id].task, timeout=5)
    assert first.agent.workspace.get() == second.agent.workspace.get() == str(b)
    assert (await asyncio.wait_for(queued, timeout=5)).ok
    row = (await client.get("/api/sessions/open")).json()[0]
    assert not row["pwd_change_pending"]
    assert "movable" not in row


@pytest.mark.parametrize("pause", [True, False])
async def test_held_input_rechecks_admission_when_move_settles(env, pause, monkeypatch):
    engine, _, _, a, _, _, _ = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    agent = creature.agent
    reached, first, second, settling, started = (asyncio.Event() for _ in range(5))
    run_batch = agent._run_turn_for_batch

    async def observe_batch(run):
        started.set()
        await run_batch(run)

    monkeypatch.setattr(agent, "_run_turn_for_batch", observe_batch)

    async def boundary():
        reached.set()
        await first.wait()
        if pause:
            agent._consumer_resume.clear()
            agent.workspace.move_boundary = None
        else:
            agent.workspace.move_boundary = second.wait
        settling.set()

    agent.workspace.move_boundary = boundary
    queued = asyncio.create_task(
        agent.run_event(TriggerEvent(type=EventType.CHANNEL_MESSAGE, content="queued"))
    )
    try:
        await asyncio.wait_for(reached.wait(), timeout=5)
        first.set()
        await asyncio.wait_for(settling.wait(), timeout=5)
        assert not started.is_set()
    finally:
        agent.workspace.move_boundary = None
        agent._consumer_resume.set()
        second.set()
    assert (await asyncio.wait_for(queued, timeout=5)).ok


async def test_interrupt_releases_pending_move_and_preserves_channel_input(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    graph_id = creature.graph_id
    creature.agent.llm.script = [
        ScriptEntry("working", delay_per_chunk=20),
        ScriptEntry("received"),
    ]
    turn = asyncio.create_task(creature.agent.run("work", raise_on_error=False))
    async with asyncio.timeout(3):
        while not creature.agent.llm.call_count:
            await asyncio.sleep(0.01)
    response = await client.put(
        f"/api/sessions/{graph_id}/project", json={"project_id": p2}
    )
    assert response.status_code == 202
    queued = asyncio.create_task(
        creature.agent.run_event(
            TriggerEvent(
                type=EventType.CHANNEL_MESSAGE, content="deliver after interrupt"
            )
        )
    )
    await asyncio.sleep(0)
    creature.agent.interrupt()
    result = await asyncio.wait_for(turn, timeout=5)
    assert result.status == "interrupted"
    await asyncio.wait_for(engine._workspace_moves[graph_id].task, timeout=5)
    assert creature.agent.workspace.get() == str(b)
    assert (await asyncio.wait_for(queued, timeout=5)).text == "received"


async def test_failure_rolls_back_and_clears_pending(env):
    engine, client, _, a, b, p1, p2 = env
    first = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    second = await engine.add_creature(
        AgentConfig(name="bob"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
        graph=first.graph_id,
    )
    graph_id = first.graph_id
    store = engine._session_stores[graph_id]
    async with second.agent._processing_lock:
        reply = await client.put(
            f"/api/sessions/{graph_id}/project", json={"project_id": p2}
        )
        assert reply.status_code == 202
        async with asyncio.timeout(3):
            while first.agent.workspace.get() != str(b):
                await asyncio.sleep(0.01)
        b.rmdir()
    with pytest.raises(WorkspaceMoveError, match="does not exist"):
        await asyncio.wait_for(engine._workspace_moves[graph_id].task, timeout=5)
    assert first.agent.workspace.get() == second.agent.workspace.get() == str(a)
    assert not first.agent.workspace.move_pending
    assert "workspace_move_notice" not in store.meta
    assert not any(
        event["type"] == "workspace_moved" for _, event in store.events.items()
    )
    row = (await client.get("/api/sessions/open")).json()[0]
    assert row["project"]["id"] == p1
    assert row["pwd_change_error"]["code"] == "target_missing"
    saved_row = (await client.get("/api/sessions", params={"project": p1})).json()[
        "sessions"
    ][0]
    assert saved_row["pwd_change_error"]["code"] == "target_missing"
    await unload_session_graph(engine, graph_id)
    saved_row = (await client.get("/api/sessions", params={"project": p1})).json()[
        "sessions"
    ][0]
    assert saved_row["pwd_change_error"] is None


async def test_pending_move_survives_shutdown_and_resume(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    graph_id = creature.graph_id
    path = engine._session_stores[graph_id].path
    async with creature.agent._processing_lock:
        reply = await client.put(
            f"/api/sessions/{graph_id}/project", json={"project_id": p2}
        )
        assert reply.status_code == 202
        store = engine._session_stores[graph_id]
        assert store.meta["workspace_move_pending"] == str(b)
        task = engine._workspace_moves[graph_id].task
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await asyncio.wait_for(engine.shutdown(), timeout=10)
    a.rename(a.with_name("removed"))
    before = read_session_meta(Path(path))
    preflight = await client.post(f"/api/sessions/{Path(path).stem}/resume/preflight")
    assert preflight.status_code == 200, preflight.text
    assert preflight.json()["ready"] is True
    assert read_session_meta(Path(path)) == before
    resumed = Terrarium()
    try:
        await resumed.adopt_session(path, llm="codex/gpt-6-astra")
        (restored,) = resumed._creatures.values()
        assert restored.agent.workspace.get() == str(b)
        notices = [
            m.content
            for m in restored.agent.controller.conversation.get_messages()
            if m.role == "user" and str(m.content).startswith("[system] 工作目录已从 ")
        ]
        assert len(notices) == 1
        assert notices[0].endswith(str(b))
        store = resumed._session_stores[restored.graph_id]
        assert store.meta.get("workspace_move_pending") is None
        assert (
            len(
                [
                    event
                    for _, event in store.events.items()
                    if event["type"] == "workspace_moved"
                ]
            )
            == 1
        )
    finally:
        await resumed.shutdown()


async def test_in_turn_card_reply_is_accepted_while_move_pending(env):
    engine, client, _, a, b, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    graph_id = creature.graph_id
    router = creature.agent.output_router
    async with creature.agent._processing_lock:
        waiting = asyncio.create_task(
            router.emit_and_wait(
                OutputEvent(type="card", id="approval", interactive=True), timeout_s=4
            )
        )
        await asyncio.sleep(0)
        response = await client.put(
            f"/api/sessions/{graph_id}/project", json={"project_id": p2}
        )
        assert response.status_code == 202
        queue = asyncio.Queue()
        _handle_ui_reply(
            {"event_id": "approval", "action_id": "confirm"},
            engine,
            creature,
            graph_id,
            queue,
        )
        assert (await waiting).action_id == "confirm"
    await asyncio.wait_for(engine._workspace_moves[graph_id].task, timeout=5)
    assert creature.agent.workspace.get() == str(b)


@pytest.mark.parametrize("interrupted_after_event", [False, True])
async def test_resume_settles_pending_marker_once(env, interrupted_after_event):
    engine, _, _, a, b, _, _ = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    path = Path(engine._session_stores[creature.graph_id].path)
    await engine.shutdown()
    store = SessionStore(path, writer_lock=True)
    try:
        target = b if interrupted_after_event else b / "missing"
        store.meta["workspace_move_pending"] = str(target)
        if interrupted_after_event:
            key, event = store.prepare_workspace_move(
                "alice",
                {"pwd": str(target), "notice": workspace_notice(str(a), str(b))},
            )
            store.events.put_many([(key, event)])
    finally:
        store.close(update_status=False)

    caller = SessionStore(path, writer_lock=True)
    async with await Terrarium.resume(caller, llm="codex/gpt-6-astra") as resumed:
        (restored,) = resumed._creatures.values()
        owned = resumed._session_stores[restored.graph_id]
        assert restored.agent.workspace.get() == str(
            b if interrupted_after_event else a
        )
        assert owned.meta.get("workspace_move_pending") is None
        error = owned.meta.get("workspace_move_failure")
        assert (error and error["code"]) == (
            None if interrupted_after_event else "target_missing"
        )
        assert sum(
            event["type"] == "workspace_moved" for _, event in owned.events.items()
        ) == int(interrupted_after_event)
    assert caller._closed


def test_workspace_notice_stays_in_provider_history_without_becoming_an_edit_target():
    notice = workspace_notice("old", "new")
    conversation = Conversation()
    conversation.append("user", "before")
    conversation.append("assistant", "answer")
    conversation.append("user", notice, metadata={"kind": "workspace_moved"})
    assert conversation.find_last_user_index() == 0
    conversation.append("user", "next")
    messages = conversation.to_messages()
    replay = replay_conversation(
        [{"type": "workspace_moved", "notice": notice}], include_metadata=True
    )
    assert replay == [
        {
            "role": "user",
            "content": notice,
            "metadata": {"kind": "workspace_moved", "origin_known": False},
        }
    ]
    assert [m["content"] for m in conversation.snapshot_messages()[-2:]] == [
        notice,
        "next",
    ]
    joined = f"{notice}\n\nnext"
    assert prepare_messages(messages)[1][-1] == {"role": "user", "content": joined}
    assert to_responses_input(messages)[-1]["content"][0]["text"] == joined
    assert strip_internal_message_fields(messages)[-1]["content"] == joined


async def test_project_order_keeps_legacy_shape_and_isolates_groups(env):
    engine, client, _, a, b, p1, p2 = env
    found_path = b.with_name("found")
    found_path.mkdir()
    await engine.add_creature(AgentConfig(name="found"), pwd=found_path, io="headless")
    found_id = project_id("", normalize_path(str(found_path), "")[1])
    hidden_path = b.with_name("hidden")
    hidden_path.mkdir()
    hidden = (
        await client.post("/api/projects", json={"path": str(hidden_path)})
    ).json()["id"]
    remote = (
        await client.post("/api/projects", json={"path": "/srv/app", "node": "worker"})
    ).json()["id"]
    store = projects_path()
    document = json.loads(store.read_text(encoding="utf-8"))
    document["future"] = {"enabled": True}
    document["projects"][0]["future"] = [1, 2]
    store.write_text(json.dumps(document), encoding="utf-8")
    before = store.read_bytes()

    found = {"id": found_id, "path": str(found_path)}
    order = [found, {"id": hidden}, {"id": p1}, {"id": p2}]
    for invalid, status in [
        ([], 400),
        ([{"id": p1}, {"id": p1}], 400),
        ([{"id": remote}], 400),
        ([{"id": "unknown"}], 404),
        (order, 400),
    ]:
        assert (
            await client.put("/api/projects/order", json={"order": invalid})
        ).status_code == status
        assert store.read_bytes() == before
    found["node"] = None
    response = await client.put("/api/projects/order", json={"order": order})
    assert response.status_code == 200
    assert response.json() == (await client.get("/api/projects")).json()
    rows = response.json()["projects"]
    assert [row["id"] for row in rows if row["id"] != remote] == [
        found_id,
        hidden,
        p1,
        p2,
    ]
    assert all(row["saved"] and "position" not in row for row in rows)
    document = json.loads(store.read_text(encoding="utf-8"))
    assert document["future"] == {"enabled": True}
    assert document["projects"][0]["future"] == [1, 2]
    assert document["projects"][-1]["path"] == str(found_path)
    remote_record = next(row for row in document["projects"] if row["id"] == remote)

    assert (
        await client.patch(f"/api/projects/{hidden}", json={"hidden": True})
    ).status_code == 200
    assert (
        await client.patch(f"/api/projects/{p2}", json={"pinned": True})
    ).status_code == 200
    response = await client.put(
        "/api/projects/order", json={"order": [{"id": p1}, {"id": found_id}]}
    )
    assert response.status_code == 200
    assert [
        row["id"] for row in response.json()["projects"] if row["id"] != remote
    ] == [p2, p1, found_id]
    rows = (await client.get("/api/projects", params={"include_hidden": True})).json()[
        "projects"
    ]
    assert [row["id"] for row in rows if row["id"] != remote] == [
        p2,
        p1,
        hidden,
        found_id,
    ]
    document = json.loads(store.read_text(encoding="utf-8"))
    assert (
        next(row for row in document["projects"] if row["id"] == remote)
        == remote_record
    )

    new_path = a.with_name("new")
    new_path.mkdir()
    new = (await client.post("/api/projects", json={"path": str(new_path)})).json()[
        "id"
    ]
    rows = (await client.get("/api/projects")).json()["projects"]
    assert [row["id"] for row in rows if row["id"] != remote] == [p2, new, p1, found_id]


async def test_chat_attachment_receives_the_committed_move_once(env, monkeypatch):
    engine, client, _, a, _, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    router = creature.agent.output_router
    emit = router.emit
    delivery_started = asyncio.Event()
    release_delivery = asyncio.Event()

    async def pause_delivery(event):
        if event.type == "workspace_moved":
            delivery_started.set()
            await release_delivery.wait()
        await emit(event)

    monkeypatch.setattr(router, "emit", pause_delivery)
    frames = asyncio.Queue()
    websocket = SimpleNamespace(send_json=frames.put, receive_json=asyncio.Event().wait)
    service = LocalTerrariumService(engine)
    attach = asyncio.create_task(
        attach_io(websocket, service, creature.graph_id, creature.creature_id)
    )
    try:
        assert (await asyncio.wait_for(frames.get(), 5))[
            "activity_type"
        ] == "session_info"
        request = asyncio.create_task(
            client.put(
                f"/api/sessions/{creature.graph_id}/project", json={"project_id": p2}
            )
        )
        try:
            await asyncio.wait_for(delivery_started.wait(), 5)
            assert not creature.agent.workspace.move_pending
            await asyncio.wait_for(
                engine._workspace_move_stop_hook(engine, creature.graph_id), 5
            )
        finally:
            release_delivery.set()
            response = await asyncio.wait_for(request, 5)
        assert response.status_code == 200, response.text
        frame = await asyncio.wait_for(frames.get(), 5)
    finally:
        attach.cancel()
        await asyncio.gather(attach, return_exceptions=True)
    assert frames.empty()

    page = await service.chat_history_page(creature.creature_id, stream="events")
    [record] = [row for row in page["events"] if "workspace_moved" in row["type"]]
    assert isinstance(record["event_id"], int)
    assert record["type"] == "workspace_moved"
    assert frame == {
        **{key: record[key] for key in ("type", "event_id", "notice", "pwd", "agent")},
        "source": creature.name,
        "ts": frame["ts"],
        "log_position": frame["log_position"],
    }


async def test_chat_snapshot_tags_only_the_workspace_notice(env):
    engine, client, _, a, _, _, p2 = env
    creature = await engine.add_creature(
        AgentConfig(name="alice"),
        llm="codex/gpt-6-astra",
        pwd=a,
        io="headless",
        start=True,
    )
    conversation = creature.agent.controller.conversation
    conversation.append("user", "before", metadata={"kind": "user_input"})
    conversation.append("assistant", "answer")
    conversation.append("user", "last input", metadata={"kind": "user_input"})
    service = LocalTerrariumService(engine)
    page = await service.chat_history_page(creature.creature_id, stream="snapshot")
    before = page["messages"]
    assert all("kind" not in row and "metadata" not in row for row in before)
    response = await client.put(
        f"/api/sessions/{creature.graph_id}/project", json={"project_id": p2}
    )
    assert response.status_code == 200, response.text
    page = await service.chat_history_page(creature.creature_id, stream="events")
    [record] = [row for row in page["events"] if row["type"] == "workspace_moved"]
    page = await service.chat_history_page(creature.creature_id, stream="snapshot")
    assert page["messages"][:-1] == before
    snapshot = page["messages"][-1]
    assert snapshot["role"] == "user"
    assert snapshot["kind"] == "workspace_moved"
    assert snapshot["content"] == record["notice"]
    assert snapshot["event_id"] == record["event_id"]
    [replayed] = replay_conversation([record], include_metadata=True)
    assert replayed["metadata"]["event_id"] == record["event_id"]
