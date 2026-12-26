"""Integration tests sweeping every Lab APP-extension adapter verb.

Each test method drives one adapter namespace end-to-end against an
in-process HostEngine + ClientConnector over InProcTransport.  These
are the *local-vs-remote divergent paths* — everything reachable
through ``host.request(to_node=..., namespace="...", type=..., body=...)``.
The host-side equivalent (single-host mode) is exercised by the
standalone integration tier; these tests pin the WORKER-side path so
behavior parity is real, not assumed.

Per the directive: every feature, especially every place where local
and remote paths diverge. Coverage is the proxy; behavior parity is
the target.

Adapters covered:
  * ``terrarium.files``     — list/stat/read/write/write_*/delete/push_bundle
  * ``terrarium.session``   — history/search/stores/resume
  * ``terrarium.broadcast`` — subscribe/unsubscribe/proxy_*/inject
  * ``terrarium.output_wire``— inject
  * ``studio.identity``     — get_api_key/get_profile/list_*/get_codex_token
  * ``studio.deploy``       — push_creature_bundle
  * ``studio.catalog``      — list/install/uninstall

Each test sets up the minimum stack it needs.  Workers are
in-process so coverage instrumentation captures their execution.
"""

import asyncio
import base64
import hashlib
import json
import os
import shutil
import time
from contextlib import asynccontextmanager, nullcontext
from contextvars import ContextVar
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import (
    get_present_service,
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api import node as host_nodes
from kohakuterrarium.api.node import make_node
from kohakuterrarium.api.routes.persistence import history as persistence_history
from kohakuterrarium.api.routes.persistence import summary_edit
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.api.routes.persistence import restore_state
from kohakuterrarium.api.routes.persistence import saved as saved_sessions
from kohakuterrarium.api.routes.persistence.viewer import viewer as persistence_viewer
from kohakuterrarium.api.routes.persistence.resume import remote_transfer
from kohakuterrarium.api.routes.persistence.resume.absent import (
    bring_back,
)
from kohakuterrarium.api.routes.persistence.resume import resume as persistence_resume
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import chat, waiting
from kohakuterrarium.api.routes.sessions_v2.active import (
    active_session_row,
    active_session_rows,
)
from kohakuterrarium.core.agent.turn.inbound import INBOUND_EVENT
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import SessionLockedError, error_text
from kohakuterrarium.session import run_state
from kohakuterrarium.session.history.inbound import RESTARTED
from kohakuterrarium.session.machines.holder import TOLD_KEY, take_from_worker
from kohakuterrarium.session.occupancy.gate import GATE, try_fast
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionEventTee, SessionMirrorWriter
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.targets import Targets
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index.exchange import (
    latest_exchange,
    primary_agent,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.rejoined import follow_sessions, learn_sessions
from kohakuterrarium.studio.setup.approvals import choose as choose_approvals

from kohakuterrarium.bootstrap import agent_init as _agent_init_mod
from kohakuterrarium.bootstrap import llm as _bootstrap_llm_mod
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.machines.answers import (
    StudioCatalogAdapter,
    StudioDeployAdapter,
    TeamNotesLink,
    TerrariumBroadcastAdapter,
    TerrariumFilesAdapter,
    TerrariumGroupAdapter,
    TerrariumNodeAdapter,
    TerrariumOutputWireAdapter,
    TerrariumRuntimeAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.node import TerrariumNodeAdapter
from kohakuterrarium.machines.answers.studio.identity import (
    StudioIdentityAdapter,
)
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.identity_cache import IdentityCache
from kohakuterrarium.llm.profiles.api_keys import (
    clear_api_key_resolver,
    register_api_key_resolver,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.core.memory.as_user import agent_change_memory
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.multi_node.away import returns
from kohakuterrarium.terrarium.multi_node.away.retire import retire_copy
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.one_conversation import assert_one_conversation
from tests.helpers.sessions.session_formats import store_whole
from tests.helpers.sessions.slow_opening import being_opened
from tests.helpers.creatures.team_journey import exercise_team_on_two_machines
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

LAB_TOKEN = "adapters-token"


@pytest.fixture
def _reset_inproc():
    InProcTransport._clear_registry()
    yield
    InProcTransport._clear_registry()


@pytest.fixture
def scripted_llm(monkeypatch):
    """Patch LLM factory in case anything spawns a creature."""

    def _create(config, llm=None):
        return ScriptedLLM(["ok"])

    monkeypatch.setattr(_bootstrap_llm_mod, "create_llm_provider", _create)
    monkeypatch.setattr(_agent_init_mod, "create_llm_provider", _create)


async def _start_host(port: int = 1) -> HostEngine:
    host = HostEngine(
        HostConfig(
            bind_host="adapt",
            bind_port=port,
            token=LAB_TOKEN,
            heartbeat_timeout_seconds=10.0,
        ),
        InProcTransport(),
    )
    await host.start()
    return host


async def _start_client(name: str, port: int = 1) -> ClientConnector:
    client = ClientConnector(
        ClientConfig(
            client_name=name,
            host_url=f"adapt:{port}",
            token=LAB_TOKEN,
            reconnect_initial_delay_seconds=0.1,
        ),
        InProcTransport(),
    )
    await client.start()
    return client


async def _wait_joined(host: HostEngine, name: str, timeout: float = 5.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        if name in host.alive_clients():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"worker {name!r} did not join host")


# ─────────────────────────────────────────────────────────────────────
# terrarium.files — 11 verbs
# ─────────────────────────────────────────────────────────────────────


class TestTerrariumFilesAdapter:
    """Drive every verb in the ``terrarium.files`` namespace against
    a worker. Each verb is a local-vs-remote divergent path: the host
    has no filesystem of its own in lab-host mode, so every file op
    becomes a remote RPC."""

    async def test_files_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm
    ):
        host = await _start_host()
        try:
            client = await _start_client("w-files")
            engine = Terrarium(session_dir=str(tmp_path / "w-files-sess"))
            # Files adapter needs config:// resolver — point KT_CONFIG_DIR
            # at the worker's config dir.
            old_config_dir = os.environ.get("KT_CONFIG_DIR")
            worker_cfg_dir = tmp_path / "w-files-cfg"
            worker_cfg_dir.mkdir(parents=True, exist_ok=True)
            os.environ["KT_CONFIG_DIR"] = str(worker_cfg_dir)
            try:
                TerrariumFilesAdapter(engine, client)
                await _wait_joined(host, "w-files")

                # write — verb 1
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write",
                    body={
                        "scope": "config://",
                        "path": "test.txt",
                        "bytes_b64": "aGVsbG8=",
                    },
                    timeout=5.0,
                )
                hello_sha = hashlib.sha256(b"hello").hexdigest()
                assert resp == {"written": 5, "sha256": hello_sha}
                assert (worker_cfg_dir / "test.txt").read_bytes() == b"hello"

                # stat — verb 2
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="stat",
                    body={"scope": "config://", "path": "test.txt"},
                    timeout=5.0,
                )
                assert resp["stat"]["size"] == 5
                assert resp["stat"]["is_dir"] is False
                assert resp["stat"]["sha256"] == hello_sha
                assert Path(resp["stat"]["path"]) == worker_cfg_dir / "test.txt"

                # read — verb 3
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="read",
                    body={"scope": "config://", "path": "test.txt"},
                    timeout=5.0,
                )
                assert resp == {
                    "bytes_b64": base64.b64encode(b"hello").decode(),
                    "sha256": hello_sha,
                }

                # list — verb 4
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="list",
                    body={"scope": "config://", "path": ""},
                    timeout=5.0,
                )
                # KT may have begun its log here meanwhile.
                assert [
                    (e["name"], e["is_dir"], e["size"])
                    for e in resp["entries"]
                    if e["name"] != "logs"
                ] == [("test.txt", False, 5)]

                # write_begin / write_chunk / write_commit — verbs 5,6,7
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write_begin",
                    body={
                        "scope": "config://",
                        "path": "chunked.bin",
                        "total_size": 11,
                    },
                    timeout=5.0,
                )
                transfer_id = resp["transfer_id"]
                chunk = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write_chunk",
                    body={
                        "transfer_id": transfer_id,
                        "bytes_b64": "aGVsbG8gd29ybGQ=",
                        "seq": 0,
                    },
                    timeout=5.0,
                )
                assert chunk == {"received": 11}
                committed = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write_commit",
                    body={"transfer_id": transfer_id},
                    timeout=5.0,
                )
                assert committed == {
                    "written": 11,
                    "sha256": hashlib.sha256(b"hello world").hexdigest(),
                }
                assert (worker_cfg_dir / "chunked.bin").read_bytes() == b"hello world"

                # write_abort — verb 8 (start + abort a new stream)
                resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write_begin",
                    body={
                        "scope": "config://",
                        "path": "aborted.bin",
                        "total_size": 100,
                    },
                    timeout=5.0,
                )
                aborted_id = resp["transfer_id"]
                aborted = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="write_abort",
                    body={"transfer_id": aborted_id},
                    timeout=5.0,
                )
                assert aborted == {}
                assert not (worker_cfg_dir / "aborted.bin").exists()
                assert not list(worker_cfg_dir.glob(".staging-stream-*"))

                # delete — verb 9
                await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="delete",
                    body={"scope": "config://", "path": "test.txt"},
                    timeout=5.0,
                )

                # getcwd — verb 10 (worker-side default working dir)
                cwd_resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="getcwd",
                    body={},
                    timeout=5.0,
                )
                assert isinstance(cwd_resp, dict), f"getcwd response: {cwd_resp!r}"
                assert "error" not in cwd_resp, f"getcwd error: {cwd_resp}"
                # Worker returns its own cwd, home, and platform — all
                # three must be present strings so the host endpoint
                # can populate the New Creature modal's working-dir
                # field with a sensible default.
                assert cwd_resp.get("cwd"), f"getcwd missing cwd: {cwd_resp}"
                assert cwd_resp.get("home"), f"getcwd missing home: {cwd_resp}"
                assert cwd_resp.get("platform"), f"getcwd missing platform: {cwd_resp}"

                # push_bundle — verb 11
                bundle_resp = await host.request(
                    to_node="w-files",
                    namespace="terrarium.files",
                    type="push_bundle",
                    body={
                        "scope": "config://",
                        "files": {
                            "bundle-test/a.txt": [
                                hashlib.sha256(b"hello").hexdigest(),
                                "aGVsbG8=",
                            ],
                            "bundle-test/subdir/b.txt": [
                                hashlib.sha256(b"world").hexdigest(),
                                "d29ybGQ=",
                            ],
                        },
                    },
                    timeout=10.0,
                )
                assert bundle_resp == {
                    "deployed": ["bundle-test/a.txt", "bundle-test/subdir/b.txt"],
                    "conflicts": [],
                }
                assert (worker_cfg_dir / "bundle-test/a.txt").read_bytes() == b"hello"
                assert (
                    worker_cfg_dir / "bundle-test/subdir/b.txt"
                ).read_bytes() == b"world"
                assert not (worker_cfg_dir / "test.txt").exists()
                target = worker_cfg_dir / "gated.kohakutr"
                for operation in ("write", "delete"):
                    admission = try_fast(target, eligible=True)
                    assert admission.lease is not None
                    body = {"scope": "config://", "path": target.name}
                    if operation == "write":
                        body["bytes_b64"] = "aGVsbG8="
                    request = asyncio.create_task(
                        host.request(
                            to_node="w-files",
                            namespace="terrarium.files",
                            type=operation,
                            body=body,
                            timeout=10.0,
                        )
                    )
                    try:
                        deadline = asyncio.get_running_loop().time() + 5
                        while GATE.snapshot(target).legacy_pending == 0:
                            assert asyncio.get_running_loop().time() < deadline
                            await asyncio.sleep(0.01)
                        assert not request.done()
                        assert target.exists() == (operation == "delete")
                    finally:
                        admission.lease.finish(source_released=True)
                    result = await request
                    assert "error" not in result
                    assert target.exists() == (operation == "write")
                    assert not GATE.snapshot(target).registered
                owner = worker_cfg_dir / "sidecar.kohakutr.v2"
                owner.write_bytes(b"keep main untouched")
                sidecar = owner.with_name(owner.name + "-wal")
                for operation in ("write", "delete"):
                    admitted = try_fast(owner, eligible=True)
                    body = {"scope": "config://", "path": sidecar.name}
                    if operation == "write":
                        body["bytes_b64"] = "aGVsbG8="
                    request = asyncio.create_task(
                        host.request(
                            to_node="w-files",
                            namespace="terrarium.files",
                            type=operation,
                            body=body,
                            timeout=10,
                        )
                    )
                    try:
                        deadline = asyncio.get_running_loop().time() + 5
                        while GATE.snapshot(owner).legacy_pending == 0:
                            assert not request.done()
                            assert asyncio.get_running_loop().time() < deadline
                            await asyncio.sleep(0.01)
                        assert sidecar.exists() == (operation == "delete")
                    finally:
                        admitted.lease.finish(source_released=True)
                    result = await request
                    assert "error" not in result
                    assert sidecar.exists() == (operation == "write")
                    assert owner.read_bytes() == b"keep main untouched"
                    assert not GATE.snapshot(owner).registered
            finally:
                if old_config_dir is None:
                    os.environ.pop("KT_CONFIG_DIR", None)
                else:
                    os.environ["KT_CONFIG_DIR"] = old_config_dir
                await client.stop()
                await engine.shutdown()
        finally:
            await host.stop()


# ─────────────────────────────────────────────────────────────────────
# terrarium.session — 4 verbs
# ─────────────────────────────────────────────────────────────────────


