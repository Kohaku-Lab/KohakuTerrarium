"""Runtime-topology persistence: does ``service.add_channel`` /
``service.connect`` *after* the initial recipe survive a resume?

Reproduces the user-asked question: "if I manually connect two
creatures at runtime, does the connection persist?"

Pre-fix expectation: NO. The recipe-described topology comes back,
but every runtime mutation is lost — they never reach the session
store.

After the fix lands: the runtime-added channel + wiring should
survive resume.
"""

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.core.agent import model as _agent_model
from kohakuterrarium.core.channel import short_id
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.graph import checkpoint as graph_checkpoint
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.core.agent.history import compact as _agent_compact
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.profiles.backends import save_yaml_store
from kohakuterrarium.llm.profiles.resolve import resolve_controller_llm
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.history.paging import page_channel_store
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.terrarium.drive.config import (
    DriveRetryConfig,
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import (
    CreateDriveRequest,
    DrivePatch,
    DriveQuery,
)
from kohakuterrarium.terrarium.drive.store.migration import drive_sidecar_family
from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.spawn.budget import spawn_limit
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool

pytestmark = pytest.mark.timeout(60)

SERVICE = ActorRef("service", "ops")


def _drive_kwargs() -> dict:
    return dict(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )


async def _wait_for(predicate, *, timeout: float = 30.0):
    """Poll ``predicate`` (async) until truthy or timeout — returns the value."""
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        value = await predicate()
        if value:
            return value
        await asyncio.sleep(0.05)
    return await predicate()


@pytest.fixture
def patched_llm(monkeypatch):
    def _fake_create(config, llm=None):
        return ScriptedLLM(["ack"])

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)


@pytest.fixture
def patched_llm_drive(monkeypatch):
    # The first turn does not end by itself; the ones after it answer at once.
    def _fake_create(config, llm=None):
        held = ScriptEntry("on it", delay_per_chunk=3600, chunk_size=1)
        return ScriptedLLM([held, *["ack"] * 50])

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)


@pytest.fixture
def patched_llm_resume(monkeypatch):
    # Resume rebuilds the agent by profile name, so the profile-resolution
    # factories must be seamed too (not just create_llm_provider) — otherwise
    # a resumed creature's LLM build escapes to a real provider. Mirrors the
    # e2e ``install_scripted_llm`` five-site patch.
    def _fake_create(config, llm=None):
        return ScriptedLLM(["ack"] * 50)

    def _fake_from_profile(name):
        return ScriptedLLM(["ack"] * 50)

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    monkeypatch.setattr(
        _bootstrap_llm, "create_llm_from_profile_name", _fake_from_profile
    )
    monkeypatch.setattr(
        _agent_model, "create_llm_from_profile_name", _fake_from_profile
    )
    monkeypatch.setattr(
        _agent_compact, "create_llm_from_profile_name", _fake_from_profile
    )


async def _delivery_in(manager, drive_id, state):
    for delivery in await manager.list_deliveries(drive_id):
        if delivery.state == state:
            return delivery
    return None


def _write_creature_dir(root: Path, name: str) -> Path:
    cdir = root / f"creature_{name}"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "name": name,
                "system_prompt": f"You are {name}.",
                "llm_profile": "codex/gpt-6-astra",
                "input": {"type": "none"},
                "output": {"type": "stdout"},
                "tool_format": "bracket",
                "include_tools_in_prompt": False,
                "include_hints_in_prompt": False,
            }
        ),
        encoding="utf-8",
    )
    return cdir


def _write_recipe(root: Path) -> Path:
    """Write a recipe with 2 creatures and NO channels in the recipe —
    the test adds the channel at runtime via ``service.add_channel``."""
    _write_creature_dir(root, "alice")
    _write_creature_dir(root, "bob")
    rdir = root / "duo"
    rdir.mkdir(parents=True, exist_ok=True)
    rpath = rdir / "terrarium.yaml"
    rpath.write_text(
        yaml.safe_dump(
            {
                "name": "duo",
                "creatures": [
                    {"name": "alice", "base_config": str(root / "creature_alice")},
                    {
                        "name": "bob",
                        "base_config": str(root / "creature_bob"),
                        "output_log": True,
                        "output_log_size": 1,
                    },
                ],
                "channels": {},
                "max_creatures": 9,
            }
        ),
        encoding="utf-8",
    )
    return rpath


def _saved_model_selectors(path: Path) -> dict[str, str]:
    manifest = read_session_meta(path)[MANIFEST_KEY]
    return {
        item["creature_id"]: item["config_snapshot"]["llm_profile"]
        for item in manifest["creatures"]
    }


