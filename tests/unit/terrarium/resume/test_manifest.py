import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.load import AgentConfig, build_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.session import Session
from kohakuterrarium.errors import (
    GraphManifestError,
    SessionLockedError,
    SessionNotResumableError,
)
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.resume import resume as resume_mod
from kohakuterrarium.terrarium.resume import manifest as manifest_resume_mod
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


@pytest.mark.parametrize("legacy_recipe", [False, True])
@pytest.mark.parametrize("io", ["none", "headless"])
async def test_restore_default_output_policy(
    tmp_path, capsys, monkeypatch, legacy_recipe, io
):
    monkeypatch.setattr(
        "kohakuterrarium.core.agent.history.compact.create_llm_from_profile_name",
        lambda *_args, **_kwargs: ScriptedLLM(["compacted"]),
    )
    for module in ("bootstrap.llm", "bootstrap.agent_init"):
        monkeypatch.setattr(
            f"kohakuterrarium.{module}.create_llm_provider",
            lambda *_args, **_kwargs: ScriptedLLM(["restored answer"]),
        )
    definition = {
        "name": "worker",
        "tools": [],
        "input": {"type": "none"},
        "output": {"type": "stdout"},
        "compact": {"enabled": False},
    }
    recipe = tmp_path / "recipe.json"
    recipe.write_text(
        json.dumps({"terrarium": {"name": "team", "creatures": [definition]}}),
        encoding="utf-8",
    )
    path = tmp_path / "saved.kohakutr"
    store = SessionStore(path)
    store.init_meta("saved", "terrarium", str(recipe), str(tmp_path), ["worker"])
    if not legacy_recipe:
        manifest = _manifest(str(tmp_path))
        manifest["creatures"][0].update(
            name="worker",
            config_snapshot=pack_agent_config(build_agent_config(definition, tmp_path)),
        )
        store.meta[MANIFEST_KEY] = manifest
    store.close(update_status=False)
    async with Terrarium() as engine:
        await engine.adopt_session(str(path), io=io)
        worker = engine.list_creatures()[0]
        result = await worker.run("hello", timeout=5)
        assert result.text == "restored answer"
    output = capsys.readouterr().out
    if io == "headless":
        assert output == ""
    else:
        assert "restored answer" in output


async def _async_noop(*_a, **_k):
    return None


@pytest.mark.parametrize("legacy_recipe", [False, True])
async def test_team_resume_reads_each_log_once(tmp_path, monkeypatch, legacy_recipe):
    definitions = [
        {
            "name": name,
            "tools": [],
            "input": {"type": "none"},
            "output": {"type": "stdout"},
            "compact": {"enabled": False},
        }
        for name in ("one", "two")
    ]
    recipe = tmp_path / "recipe.json"
    recipe.write_text(
        json.dumps({"terrarium": {"name": "team", "creatures": definitions}}),
        encoding="utf-8",
    )
    path = tmp_path / "saved.kohakutr"
    store = SessionStore(path)
    store.init_meta("saved", "terrarium", str(recipe), str(tmp_path), ["one", "two"])
    for name in ("one", "two"):
        store.append_event(
            name, "user_message", {"content": f"to {name}"}, turn_index=1, branch_id=1
        )
    if not legacy_recipe:
        manifest = _manifest(str(tmp_path))
        (template,) = manifest["creatures"]
        manifest["creatures"] = [
            {
                **copy.deepcopy(template),
                "creature_id": f"{item['name']}-id",
                "name": item["name"],
                "config_snapshot": pack_agent_config(
                    build_agent_config(item, tmp_path)
                ),
            }
            for item in definitions
        ]
        manifest.update(channels=[], listen=[], send=[])
        store.meta[MANIFEST_KEY] = manifest
    store.close(update_status=False)
    reads = []
    whole = SessionStore.get_events

    def counted(self, agent, since_event_id=None):
        reads.append(agent)
        return whole(self, agent, since_event_id)

    monkeypatch.setattr(SessionStore, "get_events", counted)
    async with await Terrarium.resume(
        path, llm=ScriptedLLM(["ok"]), missing_images="error"
    ) as engine:
        assert sorted(reads) == ["one", "two"]
        assert {
            creature.name: [
                message["content"]
                for message in creature.agent.controller.conversation.to_messages()
                if message["role"] == "user"
            ]
            for creature in engine.list_creatures()
        } == {"one": ["to one"], "two": ["to two"]}