class TestTerrariumSessionAdapter:
    """Drive every verb in the ``terrarium.session`` namespace —
    history/search/stores/resume across the wire."""

    async def test_session_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        config = tmp_path / "config"
        transfer_root = config / "resume"
        transfer_root.mkdir(parents=True)
        monkeypatch.setenv("KT_CONFIG_DIR", str(config))
        host = await _start_host(port=2)
        try:
            client = await _start_client("w-sess", port=2)
            engine = Terrarium(session_dir=str(tmp_path / "w-sess-sess"))
            session_attacher = WorkerSessionAttacher(
                engine, client, session_dir=str(tmp_path / "w-sess-sess")
            )
            session_adapter = TerrariumSessionAdapter(engine, client)
            TerrariumRuntimeAdapter(engine, client, session_attacher=session_attacher)
            try:
                await _wait_joined(host, "w-sess")

                async def call(type_, body):
                    return await host.request(
                        to_node="w-sess",
                        namespace="terrarium.session",
                        type=type_,
                        body=body,
                        timeout=5.0,
                    )

                # A fresh worker holds no session stores.
                assert await call("stores", {}) == {"session_ids": []}

                # What this version does not know is told as such, not as a failure.
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await call("bogus", {})
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await host.request(
                        to_node="w-sess", namespace="terrarium.runtime", type="bogus"
                    )

                # history names its missing argument.
                resp = await call("history", {"session_id": "nonexistent"})
                assert resp["error"] == {
                    "kind": "invalid",
                    "message": "agent is required",
                }

                # With complete arguments, a session with no live store is not_found.
                resp = await call(
                    "history", {"session_id": "nonexistent", "agent": "ghost"}
                )
                assert resp["error"]["kind"] == "not_found"
                assert "nonexistent" in resp["error"]["message"]

                # resume needs a path (or scope + rel) to a saved session.
                resp = await call("resume", {"session_id": "nonexistent"})
                assert resp["error"] == {
                    "kind": "invalid",
                    "message": "path or scope+rel is required",
                }
                resp = await call("resume", {"path": "/does/not/exist"})
                assert resp["error"]["kind"] == "session"
                for operation in ("delete_transfer", "rollback_resume"):
                    target = transfer_root / (operation + ".kohakutr")
                    target.write_bytes(b"transfer")
                    wal = target.with_name(target.name + "-wal")
                    wal.write_bytes(b"wal")
                    unknown = target.with_name(target.name + ".backup")
                    unknown.write_bytes(b"keep")
                    admitted = try_fast(wal, eligible=True)
                    body = {"session_path": str(target), "resume_token": "expired"}
                    request = asyncio.create_task(
                        host.request(
                            to_node="w-sess",
                            namespace="terrarium.session",
                            type=operation,
                            body=body,
                            timeout=10,
                        )
                    )
                    try:
                        deadline = asyncio.get_running_loop().time() + 5
                        while GATE.snapshot(wal).legacy_pending == 0:
                            assert not request.done()
                            assert asyncio.get_running_loop().time() < deadline
                            await asyncio.sleep(0.01)
                        assert target.exists() and wal.exists()
                    finally:
                        admitted.lease.finish(source_released=True)
                    result = await request
                    assert result["ok"] is True
                    assert not target.exists() and not wal.exists()
                    assert unknown.read_bytes() == b"keep"
                    assert not GATE.snapshot(target).registered
                    retry = await host.request(
                        to_node="w-sess",
                        namespace="terrarium.session",
                        type=operation,
                        body=body,
                        timeout=10,
                    )
                    assert retry["ok"] is True

                target = transfer_root / "cancelled-rollback.kohakutr"
                creature = await engine.add_creature(
                    AgentConfig(name="rollback"),
                    llm=ScriptedLLM(["recorded"]),
                    io="headless",
                    session=target,
                    start=True,
                )
                assert (await creature.run("record before rollback")).ok
                graph_id = creature.graph_id
                store = engine._session_stores[graph_id]
                session_adapter._remember_resume_token("cancelled", graph_id, target)
                original_close = store.close
                loop = asyncio.get_running_loop()

                def close_then_cancel(*args, **kwargs):
                    original_close(*args, **kwargs)
                    loop.call_soon(rollback.cancel)

                with monkeypatch.context() as scoped:
                    scoped.setattr(store, "close", close_then_cancel)
                    rollback = asyncio.create_task(
                        session_adapter._op_rollback_resume({"graph_id": graph_id})
                    )
                    with pytest.raises(asyncio.CancelledError):
                        await rollback
                assert not target.exists()
                assert not engine.list_creatures()
                assert graph_id not in engine._session_stores
                assert not GATE.snapshot(target).registered
                retry = await host.request(
                    to_node="w-sess",
                    namespace="terrarium.session",
                    type="rollback_resume",
                    body={"graph_id": graph_id},
                    timeout=5,
                )
                assert retry == {"ok": True, "removed": []}
                assert not target.exists()
            finally:
                await client.stop()
                await engine.shutdown()
                session_attacher.close_all()
        finally:
            await host.stop()