class TestRuntimeTopologyResume:
    """One workflow: apply recipe → runtime add_channel + connect →
    close → cold-reopen + adopt_session → verify channel + wiring."""

    @pytest.mark.parametrize("resume_entrypoint", ["adopt_session", "resume"])
    async def test_runtime_added_channel_and_wiring_survive_resume(
        self, patched_llm, tmp_path, monkeypatch, resume_entrypoint
    ):
        def profiled_llm(config, llm=None):
            provider = ScriptedLLM(["ack"])
            profile = resolve_controller_llm(
                _bootstrap_llm._extract_controller_data(config), llm
            )
            if profile:
                provider._profile_max_context = profile.max_context
                provider.reasoning_effort = profile.reasoning_effort
            return provider

        monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", profiled_llm)
        monkeypatch.setattr(_agent_init, "create_llm_provider", profiled_llm)
        for name in ("mute-first", "mute-later"):
            skill = Path.home() / ".claude/skills" / name / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                f"---\nname: {name}\ndescription: {name}\n---\nbody", encoding="utf-8"
            )

        def muted(engine, creature):
            """Skills ``creature`` has off; its prompt must list all the others."""
            agent = engine.get_creature(creature).agent
            off = {skill.name for skill in agent.skills.all() if not skill.enabled}
            agent.refresh_system_prompt()
            listed = {
                name
                for name in agent.skills.names()
                if f"- `{name}`" in agent.get_system_prompt()
            }
            assert listed == set(agent.skills.names()) - off
            return off

        recipe_path = _write_recipe(tmp_path)
        recipe = load_terrarium_config(str(recipe_path))
        sess_dir = tmp_path / "sessions"
        sess_dir.mkdir()

        # --- phase 1: apply recipe, runtime-mutate, save, shutdown -------
        engine1 = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
        graph = await engine1.apply_recipe(recipe, pwd=str(tmp_path))
        gid = graph.graph_id

        store_path = sess_dir / f"{gid}.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta(
            session_id=gid,
            config_type="terrarium",
            config_path=str(recipe_path),
            pwd=str(tmp_path),
            agents=["alice", "bob"],
            terrarium_name="duo",
            terrarium_channels=[],
            terrarium_creatures=[
                {"name": "alice", "listen": [], "send": []},
                {"name": "bob", "listen": [], "send": []},
            ],
        )
        await engine1.attach_session(gid, store)

        service = LocalTerrariumService(engine1)

        selector = "codex/gpt-6-astra@context=400k,reasoning=low,speed=normal"
        parent = await engine1.add_creature(
            AgentConfig(name="selector-root"),
            graph=gid,
            llm=selector,
            pwd=str(tmp_path),
            is_privileged=True,
            io="headless",
        )
        await engine1.enroll_members(gid)
        child_path = tmp_path / "inheriting.yaml"
        child_path.write_text(
            "name: inheriting\ninput: {type: none}\noutput: {type: none}\n",
            encoding="utf-8",
        )
        worker_pwd = tmp_path / ".worktrees" / "worker"
        worker_pwd.mkdir(parents=True)

        def ctx_of(creature):
            return ToolContext(
                agent_name=creature.name,
                session=creature.agent.session,
                working_dir=str(tmp_path),
                environment=engine1.environment(gid),
                creature_id=creature.creature_id,
            )

        result = await GroupAddNodeTool()._execute(
            {
                "config_path": str(child_path),
                "name": "inherited-worker",
                "pwd": str(worker_pwd),
                "spawn_limit": 1,
            },
            context=ctx_of(parent),
        )
        assert result.error is None, result.error
        child_id = json.loads(result.output)["creature_id"]
        child = engine1.get_creature(child_id)
        assert child.agent.llm_identifier() == selector
        assert child.agent.llm.reasoning_effort == "low"
        assert child.agent.compact_manager.config.max_tokens == 400000
        assert not child.is_privileged
        assert store.state.get("inherited-worker:model_selection") is None

        # The child makes a closed channel; its limit is raised, its line's rule changed.
        made = await GroupChannelTool()._execute(
            {"action": "create", "channel": "team-room", "closed": True},
            context=ctx_of(child),
        )
        assert made.error is None, made.error
        # A changed one is told of at once, and saved.
        told = engine1.subscribe()
        hears = asyncio.create_task(anext(told))
        await asyncio.sleep(0)
        words = "Where the team of the child meets."
        before = store.load_meta()[MANIFEST_KEY]["revision"]
        await engine1.update_channel(gid, "team-room", description=words)
        assert (await asyncio.wait_for(hears, 30)).channel == "team-room"
        await told.aclose()
        manifest = store.load_meta()[MANIFEST_KEY]
        saved = {one["name"]: one for one in manifest["channels"]}
        assert saved["team-room"]["description"] == words
        assert manifest["revision"] > before, "a resume sees a change by its number"
        await engine1.set_spawn_budget(child_id, limit=33)
        await engine1.set_spawn_budget(parent.creature_id, ratio=0.25)

        def assert_ownership(engine, graph_id):
            graph = engine.get_graph(graph_id)
            assert graph.max_creatures == 9
            room = graph.channels["team-room"]
            assert (room.creator, room.closed) == (child_id, True)
            saved = engine.get_creature(child_id)
            assert saved.parent_creature_id == parent.creature_id
            status = saved.get_status()
            assert status["spawn"] == {
                "generation": 1,
                "limit": 33,
                "child_limit": 4,
                "first": 16,
                "ratio": 0.25,
            }
            assert spawn_limit(engine.get_creature("alice")) == 16

        assert_ownership(engine1, gid)

        def looks_in(engine):
            return {one.creature_id: one.look for one in engine.list_creatures()}

        # Each member has a picture of its own.
        looks = looks_in(engine1)
        assert all(looks.values()) and len(set(looks.values())) == len(looks)

        # Runtime mutation — the thing the user is asking about.
        await service.add_channel(gid, "manual_chat", "user-added at runtime")
        await service.connect("alice", "bob", channel="manual_chat")

        asked = await service.send_channel_message(gid, "manual_chat", "before rename")
        await service.rename_channel(gid, "manual_chat", "renamed_chat")
        renamed_page = await store.run(
            page_channel_store, store, "renamed_chat", session_id=gid
        )
        assert [row["content"] for row in renamed_page["items"]] == ["before rename"]
        await service.send_channel_message(gid, "renamed_chat", "after rename")
        assert [
            row["content"] for row in await service.channel_history(gid, "renamed_chat")
        ] == ["before rename", "after rename"]
        # Bob reads the id of a message and answers it; the quote goes along.
        await service.wire_creature(gid, "bob", "renamed_chat", "send")
        answered = await SendChannelTool()._execute(
            {
                "channel": "renamed_chat",
                "message": "it is",
                "reply_to": short_id(asked.message_id),
            },
            context=ctx_of(engine1.get_creature("bob")),
        )
        assert answered.error is None, answered.error
        last = (await service.channel_history(gid, "renamed_chat"))[-1]
        quote = {"sender": "human", "sender_id": None, "text": "before rename"}
        assert (last["reply_to"], last["quote"]) == (asked.message_id, quote)

        # That line is taken off again: bob only listens, also after the resume.
        await service.wire_creature(gid, "bob", "renamed_chat", "send", enabled=False)

        # Pre-shutdown sanity: live engine has the wiring.
        info_alice = await service.get_creature_info("alice")
        info_bob = await service.get_creature_info("bob")
        assert "renamed_chat" in info_alice.send_channels
        assert "renamed_chat" in info_bob.listen_channels

        # A skill switched off in one creature, persisted in the session state
        # snapshot that resume reads.
        toggled = await service.execute_command("alice", "skill", "disable mute-first")
        assert not toggled.get("error"), toggled
        alice_agent = engine1.get_creature("alice").agent
        await store.run(
            store.save_state,
            "alice",
            scratchpad=alice_agent.session.scratchpad.to_dict(),
        )

        in_order = [one.name for one in await service.list_channels(gid)]
        assert in_order[-2:] == ["team-room", "renamed_chat"]
        store.flush()
        await engine1.shutdown()
        store.close()

        # --- phase 2: cold engine, adopt the saved file -----------------
        engine2 = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
        # ``adopt_session`` may mint a fresh graph_id (apply_recipe
        # generates them); the saved-session identity check happens
        # via the saved meta's ``agents`` list rather than gid equality.
        sid = await engine2.adopt_session(store_path)
        assert engine2._session_stores[sid].meta["pwd"] == str(tmp_path)
        assert engine2.get_creature(child_id).build_pwd == str(worker_pwd)
        assert_ownership(engine2, sid)
        assert looks_in(engine2) == looks

        service2 = LocalTerrariumService(engine2)
        chans = await service2.list_channels(sid)
        chan_names = {c.name for c in chans}
        assert [c.name for c in chans] == in_order
        info_alice2 = await service2.get_creature_info("alice")
        info_bob2 = await service2.get_creature_info("bob")

        for cid in (parent.creature_id, child_id):
            restored = engine2.get_creature(cid).agent
            assert restored.llm_identifier() == selector
            assert restored.llm.reasoning_effort == "low"
            assert restored.compact_manager.config.max_tokens == 400000

        resumed_page = page_channel_store(
            engine2._session_stores[sid], "renamed_chat", session_id=sid
        )
        assert [row["content"] for row in resumed_page["items"]] == [
            "before rename",
            "after rename",
            "it is",
        ]
        assert resumed_page["items"][-1]["quote"] == quote
        # A message from before the restart is found: to answer it, and to show it.
        await service2.send_channel_message(
            sid, "renamed_chat", "still?", reply_to=last["message_id"]
        )
        [live] = await service2.channel_history(sid, "renamed_chat")
        assert (live["quote"]["sender"], live["quote"]["text"]) == ("bob", "it is")
        assert live["quote"]["sender_id"] == last["sender_id"]
        page = await service2.channel_history_page(
            sid, "renamed_chat", around=asked.message_id, limit=10
        )
        assert [m["content"] for m in page["messages"]] == [
            "before rename",
            "after rename",
            "it is",
            "still?",
        ]
        bob2 = engine2.get_creature("bob")
        read = await GroupChannelTool()._execute(
            {"action": "read", "channel": "renamed_chat", "limit": 3},
            context=ToolContext(
                agent_name="bob",
                session=bob2.agent.session,
                working_dir=str(tmp_path),
                environment=engine2.environment(sid),
                creature_id=bob2.creature_id,
            ),
        )
        assert read.error is None, read.error
        assert "Older ones: before=" in read.output
        assert "] after rename\n" in read.output
        assert f"reply to #{short_id(last['message_id'])}] still?" in read.output
        assert all(
            row["data"].get("channel_name") != "manual_chat"
            for row in engine2._session_stores[sid].load_triggers("bob")
        )
        assert muted(engine2, "alice") == {"mute-first"}
        assert muted(engine2, "bob") == set()
        # The log that the recipe asked for goes on, as long as it was.
        async for _ in service2.chat("bob", "and now"):
            pass
        bob2.output_log.on_activity("probe", "the newest")
        assert [e.content for e in bob2.get_log_entries()] == ["the newest"]
        alice2 = engine2.get_creature("alice").agent
        alice2.skills.disable("mute-later")
        store2 = engine2._session_stores[sid]
        await store2.run(
            store2.save_state,
            "alice",
            scratchpad=alice2.session.scratchpad.to_dict(),
        )
        await engine2.shutdown()

        # THE GAP: pre-fix, "manual_chat" disappears and alice / bob
        # come back without the wiring. These asserts pin the desired
        # post-fix behaviour.
        assert "manual_chat" not in chan_names
        assert "renamed_chat" in chan_names, (
            f"runtime-added channel did not survive resume; "
            f"channels after resume = {chan_names!r}"
        )
        assert "renamed_chat" in info_alice2.send_channels, (
            f"alice wiring lost after resume; send_channels = "
            f"{info_alice2.send_channels!r}"
        )
        assert "renamed_chat" not in info_bob2.send_channels
        assert "renamed_chat" in info_bob2.listen_channels, (
            f"bob wiring lost after resume; listen_channels = "
            f"{info_bob2.listen_channels!r}"
        )

        preset = deepcopy(get_all_presets()[("codex", "gpt-6-astra")])
        preset["variation_groups"]["reasoning"]["low"]["reasoning_effort"] = "medium"
        preset["max_context"] = 450000
        save_yaml_store({"version": 2, "presets": {"codex": {"gpt-6-astra": preset}}})

        # --- phase 3: SECOND cold resume off the same store -------------
        # The first replay used to overwrite the saved snapshot mid-
        # restore (channels written while edges were still empty), so
        # the wiring survived cycle 1 but vanished on cycle 2.
        engine3 = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
        sid3 = await engine3.adopt_session(store_path)
        assert engine3._session_stores[sid3].meta["pwd"] == str(tmp_path)
        assert engine3.get_creature(child_id).build_pwd == str(worker_pwd)
        assert_ownership(engine3, sid3)

        service3 = LocalTerrariumService(engine3)
        chans3 = {c.name for c in await service3.list_channels(sid3)}
        info_alice3 = await service3.get_creature_info("alice")
        info_bob3 = await service3.get_creature_info("bob")

        for cid in (parent.creature_id, child_id):
            restored = engine3.get_creature(cid).agent
            assert restored.llm_identifier() == selector
            assert restored.llm.reasoning_effort == "medium"
            assert restored.compact_manager.config.max_tokens == 400000
        assert muted(engine3, "alice") == {"mute-first", "mute-later"}
        assert muted(engine3, "bob") == set()

        await engine3.shutdown()

        assert (
            "renamed_chat" in chans3
        ), f"channel lost on SECOND resume; channels = {chans3!r}"
        assert "renamed_chat" in info_alice3.send_channels, (
            f"alice wiring lost on SECOND resume; send_channels = "
            f"{info_alice3.send_channels!r}"
        )
        assert "renamed_chat" in info_bob3.listen_channels, (
            f"bob wiring lost on SECOND resume; listen_channels = "
            f"{info_bob3.listen_channels!r}"
        )

        saved_selectors = _saved_model_selectors(store_path)
        assert saved_selectors[parent.creature_id] == selector
        assert saved_selectors[child_id] == selector

        temporary_selector = "anthropic/claude-opus-4.8"
        if resume_entrypoint == "resume":
            engine4 = await Terrarium.resume(
                store_path, pwd=str(tmp_path), llm=temporary_selector
            )
        else:
            engine4 = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
            await engine4.adopt_session(
                store_path, pwd=str(tmp_path), llm=temporary_selector
            )
        try:
            for cid in (parent.creature_id, child_id):
                restored = engine4.get_creature(cid).agent
                assert restored.llm_identifier() == temporary_selector
                assert restored.compact_manager.config.max_tokens == 1000000
            assert _saved_model_selectors(store_path) == saved_selectors
            assert muted(engine4, "alice") == {"mute-first", "mute-later"}

            service4 = LocalTerrariumService(engine4)
            await service4.add_channel(
                gid, "override_checkpoint", "Added during a temporary model override"
            )
            assert _saved_model_selectors(store_path) == saved_selectors
        finally:
            await engine4.shutdown()
        assert _saved_model_selectors(store_path) == saved_selectors

        engine5 = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
        sid5 = await engine5.adopt_session(store_path, pwd=str(tmp_path))
        try:
            for cid in (parent.creature_id, child_id):
                restored = engine5.get_creature(cid).agent
                assert restored.llm_identifier() == selector
                assert restored.llm.reasoning_effort == "medium"
                assert restored.compact_manager.config.max_tokens == 400000
            service5 = LocalTerrariumService(engine5)
            channels5 = {channel.name for channel in await service5.list_channels(sid5)}
            assert "override_checkpoint" in channels5
            assert _saved_model_selectors(store_path) == saved_selectors
            delta = await service5.remove_channel(sid5, "override_checkpoint")
            assert delta.kind == "nothing"
            names = {
                engine5.get_creature(cid).name
                for cid in engine5.get_graph(sid5).creature_ids
            }
            assert {"alice", "bob", "selector-root", "inherited-worker"} == names
        finally:
            await engine5.shutdown()

        for override, expected in (
            (None, selector),
            (temporary_selector, "codex/gpt-6-astra"),
        ):
            agent_path = sess_dir / f"standalone-{bool(override)}.kohakutr"
            standalone = SessionStore(agent_path)
            standalone.init_meta(
                session_id="standalone",
                config_type="agent",
                config_path=str(tmp_path / "creature_alice"),
                pwd=str(tmp_path),
                agents=["alice"],
            )
            standalone.state["alice:llm_profile"] = selector
            standalone.save_state(
                "alice", scratchpad={SCRATCHPAD_ENABLED_KEY: '{"mute-later": false}'}
            )
            standalone.close(update_status=False)
            async with Terrarium() as resumed:
                await resumed.adopt_session(agent_path, llm=override)
                (creature,) = resumed.list_creatures()
                assert creature.agent.llm_identifier() == (override or selector)
                assert muted(resumed, creature.creature_id) == {"mute-later"}
                assert list(_saved_model_selectors(agent_path).values()) == [expected]

        for override in (temporary_selector, ScriptedLLM(["ack"])):
            tomb = SessionStore(store_path)
            tomb.meta[MANIFEST_KEY] = None
            tomb.close(update_status=False)
            resumed = await Terrarium.resume(store_path, llm=override)
            try:
                for creature in resumed.list_creatures():
                    if isinstance(override, str):
                        assert creature.agent.llm_identifier() == override
                    else:
                        assert creature.agent.llm is override
                assert muted(resumed, "alice") == {"mute-first", "mute-later"}
                assert muted(resumed, "bob") == set()
                assert list(_saved_model_selectors(store_path).values()) == [
                    "codex/gpt-6-astra",
                    "codex/gpt-6-astra",
                ]
            finally:
                await resumed.shutdown()

    async def test_live_drive_redelivers_after_creature_restart(
        self, patched_llm_drive, tmp_path
    ):
        """A creature stopped in the middle of its Drive's turn gets that turn
        again when it starts, while a runtime-added channel (a topology leftover)
        keeps working.

        Ephemeral drives keep this fast + deterministic: session-backed drives
        share the ``.kohakutr`` file with KVault, so a live dispatcher serializes
        against conversation writes (Phase 0 busy_timeout tradeoff); the durable
        path is pinned by the unit persistent-merge + resume-reconcile tests."""
        recipe_path = _write_recipe(tmp_path)

        at_once = DriveRuntimeConfig(retry=DriveRetryConfig(initial_backoff_s=0))
        engine = Terrarium(
            pwd=str(tmp_path),
            drive_config=at_once,
            drive_registrations=default_registrations(),
        )
        async with engine:
            graph = await engine.apply_recipe(str(recipe_path), pwd=str(tmp_path))
            gid = graph.graph_id
            assert engine.drives.durability == "ephemeral"

            service = LocalTerrariumService(engine)
            await service.add_channel(gid, "manual_chat", "runtime")
            await service.connect("alice", "bob", channel="manual_chat")

            alice = next(c for c in engine.list_creatures() if c.name == "alice")
            manager = engine.drives.manager_for(gid)
            rec = await manager.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch deploy",
                    scope_type="graph",
                    scope_id=gid,
                    owner=SERVICE,
                    owner_scope="service",
                    created_by=SERVICE,
                    assignee_creature_id=alice.creature_id,
                    spec={"instruction": "monitor"},
                ),
                actor=SERVICE,
                graph_id=gid,
                is_privileged=True,
            )
            did = rec.drive_id
            asked = alice.agent.llm
            assert await _wait_for(
                lambda: _delivery_in(manager, did, "admitted"), timeout=25.0
            ), "the Drive never reached alice"
            while not asked.call_count:
                await asyncio.sleep(0.01)

            await engine.stop(alice)
            assert await _delivery_in(manager, did, "acknowledged") is None
            await engine.start(alice)
            assert await _wait_for(
                lambda: _delivery_in(manager, did, "acknowledged"), timeout=25.0
            ), "the Drive's turn did not come again after the restart"
            assert asked.call_count == 2

            # The Drive record is intact and the runtime channel (a leftover)
            # still routes.
            still = await manager.get_drive(did)
            assert still is not None and still.title == "watch deploy"
            chans = {c.name for c in await service.list_channels(gid)}
            assert "manual_chat" in chans

    async def test_resume_drive_enabled_session_completes(
        self, patched_llm_resume, tmp_path
    ):
        """Resuming a session on a Drive-ENABLED engine with a session-backed
        (persistent) Drive must COMPLETE, not hang (the 32d/32g journey repro).

        The persisted Drive's repository shares the ``.kohakutr`` with KVault, so
        a dispatcher/reconcile started during ``adopt_session`` must not stall the
        resume against the store writes. ``adopt_session`` is bounded here; before
        the fix it never returns."""
        recipe = _write_recipe(tmp_path)
        sess = tmp_path / "sessions"

        engine1 = Terrarium(pwd=str(tmp_path), session_dir=str(sess), **_drive_kwargs())
        async with engine1:
            graph = await engine1.apply_recipe(str(recipe), pwd=str(tmp_path))
            gid = graph.graph_id
            # session_dir -> the Drive repo is session-backed (persistent).
            assert engine1.drives.durability == "persistent"
            alice = next(c for c in engine1.list_creatures() if c.name == "alice")
            manager = engine1.drives.manager_for(gid)
            rec = await manager.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch deploy",
                    scope_type="graph",
                    scope_id=gid,
                    owner=SERVICE,
                    owner_scope="service",
                    created_by=SERVICE,
                    assignee_creature_id=alice.creature_id,
                    spec={"instruction": "monitor"},
                ),
                actor=SERVICE,
                graph_id=gid,
                is_privileged=True,
            )
            did = rec.drive_id
            store_path = engine1._session_stores[gid].path

        # Resume into a fresh Drive-enabled engine — MUST complete within bound.
        engine2 = Terrarium(
            pwd=str(tmp_path), session_dir=str(tmp_path / "resumed"), **_drive_kwargs()
        )
        try:
            sid = await asyncio.wait_for(
                engine2.adopt_session(store_path, pwd=str(tmp_path)), timeout=25.0
            )
            assert sid, "adopt_session returned no graph id"
            # The persisted Drive came back on the resumed engine.
            rmgr = engine2.drives.manager_for(sid)
            assert await rmgr.get_drive(did) is not None
        finally:
            await engine2.shutdown()

    async def test_agent_resume_remaps_assigned_drive_to_reminted_creature(
        self, patched_llm_resume, tmp_path
    ):
        """R1-43 across both resume paths. A manifest resume restores the
        creature's exact runtime id, so the persisted assignment stays valid
        as-is. A legacy (manifest-less) resume re-mints the id
        (``_safe_creature_id``), so an assignment naming the OLD id must be
        remapped to the resumed creature — else reconcile runs for the new id
        and the saved assignment never redelivers (a silent failure)."""
        _write_creature_dir(tmp_path, "solo")
        agent_yaml = str(tmp_path / "creature_solo" / "config.yaml")
        store_path = str(tmp_path / "solo.kohakutr")

        engine1 = Terrarium(pwd=str(tmp_path), **_drive_kwargs())
        async with engine1:
            solo = await engine1.add_creature(
                agent_yaml, session=store_path, start=True
            )
            gid = solo.graph_id
            old_id = solo.creature_id
            assert old_id != "solo"  # standalone add re-mints <name>_<random>
            rec = await engine1.drives.manager_for(gid).create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch",
                    scope_type="graph",
                    scope_id=gid,
                    owner=SERVICE,
                    owner_scope="service",
                    created_by=SERVICE,
                    assignee_creature_id=old_id,
                    spec={"instruction": "monitor"},
                ),
                actor=SERVICE,
                graph_id=gid,
                is_privileged=True,
            )
            did = rec.drive_id

        # Shutdown checkpointed a manifest — resume restores the exact
        # creature id, so the saved assignment needs no remap at all.
        engine2 = Terrarium(
            pwd=str(tmp_path), session_dir=str(tmp_path / "resumed"), **_drive_kwargs()
        )
        try:
            sid = await asyncio.wait_for(
                engine2.adopt_session(store_path, pwd=str(tmp_path)), timeout=25.0
            )
            rmgr = engine2.drives.manager_for(sid)
            resumed = engine2.list_creatures()[0]
            assert resumed.creature_id == old_id

            async def _still_assigned():
                a = await rmgr.get_assignment(did)
                if a is not None and a.assignee_creature_id == old_id:
                    return a
                return None

            assert await _wait_for(
                _still_assigned, timeout=25.0
            ), "manifest resume must keep the assignment on the restored id"
        finally:
            await engine2.shutdown()

        # Tombstone the manifest (the checkpoint's invalidation marker) to
        # force the legacy agent path: id re-mints, assignment must remap.
        tomb = SessionStore(store_path)
        tomb.meta[MANIFEST_KEY] = None
        tomb.flush()
        tomb.close(update_status=False)

        engine3 = Terrarium(
            pwd=str(tmp_path), session_dir=str(tmp_path / "resumed3"), **_drive_kwargs()
        )
        try:
            sid = await asyncio.wait_for(
                engine3.adopt_session(store_path, pwd=str(tmp_path)), timeout=25.0
            )
            rmgr = engine3.drives.manager_for(sid)
            resumed = engine3.list_creatures()[0]
            assert resumed.creature_id != old_id  # id was re-minted on resume

            async def _remapped():
                a = await rmgr.get_assignment(did)
                if a is not None and a.assignee_creature_id == resumed.creature_id:
                    return a
                return None

            assert await _wait_for(
                _remapped, timeout=25.0
            ), "assignment was not remapped to the resumed creature (R1-43)"
        finally:
            await engine3.shutdown()

        # Studio teardown preserves the saved graph and both Drive scopes.
        path = str(tmp_path / "studio-stop.kohakutr")
        engine = Terrarium(pwd=str(tmp_path), **_drive_kwargs())
        studio = Studio(engine=engine)
        try:
            solo = await engine.add_creature(agent_yaml, session=path, start=True)
            await solo.wait_restoration_ready()
            cid, gid = solo.creature_id, solo.graph_id
            actor = ActorRef("creature", cid)
            manager = engine.drives.manager_for(gid)
            records = []
            for scope in ("creature", "graph"):
                for status in (
                    DriveStatus.ACTIVE,
                    DriveStatus.PAUSED,
                    DriveStatus.BLOCKED,
                    DriveStatus.CANCELLED,
                ):
                    record = await manager.create_drive(
                        CreateDriveRequest(
                            kind="goal",
                            title=f"{scope}-{status.value}",
                            scope_type=scope,
                            scope_id=cid if scope == "creature" else gid,
                            owner=actor,
                            owner_scope="creature",
                            created_by=actor,
                            assignee_creature_id=cid,
                            spec={
                                "objective": "preserve the commitment",
                                "autonomy": "manual",
                            },
                            not_before=datetime.now(timezone.utc) + timedelta(days=1),
                        ),
                        actor=actor,
                        graph_id=gid,
                        is_privileged=True,
                    )
                    if status is not DriveStatus.ACTIVE:
                        record = await manager.transition(
                            record.drive_id,
                            status,
                            expected_revision=record.revision,
                            actor=actor,
                            status_reason="user decision",
                        )
                    records.append(record)
            for _ in range(2):
                await studio.sessions.stop(gid)
                assert engine.list_creatures() == []
                assert read_session_meta(path)[MANIFEST_KEY] is not None
                assert await engine.adopt_session(path, pwd=str(tmp_path)) == gid
                assert engine.get_creature(cid).creature_id == cid
                await engine.get_creature(cid).wait_restoration_ready()
                manager = engine.drives.manager_for(gid)
                rows = await manager.list_drives(DriveQuery(graph_id=gid))
                assert {row.drive_id for row in rows} == {r.drive_id for r in records}
                for original in records:
                    current = await manager.get_drive(original.drive_id)
                    assignment = await manager.get_assignment(original.drive_id)
                    assert current.owner == actor
                    assert current.scope_id == original.scope_id
                    assert current.status == original.status
                    assert current.status_reason == original.status_reason
                    assert current.status_change == original.status_change
                    assert assignment.assignee_creature_id == cid
                    assert assignment.assignee_graph_id == gid
                    assert assignment.assignment_state == "assigned"
            with graph_checkpoint.suppress(engine):
                with pytest.raises(RuntimeError, match="manifest"):
                    await studio.sessions.stop(gid)
            assert engine.get_creature(cid).is_running
            await engine.get_creature(cid).wait_restoration_ready()
            manager = engine.drives.manager_for(gid)
            # A cancelled Drive starts again after the restarts, still assigned.
            for record in records:
                if record.status is DriveStatus.CANCELLED:
                    again = await manager.transition(
                        record.drive_id,
                        DriveStatus.ACTIVE,
                        expected_revision=record.revision,
                        actor=ActorRef("user", "local"),
                        is_privileged=True,
                    )
                    assert again.status_change.before is DriveStatus.CANCELLED
                    assert again.status_change.by == ActorRef("user", "local")
                    assignment = await manager.get_assignment(record.drive_id)
                    assert assignment.assignee_creature_id == cid
            active = await manager.get_drive(records[0].drive_id)
            updated = await manager.update_drive(
                active.drive_id,
                DrivePatch(not_before=None, title="owner still authorized"),
                expected_revision=active.revision,
                actor=actor,
            )
            await manager.wake_drive(
                updated.drive_id, actor=actor, expected_revision=updated.revision
            )
            assert await _wait_for(
                lambda: _delivery_in(manager, updated.drive_id, "acknowledged")
            )
            await engine.remove_creature(cid)
            # Explicit deletion still applies permanent-removal policy.
            saved = SqliteDriveRepository(drive_sidecar_family(path)[0])
            for original in records:
                assignment = await saved.get_assignment(original.drive_id)
                if original.scope_type == "creature":
                    current = await saved.get(original.drive_id)
                    assert current.status is DriveStatus.BLOCKED
                    assert assignment.assignment_state == "orphaned"
                else:
                    assert assignment.assignment_state == "unassigned"
            await saved.close()
        finally:
            await engine.shutdown()

    async def test_cross_graph_wire_drains_drive_rows_immediately(
        self, patched_llm, tmp_path
    ):
        """R1-12: a cross-graph merge through ``ensure_same_graph`` (the
        ``group_wire`` path) must drain pending Drive row movement BEFORE
        returning, so the survivor lists both graphs' Drives immediately —
        not only after some later unrelated topology operation."""
        import kohakuterrarium.terrarium.channels.channels as channels

        _write_creature_dir(tmp_path, "alice")
        _write_creature_dir(tmp_path, "bob")
        engine = Terrarium(pwd=str(tmp_path), **_drive_kwargs())

        def _graph_drive(gid, assignee):
            return CreateDriveRequest(
                kind="generic",
                title=f"watch {gid}",
                scope_type="graph",
                scope_id=gid,
                owner=SERVICE,
                owner_scope="service",
                created_by=SERVICE,
                assignee_creature_id=assignee,
                spec={"instruction": "monitor"},
            )

        async with engine:
            alice = await engine.add_creature(
                str(tmp_path / "creature_alice" / "config.yaml"), start=False
            )
            bob = await engine.add_creature(
                str(tmp_path / "creature_bob" / "config.yaml"), start=False
            )
            assert alice.graph_id != bob.graph_id  # two disconnected graphs
            a_gid, b_gid = alice.graph_id, bob.graph_id
            rec_a = await engine.drives.manager_for(a_gid).create_drive(
                _graph_drive(a_gid, alice.creature_id),
                actor=SERVICE,
                graph_id=a_gid,
                is_privileged=True,
            )
            rec_b = await engine.drives.manager_for(b_gid).create_drive(
                _graph_drive(b_gid, bob.creature_id),
                actor=SERVICE,
                graph_id=b_gid,
                is_privileged=True,
            )

            keep_gid = await channels.ensure_same_graph(engine, alice, bob)

            # Drained inside ensure_same_graph: the survivor lists BOTH Drives.
            survivor = engine.drives.manager_for(keep_gid)
            assert await survivor.get_drive(rec_a.drive_id) is not None
            assert await survivor.get_drive(rec_b.drive_id) is not None
            # The absorbed graph's manager is gone (one canonical repo/Drive).
            dropped = b_gid if keep_gid != b_gid else a_gid
            assert engine.drives.peek_manager(dropped) is None