def _manifest(pwd: str = "."):
    return {
        "kind": "kohakuterrarium.live_graph",
        "version": 1,
        "revision": 2,
        "graph_id": "graph_saved",
        "creatures": [
            {
                "creature_id": "alice_id",
                "name": "warm-ember",
                "config_snapshot": pack_agent_config(AgentConfig(name="alice-config")),
                "source_ref": "@pack/alice",
                "config_name": "alice-config",
                "config_ref": "@pack/alice",
                "pwd": pwd,
                "is_privileged": True,
                "parent_creature_id": None,
            }
        ],
        "channels": [{"name": "tasks", "description": "saved"}],
        "listen": [["alice_id", "tasks"]],
        "send": [["alice_id", "tasks"]],
    }


def _restore_creature(config, *, creature_id, name, graph, pwd, **kwargs):
    agent = _FakeAgent(name=name)
    agent.config = config
    agent.controller = SimpleNamespace(conversation=None)
    agent.session = Session(key=creature_id)
    agent._branch_id = "main"
    agent._parent_branch_path = []
    return Creature(
        creature_id=creature_id,
        name=name,
        agent=agent,
        config=config,
        graph_id=graph,
        config_snapshot=pack_agent_config(config),
        source_ref="@pack/alice",
        config_name=config.name,
        config_ref="@pack/alice",
        build_pwd=pwd,
    )


async def _engine_for_manifest_resume(monkeypatch):
    engine = await TestTerrariumBuilder().build()
    original_add = engine.add_creature

    async def add_creature(config, **kwargs):
        if isinstance(config, AgentConfig):
            creature = _restore_creature(config, **kwargs)
            return await original_add(
                creature,
                graph=kwargs["graph"],
                start=False,
                session=False,
                _identity_reserved=kwargs.get("_identity_reserved", False),
            )
        return await original_add(config, **kwargs)

    monkeypatch.setattr(engine, "add_creature", add_creature)
    monkeypatch.setattr(manifest_resume_mod, "inject_saved_state_async", _async_noop)
    return engine


def _write_manifest_store(path, manifest, *, pwd="legacy-original"):
    store = SessionStore(path)
    store.init_meta("saved", "agent", "", pwd, ["alice"])
    store.meta[MANIFEST_KEY] = copy.deepcopy(manifest)
    store.close(update_status=False)


async def _false_checkpoint(*args, **kwargs):
    return False


@pytest.mark.parametrize(
    "members,expected",
    [
        ([("repo", None, False), ("repo", "alice_id", False)], "repo"),
        ([("repo", None, False), ("worktree", "alice_id", False)], "repo"),
        ([("repo", None, True), ("worktree", None, False)], "repo"),
        ([("repo", None, False), ("worktree", None, False)], ""),
        ([("repo", None, True), ("worktree", None, True)], ""),
        ([("repo", None, True), ("repo/.worktrees/a", None, True)], "repo"),
        ([("repo/.worktrees/a", None, False), ("repo", None, False)], "repo"),
        ([("repo", None, True), ("repository", None, True)], ""),
    ],
)
def test_the_folder_a_session_belongs_to(members, expected):
    raw = _manifest()
    template = raw["creatures"][0]
    raw["creatures"] = [
        {
            **template,
            "creature_id": "alice_id" if index == 0 else f"worker_{index}",
            "name": f"member_{index}",
            "pwd": pwd,
            "parent_creature_id": parent,
            "is_privileged": privileged,
        }
        for index, (pwd, parent, privileged) in enumerate(members)
    ]
    manifest = manifest_resume_mod._manifest.parse_manifest(raw)
    assert manifest_resume_mod._folder_of_session(manifest, [], "") == expected