@asynccontextmanager
async def _worker_cluster(tmp_path, monkeypatch, *names, autosession=True):
    """The node of a server with its resume route, and workers called ``names``.

    ``autosession`` gives the worker engines a session folder of their own;
    without it they are set up like the workers that ``kt`` starts.
    """
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    cluster = SimpleNamespace(sessions=sessions, workers={}, sessions_of={})

    async def start_host():
        node = cluster.node = make_node(sessions)
        cluster.service, cluster.host = node.service, await node.open()
        cluster.door = Door(
            InProcTransport(), lambda _token: asyncio.sleep(0, cluster.host)
        )
        await cluster.door.open("adapt", 3)

    async def stop_host():
        await cluster.door.close()
        await cluster.node.stop()

    async def restart_host():
        """Stop the host and start another one; its workers come back to it."""
        await stop_host()
        await start_host()
        for name in cluster.workers:
            await wait_until(lambda: name in cluster.service.connected_nodes())

    await start_host()
    cluster.restart_host = restart_host
    cluster.start_host, cluster.stop_host = start_host, stop_host
    app = cluster.app = FastAPI()
    app.state.lab_mode = "lab-host"
    app.dependency_overrides[get_service] = lambda: cluster.service
    app.dependency_overrides[get_present_service] = lambda: cluster.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: cluster.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: sessions
    app.include_router(persistence_resume.router, prefix="/sessions")
    app.include_router(open_sessions.router, prefix="/sessions")
    app.include_router(restore_state.router, prefix="/sessions")
    app.include_router(summary_edit.router, prefix="/sessions")
    app.include_router(saved_sessions.router, prefix="/sessions")
    app.include_router(persistence_history.router, prefix="/sessions")
    app.include_router(persistence_viewer.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    app.include_router(chat.router, prefix="/active")
    app.include_router(waiting.router, prefix="/active")
    workers, sessions_of = cluster.workers, cluster.sessions_of
    adapters = {}

    async def start_worker(name):
        client = await _start_client(name, port=3)
        folder = str(tmp_path / name)
        engine = Terrarium(session_dir=folder) if autosession else Terrarium()
        attacher = WorkerSessionAttacher(
            engine, client, session_dir=folder, worker_name=name
        )
        TerrariumRuntimeAdapter(engine, client, session_attacher=attacher)
        TerrariumNodeAdapter(engine, client)
        sessions_of[name] = TerrariumSessionAdapter(
            engine, client, session_attacher=attacher
        )
        files = TerrariumFilesAdapter(engine, client)
        StudioDeployAdapter(engine, client, files_adapter=files)
        TeamNotesLink(engine, client)
        adapters[name] = (
            TerrariumBroadcastAdapter(engine, client),
            TerrariumOutputWireAdapter(engine, client),
            TerrariumGroupAdapter(engine, client),
        )
        for sender in adapters[name]:
            sender.keep_on(attacher.shelf)
        attacher.catch_up()
        await wait_until(lambda: name in cluster.service.connected_nodes())
        workers[name] = (client, engine, attacher)

    async def stop_worker(name):
        """End the process of a worker; its folder stays for the next one."""
        client, engine, attacher = workers.pop(name)
        await client.stop()
        for sender in adapters.pop(name):
            sender.detach()
        attacher.close_all()
        attacher.shelf.close()
        await engine.shutdown()

    cluster.start_worker, cluster.stop_worker = start_worker, stop_worker
    for name in names:
        await start_worker(name)
    try:
        yield cluster
    finally:
        for name in list(workers):
            await stop_worker(name)
        await stop_host()


def _mirrored(cluster, ids):
    """Whether the host has every event that the sessions on w1 recorded."""
    engine, mirror = cluster.workers["w1"][1], cluster.node.mirror
    stores = {Path(store.path).stem: store for store in engine._session_stores.values()}
    return all(
        mirror.store_for(sid).event_ends() == stores[sid].event_ends()
        for sid in ids.values()
    )


EXCHANGE_KEYS = ("turn_count", "last_user", "last_reply")


async def _never_sent(self, wire_type, body):
    await asyncio.Event().wait()


def _users(events):
    return [e["content"] for e in events if e["type"] == "user_message"]


class TestWorkerSessionResume:
    """Worker sessions closed and resumed through the API route, repeatedly."""

    @pytest.mark.timeout(180)
    async def test_a_session_resumed_again_continues_its_saved_file(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
            await self._resume_again(cluster, tmp_path, monkeypatch)
            await self._part_and_join_beside_others(cluster)

    @pytest.mark.parametrize("version", [3, None], ids=["2.x", "now"])
    async def test_who_resumes_at_the_same_time_gets_one_session(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch, version
    ):
        async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
            await self._resume_together(cluster, tmp_path, monkeypatch, version)

    async def _resume_together(self, cluster, tmp_path, monkeypatch, version):
        service = cluster.service
        here, there = service.engine, cluster.workers["w1"][1]
        started = await lifecycle.start_creature(
            service, config=AgentConfig(name="alpha"), on_node="w1"
        )
        graph_id, said = started.session_id, []
        saved = service.mirror.path_of(graph_id)

        async def say(text):
            [creature] = there.list_creatures()
            assert creature.graph_id == graph_id
            assert (await creature.run(text, timeout=5)).ok
            said.append(text)
            store = creature.agent.session_store
            await wait_until(
                lambda: service.mirror.store_for(graph_id).event_ends()
                == store.event_ends(),
                timeout=5,
                what="the copy of the host",
            )

        # Every resume sends the file: the first one is held there.
        send, sent = remote_transfer.stream_write_path, []
        held, go_on = asyncio.Event(), asyncio.Event()

        async def send_when_told(*args, **kwargs):
            sent.append(args)
            if len(sent) == 1:
                held.set()
                await go_on.wait()
                if go_on.fails:
                    raise ConnectionError("the machine is gone")
            return await send(*args, **kwargs)

        monkeypatch.setattr(remote_transfer, "stream_write_path", send_when_told)
        transport = httpx.ASGITransport(app=cluster.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:

            def ask(name=graph_id, **body):
                url = f"/sessions/{name}/resume"
                return asyncio.create_task(http.post(url, json=body))

            def ask_as_agent():
                return asyncio.create_task(resume_session(service, saved))

            async def under_way(*, fails=False):
                """The page resumes the stopped session, up to where it is sent."""
                for node in ("w1", None):
                    engine = there if node else here
                    for graph in engine.list_graphs():
                        await lifecycle.stop_session(service, graph.graph_id)
                sent.clear()
                held.clear()
                go_on.clear()
                go_on.fails = fails
                page = ask(on_node="w1")
                await asyncio.wait_for(held.wait(), 10)
                return page

            async def answers(*asked):
                await asyncio.sleep(0.2)
                go_on.set()
                return await asyncio.gather(*asked, return_exceptions=True)

            async def is_one():
                rows = (await http.get("/sessions", params={"refresh": True})).json()
                assert len(rows["sessions"]) == 1, rows
                assert here.list_graphs() == []
                assert [one.graph_id for one in there.list_graphs()] == [graph_id]
                assert_one_conversation(said, tmp_path / "sessions")
                sent_to = Path(there._session_stores[graph_id].path).parent
                assert_one_conversation(said, tmp_path / "w1", sent_to.parent)

            await say("one")
            if version is not None:
                await lifecycle.stop_session(service, graph_id)
                service.mirror.release(graph_id)
                store_whole(saved, version=version)

            # A double click, one who names no machine, and an agent that manages KT.
            page = await under_way()
            twice, other, agent = ask(on_node="w1"), ask(), ask_as_agent()
            first, second, third, fourth = await answers(page, twice, other, agent)
            assert first.status_code == 200, first.text
            assert second.json() == first.json()
            assert third.status_code == 200, third.text
            assert third.json()["already_running"] is True
            assert {third.json()["instance_id"], fourth.session_id} == {graph_id}
            assert len(sent) == 1
            await say("two")
            await is_one()

            # Who passes by all others is refused, here and on the worker.
            page = await under_way()
            passing = asyncio.create_task(here.adopt_session(saved))
            first, refused = await answers(page, passing)
            assert first.status_code == 200, first.text
            assert isinstance(refused, SessionLockedError), refused
            copy = tmp_path / "again" / f"{graph_id}.kohakutr"
            copy.parent.mkdir()
            shutil.copy(there._session_stores[graph_id].path, copy)
            again = await cluster.sessions_of["w1"]._answered(
                "resume",
                cluster.sessions_of["w1"]._op_resume(
                    {"path": str(copy), "graph_id": graph_id}
                ),
            )
            assert "runs on this machine already" in again["error"]["message"]
            shutil.rmtree(copy.parent)
            # An agent beside the engine of this computer finds it where it runs.
            reach = Reach(session_dir=cluster.sessions)
            found = await Targets(LocalTerrariumService(here), reach).resolve(graph_id)
            assert (found.view.word, found.member.machine) == (graph_id, "w1")
            await say("three")
            await is_one()

            # One that fails leaves the session to who waits for it.
            page = await under_way(fails=True)
            first, fourth = await answers(page, ask_as_agent())
            assert first.status_code == 502, first.text
            assert fourth.session_id == graph_id
            [mine] = here.list_creatures()
            assert there.list_graphs() == []
            # The worker keeps the newest of the copies it was sent.
            kept = tmp_path / "config" / "resume"
            await wait_until(
                lambda: len(list(kept.glob(f"*/{graph_id}.kohakutr"))) == 1,
                timeout=10,
                what="the older copy to be gone",
            )
            assert (await mine.run("four", timeout=5)).ok
            said.append("four")
            assert_one_conversation(said, tmp_path / "sessions")

    async def test_a_team_and_one_of_its_members_are_resumed_together(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
            service = cluster.service
            for name, node in (("alpha", "w1"), ("beta", "w2")):
                await lifecycle.start_creature(
                    service, config=AgentConfig(name=name), on_node=node
                )
            engines = [cluster.workers[node][1] for node in ("w1", "w2")]
            [alpha], [beta] = (engine.list_creatures() for engine in engines)
            await service.connect(alpha.creature_id, beta.creature_id, channel="both")
            for creature in (alpha, beta):
                assert (await creature.run("one", timeout=5)).ok
            team, member = alpha.graph_id, service.mirror.path_of(beta.graph_id)
            await wait_until(
                lambda: all(
                    _users(service.mirror.store_for(one.graph_id).get_events(one.name))
                    == ["one"]
                    for one in (alpha, beta)
                ),
                timeout=5,
                what="the copies of the host",
            )

            def runs():
                return sorted(
                    creature.name
                    for engine in (service.engine, *engines)
                    for creature in engine.list_creatures()
                )

            async def page(name=team):
                url = f"http://kt/sessions/{name}/resume"
                transport = httpx.ASGITransport(app=cluster.app)
                async with httpx.AsyncClient(transport=transport) as http:
                    return await http.post(url)

            async def agent():
                return await resume_session(service, member)

            async def by_itself():
                await bring_back(service, service.mirror.path_of(team))

            # One that was ended stays so while its team is opened, or comes back by
            # itself at the same time, until it is asked for.
            ended = beta.graph_id
            for also in ((), (by_itself,)):
                await lifecycle.stop_session(service, team)
                assert runs() == []
                store = SessionStore(service.mirror.path_of(ended))
                store.meta["conversation_open"] = False
                store.close(update_status=False)
                *_, answer = await asyncio.gather(*(one() for one in also), page())
                assert answer.status_code == 200, answer.text
                assert "absent" not in answer.json() and runs() == ["alpha"]
                answer = await page(ended)
                assert answer.status_code == 200, answer.text
                assert runs() == ["alpha", "beta"]

            for order in ((page, agent), (agent, page)):
                for creature in service.engine.list_creatures():
                    await lifecycle.stop_session(service, creature.graph_id)
                for engine in engines:
                    for graph in engine.list_graphs():
                        await lifecycle.stop_session(service, graph.graph_id)
                assert runs() == []
                answers = await asyncio.gather(*(one() for one in order))
                [answer] = [one for one in answers if hasattr(one, "status_code")]
                assert answer.status_code == 200, answer.text
                assert runs() == ["alpha", "beta"]

    async def _part_and_join_beside_others(self, cluster):
        """Two creatures of w1, each with one on w2, are connected and disconnected."""
        service = cluster.service
        engines = {node: cluster.workers[node][1] for node in ("w1", "w2")}

        async def start(name, node):
            handle = await lifecycle.start_creature(
                service, config=AgentConfig(name=name), on_node=node
            )
            return engines[node].get_creature(handle.creatures[0]["creature_id"])

        async def connect(one, other, channel):
            await service.connect(one.creature_id, other.creature_id, channel=channel)

        def teams():
            return {frozenset(ids) for ids in cluster_groups(service).values()}

        async def hears(sender, listener, channel):
            """What is said where ``sender`` is arrives where ``listener`` is, once."""
            said = f"{sender.name} {len(heard)}"
            heard.append(said)
            await service.send_channel_message(sender.graph_id, channel, said)
            node = "w1" if listener.name in ("one", "two") else "w2"
            env = engines[node]._environments[listener.graph_id]
            there = env.shared_channels.get(channel)

            def count():
                return [message.content for message in there.history].count(said)

            await wait_until(lambda: count() > 0, timeout=5, what=said)
            assert count() == 1

        heard = []
        one, two = await start("one", "w1"), await start("two", "w1")
        west, east = await start("west", "w2"), await start("east", "w2")
        await connect(one, west, "to-west")
        await connect(two, east, "to-east")
        apart = {
            frozenset({one.graph_id, west.graph_id}),
            frozenset({two.graph_id, east.graph_id}),
        }
        assert teams() == apart
        for _round in range(2):
            await connect(one, two, "between")
            assert one.graph_id == two.graph_id
            assert teams() == {frozenset(c.graph_id for c in (one, west, east))}
            await hears(one, west, "to-west")
            await hears(two, east, "to-east")
            await service.disconnect(one.creature_id, two.creature_id)
            assert one.graph_id != two.graph_id
            assert teams() == {
                frozenset({one.graph_id, west.graph_id}),
                frozenset({two.graph_id, east.graph_id}),
            }
            await hears(one, west, "to-west")
            await hears(two, east, "to-east")

        # The same by w1 alone while it is away, and its process ends before it is back.
        async def new_process():
            """What the sessions of w1 were, resumed in the next process of w1."""
            ran = dict.fromkeys(engines["w1"].get_creature(c).graph_id for c in here)
            await cluster.stop_worker("w1")
            await cluster.start_worker("w1")
            engines["w1"] = cluster.workers["w1"][1]
            await wait_until(lambda: "w1" in service.connected_nodes())
            await service.list_creatures()
            transport = httpx.ASGITransport(app=cluster.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://kt"
            ) as http:
                for graph_id in ran:
                    resumed = await http.post(
                        f"/sessions/{graph_id}/resume", json={"on_node": "w1"}
                    )
                    assert resumed.status_code == 200, resumed.text
                    await service.list_creatures()
                    await service.group.kin.settled()
            return [engines["w1"].get_creature(c) for c in here]

        here = (one.creature_id, two.creature_id)
        for joins in (True, False):
            service.drop_remote("w1")
            if joins:
                await engines["w1"].connect(one, two, channel="between")
            else:
                await engines["w1"].disconnect(one, two, channel="between")
            one, two = await new_process()
            assert (one.graph_id == two.graph_id) is joins
            pairs = [{one.graph_id, west.graph_id}, {two.graph_id, east.graph_id}]
            wanted = [set().union(*pairs)] if joins else pairs
            assert teams() == {frozenset(team) for team in wanted}
            for near, far, channel in ((one, west, "to-west"), (two, east, "to-east")):
                await hears(near, far, channel)
                await hears(far, near, channel)

    async def _resume_again(self, cluster, tmp_path, monkeypatch):
        sessions, service, app = cluster.sessions, cluster.service, cluster.app
        workers, mirror = cluster.workers, service.mirror

        async def say(node, graph_id, text):
            """Run one turn on the worker; return every user turn it holds."""
            engine = workers[node][1]
            [creature_id] = engine.get_graph(graph_id).creature_ids
            creature = engine.get_creature(creature_id)
            assert (await creature.run(text, timeout=5)).ok
            held = engine._session_stores[graph_id].get_events(record_key(creature))
            await wait_until(
                lambda: (
                    len(mirror.store_for(graph_id).get_events(record_key(creature)))
                    == len(held)
                ),
                timeout=5,
                what="mirror",
            )
            return _users(held)

        def saved():
            """User turns and members of every saved file on the controller."""
            found = {}
            for path in sessions.rglob("*.kohakutr"):
                store = SessionStore.open_readonly(path)
                members = store.meta.get("cluster_members") or []
                turns = [
                    _users(store.get_events(n)) for n in store.load_meta()["agents"]
                ]
                found[path.stem] = (
                    [turn for each in turns for turn in each],
                    sorted(m["sid"] for m in members),
                )
                store.close(update_status=False)
            return found

        a = await lifecycle.start_creature(
            service, config=AgentConfig(name="alpha"), on_node="w1"
        )
        b = await lifecycle.start_creature(
            service, config=AgentConfig(name="bravo"), on_node="w2"
        )
        nodes = {a.session_id: "w1", b.session_id: "w2"}
        pair = sorted(nodes)
        await service.connect(
            a.creatures[0]["creature_id"],
            b.creatures[0]["creature_id"],
            channel="team",
        )
        turns = {sid: ["first"] for sid in pair}
        for sid in pair:
            assert await say(nodes[sid], sid, "first") == ["first"]
        await lifecycle.stop_session(service, a.session_id)

        body = {"on_node": nodes[pair[0]]}
        listed = [{"sid": sid, "on_node": nodes[sid]} for sid in pair]
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            for text, extra in (
                ("second", {"members": listed}),
                ("third", {}),
                ("fourth", {"members": listed}),
            ):
                resumed = await http.post(
                    f"/sessions/{pair[0]}/resume", json=body | extra
                )
                assert resumed.status_code == 200, resumed.text
                live = resumed.json()["cluster_members"]
                assert sorted(live, key=lambda m: m["sid"]) == listed
                assert cluster_groups(service) == {pair[0]: set(pair)}
                for sid in pair:
                    turns[sid].append(text)
                    assert await say(nodes[sid], sid, text) == turns[sid]
                await lifecycle.stop_session(service, pair[0])
                assert saved() == {sid: (turns[sid], pair) for sid in pair}

            # A member that cannot be resumed leaves both files as they were.
            await wait_until(
                lambda: not any(
                    _saved_meta(sessions, sid)["lifecycle"]["live"] for sid in pair
                ),
                timeout=5,
                what="both ends",
            )
            before = {sid: dict(_saved_meta(sessions, sid)) for sid in pair}
            peer = workers[nodes[pair[1]]][1]
            with monkeypatch.context() as scoped:
                scoped.setattr(peer, "adopt_session", _refuse_adoption)
                failed = await http.post(f"/sessions/{pair[0]}/resume", json=body)
                assert failed.status_code == 502
            assert {sid: dict(_saved_meta(sessions, sid)) for sid in pair} == before
            assert saved() == {sid: (turns[sid], pair) for sid in pair}
            assert not any(engine.list_graphs() for _c, engine, _a in workers.values())

            # A session the controller saved itself moves to a worker and back.
            async with Terrarium(session_dir=str(sessions)) as local:
                own = await local.add_creature(
                    AgentConfig(name="own"), llm=ScriptedLLM(["ok"]), io="headless"
                )
                assert (await own.run("at home", timeout=5)).ok
                sid = Path(own.agent.session_store.path).stem
            told = ["at home"]
            for text in ("on w1", "on w1 again"):
                moved = await http.post(
                    f"/sessions/{sid}/resume", json={"on_node": "w1"}
                )
                assert moved.status_code == 200, moved.text
                told.append(text)
                graph_id = moved.json()["session"]["session_id"]
                assert await say("w1", graph_id, text) == told
                opened = (await http.get("/sessions/open")).json()
                [live] = [row for row in opened if row["is_live"]]
                # Nobody named it: the lists call it by what was said first.
                assert live["title"] == ""
                assert (live["summary"] or live["preview"]) == "at home"
                await lifecycle.stop_session(service, graph_id)
                assert saved()[sid][0] == told
                async with await Terrarium.resume(
                    sessions / f"{sid}.kohakutr", llm=ScriptedLLM(["ok"])
                ) as local:
                    [own] = local.list_creatures()
                    told.append(f"home after {text}")
                    assert (await own.run(told[-1], timeout=5)).ok
                assert saved()[sid][0] == told
            assert set(saved()) == {*pair, sid}

            # A renamed one keeps the name of its creature, so its messages load.
            title = {"title": "Meeting notes"}
            renamed = await http.put(f"/sessions/{sid}/title", json=title)
            assert renamed.json() == title
            # A creature that gets another name leaves the session its own.
            title = "Meeting notes"
            for called in ("own", "Other"):
                moved = await http.post(
                    f"/sessions/{sid}/resume", json={"on_node": "w1"}
                )
                graph_id = moved.json()["session"]["session_id"]
                rows = (await http.get("/active")).json()
                assert [r["name"] for r in rows] == [title]
                graphs = (await service.runtime_graph_snapshot())["graphs"]
                assert [g["session_name"] for g in graphs] == [sid]
                opened = (await http.get("/sessions/open")).json()
                [live] = [row for row in opened if row["is_live"]]
                assert (live["saved_name"], live["config_name"]) == (
                    sid,
                    title,
                )
                shown = [
                    lifecycle.get_session(service, graph_id).creatures,
                    lifecycle.list_creatures(service, graph_id),
                    (await http.get(f"/active/{graph_id}")).json()["creatures"],
                ]
                assert [[c["name"] for c in each] for each in shown] == [[called]] * 3
                page = await http.get(f"/active/{graph_id}/creatures/{called}/history")
                assert page.status_code == 200, page.text
                assert _users(page.json()["events"]) == told
                creature_id = shown[0][0]["creature_id"]
                status = await lifecycle.rename_creature(service, creature_id, "Other")
                assert status["name"] == "Other"
                assert workers["w1"][1].get_creature(creature_id).name == "Other"
                assert lifecycle.get_session(service, graph_id).name == title
                await lifecycle.stop_session(service, graph_id)

            # It goes on on the other worker and then here, and knows where it was.
            for node, text in (("w2", "on w2"), ("_host", "")):
                moved = await http.post(
                    f"/sessions/{sid}/resume", json={"on_node": node}
                )
                assert moved.status_code == 200, moved.text
                graph_id = moved.json()["session"]["session_id"]
                if text:
                    told.append(text)
                    assert await say(node, graph_id, text) == told
                await lifecycle.stop_session(service, graph_id)
            kept = _saved_meta(sessions, sid)
            assert (kept["on_node"], kept["former_nodes"]) == ("_host", ["w2", "w1"])

            # Deleted, it leaves nothing on the workers, and the others stay.
            staged = tmp_path / "config" / "resume"
            sent = {path.stem for path in staged.glob("*/*.kohakutr")}
            assert sid in sent and set(saved()) == {*pair, sid}
            gone = await http.delete(f"/sessions/{sid}?artifacts=true")
            assert (gone.json()["node"], gone.json()["node_waits"]) == ("w2, w1", False)
            left = {path.stem for path in staged.glob("*/*.kohakutr")}
            assert left == sent - {sid}
            assert set(saved()) == set(pair)

    async def test_a_machine_that_died_ends_only_what_nobody_took_over(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        """It is back, and its own files lack the last events that it had sent. What
        nobody took over runs there again."""
        monkeypatch.setattr(run_state, "BOOT_ID", "first process of w1")
        async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
            service, sessions = cluster.service, cluster.sessions
            transport = httpx.ASGITransport(app=cluster.app)
            http = httpx.AsyncClient(transport=transport, base_url="http://kt")

            async def resume(sid, node):
                body = {"on_node": node, "pwd": str(tmp_path)}
                resumed = await http.post(f"/sessions/{sid}/resume", json=body)
                assert resumed.status_code == 200, resumed.text
                return resumed.json()["session"]["session_id"]

            async def listed():
                rows = await http.get("/sessions?refresh=true&full_rescan=true")
                return {row["agents"][0]: row for row in rows.json()["sessions"]}

            async def ends():
                """Why each saved session does not run; None for one that does."""
                found = {}
                for row in (await listed()).values():
                    page = await http.get(f"/sessions/{row['name']}/history")
                    assert page.json()["stop_reason"] == row["stop_reason"], row
                    found[row["agents"][0]] = row["stop_reason"]
                return found

            async with Terrarium(session_dir=str(sessions)) as local:
                own = await local.add_creature(AgentConfig(name="own"), io="headless")
                ids = {"own": Path(own.agent.session_store.path).stem}
            with monkeypatch.context() as unwritten:
                unwritten.setattr(SessionStore, "DEFAULT_FLUSH_EVERY_N_SECONDS", 0)
                await resume(ids["own"], "w1")
                # The last one is the last that w1 completes when it is back.
                for name in ("here", "closed", "moved", "terminal", "left"):
                    started = await lifecycle.start_creature(
                        service, config=AgentConfig(name=name), on_node="w1"
                    )
                    ids[name] = started.session_id
                await wait_until(lambda: _mirrored(cluster, ids))
                cluster.workers["w1"][1]._session_stores.clear()
                await cluster.stop_worker("w1")
            await wait_until(lambda: "w1" not in service.connected_nodes())
            monkeypatch.setattr(run_state, "BOOT_ID", "the host")

            await resume(ids["own"], "_host")
            await resume(ids["here"], "_host")
            await lifecycle.stop_session(service, await resume(ids["closed"], "_host"))
            await resume(ids["moved"], "w2")
            saved = cluster.node.mirror.path_of(ids["terminal"])
            async with await Terrarium.resume(saved, pwd=str(tmp_path)) as terminal:
                [creature] = terminal.list_creatures()
                shown = creature.agent.session_store.get_events(record_key(creature))
                notes = [e for e in shown if e["type"] == "file_note"]
                assert [(e["kind"], e["machine"]) for e in notes] == [
                    ("goes_on_here", "w1")
                ]
                assert (await creature.run("on the host", timeout=5)).ok
                before = await ends()
                assert before["left"] == "away"
                await cluster.start_worker("w1")
                await wait_until(
                    lambda: _saved_meta(sessions, ids["left"])["lifecycle"].get(
                        "stop_reason"
                    ),
                    timeout=10,
                    what="the end of the last one",
                )
                deadline = time.monotonic() + 20
                while (await listed())["left"]["stop_reason"] == "coming":
                    assert time.monotonic() < deadline, "the last one stays away"
                    await asyncio.sleep(0.05)
                now = await ends()
                assert now == {**before, "left": None}
                on = ("own", "here", "moved", "terminal")
                assert [now[name] for name in on] == [None] * 4
                assert now["closed"] == "user"
            await http.aclose()

    async def test_this_computer_works_beside_its_workers(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        """A team of this computer and a worker, stopped, resumed and brought home."""
        async with _worker_cluster(tmp_path, monkeypatch, "w1") as cluster:
            await self._team_of_both(cluster)

    async def _team_of_both(self, cluster):
        service, sessions = cluster.service, cluster.sessions
        engines = {"_host": service.engine, "w1": cluster.workers["w1"][1]}
        http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cluster.app), base_url="http://kt"
        )

        def told(node, name):
            creature = engines[node].get_creature(ids[name])
            return _users(creature.agent.session_store.get_events(record_key(creature)))

        async def listed():
            return {
                row["session_id"]: row["node_id"]
                for row in (await http.get("/active")).json()
            }

        # A creature here asks no worker anything. The host does so by itself, when a
        # worker joins and about its settings: that is no work of what is begun here.
        asked, request = [], cluster.host.request
        of_ann = ContextVar("of_ann", default=False)

        async def note(**message):
            if of_ann.get():
                asked.append((message["to_node"], message["type"]))
            return await request(**message)

        cluster.host.request = note
        of_ann.set(True)
        here = await lifecycle.start_creature(service, config=AgentConfig(name="ann"))
        ids = {"ann": here.creatures[0]["creature_id"]}
        await service.inject_input(ids["ann"], "alone")
        await wait_until(lambda: told("_host", "ann") == ["alone"])
        assert [one for one in asked if one[0] != "_host"] == []
        cluster.host.request = request

        there = await lifecycle.start_creature(
            service, config=AgentConfig(name="bob"), on_node="w1"
        )
        ids["bob"] = there.creatures[0]["creature_id"]
        assert service.home_of(ids["ann"]) == "_host"
        assert service.home_of(ids["bob"]) == "w1"
        places = {here.session_id: "_host", there.session_id: "w1"}
        assert await listed() == places

        # Channels and the ends of turns reach the other side, both ways.
        await service.connect(ids["ann"], ids["bob"], channel="news")
        await service.connect(ids["bob"], ids["ann"], channel="back")
        for source, target, name in ((here, there, "news"), (there, here, "back")):
            sid, other = source.session_id, target.session_id
            await service.send_channel_message(sid, name, f"by {name}")
            channels = engines[places[other]]._environments[other].shared_channels
            await wait_until(
                lambda: [m.content for m in channels.get(name).history],
                timeout=5,
                what=f"the message on {name} at the other machine",
            )
            assert [m.content for m in channels.get(name).history] == [f"by {name}"]
        # The team's notes too.
        team = {
            node: engines[node].get_creature(ids[name]).agent
            for node, name in (("_host", "ann"), ("w1", "bob"))
        }
        for node, other in (("_host", "w1"), ("w1", "_host")):
            await agent_change_memory(team[node], f"from{node}", "A", where="team")
            await wait_until(
                lambda: f"from{node}" in team[other].team_notes.current(),
                timeout=5,
                what=f"the note of {node} at the other machine",
            )
        for source, target, node in (("ann", "bob", "w1"), ("bob", "ann", "_host")):
            await service.wire_output(ids[source], ids[target])
            wired, prompt = engines[node].get_creature(ids[target]), f"{source} says"
            before = len(wired.agent.conversation_history)
            sender = engines["_host" if node == "w1" else "w1"].get_creature(
                ids[source]
            )
            assert (await sender.run(prompt, timeout=5)).ok
            await wait_until(
                lambda: len(wired.agent.conversation_history) > before,
                timeout=5,
                what=f"what {source} said",
            )
            for edge in await service.list_output_wiring(ids[source]):
                await service.unwire_output(ids[source], edge["id"])
        assert cluster_groups(service) == {min(places): set(places)}
        [team] = (await http.get("/active")).json()
        assert (team["session_id"], team["creatures"]) == (min(places), 2)
        ann_path = engines["_host"].get_creature(ids["ann"]).agent.session_store.path
        ann_file = Path(ann_path).stem

        # After a restart of this computer it is one team again, once its own
        # session is back.
        heard = dict(service._cross_subs)
        await cluster.restart_host()
        service = cluster.service
        engines["_host"] = service.engine
        await wait_until(lambda: service._record.unheard, timeout=10)
        back = await resume_session(service, ann_path)
        assert back.session_id == here.session_id
        await service.list_creatures()
        assert cluster_groups(service) == {min(places): set(places)}
        assert heard.items() <= service._cross_subs.items()
        assert not service._record.unheard
        # A copy goes to the other machine; who only sends there does not read it.
        await service.send_channel_message(there.session_id, "news", "not for ann")
        for source, target, name in ((here, there, "news"), (there, here, "back")):
            sid, other = source.session_id, target.session_id
            await service.send_channel_message(sid, name, f"again by {name}")
            channels = engines[places[other]]._environments[other].shared_channels
            await wait_until(
                lambda: [m.content for m in channels.get(name).history][-1:]
                == [f"again by {name}"],
                timeout=5,
                what=f"the message on {name} at the other machine",
            )
        ann = engines["_host"].get_creature(ids["ann"])
        await wait_until(lambda: "again by back" in read_by(ann), timeout=5)
        news = engines["_host"]._environments[ann.graph_id].shared_channels.get("news")
        assert "not for ann" in [m.content for m in news.history]
        assert "not for ann" not in read_by(ann)

        # The same through the page: the half that runs brings the other one along, and
        # after that each is the answer as it is.
        primary = min(places)
        names = {here.session_id: ann_file, there.session_id: there.session_id}
        ran_on = engines["w1"].get_creature(ids["bob"])
        await cluster.restart_host()
        service = cluster.service
        engines["_host"] = service.engine
        await wait_until(lambda: service._record.unheard, timeout=10)

        async def resume(sid, **asked):
            answer = await http.post(
                f"/sessions/{names[sid]}/resume", json={"on_node": places[sid]} | asked
            )
            assert answer.status_code == 200, answer.text
            return answer.json()

        for sid, already in (
            (there.session_id, False),
            (here.session_id, True),
            (there.session_id, True),
        ):
            answer = await resume(sid)
            assert answer.get("already_running", False) is already
        assert cluster_groups(service) == {primary: set(places)}
        assert heard.items() <= service._cross_subs.items()
        assert engines["w1"].get_creature(ids["bob"]) is ran_on

        # Stopped as one and resumed as one, each where it was.
        before = {"ann": told("_host", "ann"), "bob": told("w1", "bob")}
        await lifecycle.stop_session(service, primary)
        assert not engines["_host"].list_graphs() and not engines["w1"].list_graphs()
        resumed = await http.post(
            f"/sessions/{names[primary]}/resume", json={"on_node": places[primary]}
        )
        assert resumed.status_code == 200, resumed.text
        assert {
            m["sid"]: m["on_node"] for m in resumed.json()["cluster_members"]
        } == places
        assert cluster_groups(service) == {primary: set(places)}
        assert (told("_host", "ann"), told("w1", "bob")) == tuple(before.values())

        # The files name the team now: with one half still running, the other joins it.
        ran_on = engines["w1"].get_creature(ids["bob"])
        await cluster.restart_host()
        service = cluster.service
        engines["_host"] = service.engine
        await wait_until(lambda: service._record.unheard, timeout=10)
        joined = await resume(primary)
        assert {m["sid"] for m in joined["cluster_members"]} == set(places)
        assert "already_running" not in joined
        assert cluster_groups(service) == {primary: set(places)}
        assert (await resume(primary))["already_running"] is True
        assert engines["w1"].get_creature(ids["bob"]) is ran_on
        assert told("w1", "bob") == before["bob"]
        await lifecycle.stop_session(service, primary)

        # The session of the worker goes on here, and is of this computer now.
        moved = await http.post(
            f"/sessions/{there.session_id}/resume",
            json={"on_node": "_host", "members": []},
        )
        assert moved.status_code == 200, moved.text
        assert service.home_of(ids["bob"]) == "_host"
        assert told("_host", "bob") == before["bob"]
        meta = _saved_meta(sessions, there.session_id)
        assert meta.get("on_node", "_host") == "_host"
        assert service.mirror.owner_of(there.session_id) == "_host"
        await lifecycle.stop_session(service, there.session_id)
        await http.aclose()

    async def test_teams_of_one_recipe_run_and_resume_on_two_workers(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        """No creature id is used on two workers, so each request finds its own."""
        async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
            await self._same_recipe_twice(cluster, tmp_path, monkeypatch)
            await exercise_team_on_two_machines(
                cluster,
                [AgentConfig(name=n, tool_format="bracket") for n in ("ada", "bob")],
            )

    async def test_who_resumes_a_session_that_comes_back_gets_that_one(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        """After both machines went down a session comes back by itself. Whoever resumes
        it meanwhile, first or second, gets the same one with all of its conversation;
        ended meanwhile it stays ended, and a return that fails changes nothing."""
        async with _worker_cluster(
            tmp_path, monkeypatch, "w1", autosession=False
        ) as cluster:
            await self._come_back(cluster, monkeypatch, tmp_path)

    async def _come_back(self, cluster, monkeypatch, tmp_path):
        started = await lifecycle.start_creature(
            cluster.service, config=AgentConfig(name="alpha"), on_node="w1"
        )
        graph_id = started.session_id
        said = []

        def engine():
            return cluster.workers["w1"][1]

        def saved():
            return cluster.service.mirror.path_of(graph_id)

        async def say(text):
            [creature] = engine().list_creatures()
            assert (await creature.run(text, timeout=5)).ok
            said.append(text)
            store = creature.agent.session_store
            assert _users(store.get_events("alpha")) == said
            await wait_until(
                lambda: cluster.service.mirror.store_for(graph_id).event_ends()
                == store.event_ends(),
                timeout=5,
                what="the copy of the host",
            )
            assert_one_conversation(said, saved().parent)
            assert_one_conversation(said, Path(store.path).parents[1])

        async def both_down():
            await cluster.stop_worker("w1")
            await cluster.restart_host()

        # Every resume sends the file: one of them, the first if not said, is held there.
        send, sent = remote_transfer.stream_write_path, []
        held, go_on = asyncio.Event(), asyncio.Event()

        async def send_when_told(*args, **kwargs):
            sent.append(args)
            if len(sent) == go_on.at:
                held.set()
                await go_on.wait()
            if len(sent) <= go_on.fails:
                raise ConnectionError("the machine is gone")
            return await send(*args, **kwargs)

        def hold(*, fails=0, at=1):
            sent.clear()
            held.clear()
            go_on.clear()
            go_on.fails, go_on.at = fails, at

        monkeypatch.setattr(remote_transfer, "stream_write_path", send_when_told)
        transport = httpx.ASGITransport(app=cluster.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:

            def ask(**body):
                url = f"/sessions/{graph_id}/resume"
                return asyncio.create_task(http.post(url, json=body))

            async def all_have_it(*asked):
                """One session runs, and it is the answer to all."""
                for answer in await asyncio.gather(*asked):
                    assert answer.status_code == 200, answer.text
                    assert answer.json()["instance_id"] == graph_id
                [graph] = engine().list_graphs()
                assert graph.graph_id == graph_id
                assert not cluster.service.engine.list_graphs()
                assert [one.name for one in saved().parent.glob("*.kohakutr")] == [
                    saved().name
                ]

            await say("one")

            # It comes back; the page, somebody who names no machine and an agent that
            # manages KT ask for it meanwhile.
            await both_down()
            hold()
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            page, other = ask(on_node="w1"), ask()
            manager = asyncio.create_task(resume_session(cluster.service, saved()))
            await asyncio.sleep(0.2)
            go_on.set()
            await all_have_it(page, other)
            assert (await manager).session_id == graph_id
            assert len(sent) == 1
            await say("two")

            # The user is first, and the return finds it there.
            await both_down()
            hold()
            learned = asyncio.Event()

            async def learn_late(*args):
                await learned.wait()
                await learn_sessions(*args)

            with monkeypatch.context() as late:
                late.setattr(host_nodes, "learn_sessions", learn_late)
                await cluster.start_worker("w1")
                page = ask(on_node="w1")
                await asyncio.wait_for(held.wait(), 10)
                back = asyncio.create_task(host_nodes.take_in(cluster.service, "w1"))
                learned.set()
                await asyncio.sleep(0.2)
                go_on.set()
                await all_have_it(page)
                await back
            await all_have_it(ask())
            assert len(sent) == 1
            await say("three")

            # A return that fails leaves the session to who asked for it meanwhile.
            await both_down()
            hold(fails=1)
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            page = ask(on_node="w1")
            await asyncio.sleep(0.2)
            go_on.set()
            await all_have_it(page)
            await say("four")

            async def failed():
                rows = (await http.get("/sessions/restore-state")).json()["rows"]
                return rows[0] if rows else None

            async def tried_out():
                """Wait until it failed and nothing tries it any more."""
                while (why := await failed()) is None or why["again_at"]:
                    await asyncio.sleep(0.01)

            # The line to the machine breaks once: it comes back a little later.
            monkeypatch.setattr(returns, "WAITS", (0.05, 0.05))
            await both_down()
            hold(fails=1)
            go_on.set()
            await cluster.start_worker("w1")
            await wait_until(lambda: engine().list_graphs(), timeout=5)
            await all_have_it(ask())
            assert len(sent) == 2 and await failed() is None
            await say("five")

            # It breaks each time: that ends, and the reason waits for the user.
            await both_down()
            hold(fails=4)
            go_on.set()
            await cluster.start_worker("w1")
            await wait_until(lambda: len(sent) == 3, timeout=5)
            await asyncio.wait_for(tried_out(), 5)
            await asyncio.sleep(0.2)
            assert len(sent) == 3 and engine().list_graphs() == []
            why = await failed()
            assert (why["node_id"], why["names"]) == ("w1", ["alpha"])
            retry = "/sessions/restore-state/retry"
            answer = (await http.post(retry, json={"path": why["path"]})).json()
            assert answer["status"] == "failed" and "gone" in answer["error"]
            answer = (await http.post(retry, json={"path": why["path"]})).json()
            assert answer["status"] == "restored" and await failed() is None
            await all_have_it(ask())
            await say("six")

            # Dismissed it is not tried any more, also by the next host, and still there.
            await both_down()
            hold(fails=3)
            go_on.set()
            await cluster.start_worker("w1")
            await asyncio.wait_for(tried_out(), 5)
            gone = {"path": (await failed())["path"]}
            await http.post("/sessions/restore-state/dismiss", json=gone)
            assert await failed() is None
            await both_down()
            await cluster.start_worker("w1")
            await host_nodes.take_in(cluster.service, "w1")
            assert len(sent) == 3 and engine().list_graphs() == []
            await all_have_it(ask(on_node="w1"))
            await say("seven")

            # Dismissed while it is tried again, that ends and nothing more is said.
            await both_down()
            hold(fails=1, at=2)
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            gone = {"path": (await failed())["path"]}
            await http.post("/sessions/restore-state/dismiss", json=gone)
            go_on.set()
            await asyncio.sleep(0.2)
            await host_nodes.take_in(cluster.service, "w1")
            assert len(sent) == 2 and engine().list_graphs() == []
            assert await failed() is None
            await all_have_it(ask(on_node="w1"))
            await say("eight")

            # Named while it comes back, it has that name; its creature has its own.
            [alpha] = [one["creature_id"] for one in started.creatures]
            of_creature = f"/active/agents/{alpha}/rename"
            for method, url, body in (
                ("PUT", f"/sessions/{graph_id}/title", {"title": "Harbour"}),
                ("POST", of_creature, {"name": "pilot"}),
            ):
                await both_down()
                hold()
                await cluster.start_worker("w1")
                await asyncio.wait_for(held.wait(), 10)
                naming = asyncio.create_task(http.request(method, url, json=body))
                await asyncio.sleep(0.2)
                go_on.set()
                named = await naming
                assert named.status_code == 200, named.text
                await all_have_it(ask())
                [row] = (await http.get("/sessions/open")).json()
                assert row["config_name"] == "Harbour"
            assert [one.name for one in engine().list_creatures()] == ["pilot"]
            assert (await http.post(of_creature, json={"name": "alpha"})).is_success

            # A copy that nobody can read holds up neither the host nor its machine.
            await both_down()
            await cluster.stop_host()
            whole = saved().read_bytes()
            saved().write_bytes(b"broken" * 1000)
            await cluster.start_host()
            await cluster.start_worker("w1")
            await asyncio.wait_for(tried_out(), 5)
            assert "is damaged" in (await failed())["failed"]
            await cluster.stop_worker("w1")
            await cluster.stop_host()
            saved().write_bytes(whole)
            await cluster.start_host()
            await cluster.start_worker("w1")
            await wait_until(lambda: engine().list_graphs(), timeout=5)
            await all_have_it(ask())
            await say("nine")

            # Stopped while it comes back, it is stopped.
            await both_down()
            hold()
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            stop = asyncio.create_task(http.delete(f"/active/terrariums/{graph_id}"))
            await asyncio.sleep(0.2)
            go_on.set()
            stopped = await stop
            assert stopped.status_code == 200, stopped.text
            assert engine().list_graphs() == []
            await host_nodes.take_in(cluster.service, "w1")
            assert engine().list_graphs() == []
            await all_have_it(ask(on_node="w1"))
            await say("ten")

            # Ended while it comes back, it does not run on.
            await both_down()
            hold()
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            [row] = (await http.get("/sessions/open")).json()
            end = asyncio.create_task(
                http.post(f"/sessions/open/{row['conversation_id']}/end")
            )
            await asyncio.sleep(0.2)
            go_on.set()
            ended = await end
            assert ended.status_code == 200, ended.text
            await host_nodes.take_in(cluster.service, "w1")
            assert engine().list_graphs() == []
            assert (await http.get("/sessions/open")).json() == []

            # A deletion that fails leaves a session that says why it is not back.
            await all_have_it(ask(on_node="w1"))
            await both_down()
            hold()
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            with monkeypatch.context() as broken:
                in_use = AsyncMock(side_effect=PermissionError("in use"))
                broken.setattr(saved_sessions, "delete_team", in_use)
                deleted = await http.delete(f"/sessions/{graph_id}")
            assert deleted.status_code == 409, deleted.text
            await asyncio.wait_for(tried_out(), 5)
            answer = await http.post(retry, json={"path": (await failed())["path"]})
            assert answer.json()["status"] == "restored"

            # Deleted while it is being sent, it is gone, here and there, for good.
            await all_have_it(ask())
            await both_down()
            hold()
            await cluster.start_worker("w1")
            await asyncio.wait_for(held.wait(), 10)
            page = ask(on_node="w1")
            deleted = await asyncio.wait_for(http.delete(f"/sessions/{graph_id}"), 10)
            assert deleted.status_code == 200, deleted.text
            go_on.set()
            assert (await page).status_code in (404, 409)
            await host_nodes.take_in(cluster.service, "w1")
            assert engine().list_graphs() == [] and await failed() is None
            assert not list(tmp_path.rglob(f"{graph_id}*.kohakutr"))

            # One of this computer that an older KT saved: the first converts the file.
            here = await lifecycle.start_creature(
                cluster.service, config=AgentConfig(name="old")
            )
            old = Path(cluster.service.engine._session_stores[here.session_id].path)
            await lifecycle.stop_session(cluster.service, here.session_id)
            store_whole(old, version=3)
            url = f"/sessions/{normalize_session_stem(old)}/resume"
            both = await asyncio.gather(
                http.post(url), http.post(url, json={"pwd": str(old.parent)})
            )
            assert [one.status_code for one in both] == [200, 200], both[1].text
            assert {one.json()["instance_id"] for one in both} == {here.session_id}
            assert len(cluster.service.engine.list_graphs()) == 1

    async def test_a_session_taken_over_while_its_worker_is_away(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        async with _worker_cluster(
            tmp_path, monkeypatch, "w1", "w2", "w3", autosession=False
        ) as cluster:
            await self._take_over(cluster, monkeypatch, tmp_path)

    async def _take_over(self, cluster, monkeypatch, tmp_path):
        service, workers = cluster.service, cluster.workers
        mirror = cluster.service.mirror
        asked, prepare = [], cluster.sessions_of["w2"]

        async def note_model(selector):
            asked.append((selector, bool(workers["w2"][1].list_graphs())))

        prepare._prepare_model = note_model
        moved, stays = [
            await lifecycle.start_creature(
                service, config=AgentConfig(name=name, llm_profile=llm), on_node=node
            )
            for name, llm, node in (("alpha", "openai/m", "w1"), ("bravo", "", "w3"))
        ]
        graph_id = moved.session_id
        [alpha], [bravo] = [
            [one["creature_id"] for one in session.creatures]
            for session in (moved, stays)
        ]
        # A channel is closed and removed on both machines; with it goes the team.
        await service.connect(alpha, bravo, channel="first")
        graphs = {
            workers["w1"][1].get_graph(graph_id).graph_id: workers["w1"][1],
            workers["w3"][1].get_graph(stays.session_id).graph_id: workers["w3"][1],
        }
        closed = await service.update_channel(graph_id, "first", closed=True)
        assert closed.closed
        for gid, engine in graphs.items():
            assert engine.get_graph(gid).channels["first"].closed
        gone = await service.remove_channel(stays.session_id, "first")
        assert gone.kind == "split" and gone.affected_creatures == {alpha, bravo}
        for gid, engine in graphs.items():
            assert "first" not in engine.get_graph(gid).channels
        assert cluster_groups(service) == {} and not service._cross_subs
        with pytest.raises(KeyError) as refused:
            await service.remove_channel(graph_id, "first")
        said = error_text(refused.value)
        assert "channel 'first'" in said and not set(said) & {'"', "\\"}

        # A machine that was away drops the channel when it is back; it goes for good
        # with the team, and stays when the others have made one of that name again.
        async def while_away(*steps):
            service.drop_remote("w1")
            for step in steps:
                await step()
            assert "aside" in workers["w1"][1].get_graph(graph_id).channels
            service.add_remote("w1")
            await learn_sessions(service, "w1")
            return "aside" in workers["w1"][1].get_graph(graph_id).channels

        delete = partial(service.remove_channel, stays.session_id, "aside")
        await service.connect(alpha, bravo, channel="aside")
        assert not await while_away(delete)
        assert workers["w1"][1].get_creature(alpha).send_channels == []
        assert cluster_groups(service) == {} and not service._cross_subs
        assert not service._record.links and not service._record.subscriptions

        await service.connect(alpha, bravo, channel="team")
        team = cluster_groups(service)
        await service.connect(alpha, bravo, channel="aside")
        make = partial(service.add_channel, stays.session_id, "aside")
        assert await while_away(delete, make)
        assert not await while_away(delete)
        assert cluster_groups(service) == team
        assert {key[3] for key in service._cross_subs} == {"team"}

        def told(store):
            return _users(store.get_events("alpha"))

        async def say(node, text):
            creature = workers[node][1].get_creature(alpha)
            assert (await creature.run(text, timeout=5)).ok
            return creature.agent.session_store

        noted = workers["w1"][1].get_creature(alpha).agent
        await agent_change_memory(noted, "rule", "old", where="team")
        await agent_change_memory(noted, "rule", "FROM-W1", where="team")
        store = await say("w1", "first")
        await wait_until(
            lambda: mirror.store_for(graph_id).event_ends() == store.event_ends(),
            timeout=5,
        )

        transport = httpx.ASGITransport(app=cluster.app)

        async def active():
            """What the session list and the session itself answer."""
            async with httpx.AsyncClient(
                transport=transport, base_url="http://kt"
            ) as http:
                rows = (await http.get("/active")).json()
                one = await http.get(f"/active/{graph_id}")
            listed = {row["session_id"]: row["node_id"] for row in rows}
            shown = [c["creature_id"] for c in one.json().get("creatures", ())]
            return listed, one.status_code, sorted(shown)

        # A short absence changes nothing, for the team neither; it goes on meanwhile.
        before = await active()
        assert before[1:] == (200, sorted([alpha, bravo]))
        service.drop_remote("w1")
        assert cluster_groups(service) == team
        assert await active() == ({min(before[0]): "w3"}, *before[1:])
        service.add_remote("w1")
        await service.list_creatures()
        assert cluster_groups(service) == team
        assert await active() == before

        async def resume_while_listed(node, *, lost=False):
            """Resume on ``node``; the creatures are listed before its answer is here."""
            ask, listed = cluster.host.request, []

            async def answer_late(**message):
                answer = await ask(**message)
                job = answer.get("job") if isinstance(answer, dict) else None
                if job and job["state"] == "done":
                    assert workers[node][1].get_creature(alpha).is_running
                    listed.append(await service.list_creatures())
                    await wait_until(lambda: not service._retiring, timeout=10)
                    if lost:
                        raise ConnectionError("the answer is lost")
                return answer

            with monkeypatch.context() as scoped:
                scoped.setattr(cluster.host, "request", answer_late)
                async with httpx.AsyncClient(
                    transport=transport, base_url="http://kt"
                ) as http:
                    answer = await http.post(
                        f"/sessions/{graph_id}/resume", json={"on_node": node}
                    )
            assert len(listed) == 1
            return answer

        # A resume that fails while its worker is away takes nothing from it.
        service.drop_remote("w1")
        failed = await resume_while_listed("w2", lost=True)
        assert failed.status_code == 502, failed.text
        assert workers["w2"][1].list_graphs() == []
        service.add_remote("w1")
        await service.list_creatures()
        await wait_until(lambda: not service._retiring, timeout=10)
        assert workers["w1"][1].get_creature(alpha).is_running
        assert service._home[alpha] == "w1"
        assert cluster_groups(service) == team
        asked.clear()

        # Its worker is away and works on; the user goes on elsewhere.
        service.drop_remote("w1")
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            typed = await http.post(
                f"/active/{graph_id}/creatures/alpha/input",
                json={"content": "typed meanwhile", "event_id": "e1"},
            )
            assert typed.json()["waiting"]["machine"] == "w1"
            named = await http.put(
                f"/sessions/{graph_id}/title", json={"title": "Meeting notes"}
            )
            assert named.json() == {"title": "Meeting notes"}
            resumed = await http.post(
                f"/sessions/{graph_id}/resume", json={"on_node": "w2"}
            )
        assert resumed.status_code == 200, resumed.text
        assert asked == [("openai/m", False)]
        assert service._home[alpha] == "w2"
        await say("w1", "said to the old one")
        # What waited goes to the worker that has the creature now.
        taken = workers["w2"][1].get_creature(alpha).agent
        gone_on = taken.session_store
        assert taken.team_notes.get("rule").text == "FROM-W1"
        await wait_until(
            lambda: told(gone_on) == ["first", "typed meanwhile"], timeout=15
        )
        await say("w2", "second")

        # Back again it stops, and what it did alone is a branch where the session runs.
        service.add_remote("w1")
        await service.list_creatures()
        await wait_until(lambda: not workers["w1"][1].list_graphs(), timeout=10)
        await wait_until(lambda: not service._retiring, timeout=10)
        # A list asked for before that names the copy that is gone by now.
        retire_copy(service, "w1", graph_id)
        await wait_until(lambda: not service._retiring, timeout=10)
        assert workers["w2"][1].get_creature(alpha).is_running
        assert service._home[alpha] == "w2"
        assert cluster_groups(service) == {}

        def notes(store):
            return [e for e in store.get_events("alpha") if e["type"] == "file_note"]

        await wait_until(lambda: notes(gone_on), timeout=20)
        [note] = notes(gone_on)
        assert (note["machine"], note["here"], note["there"]) == ("w1", 1, 2)
        [away] = [
            e
            for e in gone_on.get_events("alpha")
            if (e["type"], e.get("branch_id")) == ("user_input", note["there"])
        ]
        assert away["content"] == "said to the old one"
        history = taken.conversation_history
        said = [m["content"] for m in history if m["role"] == "user"]
        assert said == ["first", "typed meanwhile", "second"]
        await wait_until(lambda: notes(mirror.store_for(graph_id)), timeout=10)
        only = {graph_id, stays.session_id}
        await wait_until(
            lambda: {p.stem for p in cluster.sessions.rglob("*.kohakutr")} == only,
            timeout=10,
        )

        # Back on its first worker it runs on, whoever lists the creatures meanwhile.
        await lifecycle.stop_session(service, graph_id)
        resumed = await resume_while_listed("w1")
        assert resumed.status_code == 200, resumed.text
        await service.list_creatures()
        await wait_until(lambda: not service._retiring, timeout=10)
        assert workers["w1"][1].get_creature(alpha).is_running
        assert service._home[alpha] == "w1"
        await say("w1", "third")

        # A session that runs is renamed like any other; its creature is not.
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            await http.put(
                f"/sessions/{stays.session_id}/title", json={"title": "Nightly run"}
            )
        assert lifecycle.get_session(service, stays.session_id).name == "Nightly run"

        # Resumed once more, a session that runs is the answer as it is.
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            for node in ("w1", "w2"):
                answer = await http.post(
                    f"/sessions/{graph_id}/resume",
                    json={"on_node": node, "pwd": str(cluster.sessions)},
                )
                assert answer.status_code == 200, answer.text
                assert answer.json()["already_running"] is True
                assert answer.json()["instance_id"] == graph_id
                assert answer.json()["on_node"] == "w1"
        path = mirror.store_for(graph_id).path
        assert (await resume_session(service, path)).home_node == "w1"
        assert workers["w2"][1].list_graphs() == service.engine.list_graphs() == []

        # A host that starts again learns what its workers run when they join, and
        # which of it is one team.
        await service.connect(alpha, bravo, channel="team")
        await service.connect(alpha, bravo, channel="more")
        await follow_sessions(service)

        def shown(host):
            told = {}
            for row in lifecycle.list_sessions(host):
                one = lifecycle.get_session(host, row.session_id)
                told[row.session_id] = (row.name, row.node_id) + tuple(
                    sorted(
                        (
                            c["creature_id"],
                            c["name"],
                            c["is_privileged"],
                            c["home_node"],
                        )
                        for c in one.creatures
                    )
                )
            return told

        before, team = shown(service), cluster_groups(service)
        links = set(service._cluster_links), dict(service._cluster_link_refs)
        assert set(*team.values()) == {graph_id, stays.session_id}
        # What waits for a worker when the host stops arrives over the next host.
        service.drop_remote("w1")
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            typed = await http.post(
                f"/active/{graph_id}/creatures/alpha/input",
                json={"content": "over the restart", "event_id": "e2"},
            )
            assert typed.json()["waiting"]["machine"] == "w1"
            [waits] = (await http.get(f"/active/{graph_id}/input")).json()["inputs"]
            assert (waits["creature_id"], waits["event_id"]) == (alpha, "e2")
        await cluster.restart_host()
        again = cluster.service
        there = workers["w1"][1].get_creature(alpha).agent.session_store
        await wait_until(lambda: "over the restart" in told(there), timeout=15)
        assert told(there).count("over the restart") == 1
        await wait_until(lambda: cluster_groups(again) == team, timeout=10)
        await wait_until(lambda: meta_for(again).keys() >= meta_for(service).keys())
        assert shown(again) == before
        assert (again._cluster_links, again._cluster_link_refs) == links
        for graph, meta in meta_for(service).items():
            for key in ("remote_session_path", "conversation_id"):
                assert meta_for(again)[graph][key] == meta[key] != ""
            assert meta["pwd"] in ("", meta_for(again)[graph]["pwd"])

        # The team works on, and parts like before.
        first = await again.send_channel_message(graph_id, "team", "after the restart")
        await again.send_channel_message(
            graph_id, "team", "and an answer", reply_to=first.message_id
        )
        there = workers["w3"][1]._environments[stays.session_id].shared_channels
        await wait_until(
            lambda: [m.content for m in there.get("team").history][-2:]
            == ["after the restart", "and an answer"],
            timeout=5,
        )
        answer = there.get("team").history[-1]
        assert (answer.reply_to, answer.quote["text"]) == (
            first.message_id,
            "after the restart",
        )
        # What this run no longer holds is still read from the sessions, once each.
        for node, graph in (("w1", graph_id), ("w3", stays.session_id)):
            live = workers[node][1]._environments[graph].shared_channels.get("team")
            live.history.clear()
        page = await again.channel_history_page(graph_id, "team", limit=2)
        assert [m["content"] for m in page["messages"]] == [
            "after the restart",
            "and an answer",
        ]
        for channel, left in (("team", team), ("more", {})):
            await again.disconnect(alpha, bravo, channel=channel)
            assert cluster_groups(again) == left
        alone = await again.channel_history_page(graph_id, "team", limit=2)
        assert [m["message_id"] for m in alone["messages"]] == [
            m["message_id"] for m in page["messages"]
        ]

        await self._messages_outlive_workers(
            cluster, monkeypatch, tmp_path, (alpha, graph_id), (bravo, stays.session_id)
        )

    async def _messages_outlive_workers(
        self, cluster, monkeypatch, tmp_path, sender, receiver
    ):
        """What a creature sent to an absent one arrives over new processes of both,
        and they are one team again.
        """
        monkeypatch.setattr(held, "RETRY_SECONDS", 0.1)
        service, workers = cluster.service, cluster.workers
        (alpha, graph_id), (bravo, other_id) = sender, receiver
        await service.connect(alpha, bravo, channel="team")
        team = cluster_groups(service)
        await service.wire_output(alpha, bravo)
        await cluster.stop_worker("w3")
        await wait_until(lambda: "w3" not in service.connected_nodes())

        creature = workers["w1"][1].get_creature(alpha)
        context = ToolContext(
            agent_name=creature.name,
            creature_id=alpha,
            session=None,
            working_dir=None,
            environment=creature.agent.environment,
        )

        async def use(tool, **args):
            result = await tool._execute(args, context=context)
            assert result.error is None, result.error
            return result.output

        # A file that is named is on the machine of the one who writes.
        plan = tmp_path / "plans" / "week.md"
        plan.parent.mkdir()
        plan.write_text("x", encoding="utf-8")
        creature.agent.known_files.load([[str(plan), True]])
        for number in ("one", "two about week.md"):
            sent = await use(GroupSendTool(), to=bravo, message=f"direct {number}")
            assert json.loads(sent)["held_for"] == "w3"
            sent = await use(SendChannelTool(), channel="team", message=f"all {number}")
            assert json.loads(sent)["held_for"] == ["w3"]

        def on_disk():
            shelf = workers["w1"][2].shelf
            return [
                len(shelf.line(line).everything())
                for line in ("direct", "channel", "output")
            ]

        assert (await creature.run("finish a turn", timeout=5)).ok
        await wait_until(lambda: on_disk() == [2, 2, 1])
        # Its process ends before the host has the last thing it recorded.
        with monkeypatch.context() as unsent:
            unsent.setattr(SessionEventTee, "_send_item", _never_sent)
            await agent_change_memory(creature.agent, "alone", "A", where="team")
            await asyncio.sleep(0.05)
        seen = await use(GroupStatusTool(), include_spawnable=False)
        waits = (
            f"2 for {bravo} on w3, 2 for channel team on w3, "
            f"1 for {bravo} on w3 (your output)."
        )
        assert f"Your messages that wait for a machine: {waits}" in seen

        await cluster.stop_worker("w1")
        await wait_until(lambda: "w1" not in service.connected_nodes())
        # The sessions wait for the user here, instead of coming back by themselves.
        monkeypatch.setenv("KT_AUTO_RESUME", "0")
        for name in ("w1", "w3"):
            await cluster.start_worker(name)
        await service.list_creatures()

        # Neither session runs yet, so nothing is given up.
        await asyncio.sleep(0.5)
        assert on_disk() == [2, 2, 1]
        transport = httpx.ASGITransport(app=cluster.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            for one, node in ((graph_id, "w1"), (other_id, "w3")):
                resumed = await http.post(
                    f"/sessions/{one}/resume", json={"on_node": node}
                )
                assert resumed.status_code == 200, resumed.text
        monkeypatch.delenv("KT_AUTO_RESUME")
        assert cluster_groups(service) == team
        there = workers["w3"][1].get_creature(bravo)

        def read():
            return str(there.agent.controller.conversation.to_messages())

        await wait_until(lambda: on_disk() == [0, 0, 0], timeout=15)
        wanted = ("direct one", "direct two", "all one", "all two")
        await wait_until(lambda: all(text in read() for text in wanted), timeout=10)
        assert [read().count(text) for text in wanted] == [1, 1, 1, 1]
        note = f"on another machine, w1. Files there: week.md = {plan.as_posix()}]"
        assert note in read()
        assert read().index("direct one") < read().index("direct two")
        assert read().index("all one") < read().index("all two")
        await wait_until(
            lambda: "alone" in there.agent.team_notes.current(),
            timeout=5,
            what="the team note written while the other machine was away",
        )
        back = workers["w1"][1].get_creature(alpha)
        assert "not_delivered" not in str(back.agent.conversation_history)

        # Without one machine the others resume, and that one follows when it is there.
        # Its process ends before the host has the last thing it recorded.
        send = SessionEventTee._send_item

        async def not_of_w3(self, wire_type, body):
            on_w3 = self._node is workers["w3"][0]
            await (_never_sent if on_w3 else send)(self, wire_type, body)

        with monkeypatch.context() as unsent:
            unsent.setattr(SessionEventTee, "_send_item", not_of_w3)
            await lifecycle.stop_session(service, graph_id)
            await cluster.stop_worker("w3")
        await wait_until(lambda: "w3" not in service.connected_nodes())
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            named = await http.post(
                f"/sessions/{other_id}/resume", json={"on_node": "w3"}
            )
            assert named.status_code == 404, named.text
            asked = await http.post(f"/sessions/{graph_id}/resume/preflight", json={})
            assert asked.json()["ready"], asked.text
            members = [
                {key: one[key] for key in ("sid", "on_node")}
                for one in asked.json()["members"]
            ]
            assert {one["sid"] for one in members} == {graph_id, other_id}
            for sid, already in ((graph_id, False), (other_id, True)):
                resumed = await http.post(
                    f"/sessions/{sid}/resume", json={"members": members}
                )
                assert resumed.status_code == 200, resumed.text
                answer = resumed.json()
                assert answer.get("already_running", False) is already
                assert answer["instance_id"] == min(graph_id, other_id)
                [missing] = answer["absent"]
                assert (missing["creature_id"], missing["home_node"]) == (bravo, "w3")
        await cluster.start_worker("w3")
        # The session was stopped, not its creature: that one runs with it again.
        await wait_until(
            lambda: any(
                one.creature_id == bravo and one.is_running
                for one in workers["w3"][1].list_creatures()
            ),
            timeout=15,
            what="the creature of the machine that is back",
        )
        assert cluster_groups(service) == team

    async def _same_recipe_twice(self, cluster, tmp_path, monkeypatch):
        service, workers = cluster.service, cluster.workers
        folder = tmp_path / "team"
        folder.mkdir()
        recipe = folder / "team.yaml"
        recipe.write_text(
            "terrarium:\n  name: team\n  creatures:\n"
            "    - {name: coder, system_prompt: x}\n"
            "    - {name: tester, system_prompt: x, output_log: true}\n"
        )

        async def start(node):
            session = await lifecycle.start_terrarium(
                service, config_path=str(recipe), on_node=node
            )
            store = workers[node][1]._session_stores[session.session_id]
            assert store.meta["name"] == session.name
            return session.session_id

        def names():
            return sorted(one.name for one in lifecycle.list_sessions(service))

        async def coder(session_id):
            info = await find_session_creature(service, session_id, "coder")
            return info.creature_id

        async def told(session_id, node):
            """Say something by id through the controller; read it on ``node``."""
            creature_id = await coder(session_id)
            await service.inject_input(creature_id, f"to {session_id}")
            engine = workers[node][1]
            await wait_until(
                lambda: (
                    f"to {session_id}"
                    in _users(engine._session_stores[session_id].get_events("coder"))
                ),
                timeout=5,
                what="the message at its worker",
            )
            return creature_id

        async def resume(session_id, node):
            transport = httpx.ASGITransport(app=cluster.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://kt"
            ) as http:
                resumed = await http.post(
                    f"/sessions/{session_id}/resume", json={"on_node": node}
                )
            assert resumed.status_code == 200, resumed.text
            creatures = resumed.json()["session"]["creatures"]
            return {c["creature_id"] for c in creatures}

        # An id that is free again stays, also on another worker.
        moved = await start("w1")
        await lifecycle.stop_session(service, moved)
        assert await resume(moved, "w2") == {"coder", "tester"}
        await lifecycle.stop_session(service, moved)

        # Two sessions saved with the same ids, resumed at once.
        other = await start("w1")
        await lifecycle.stop_session(service, other)
        got = await asyncio.gather(resume(moved, "w1"), resume(other, "w2"))
        assert sorted(map(sorted, got)) == [
            ["coder", "tester"],
            ["coder_2", "tester_2"],
        ]
        for session_id, node in ((moved, "w1"), (other, "w2")):
            assert await told(session_id, node) in {"coder", "coder_2"}
            await lifecycle.stop_session(service, session_id)

        # Two starts at once.
        both = await asyncio.gather(start("w1"), start("w2"))
        assert names() == ["team", "team #2"]
        got = [await told(*at) for at in zip(both, ("w1", "w2"))]
        assert sorted(got) == ["coder", "coder_2"]
        for session_id in both:
            await lifecycle.stop_session(service, session_id)

        first, second = await start("w1"), await start("w2")
        assert names() == ["team", "team #2"]
        # The log is kept at the worker that runs the creature.
        await service.inject_input("tester", "say it")
        tester = workers["w1"][1].get_creature("tester")
        await wait_until(lambda: tester.get_log_text(), timeout=5, what="its answer")
        assert await told(first, "w1") == "coder"
        assert await told(second, "w2") == "coder_2"

        await lifecycle.stop_session(service, first)
        third = await start("w1")
        assert await told(third, "w1") == "coder"
        assert await resume(first, "w2") == {"coder_3", "tester_3"}
        assert await told(first, "w2") == "coder_3"
        assert await told(second, "w2") == "coder_2"
        assert await told(third, "w1") == "coder"

        # A worker that does not know the list still refuses a clash and works on.
        ids = workers["w2"][1]._recipe_identities
        monkeypatch.setattr(ids, "avoiding", lambda _ids: nullcontext())
        for session_id in (first, second):
            await lifecycle.stop_session(service, session_id)
        with pytest.raises(ValueError, match="creature_id collision"):
            await start("w2")
        assert workers["w2"][1].list_graphs() == []
        # The name of a start that failed is free again.
        after = await start("w1")
        assert names() == ["team", "team #2"]
        await lifecycle.stop_session(service, after)
        assert await resume(first, "w2") == {"coder_3", "tester_3"}
        assert await told(first, "w2") == "coder_3"

    async def test_copies_made_without_channel_messages_are_filled(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        """A worker of an older KT sent none; the next one brings what is missing."""
        async with _worker_cluster(
            tmp_path, monkeypatch, "w1", autosession=False
        ) as cluster:
            service = cluster.service
            http = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=cluster.app), base_url="http://kt"
            )

            async def start(name):
                handle = await lifecycle.start_creature(
                    service, config=AgentConfig(name=name), on_node="w1"
                )
                await service.add_channel(handle.session_id, "team")
                return handle.session_id

            async def resume(session_id):
                url = f"/sessions/{session_id}/resume"
                answer = await http.post(url, json={"on_node": "w1"})
                assert answer.status_code == 200, answer.text

            async def talk(session_id, *texts, channel="team"):
                rooms = cluster.workers["w1"][1]._environments[session_id]
                for text in texts:
                    message = ChannelMessage(sender="user", content=text)
                    await rooms.shared_channels.get(channel).send(message)

            async def heard(session_id, channel="team"):
                url = f"/sessions/{session_id}/history/ch:{channel}"
                return [
                    one["content"] for one in (await http.get(url)).json()["messages"]
                ]

            async def takes_none(self):
                return None

            async def new_worker():
                await cluster.stop_worker("w1")
                await cluster.start_worker("w1")
                await wait_until(lambda: [*(tmp_path / "w1").glob(".kt-channels-*")])

            with monkeypatch.context() as older:
                older.setattr(SessionEventTee, "_ask_channels", takes_none)
                twice, renamed = await start("twice"), await start("renamed")
                await talk(twice, "one", "two")
                await lifecycle.stop_session(service, twice)
                # A resume continues in the copy, so that the worker has two files.
                await resume(twice)
                await talk(twice, "three")
                await talk(renamed, "before")
                await cluster.workers["w1"][1].rename_channel(renamed, "team", "plans")
                await talk(renamed, "after", channel="plans")
                await lifecycle.stop_session(service, twice)
                await lifecycle.stop_session(service, renamed)
            assert await heard(twice) == [] and await heard(renamed, "plans") == []

            [done] = (tmp_path / "w1").glob(".kt-channels-*")
            done.unlink()
            file = tmp_path / "w1" / f"{renamed}.kohakutr"
            async with being_opened(file, monkeypatch, until_refused=True):
                await new_worker()
            assert await heard(twice) == ["one", "two", "three"]
            assert await heard(renamed, "plans") == ["before", "after"]

            # They go on from there, and the next worker brings nothing twice.
            await resume(twice)
            await talk(twice, "four")
            await lifecycle.stop_session(service, twice)
            await new_worker()
            assert await heard(twice) == ["one", "two", "three", "four"]

    @pytest.mark.parametrize("autosession", [False, True])
    async def test_a_session_changed_on_a_worker_comes_back_whole(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch, autosession
    ):
        """Members join, leave and merge on a worker; the controller keeps it all."""
        async with _worker_cluster(
            tmp_path, monkeypatch, "w1", autosession=autosession
        ) as cluster:
            await self._change_and_resume(cluster, monkeypatch)

    async def _change_and_resume(self, cluster, monkeypatch):
        service, app, sessions = cluster.service, cluster.app, cluster.sessions
        engine = cluster.workers["w1"][1]
        http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://kt"
        )

        async def start(name):
            handle = await lifecycle.start_creature(
                service, config=AgentConfig(name=name), on_node="w1"
            )
            return engine.get_creature(handle.creatures[0]["creature_id"])

        async def say(text, *creatures):
            for creature in creatures:
                assert (await creature.run(text, timeout=5)).ok

        async def tell(creature, channel, *texts):
            """Say something in a channel of the creature's session."""
            room = engine._environments[creature.graph_id].shared_channels.get(channel)
            for text in texts:
                await room.send(ChannelMessage(sender=creature.name, content=text))

        async def saved_page(session_id, target):
            answer = await http.get(f"/sessions/{session_id}/history/{target}")
            assert answer.status_code == 200, answer.text
            return answer.json()["messages"]

        async def in_history(session_id):
            """How the list and the overview tell of a session that does not run."""
            rows = (await http.get("/sessions?refresh=true")).json()["sessions"]
            [row] = [one for one in rows if one["name"] == session_id]
            answer = (await http.get(f"/sessions/{session_id}/exchanges")).json()
            whole = (await http.get(f"/sessions/{session_id}/summary")).json()
            assert answer["turn_count"] == row["turn_count"], (answer, row)
            assert whole["totals"]["turns"] >= row["turn_count"]
            last = answer["exchanges"][-1]
            assert (last["user"], last["reply"]) == (
                row["last_user"],
                row["last_reply"],
            )
            return row["turn_count"], row["last_user"], row["last_reply"]

        def as_its_worker_has_it(creature):
            store = creature.agent.session_store
            messages = store.load_conversation(primary_agent(store.load_meta()))
            return tuple(latest_exchange(messages)[key] for key in EXCHANGE_KEYS)

        def channels(store):
            ends = store.channel_ends().items()
            return {name: store.channel_rows(name, 0, end) for name, end in ends}

        def told(store):
            names = store.event_namespaces()
            return {
                name: [(e["type"], e.get("content")) for e in store.get_events(name)]
                for name in names
            }

        async def mirrored(*graph_ids):
            """Wait until the controller holds each session as the worker does."""
            for graph_id in graph_ids:
                store = engine._session_stores[graph_id]

                def difference():
                    copy = service.mirror.store_for(graph_id)
                    ends = store.event_ends(), copy.event_ends()
                    if ends[0] != ends[1]:
                        return f"events: worker {ends[0]}, mirror {ends[1]}"
                    here, there = told(store), told(copy)
                    for name in here:
                        for at, pair in enumerate(zip(here[name], there[name])):
                            if pair[0] != pair[1]:
                                return f"event {at} of {name}: {pair}"
                    if channels(store) != channels(copy):
                        return f"channels: {channels(store)}, {channels(copy)}"
                    manifest = json.loads(json.dumps(store.meta[MANIFEST_KEY]))
                    if copy.meta.get(MANIFEST_KEY) != manifest:
                        return f"manifest: {manifest}, {copy.meta.get(MANIFEST_KEY)}"
                    return ""

                try:
                    await wait_until(lambda: not difference(), timeout=20)
                except AssertionError:
                    pytest.fail(f"mirror of {graph_id} differs, {difference()}")

        async def resume(asked, session_id=None):
            """Resume on the worker; return each member with its user turns."""
            session_id = session_id or asked
            answer = await http.post(
                f"/sessions/{asked}/resume", json={"on_node": "w1"}
            )
            assert answer.status_code == 200, answer.text
            assert answer.json()["session"]["session_id"] == session_id
            members = [c for c in engine.list_creatures() if c.graph_id == session_id]
            events = engine._session_stores[session_id].get_events
            return {c.name: (c, _users(events(record_key(c)))) for c in members}

        async def shown():
            """The sessions the controller lists, and who is in each when it is opened."""
            found = {}
            for row in await active_session_rows(service):
                one = await active_session_row(service, row["session_id"])
                assert row["name"] == one["name"] and row["node_id"] == "w1"
                assert row["creatures"] == len(one["creatures"])
                names = {creature["name"] for creature in one["creatures"]}
                found[one["session_id"]] = (one["name"], names)
            return found

        async def where(creature):
            """The session a creature is found in, by the creature alone, and its rooms."""
            one = await active_session_row(service, creature.creature_id)
            return one["session_id"], {channel["name"] for channel in one["channels"]}

        # A member that joins after the session began.
        alpha = await start("alpha")
        first = alpha.graph_id
        await service.add_creature(
            AgentConfig(name="bravo"), graph_id=first, on_node="w1"
        )
        [bravo] = [c for c in engine.list_creatures() if c.name == "bravo"]
        await engine.connect(alpha, bravo, channel="team")
        await say("one", alpha, bravo)
        await tell(alpha, "team", "hello team", "and more")
        await mirrored(first)
        assert await shown() == {first: ("alpha", {"alpha", "bravo"})}
        await lifecycle.stop_session(service, first)
        assert not engine.list_creatures()
        back = await resume(first)
        assert {name: turns for name, (_c, turns) in back.items()} == {
            "alpha": ["one"],
            "bravo": ["one"],
        }
        alpha, bravo = back["alpha"][0], back["bravo"][0]

        # A split: both sides keep the history and go on recording.
        await say("two", alpha)
        await lifecycle.rename_session(service, first, "Harbour")
        await engine.disconnect(alpha, bravo)
        assert alpha.graph_id != bravo.graph_id
        # Whoever looks first, by a creature or at the list, finds both sessions.
        assert await where(bravo) == (bravo.graph_id, set())
        assert await where(alpha) == (alpha.graph_id, set())
        own = {alpha.graph_id: "alpha", bravo.graph_id: "bravo"}
        assert await shown() == {
            sid: ("Harbour" if sid == first else f"Harbour · {name}", {name})
            for sid, name in own.items()
        }
        await say("three", alpha, bravo)
        await mirrored(alpha.graph_id, bravo.graph_id)
        for graph_id in (alpha.graph_id, bravo.graph_id):
            mine = service.mirror.store_for(graph_id)
            assert _users(mine.get_events("alpha"))[:2] == ["one", "two"]

        # A merge that brings more events than the outbound queue holds.
        charlie = await start("charlie")
        long = [{"type": "note", "content": f"note {n}"} for n in range(1500)]
        await charlie.agent.session_store.run(
            charlie.agent.session_store.append_events, "charlie", long
        )
        await say("four", charlie)
        await mirrored(charlie.graph_id)
        former = {charlie.graph_id, alpha.graph_id}
        await engine.connect(charlie, alpha, channel="more")
        assert charlie.graph_id == alpha.graph_id != bravo.graph_id
        await say("five", charlie, alpha)
        await tell(alpha, "more", "for charlie")
        await engine.rename_channel(alpha.graph_id, "more", "plans")
        await tell(alpha, "plans", "renamed")
        merged, apart = alpha.graph_id, bravo.graph_id
        await mirrored(merged, apart)
        [absorbed] = former - {merged}
        assert await where(charlie) == (merged, {"plans"})
        now = await shown()
        assert {sid: names for sid, (_name, names) in now.items()} == {
            merged: {"alpha", "charlie"},
            apart: {"bravo"},
        }
        # Its old address leads to where it went on.
        assert (await active_session_row(service, absorbed))["session_id"] == merged
        await wait_until(
            lambda: _saved_meta(sessions, absorbed).get(SUCCESSOR_KEY),
            timeout=5,
            what="the end of the absorbed session",
        )
        ended = _saved_meta(sessions, absorbed)
        assert ended["status"] == "completed" and not ended["conversation_open"]
        answer = await http.post(f"/sessions/{absorbed}/resume", json={})
        assert answer.status_code == 200, answer.text
        assert answer.json()["instance_id"] == merged
        assert answer.json()["already_running"] is True

        # The whole worker goes away; only the controller's files are left.
        ended = {one.graph_id: as_its_worker_has_it(one) for one in (alpha, bravo)}
        assert ended[apart][1:] == ("three", "ok")
        await unload_session_graph(engine, merged)
        await unload_session_graph(engine, apart)
        assert {sid: await in_history(sid) for sid in ended} == ended
        # What is written into a copy here does not make it empty in the list.
        await http.put(f"/sessions/{apart}/title", json={"title": "Harbour"})
        assert await in_history(apart) == ended[apart]
        heard = [one["content"] for one in await saved_page(merged, "ch:plans")]
        assert heard == ["for charlie", "renamed"]
        heard = [one["content"] for one in await saved_page(merged, "ch:team")]
        assert heard == ["hello team", "and more"]
        # The absorbed session leads to the one it is part of now.
        back = await resume(absorbed, merged)
        assert {name: turns for name, (_c, turns) in back.items()} == {
            "alpha": ["one", "two", "three", "five"],
            "charlie": ["four", "five"],
        }
        back = await resume(apart)
        assert {n: turns for n, (_c, turns) in back.items()} == {
            "bravo": ["one", "three"]
        }

        # A start that fails leaves nothing on either side, whoever asks for it.
        choose_approvals(ask=True)
        folder = sessions.parent / "team"
        folder.mkdir()
        recipe, member = folder / "team.yaml", folder / "config.yaml"
        recipe.write_text(
            "terrarium:\n  name: team\n  creatures:\n"
            "    - {name: one, system_prompt: x}\n"
            "    - {name: two, system_prompt: x}\n"
        )
        member.write_text("name: broken\nsystem_prompt: x\n")

        async def start_team(watched):
            await lifecycle.start_terrarium(
                service, config_path=str(recipe), on_node="w1", watched=watched
            )

        async def start_one(watched):
            await lifecycle.start_creature(
                service,
                config=AgentConfig(name="broken"),
                on_node="w1",
                watched=watched,
            )

        async def join(watched):
            config = CreatureConfig(
                name="broken",
                config_data={"name": "broken", "base_config": str(folder)},
                base_dir=folder,
            )
            await lifecycle.add_creature(service, apart, config, watched=watched)

        def left():
            files = set(sessions.parent.rglob("*.kohakutr"))
            return files, {one.creature_id for one in engine.list_creatures()}

        async def no_start(creature):
            raise RuntimeError("no start")

        [bravo] = [creature for creature, _turns in back.values()]
        kept = {}
        for attempt in (start_one, start_team, join):
            for watched in (False, True):
                before = left()
                with monkeypatch.context() as scoped:
                    scoped.setattr(Creature, "start", no_start)
                    with pytest.raises(Exception, match="no start"):
                        await attempt(watched)
                # What the worker sent before this has arrived with it.
                await say("still here", bravo)
                await mirrored(apart)
                if (after := left()) != before:
                    kept[attempt.__name__, watched] = [
                        now - was for now, was in zip(after, before)
                    ]
        assert not kept

        # An older worker is told each step; one that fails still leaves no creature.
        ask = cluster.host.request

        async def as_an_older_worker(**request):
            for new in ("defaults", "start_prepared"):
                request["body"].pop(new, None)
            return await ask(**request)

        _files, running = left()
        with monkeypatch.context() as scoped:
            scoped.setattr(Creature, "start", no_start)
            scoped.setattr(cluster.host, "request", as_an_older_worker)
            with pytest.raises(Exception, match="no start"):
                await start_one(True)
        assert left()[1] == running

        # The controller restarts while a worker continues one of its own files.
        async with Terrarium(session_dir=str(sessions)) as local:
            own = await local.add_creature(
                AgentConfig(name="own"), llm=ScriptedLLM(["ok"]), io="headless"
            )
            await say("at home", own)
            session_id = Path(own.agent.session_store.path).stem
        back = await resume(session_id)
        own = back["own"][0]
        await say("before", own)
        await mirrored(session_id)
        service.mirror.close()
        service.mirror = SessionMirrorWriter(cluster.host, sessions / "mirror")
        await say("after", own)
        await mirrored(session_id)
        [saved] = sessions.rglob(f"{session_id}.kohakutr")
        store = SessionStore.open_readonly(saved)
        assert _users(store.get_events("own")) == ["at home", "before", "after"]
        store.close(update_status=False)
        # It was at home, went on elsewhere and is at home again, where nobody said more.
        await lifecycle.stop_session(service, session_id)
        assert await in_history(session_id) == (3, "after", "ok")
        service.mirror.release(session_id)
        store = SessionStore(str(saved))
        take_from_worker(store.meta, store.event_ends())
        store.close(update_status=False)
        assert await in_history(session_id) == (3, "after", "ok")


async def _refuse_adoption(*_args, **_kwargs):
    raise RuntimeError("worker is out of space")


def _saved_meta(sessions: Path, sid: str) -> dict:
    [path] = sessions.rglob(f"{sid}.kohakutr")
    store = SessionStore.open_readonly(path)
    meta = dict(store.load_meta())
    store.close(update_status=False)
    meta.pop("last_active", None)
    # Counts the checkpoints, also those that changed nothing else.
    meta[MANIFEST_KEY] = {**(meta.get(MANIFEST_KEY) or {}), "revision": 0}
    # Being told the same once more is no change either.
    meta.pop(TOLD_KEY, None)
    return meta


# ─────────────────────────────────────────────────────────────────────
# studio.identity — 6 verbs (host-side adapter; clients pull via cache)
# ─────────────────────────────────────────────────────────────────────


class TestStudioIdentityAdapter:
    """Drive every verb in the ``studio.identity`` namespace — the
    host-side identity adapter responds to worker pulls."""

    async def test_identity_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):

        # Stage identity files on the host so the adapter has something
        # to return.
        host_cfg = tmp_path / "host-id-cfg"
        host_cfg.mkdir(parents=True, exist_ok=True)
        import yaml

        (host_cfg / "llm_profiles.yaml").write_text(
            yaml.safe_dump(
                {
                    "version": 3,
                    "presets": {
                        "openai": {
                            "test-preset": {
                                "model": "test-model",
                                "max_context": 4096,
                                "max_output": 256,
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        (host_cfg / "api_keys.yaml").write_text(
            yaml.safe_dump({"openai": "sk-test-key"}),
            encoding="utf-8",
        )
        monkeypatch.setenv("KT_CONFIG_DIR", str(host_cfg))

        host = await _start_host(port=3)
        # Wire the host-side identity adapter so worker requests resolve.
        StudioIdentityAdapter(host)
        try:
            # Client side just needs an IdentityCache to pull from the host.
            client = await _start_client("w-id", port=3)
            identity = IdentityCache(client)
            register_api_key_resolver(identity.sync_api_key)
            try:
                await _wait_joined(host, "w-id")

                # The host manages the identity records of the worker.
                StudioIdentityAdapter(client)

                async def call(verb, body):
                    return await host.request(
                        to_node="w-id",
                        namespace="studio.identity",
                        type=verb,
                        body=body,
                        timeout=5.0,
                    )

                # The worker resolves the host's key through the identity cache.
                assert await identity.get_api_key("openai") == "sk-test-key"

                # What draws there while nobody chose anything, and where it is asked.
                told = await identity.get_pictures("", "")
                assert told["selector"] == "openai/gpt-image-2.6-sunburst"
                assert told["backend"]["base_url"] == "https://api.openai.com/v1"
                named = "openai/gpt-image-2.5-flare"
                assert (await identity.get_pictures(named, ""))["selector"] == named

                profiles = (await call("list_profiles", {}))["profiles"]
                assert [(p["name"], p["provider"], p["model"]) for p in profiles] == [
                    ("test-preset", "openai", "test-model")
                ]
                assert (profiles[0]["max_context"], profiles[0]["max_output"]) == (
                    4096,
                    256,
                )

                resp = await call("get_profile", {"name": "no-such-preset"})
                assert resp["error"]["kind"] == "not_found"
                assert "no-such-preset" in resp["error"]["message"]

                assert await call("list_mcp_servers", {}) == {"servers": []}
                resp = await call("get_mcp_server", {"name": "nonexistent"})
                assert resp["error"]["kind"] == "not_found"
                assert "nonexistent" in resp["error"]["message"]

                resp = await call("get_codex_token", {})
                assert resp["error"]["kind"] == "not_found"
                assert "Codex tokens" in resp["error"]["message"]

                # What this version does not know is told as such, not as a failure.
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await call("bogus", {})
            finally:
                clear_api_key_resolver()
                await client.stop()
        finally:
            await host.stop()


# ─────────────────────────────────────────────────────────────────────
# studio.catalog — 3 verbs
# ─────────────────────────────────────────────────────────────────────


class TestStudioCatalogAdapter:
    """Drive every verb in the ``studio.catalog`` namespace —
    per-node package inventory."""

    async def test_catalog_namespace_full_sweep(
        self, tmp_path, monkeypatch, _reset_inproc, scripted_llm
    ):
        local_root = tmp_path / "worker-creatures"
        local_config = local_root / "worker-local"
        local_config.mkdir(parents=True)
        (local_config / "config.yaml").write_text(
            "name: worker-local\n", encoding="utf-8"
        )
        monkeypatch.setenv("KT_CREATURES_DIRS", str(local_root))
        invalidate_scan_caches()
        host = await _start_host(port=4)
        try:
            client = await _start_client("w-cat", port=4)
            StudioCatalogAdapter(client)
            try:
                await _wait_joined(host, "w-cat")

                catalog = await host.request(
                    to_node="w-cat",
                    namespace="studio.catalog",
                    type="creatures",
                    body={},
                    timeout=5.0,
                )
                assert {entry["name"]: entry["path"] for entry in catalog["creatures"]}[
                    "worker-local"
                ] == str(local_config)

                async def call(type_, body):
                    return await host.request(
                        to_node="w-cat",
                        namespace="studio.catalog",
                        type=type_,
                        body=body,
                        timeout=5.0,
                    )

                # No package is installed on the worker, and removing an
                # absent one reports that nothing was removed.
                assert await call("list", {}) == {"packages": []}
                assert await call("uninstall", {"name": "@nonexistent/pkg"}) == {
                    "removed": False,
                    "complete": True,
                    "notes": [],
                }

                # install names its missing argument.
                resp = await call("install", {"name": "@nonexistent/pkg"})
                assert resp["error"] == {
                    "kind": "invalid",
                    "message": "source is required",
                }

                # What this version does not know is told as such, not as a failure.
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await call("bogus", {})
            finally:
                await client.stop()
        finally:
            await host.stop()


# ─────────────────────────────────────────────────────────────────────
# studio.deploy — 1 verb (push_creature_bundle)
# ─────────────────────────────────────────────────────────────────────


class TestStudioDeployAdapter:
    """Drive the ``studio.deploy.push_creature_bundle`` verb — the
    path that makes path-form ``add_creature`` work on a worker.  The
    host walks a local creature directory, hashes each file, sends a
    bundle, the worker reconstructs it under ``recipe://<name>/``."""

    async def test_deploy_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm, monkeypatch
    ):
        worker_cfg = tmp_path / "w-deploy-cfg"
        worker_cfg.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("KT_CONFIG_DIR", str(worker_cfg))

        def bundle_entry(text: str) -> list[str]:
            blob = text.encode()
            return [hashlib.sha256(blob).hexdigest(), base64.b64encode(blob).decode()]

        async def push(host, name, files):
            return await host.request(
                to_node="w-deploy",
                namespace="studio.deploy",
                type="push_creature_bundle",
                body={"name": name, "files": files},
                timeout=10.0,
            )

        host = await _start_host(port=5)
        try:
            client = await _start_client("w-deploy", port=5)
            engine = Terrarium(session_dir=str(tmp_path / "w-deploy-sess"))
            files_adapter = TerrariumFilesAdapter(engine, client)
            StudioDeployAdapter(engine, client, files_adapter=files_adapter)
            try:
                await _wait_joined(host, "w-deploy")

                # A first push lands every file under the worker's recipe scope.
                resp = await push(
                    host,
                    "test-creature",
                    {
                        "config.yaml": bundle_entry("name: test\n"),
                        "prompts/system.md": bundle_entry("be brief\n"),
                    },
                )
                assert sorted(resp["deployed"]) == ["config.yaml", "prompts/system.md"]
                assert resp["conflicts"] == []
                target = Path(resp["target_path"])
                assert (target / "config.yaml").read_text() == "name: test\n"
                assert (target / "prompts" / "system.md").read_text() == "be brief\n"

                # Re-pushing identical bytes is a no-op, not a conflict.
                resp = await push(
                    host, "test-creature", {"config.yaml": bundle_entry("name: test\n")}
                )
                assert resp["deployed"] == [] and resp["conflicts"] == []

                # Different bytes at an existing path are reported and not written.
                resp = await push(
                    host,
                    "test-creature",
                    {"config.yaml": bundle_entry("name: other\n")},
                )
                assert resp["deployed"] == []
                assert resp["conflicts"] == ["config.yaml"]
                assert (target / "config.yaml").read_text() == "name: test\n"

                # A corrupted digest and an unsafe name are refused as invalid.
                resp = await push(
                    host,
                    "bad-hash",
                    {"config.yaml": ["0" * 64, base64.b64encode(b"x").decode()]},
                )
                assert resp["error"]["kind"] == "invalid"
                assert "mismatched hash" in resp["error"]["message"]
                resp = await push(host, "../escape", {})
                assert resp["error"]["kind"] == "invalid"
                assert not (worker_cfg.parent / "escape").exists()

                # What this version does not know is told as such, not as a failure.
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await host.request(
                        to_node="w-deploy", namespace="studio.deploy", type="bogus"
                    )
            finally:
                await client.stop()
                await engine.shutdown()
        finally:
            await host.stop()


# ─────────────────────────────────────────────────────────────────────
# terrarium.broadcast — 5 verbs
# ─────────────────────────────────────────────────────────────────────


class TestTerrariumBroadcastAdapter:
    """Drive every verb in ``terrarium.broadcast`` — the cross-node
    channel forwarder.  Subscribe registers a peer listener; inject
    pushes a message; proxy_* manages cross-engine indirection."""

    async def test_broadcast_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm
    ):
        async def call(host, type_, body):
            return await host.request(
                to_node="w-bcast",
                namespace="terrarium.broadcast",
                type=type_,
                body=body,
                timeout=5.0,
            )

        host = await _start_host(port=6)
        try:
            client = await _start_client("w-bcast", port=6)
            # An unrelated session on this worker has a channel of the same name.
            engine = await (
                TestTerrariumBuilder()
                .with_creature("stranger")
                .with_creature("a")
                .with_separate_graphs()
                .with_channel("chat")
                .build()
            )
            adapter = TerrariumBroadcastAdapter(engine, client)
            peer_client = await _start_client("w-peer", port=6)
            peer_engine = Terrarium(session_dir=str(tmp_path / "w-peer-sess"))
            peer_adapter = TerrariumBroadcastAdapter(peer_engine, peer_client)
            gid = engine.get_creature("a").graph_id
            await engine.add_channel(gid, "chat")
            channel = engine._environments[gid].shared_channels.get("chat")
            probe = channel.subscribe("probe")
            stranger = engine._environments[
                engine.get_creature("stranger").graph_id
            ].shared_channels.get("chat")
            try:
                await _wait_joined(host, "w-bcast")
                await _wait_joined(host, "w-peer")
                where = {"graph_id": gid, "channel": "chat"}

                # subscribe records the requesting node as a peer of the channel.
                assert await call(host, "subscribe", where) == {"subscribed": True}
                assert adapter.peers_for(gid, "chat") == {"_host"}

                # A message for a channel that nobody heard since the start is told
                # apart from one that nobody hears any more.
                message = {"sender": "remote-a", "content": "broadcast test"}
                resp = await call(host, "inject", {**where, "message": message})
                assert resp["error"]["kind"] == "not_running"
                assert channel.history == []

                # proxy_subscribe makes the worker subscribe itself to a peer,
                # which then records the worker (not the host) as its subscriber.
                proxied = {**where, "peer": "w-peer", "target_graph_id": gid}
                assert await call(host, "proxy_subscribe", proxied) == {
                    "subscribed": True
                }
                assert adapter._my_subs == {(gid, "chat"): {"w-peer"}}
                assert peer_adapter.peers_for(gid, "chat") == {"w-bcast"}

                # The peer's send is replayed through the subscribed channel only.
                await peer_adapter.forward_send(gid, "chat", message)
                received = await probe.receive(timeout=2.0)
                assert (received.sender, received.content) == (
                    "remote-a",
                    "broadcast test",
                )
                assert received._injected is True
                assert stranger.history == []

                assert await call(host, "proxy_unsubscribe", proxied) == {
                    "unsubscribed": True
                }
                assert adapter._my_subs == {}
                assert peer_adapter.peers_for(gid, "chat") == set()

                # unsubscribe drops the peer and the empty bucket.
                assert await call(host, "unsubscribe", where) == {"unsubscribed": True}
                assert adapter.peers_for(gid, "chat") == set()
                assert (gid, "chat") not in adapter._subs

                # An unknown verb is rejected by name.
                with pytest.raises(
                    ServiceNotAvailableError, match="is too old for this"
                ):
                    await call(host, "bogus", where)
            finally:
                await peer_client.stop()
                await client.stop()
                await peer_engine.shutdown()
                await engine.shutdown()
        finally:
            await host.stop()


# ─────────────────────────────────────────────────────────────────────
# terrarium.output_wire — 1 verb (inject)
# ─────────────────────────────────────────────────────────────────────


class TestTerrariumOutputWireAdapter:
    """Drive the ``terrarium.output_wire.inject`` verb — used when a
    creature on node A has a direct output wire to a creature on node
    B; A's output is forwarded over this verb."""

    async def test_output_wire_namespace_full_sweep(
        self, tmp_path, _reset_inproc, scripted_llm
    ):
        async def call(host, type_, body):
            return await host.request(
                to_node="w-ow",
                namespace="terrarium.output_wire",
                type=type_,
                body=body,
                timeout=5.0,
            )

        host = await _start_host(port=7)
        try:
            client = await _start_client("w-ow", port=7)
            engine = await TestTerrariumBuilder().with_creature("dst").build()
            TerrariumOutputWireAdapter(engine, client)
            dst = engine.get_creature("dst")
            relay = {
                "target_name": "dst",
                "event": {"type": "creature_output", "content": "forwarded output"},
                "source_creature_id": "src",
                "source_graph_id": "src-graph",
                "hop": 1,
                "peer": "_host",
            }
            try:
                await _wait_joined(host, "w-ow")

                # A claim of a different sender than the real peer is refused.
                resp = await call(host, "inject", {**relay, "peer": "somebody-else"})
                assert resp == {
                    "delivered": False,
                    "error": "invalid routing identity",
                }

                # A worker only accepts relayed events that name the exact target.
                resp = await call(host, "inject", relay)
                assert resp == {
                    "delivered": False,
                    "error": "missing exact target identity",
                }

                # A target id this worker does not host is not delivered.
                exact = {
                    **relay,
                    "target_creature_id": "ghost",
                    "target_graph_id": dst.graph_id,
                }
                resp = await call(host, "inject", exact)
                assert resp == {"delivered": False, "error": "target not found locally"}

                # A hosted creature in a different graph than claimed is not either.
                resp = await call(
                    host,
                    "inject",
                    {**exact, "target_creature_id": "dst", "target_graph_id": "other"},
                )
                assert resp == {"delivered": False, "error": "target graph mismatch"}

                # An unknown verb is a typed failure, not a silent drop.
                resp = await call(host, "bogus", relay)
                assert resp["delivered"] is False
                assert "unknown output-wire op: bogus" in resp["error"]
            finally:
                await client.stop()
                await engine.shutdown()
        finally:
            await host.stop()

    async def test_an_output_given_again_after_a_restart_is_taken_once(
        self, tmp_path, _reset_inproc, scripted_llm
    ):
        """src says something → its machine is killed before the turn is over → it hands
        its last words on again, without knowing who has them."""
        host = await _start_host(port=7)
        try:
            client = await _start_client("w-ow", port=7)
            engine = Terrarium(session_dir=str(tmp_path / "sessions"))
            TerrariumOutputWireAdapter(engine, client)
            dst = await engine.add_creature(
                AgentConfig(name="dst", agent_path=tmp_path)
            )
            await _wait_joined(host, "w-ow")

            async def say(text, turn, why, number):
                context = {"source": "src", "source_name": "Mika", "turn_index": turn}
                context |= {"with_content": True, "source_event_type": why}
                said = {"type": "creature_output", "content": text, "context": context}
                said["prompt_override"] = f"Mika says: {text}"
                body = {
                    "target_name": "dst",
                    "event": said,
                    "source_creature_id": "src",
                    "source_graph_id": "src-graph",
                    "target_creature_id": dst.creature_id,
                    "target_graph_id": dst.graph_id,
                    "hop": 1,
                    "peer": "_host",
                    "message_id": f"m{number}",
                }
                answer = await host.request(
                    to_node="w-ow",
                    namespace="terrarium.output_wire",
                    type="inject",
                    body=body,
                    timeout=5.0,
                )
                assert answer == {"delivered": True}

            def heard():
                store = engine._session_stores[dst.graph_id]
                events = store.get_events(record_key(dst))
                told = [one for one in events if one["type"] == INBOUND_EVENT]
                return [one["notice"]["source_turn_index"] for one in told]

            try:
                await say("done", 1, "user_input", 1)
                await say("done", 1, RESTARTED, 2)
                await wait_until(lambda: heard() == [1])
                await say("done", 1, RESTARTED, 3)
                # The same words of a later turn are new.
                await say("done", 2, RESTARTED, 4)
                await wait_until(lambda: 2 in heard())
                assert heard() == [1, 2]
            finally:
                await client.stop()
                await engine.shutdown()
        finally:
            await host.stop()
