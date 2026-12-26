"""Unit tests for :class:`TerrariumSessionAdapter`.

The adapter exposes worker-local session operations (``history``,
``stores``, ``resume``) over the ``terrarium.session`` APP
namespace.  Tests drive it with a fake engine carrying real
:class:`SessionStore` instances so the read ops verify actual event
data, not stubbed shapes.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.terrarium.engine.arrivals import Arrivals
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    save_manifest,
)
from kohakuterrarium.terrarium.recipe.identity import RecipeIdentityReservations


class _FakeNode:
    def __init__(self):
        self.handlers = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.handlers[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        return self.handlers.pop(ns, None) is not None


class _FakeEngine:
    """Engine double exposing only what the session adapter touches."""

    def __init__(self):
        self._session_stores: dict[str, SessionStore] = {}
        self._recipe_identities = RecipeIdentityReservations()
        self._creatures: dict[str, object] = {}
        self.creatures = self._creatures
        self._removed: list[str] = []
        self.arrivals = Arrivals()

    def list_graphs(self) -> list:
        return []

    def list_creatures(self):
        return list(self._creatures.values())

    async def remove_creature(self, creature_id):
        self._removed.append(creature_id)
        self.creatures.pop(creature_id, None)


def _msg(type_, body, sender="ctrl"):
    return AppMessage(
        namespace="terrarium.session",
        type=type_,
        body=body,
        sender_node=sender,
        request_id=None,
        in_reply_to=None,
    )


@pytest.fixture
def _engine():
    return _FakeEngine()


@pytest.fixture
def _adapter(_engine):
    node = _FakeNode()
    adapter = TerrariumSessionAdapter(_engine, node)
    yield adapter
    for store in _engine._session_stores.values():
        store.close()


def _store_with_events(tmp_path: Path, name: str, agent: str, n: int):
    store = SessionStore(str(tmp_path / f"{name}.kohakutr"))
    for i in range(n):
        store.append_event(agent, "text", {"chunk": f"msg-{i}"})
    return store


# ── construction ────────────────────────────────────────────────


async def test_unload_refuses_mismatched_session_without_removing_members(
    _adapter, _engine, tmp_path
):
    store = _store_with_events(tmp_path, "live", "worker", 1)
    _engine._session_stores["graph"] = store
    _engine._topology = SimpleNamespace(graphs={"graph": object()})
    result = await _adapter._dispatch(
        _msg(
            "unload",
            {
                "graph_id": "graph",
                "session_path": str(tmp_path / "wrong.kohakutr"),
            },
        )
    )
    assert result["error"]["kind"] == "invalid"
    assert _engine._session_stores["graph"] is store
    assert not _engine._removed


async def test_unload_retry_requires_matching_saved_graph(_adapter, _engine, tmp_path):
    path = tmp_path / "saved.kohakutr"
    store = SessionStore(path)
    save_manifest(
        store,
        GraphManifest(
            "saved-graph",
            (
                ManifestCreature(
                    "c1", "worker", {"name": "worker"}, None, str(tmp_path), False, None
                ),
            ),
            (),
            (),
            (),
        ),
    )
    store.close(update_status=False)
    _engine._topology = SimpleNamespace(graphs={})
    for graph_id, expected in [("other", "invalid"), ("saved-graph", None)]:
        result = await _adapter._dispatch(
            _msg(
                "unload",
                {
                    "graph_id": graph_id,
                    "session_path": str(path),
                },
            )
        )
        if expected:
            assert result["error"]["kind"] == expected
        else:
            assert result == {"ok": True, "removed": ["c1"], "ran": False}
    assert not _engine._removed


async def test_add_owner_names_who_started_a_live_session(_adapter, _engine, tmp_path):
    store = _store_with_events(tmp_path, "live", "worker", 1)
    _engine._session_stores["graph"] = store
    heard = []
    observe_session_stores(
        _engine,
        lambda *_: None,
        saved=lambda sid, saved: heard.append((sid, saved.load_meta()["owners"])),
    )

    async def add(**body):
        return await _adapter._dispatch(_msg("add_owner", body))

    assert await add(session_id="graph", owner="7") == {"ok": True, "owners": ["7"]}
    assert store.load_meta()["owners"] == ["7"]
    # The mirror is sent the metadata as after a checkpoint.
    assert heard == [("graph", ["7"])]
    assert (await add(session_id="graph"))["error"]["kind"] == "invalid"
    assert (await add(session_id="gone", owner="7"))["error"]["kind"] == "not_found"


# ── resume op ───────────────────────────────────────────────────


class TestResumeOp:
    def test_workspace_preflight_is_worker_local_and_runtime_free(
        self, _adapter, _engine, tmp_path
    ):
        missing = tmp_path / "missing"
        session_path = tmp_path / "preflight.kohakutr"
        store = SessionStore(session_path)
        save_manifest(
            store,
            GraphManifest(
                graph_id="graph",
                creatures=(
                    ManifestCreature(
                        creature_id="c1",
                        name="worker",
                        config_snapshot={"name": "worker"},
                        source_ref=None,
                        pwd=str(missing),
                        is_privileged=False,
                        parent_creature_id=None,
                    ),
                ),
                channels=(),
                listen=(),
                send=(),
                revision=3,
            ),
        )
        store.close(update_status=False)

        out = _adapter._op_workspace_preflight({"path": str(session_path)})

        assert out["ready"] is False
        assert out["revision"] == 3
        assert out["gaps"][0]["creature_ids"] == ["c1"]
        assert _engine._session_stores == {}

    @pytest.mark.parametrize("legacy_pwd", [None, ""])
    def test_workspace_preflight_reports_missing_legacy_pwd_as_gap(
        self, _adapter, legacy_pwd
    ):
        out = _adapter._op_workspace_preflight({"legacy_pwd": legacy_pwd})

        assert out == {
            "legacy": True,
            "ready": False,
            "members": [],
            "gaps": [
                {
                    "gap_id": "legacy",
                    "saved_pwd": "",
                    "status": "invalid",
                    "creature_ids": [],
                }
            ],
        }

    def test_a_folder_that_is_not_open_asks_for_another(self, _adapter, tmp_path):
        creature = {
            "creature_id": "c1",
            "name": "worker",
            "config_snapshot": {"name": "worker"},
            "source_ref": None,
            "pwd": str(tmp_path),
            "is_privileged": False,
            "parent_creature_id": None,
        }
        manifest = {
            "kind": "kohakuterrarium.live_graph",
            "version": 1,
            "graph_id": "graph",
            "revision": 1,
            "creatures": [creature],
            "channels": [],
            "listen": [],
            "send": [],
        }
        ask = _adapter._op_workspace_preflight
        assert ask({"manifest": manifest})["ready"] is True
        closed = {"manifest": manifest, "closed_members": ["c1"]}
        out = ask(closed)
        assert out["ready"] is False
        assert [gap["status"] for gap in out["gaps"]] == ["not_open"]
        (tmp_path / "other").mkdir()
        moved = {"workspace_overrides": {"c1": str(tmp_path / "other")}}
        assert ask({**closed, **moved})["ready"] is True

    async def test_the_end_of_a_session_that_runs_is_written_by_its_own_store(
        self, _adapter, _engine, tmp_path
    ):
        """A second store on the file could not write, or would overwrite the first."""
        path = tmp_path / "live.kohakutr"
        store = SessionStore(path, writer_lock=True)
        store.init_meta("sid", "agent", "x", str(tmp_path), ["a"])
        _engine._session_stores["sid"] = store
        body = {"session_path": str(path), "conversation_open": False}
        out = await _adapter._dispatch(
            _msg("set_lifecycle", {**body, "status": "completed"})
        )
        assert out["ok"] is True
        assert bool(store.meta["conversation_open"]) is False
        assert store.meta["status"] == "completed"


# ── resume ──────────────────────────────────────────────────────


class TestResume:

    async def test_a_file_sent_here_runs_here_until_it_is_taken_back(
        self, tmp_path, monkeypatch
    ):
        """Faults: it runs in a folder that is not here, a file sent into the folder of
        this machine is not found, or a resume that is taken back leaves something."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "worker"))
        saved, work = tmp_path / "worker" / "resume", tmp_path / "work"
        work.mkdir()
        async with Terrarium(session_dir=str(saved)) as engine:
            alice = await engine.add_creature(AgentConfig(name="alice"), pwd=str(work))
            await alice.run("hello")
            file = Path(alice.agent.session_store.path)
        sent = {"scope": "config://", "rel": f"resume/{file.name}"}
        work.rmdir()
        async with Terrarium() as engine:
            beside = await engine.add_creature(AgentConfig(name="beside"))
            adapter = TerrariumSessionAdapter(engine, _FakeNode())
            out = await adapter._dispatch(_msg("resume", sent))
            assert "error" in out
            assert engine.list_creatures() == [beside] and file.exists()

            other = tmp_path / "other"
            other.mkdir()
            body = {**sent, "resume_token": "t", "pwd_override": str(other)}
            out = await adapter._dispatch(_msg("resume", body))
            [here] = [one for one in engine.list_creatures() if one is not beside]
            assert out["session_id"] == here.graph_id
            assert Path(out["session_path"]) == file
            assert out["meta"]["agents"] == ["alice"]
            assert (out["pwd_exists"], here.build_pwd) == (True, str(other))
            assert out["creatures"] == [
                {
                    "creature_id": here.creature_id,
                    "name": "alice",
                    "running": True,
                    "is_privileged": True,
                }
            ]
            assert "hello" in str(here.agent.controller.conversation.to_messages())

            body = {"session_path": str(file), "resume_token": "t"}
            out = await adapter._dispatch(_msg("rollback_resume", body))
            assert out == {"ok": True, "removed": [here.creature_id]}
            assert engine.list_creatures() == [beside] and not file.exists()