class TestManifestResume:
    async def test_manifest_path_bypasses_legacy_and_restores_exact_topology(
        self, monkeypatch, tmp_path
    ):
        path = Path(tmp_path / "saved.kohakutr")
        _write_manifest_store(path, _manifest(), pwd=".")
        monkeypatch.setattr(
            resume_mod,
            "detect_session_type",
            lambda _path: pytest.fail("legacy dispatch must not run"),
        )
        engine = await _engine_for_manifest_resume(monkeypatch)
        try:
            graph_id = await resume_mod.resume_into_engine(engine, path)
            assert graph_id == "graph_saved"
            graph = engine.get_graph(graph_id)
            assert graph.creature_ids == {"alice_id"}
            assert set(graph.channels) == {"tasks"}
            assert graph.listen_edges["alice_id"] == {"tasks"}
            assert graph.send_edges["alice_id"] == {"tasks"}
            creature = engine.get_creature("alice_id")
            assert creature.name == "warm-ember"
            assert creature.config_name == "alice-config"
            assert creature.config_ref == "@pack/alice"
        finally:
            await engine.shutdown()

    async def test_one_file_is_never_restored_twice_at_the_same_time(
        self, monkeypatch, tmp_path
    ):
        manifest_data = _manifest()
        manifest = resume_mod._manifest.parse_manifest(manifest_data)
        path = tmp_path / "run.kohakutr"
        _write_manifest_store(path, manifest_data, pwd=".")
        plan = resume_mod._workspace.plan_workspace_resume(manifest)
        engine = await TestTerrariumBuilder().build()
        first_started = asyncio.Event()
        release_first = asyncio.Event()
        calls = 0

        async def blocked_restore(*args, **kwargs):
            nonlocal calls
            calls += 1
            first_started.set()
            await release_first.wait()
            kwargs["store"].close(update_status=False)
            return "graph_saved"

        monkeypatch.setattr(
            manifest_resume_mod, "_resume_reserved_manifest", blocked_restore
        )
        first = asyncio.create_task(
            manifest_resume_mod.resume_manifest_into_engine(
                engine,
                path,
                plan,
            )
        )
        await first_started.wait()
        assert engine._recipe_identities._reserved == {"alice_id"}
        with pytest.raises(SessionLockedError, match="open in this process"):
            await manifest_resume_mod.resume_manifest_into_engine(
                engine,
                path,
                plan,
            )
        release_first.set()
        assert await first == "graph_saved"
        assert calls == 1
        await engine.shutdown()

    async def test_checkpoint_failure_restores_original_workspace_metadata(
        self, monkeypatch, tmp_path
    ):
        old_pwd = tmp_path / "old"
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        path = tmp_path / "checkpoint.kohakutr"
        original = _manifest(str(old_pwd))
        _write_manifest_store(path, original)
        engine = await _engine_for_manifest_resume(monkeypatch)
        monkeypatch.setattr(
            manifest_resume_mod._checkpoint, "checkpoint", _false_checkpoint
        )

        with pytest.raises(SessionNotResumableError, match="checkpoint"):
            await resume_mod.resume_into_engine(
                engine,
                path,
                workspace_overrides={"alice_id": str(replacement)},
            )

        verify = SessionStore.open_readonly(path)
        try:
            assert verify.meta[MANIFEST_KEY] == original
            assert verify.meta["pwd"] == "legacy-original"
            assert "workspace_resume_state" not in verify.meta
        finally:
            verify.close(update_status=False)
        assert "graph_saved" not in engine._topology.graphs

    async def test_rollback_failure_marks_partial_dirty(self, monkeypatch, tmp_path):
        old_pwd = tmp_path / "old"
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        path = tmp_path / "dirty.kohakutr"
        original = _manifest(str(old_pwd))
        _write_manifest_store(path, original)
        engine = await _engine_for_manifest_resume(monkeypatch)

        def fail_rollback(target, manifest):
            raise OSError("rollback failed")

        monkeypatch.setattr(
            manifest_resume_mod._manifest, "save_manifest", fail_rollback
        )
        monkeypatch.setattr(
            manifest_resume_mod._checkpoint, "checkpoint", _false_checkpoint
        )

        with pytest.raises(SessionNotResumableError, match="checkpoint"):
            await resume_mod.resume_into_engine(
                engine,
                path,
                workspace_overrides={"alice_id": str(replacement)},
            )

        verify = SessionStore.open_readonly(path)
        try:
            state = verify.meta["workspace_resume_state"]
            assert state["status"] == "partial_dirty"
            assert "rollback failed" in state["rollback_error"]
        finally:
            verify.close(update_status=False)

    async def test_status_failure_restores_all_checkpoint_metadata(
        self, monkeypatch, tmp_path
    ):
        old_pwd = tmp_path / "old"
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        path = tmp_path / "status-failure.kohakutr"
        original = _manifest(str(old_pwd))
        _write_manifest_store(path, original)
        seed = SessionStore(path)
        seed.meta["runtime_topology"] = {"channels": [{"name": "old"}]}
        seed.meta["status"] = "completed"
        seed.meta["last_active"] = "before-resume"
        seed.close(update_status=False)
        engine = await _engine_for_manifest_resume(monkeypatch)

        def fail_status(store, status):
            store.meta["status"] = status
            store.meta["last_active"] = "partially-updated"
            raise OSError("status write failed")

        monkeypatch.setattr(SessionStore, "update_status", fail_status)

        with pytest.raises(OSError, match="status write failed"):
            await resume_mod.resume_into_engine(
                engine,
                path,
                workspace_overrides={"alice_id": str(replacement)},
            )

        verify = SessionStore.open_readonly(path)
        try:
            assert verify.meta[MANIFEST_KEY] == original
            assert verify.meta["pwd"] == "legacy-original"
            assert verify.meta["runtime_topology"] == {"channels": [{"name": "old"}]}
            assert verify.meta["status"] == "completed"
            assert verify.meta["last_active"] == "before-resume"
        finally:
            verify.close(update_status=False)
        assert "graph_saved" not in engine._topology.graphs

    async def test_start_failure_does_not_pollute_authoritative_store(
        self, monkeypatch, tmp_path
    ):
        path = tmp_path / "start-failure.kohakutr"
        original = _manifest(str(tmp_path))
        _write_manifest_store(path, original)
        seed = SessionStore(path)
        seed.append_event("alice", "seed", {"content": "original"})
        seed.close(update_status=False)
        engine = await _engine_for_manifest_resume(monkeypatch)

        async def fail_start(self, *, requested=True):
            if self.agent.session_store is not None:
                self.agent.session_store.append_event(
                    self.name, "startup", {"content": "pollution"}
                )
            raise RuntimeError("start failed")

        monkeypatch.setattr(Creature, "start", fail_start)

        with pytest.raises(RuntimeError, match="start failed"):
            await resume_mod.resume_into_engine(engine, path)

        verify = SessionStore.open_readonly(path)
        try:
            assert [event["type"] for event in verify.get_events("alice")] == ["seed"]
            assert verify.meta[MANIFEST_KEY] == original
            assert verify.meta["pwd"] == "legacy-original"
        finally:
            verify.close(update_status=False)
        assert "graph_saved" not in engine._topology.graphs

    async def test_attach_failure_removes_partially_attached_store(
        self, monkeypatch, tmp_path
    ):
        path = tmp_path / "attach-failure.kohakutr"
        original = _manifest(str(tmp_path))
        _write_manifest_store(path, original)
        engine = await _engine_for_manifest_resume(monkeypatch)

        async def fail_after_attach(graph_id, store):
            engine._session_stores[graph_id] = store
            raise RuntimeError("drive bind failed")

        monkeypatch.setattr(engine, "attach_session", fail_after_attach)

        with pytest.raises(RuntimeError, match="drive bind failed"):
            await resume_mod.resume_into_engine(engine, path)

        assert "graph_saved" not in engine._session_stores
        assert "graph_saved" not in engine._owned_sessions
        assert "graph_saved" not in engine._topology.graphs
        verify = SessionStore.open_readonly(path)
        try:
            assert verify.meta[MANIFEST_KEY] == original
            assert verify.meta["pwd"] == "legacy-original"
        finally:
            verify.close(update_status=False)

    async def test_manifest_requires_stable_build_provenance(self, tmp_path):
        raw = _manifest()
        raw["creatures"][0]["source_ref"] = None
        raw["creatures"][0]["config_snapshot"] = None
        path = Path(tmp_path / "bad.kohakutr")
        _write_manifest_store(path, raw, pwd=".")
        engine = await TestTerrariumBuilder().build()
        with pytest.raises(GraphManifestError):
            await resume_mod.resume_into_engine(engine, path)


_STATE_PLUGIN = """
from kohakuterrarium.modules.plugin.base import BasePlugin

class Remembering(BasePlugin):
    name = "remembering"

    async def on_load(self, context):
        self.loaded = []
        self.loaded.append((context.agent_name, context.get_state("count")))
        context.set_state("count", (context.get_state("count") or 0) + 1)
        self.loaded.append((context.agent_name, context.get_state("count")))
"""


class TestTurnsWhileTheGraphIsStarting:
    """Creatures of one graph start one after another before the store attaches."""

    @pytest.fixture
    def saved(self, tmp_path, monkeypatch):
        """A two-creature session whose first member has a startup trigger."""
        for module in ("bootstrap.llm", "bootstrap.agent_init"):
            monkeypatch.setattr(
                f"kohakuterrarium.{module}.create_llm_provider",
                lambda *_args, **_kwargs: ScriptedLLM(["one", "two", "three"]),
            )
        (tmp_path / "remembering.py").write_text(_STATE_PLUGIN, encoding="utf-8")
        manifest = _manifest(str(tmp_path))
        template = manifest["creatures"][0]
        manifest["channels"], manifest["listen"], manifest["send"] = [], [], []
        manifest["creatures"] = []
        for name in ("early", "late"):
            definition = {
                "name": name,
                "tools": [],
                "input": {"type": "none"},
                "output": {"type": "none"},
                "compact": {"enabled": False},
                "plugins": [
                    {
                        "name": "remembering",
                        "type": "custom",
                        "module": str(tmp_path / "remembering.py"),
                        "class": "Remembering",
                    }
                ],
            }
            if name == "early":
                definition["startup_trigger"] = {"prompt": "wake up"}
            config = build_agent_config(definition, tmp_path)
            manifest["creatures"].append(
                {
                    **template,
                    "creature_id": f"{name}_id",
                    "name": name,
                    "config_name": name,
                    "config_snapshot": pack_agent_config(config),
                }
            )
        path = tmp_path / "saved.kohakutr"
        store = SessionStore(path)
        store.init_meta("saved", "terrarium", "", str(tmp_path), ["early", "late"])
        store.meta[MANIFEST_KEY] = manifest
        for name in ("early", "late"):
            context = PluginContext(
                agent_name=name,
                _host_agent=SimpleNamespace(session_store=store),
                _plugin_name="remembering",
            )
            context.set_state("count", 7)
        store.close(update_status=False)
        return path

    @staticmethod
    def _hold_late_start(monkeypatch, *, fail=False):
        """Pause the second member's start; returns (reached, release)."""
        reached, release = asyncio.Event(), asyncio.Event()
        start = Creature.start

        async def slow_start(self, **kwargs):
            if self.name == "late":
                reached.set()
                await release.wait()
                if fail:
                    raise RuntimeError("start failed")
            await start(self, **kwargs)

        monkeypatch.setattr(Creature, "start", slow_start)
        return reached, release

    @staticmethod
    def _count(store, name):
        return PluginContext(
            agent_name=name,
            _host_agent=SimpleNamespace(session_store=store),
            _plugin_name="remembering",
        ).get_state("count")

    async def test_a_turn_asked_for_during_the_start_is_recorded(
        self, saved, monkeypatch
    ):
        reached, release = self._hold_late_start(monkeypatch)
        async with Terrarium() as engine:
            resuming = asyncio.create_task(engine.adopt_session(str(saved)))
            await asyncio.wait_for(reached.wait(), 10)
            early = engine.get_creature("early_id")
            asked = asyncio.create_task(early.run("hello", timeout=10))
            await asyncio.sleep(0.2)
            assert not asked.done()
            release.set()
            await asyncio.wait_for(resuming, 10)
            assert (await asked).status == "ok"
            await asyncio.wait_for(early.wait_restoration_ready(), 10)

            events = early.agent.session_store.get_events("early")
            assert [e["content"] for e in events if e["type"] == "user_message"] == [
                "hello"
            ]
            starts = [e for e in events if e["type"] == "processing_start"]
            ends = [e for e in events if e["type"] == "processing_end"]
            # The startup turn and the one asked for.
            assert len(starts) == len(ends) == 2

    async def test_what_a_user_says_during_the_start_is_kept(self, saved, monkeypatch):
        """Said to a member that has not started, from a page that is gone since."""
        reached, release = self._hold_late_start(monkeypatch)
        async with Terrarium() as engine:
            service = LocalTerrariumService(engine)
            resuming = asyncio.create_task(engine.adopt_session(str(saved)))
            await asyncio.wait_for(reached.wait(), 10)
            said = asyncio.create_task(
                service.node_call(
                    "attach.input",
                    {
                        "session_id": "saved",
                        "creature_id": "late_id",
                        "called": "late",
                        "authority": {},
                        "frame": {"type": "input", "content": "hello"},
                    },
                )
            )
            await asyncio.wait({said}, timeout=0.2)
            release.set()
            await asyncio.wait_for(resuming, 10)
            await asyncio.wait_for(said, 10)
            store = engine.get_creature("late_id").agent.session_store
            await wait_until(
                lambda: "processing_end"
                in [e["type"] for e in store.get_events("late")],
                timeout=10,
                what="the answer",
            )
            events = store.get_events("late")
            users = [e["content"] for e in events if e["type"] == "user_message"]
            assert users == ["hello"]

    @pytest.mark.parametrize("fail", [False, True])
    async def test_saved_history_is_readable_during_the_start(
        self, saved, monkeypatch, fail
    ):
        store = SessionStore(saved)
        for name in ("early", "late"):
            for kind, text in (("user_message", "hi"), ("text_chunk", f"I am {name}")):
                store.append_event(
                    name, kind, {"content": text}, turn_index=1, branch_id=1
                )
        store.close(update_status=False)
        reached, release = self._hold_late_start(monkeypatch, fail=fail)
        async with Terrarium() as engine:
            service = LocalTerrariumService(engine)

            async def shown(name):
                cid = f"{name}_id"
                page = await service.chat_history_page(cid, stream="events", limit=50)
                whole = await service.chat_history(cid)
                branches = await service.chat_branches(cid)
                texts = [
                    [e["content"] for e in events if e["type"] == "text_chunk"]
                    for events in (page["events"], whole["events"])
                ]
                chunk = next(e for e in whole["events"] if e["type"] == "text_chunk")
                one = await service.chat_event(cid, chunk["event_id"])
                return *texts, len(branches), one["event"]["content"]

            expected = {
                name: ([f"I am {name}"], [f"I am {name}"], 1, f"I am {name}")
                for name in ("early", "late")
            }
            resuming = asyncio.create_task(engine.adopt_session(str(saved)))
            await asyncio.wait_for(reached.wait(), 10)
            assert {name: await shown(name) for name in expected} == expected
            release.set()
            if fail:
                with pytest.raises(RuntimeError, match="start failed"):
                    await asyncio.wait_for(resuming, 10)
            else:
                await asyncio.wait_for(resuming, 10)
                assert (await shown("late")) == expected["late"]
            assert engine._restoring_stores == {}

    async def test_plugins_read_and_change_saved_state_while_loading(
        self, saved, monkeypatch
    ):
        async with Terrarium() as engine:
            # The file is made by hand, so KT does not know its plugin as its own.
            resuming = engine.adopt_session(str(saved), use_all_parts=True)
            await asyncio.wait_for(resuming, 10)
            agent = engine.get_creature("early_id").agent
            plugin = agent.plugins.get_plugin("remembering")
            assert plugin.loaded == [("early", 7), ("early", 8)]
            assert self._count(agent.session_store, "early") == 8
            assert self._count(agent.session_store, "late") == 8

    async def test_a_failed_start_writes_neither_turns_nor_plugin_state(
        self, saved, monkeypatch
    ):
        reached, release = self._hold_late_start(monkeypatch, fail=True)
        async with Terrarium() as engine:
            resuming = asyncio.create_task(engine.adopt_session(str(saved)))
            await asyncio.wait_for(reached.wait(), 10)
            early = engine.get_creature("early_id")
            asked = asyncio.create_task(early.run("hello", raise_on_error=False))
            await asyncio.sleep(0.05)
            release.set()
            with pytest.raises(RuntimeError, match="start failed"):
                await asyncio.wait_for(resuming, 10)
            assert (await asyncio.wait_for(asked, 10)).status == "rejected"
        verify = SessionStore.open_readonly(saved)
        try:
            assert verify.get_events("early") == []
            assert self._count(verify, "early") == 7
        finally:
            verify.close(update_status=False)
