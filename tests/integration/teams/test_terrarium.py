"""Integration test for the ``terrarium/`` package.

The comprehensive usage example of the Terrarium runtime engine,
driving it the *same way the real consumer does* —
``studio/sessions/lifecycle.py`` never pokes ``Terrarium`` internals;
it builds a :class:`Terrarium`, wraps it in
:class:`LocalTerrariumService`, and operates through the
``TerrariumService`` Protocol (``add_creature`` / ``add_channel`` /
``connect`` / ``remove_creature`` / ``status_snapshot`` / ``subscribe``
…). ``attach_session`` and ``apply_recipe`` are not on the Protocol —
lifecycle.py reaches the engine directly for those, so the test does
the same.

Each ``test_*`` method runs ONE complete workflow end-to-end. No
shape asserts — every assertion pins an exact value or side effect.
The only seam is the LLM: both ``bootstrap.llm.create_llm_provider``
and ``bootstrap.agent_init.create_llm_provider`` are monkeypatched to
a :class:`ScriptedLLM`. The engine, ``LocalTerrariumService``, real
``Agent``-backed creatures, the live channel registry, the ``group_*``
tools, topology auto-merge / auto-split, and session-store
coordination are all real.
"""

import asyncio
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
)
from kohakuterrarium.session.conversation.chosen import live_branch_path
from kohakuterrarium.core.conversation.pinned import pin_message
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.tool.function import FunctionTool
from kohakuterrarium.session.history.replay import (
    normalize_resumable_events,
    replay_conversation,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.occupancy.gate import try_fast
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.core.memory.as_user import agent_change_memory, read_memory
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.drive.store.migration import _migrate_same_file_drives
from kohakuterrarium.terrarium.drive.wire import pack_drive_record
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.studio.attach.io import attach_io
from kohakuterrarium.studio.persistence.viewer.exchanges import build_exchanges_payload
import kohakuterrarium.terrarium.session.coord as _session_coord
from kohakuterrarium.terrarium.drive.store.store import (
    DriveRepositoryClosedError,
    SqliteDriveRepository,
)
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.studio.sessions import rooms
from kohakuterrarium.studio.sessions.lifecycle import rename_creature
from kohakuterrarium.terrarium.config import (
    ChannelConfig,
    CreatureConfig,
    RootConfig,
    TerrariumConfig,
)
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.delivery.delivery import USER_INTERRUPTED_REASON
from kohakuterrarium.terrarium.drive.models import SYSTEM_ACTOR, ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
    GenericDriveRegistration,
)
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery

from tests.helpers.models.fed_llm import FedLLM
from tests.helpers.creatures.shown import ShownInOrder
from tests.helpers.creatures.team_journey import exercise_team_notes
from tests.helpers.waiting import wait_for_answer, wait_until
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.testing.llm import ScriptEntry
from kohakuterrarium.terrarium.creature.ops import build_runtime_graph_snapshot_for
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.spawn.budget import spawn_limit
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.send import (
    GroupSendTool,
    SendChannelTool,
)
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from kohakuterrarium.terrarium.tools.wire import GroupWireTool
from kohakuterrarium.testing.llm import ScriptedLLM

pytestmark = pytest.mark.timeout(60)
MODULE_TYPES = {"plugin", "native_tool", "tool", "subagent"}

_PICTURE = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


# ---------------------------------------------------------------------------
# fixtures — the LLM seam, plus real-creature + service builders
# ---------------------------------------------------------------------------


@pytest.fixture
def patched_llm(monkeypatch):
    """Patch BOTH LLM factory import sites so every real ``Agent`` the
    engine builds gets a deterministic :class:`ScriptedLLM`.

    The default script answers every turn with a short ack — the
    workflows that need a creature to *do* something (emit a tool
    call) register their own per-creature script via the returned
    ``set_script(name, [...])`` hook before the creature is built.
    """

    class _Scripts:
        def __init__(self) -> None:
            self.by_name: dict[str, list] = {}

        def set_script(self, name: str, script: list) -> None:
            self.by_name[name] = list(script)

    scripts = _Scripts()

    def _fake_create(config, llm=None):
        return ScriptedLLM(scripts.by_name.get(config.name, ["ack"]))

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    return scripts


def _agent_config(name: str, tmp_path: Path) -> AgentConfig:
    """Minimal real ``AgentConfig`` — a NoneInput creature, the shape
    ``lifecycle.start_creature`` feeds to ``add_creature(config=...)``."""
    return AgentConfig(
        name=name,
        llm_profile="test/scripted",
        model="scripted-model",
        provider="test",
        api_key_env="",
        system_prompt=f"You are {name}.",
        include_tools_in_prompt=True,
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
        tools=[],
    )


def _assert_ended_and_free(path) -> None:
    """The file of a session that goes on in others: who opens it has it alone."""
    store = SessionStore(path, writer_lock=True)
    try:
        assert store.meta["status"] == "completed"
        assert not store.meta["conversation_open"]
    finally:
        store.close(update_status=False)


def _dialogue(creature):
    return [
        message
        for message in creature.agent.controller.conversation.to_messages()
        if message["role"] != "system"
    ]


class _ChatSocket:
    def __init__(self):
        self.ready = asyncio.Event()
        self.replies = asyncio.Queue()

    async def receive_json(self):
        self.ready.set()
        await asyncio.Future()

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        if frame.get("type") == "text":
            self.replies.put_nowait((frame["source"], frame["content"]))


@pytest.fixture
async def live_chat(make_service):
    service = make_service()
    socket = _ChatSocket()
    task = None

    async def connect(graph_id):
        nonlocal task
        task = asyncio.create_task(attach_io(socket, service, graph_id, "lead"))
        await asyncio.wait_for(socket.ready.wait(), timeout=30)
        return socket.replies

    try:
        yield service, connect
    finally:
        if task is not None:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task


@pytest.fixture
async def make_service(patched_llm, tmp_path):
    """Build a real ``Terrarium`` wrapped in ``LocalTerrariumService``
    — how ``lifecycle.py`` obtains the runtime surface. ``session_dir``
    is wired so session-store merge/split coordination mints real
    files (without it merge degrades to "keep first store"). Async
    fixture so teardown can ``await engine.shutdown()`` — a safety net
    for tests that fail before their own explicit shutdown."""
    engines: list[Terrarium] = []
    sess_dir = tmp_path / "sessions"
    sess_dir.mkdir()

    def _build() -> LocalTerrariumService:
        engine = Terrarium(pwd=str(tmp_path), session_dir=str(sess_dir))
        engines.append(engine)
        return LocalTerrariumService(engine)

    yield _build

    # Cap shutdown — on Python 3.10/3.11 CI runners the kohakuvault
    # daemon threads sometimes don't drain in time and ``shutdown``
    # blocks on a thread join that exceeds pytest's per-test timeout.
    # Fixture teardown that blocks is reported as a test timeout even
    # when every assertion already passed; bounding the wait surfaces
    # the leak without losing the test result.
    for engine in engines:
        try:
            await asyncio.wait_for(engine.shutdown(), timeout=15.0)
        except (asyncio.TimeoutError, Exception):
            pass


def _ctx_for(service: LocalTerrariumService, creature_id: str) -> ToolContext:
    """The ToolContext a privileged ``group_*`` tool call carries — the
    engine resolves the caller from ``environment`` + ``agent_name``,
    exactly as the real tool-executor path does."""
    engine = service.engine
    creature = engine.get_creature(creature_id)
    env = engine._environments[creature.graph_id]
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=Path("."),
        environment=env,
    )


async def _events(service: LocalTerrariumService, sink: list) -> asyncio.Task:
    """Collect engine events into ``sink`` via the Protocol's
    ``subscribe``; returns the collector task."""

    async def _collect() -> None:
        async for ev in service.subscribe():
            sink.append(ev)

    task = asyncio.create_task(_collect())
    await asyncio.sleep(0)  # let the subscriber register
    return task


def _has(events: list, *kinds: EventKind) -> bool:
    return set(kinds) <= {event.kind for event in events}


async def _reads(service: LocalTerrariumService, name: str, text: str) -> list[dict]:
    """The messages of a creature with ``text`` in them, once there is one."""

    async def ask() -> list[dict]:
        said = (await service.chat_history(name))["messages"]
        return [one for one in said if text in str(one.get("content"))]

    return await wait_for_answer(ask, what=f"{text!r} read by {name}")


async def _settle() -> None:
    """Let the tasks that the engine has scheduled run."""
    for _ in range(5):
        await asyncio.sleep(0)


class _TwoPartyReviewReg(GenericDriveRegistration):
    """A ``review``-kind registration whose terminal completion needs a distinct
    approver (verifier_mode ``two_party``), so a propose_transition PERSISTS a
    pending proposal and emits ``drive_proposal_pending`` (item 5 event surface)."""

    name = "review"
    kind = "review"

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name=self.name,
            kind=self.kind,
            schema_version=1,
            required_roles=frozenset({"spec", "transition", "readiness"}),
            optional_roles=frozenset({"projection", "verifier", "prompt"}),
            verifier_mode="two_party",
        )


# ===========================================================================
# the workflows
# ===========================================================================


class TestTerrariumIntegration:
    """Each method is one complete terrarium workflow, driven through
    ``LocalTerrariumService`` the way ``studio/sessions`` does."""

    async def test_build_wire_and_broadcast_to_exact_listeners(
        self, make_service, tmp_path
    ):
        """Build engine + service → add three creatures into one graph
        → declare a channel → connect two of them → broadcast → assert
        the message reached the EXACT listeners (the wired receiver,
        not the unwired third creature)."""
        service = make_service()

        # First add_creature mints a fresh singleton graph; the next
        # two join it explicitly (the multi-creature session shape).
        # Explicit ``creature_id`` keeps the namespace deterministic.
        alice = await service.add_creature(
            _agent_config("alice", tmp_path), creature_id="alice"
        )
        gid = alice.graph_id
        await service.add_creature(
            _agent_config("bob", tmp_path), graph_id=gid, creature_id="bob"
        )
        await service.add_creature(
            _agent_config("carol", tmp_path), graph_id=gid, creature_id="carol"
        )
        # All three share one graph — that is one session.
        assert {c.creature_id for c in await service.list_creatures()} == {
            "alice",
            "bob",
            "carol",
        }
        graphs = await service.list_graphs()
        assert len(graphs) == 1
        assert graphs[0].creature_ids == {"alice", "bob", "carol"}

        # Declare a channel, then wire alice -> bob over it.
        chan = await service.add_channel(gid, "ops", "operations channel")
        assert chan.name == "ops"
        result = await service.connect("alice", "bob", channel="ops")
        assert result.channel == "ops"
        assert result.delta_kind == "nothing"  # same graph already
        assert result.graph_id == gid

        # connect() wires alice as sender, bob as listener; carol is
        # untouched. Verified through the Protocol's creature info.
        info_alice = await service.get_creature_info("alice")
        info_bob = await service.get_creature_info("bob")
        info_carol = await service.get_creature_info("carol")
        assert info_alice.send_channels == ("ops",)
        assert info_bob.listen_channels == ("ops",)
        assert info_carol.listen_channels == ()
        assert info_carol.send_channels == ()

        # Broadcast on the live channel and capture engine events.
        events: list = []
        collector = await _events(service, events)
        env = service.engine._environments[gid]
        ops = env.shared_channels.get("ops")
        await ops.send(ChannelMessage(sender="alice", content="status: green"))
        await wait_until(lambda: _has(events, EventKind.CHANNEL_MESSAGE))
        collector.cancel()

        # Broadcast channel: only the wired listener is subscribed; the
        # unwired creature is not subscribed at all.
        assert ops.history[-1].content == "status: green"
        assert set(ops._subscribers) == {"bob_ops"}  # only bob listens
        # Exactly one CHANNEL_MESSAGE event fired for that send.
        channel_msgs = [ev for ev in events if ev.kind == EventKind.CHANNEL_MESSAGE]
        assert len(channel_msgs) == 1
        assert channel_msgs[0].channel == "ops"
        assert channel_msgs[0].graph_id == gid
        assert channel_msgs[0].payload["content"] == "status: green"
        assert channel_msgs[0].payload["sender"] == "alice"

        # --- a stopped-then-started listener still hears the channel ------
        # Stopping clears the agent's triggers; start must re-install bob's
        # listen trigger from the graph, or bob is silently deaf on ``ops``.
        await service.stop_creature("bob")
        assert "bob_ops" not in ops._subscribers
        await service.start_creature("bob")
        assert set(ops._subscribers) == {"bob_ops"}
        assert [t["trigger_id"] for t in await service.list_triggers("bob")] == [
            "channel_bob_ops"
        ]
        await ops.send(ChannelMessage(sender="alice", content="after restart"))
        delivered = await _reads(service, "bob", "after restart")
        assert len(delivered) == 1

        # --- the Protocol's topology / status read surface ---------------
        # ``list_channels`` reflects the declared channel; the per-graph
        # ``get_graph`` exposes the live wiring edges.
        channels = await service.list_channels(gid)
        assert {c.name for c in channels} == {"ops"}
        graph = await service.get_graph(gid)
        assert "ops" in graph.send_edges["alice"]
        assert "ops" in graph.listen_edges["bob"]
        # ``creature_status`` is the single-creature shape; ``status_snapshot``
        # is the engine-wide roll-up.
        cstat = await service.creature_status("alice")
        assert cstat["creature_id"] == "alice"
        assert cstat["running"] is True
        snap = await service.status_snapshot()
        assert set(snap["creatures"]) == {"alice", "bob", "carol"}
        # Unknown ids return None / () rather than raising — the
        # null-object contract API routes rely on for 404s.
        assert await service.get_creature_info("ghost") is None
        assert await service.get_graph("no_such_graph") is None
        assert await service.creature_status("ghost") is None
        assert await service.list_channels("no_such_graph") == ()

        # --- a second channel + disconnect path --------------------------
        # Declare a second channel and wire carol in as a listener via the
        # per-side ``wire_creature`` primitive (the cross-node connect
        # building block), then disconnect it.
        await service.add_channel(gid, "side", "side channel")
        await service.wire_creature(gid, "alice", "side", "send")
        await service.wire_creature(gid, "carol", "side", "listen")
        assert (await service.get_creature_info("carol")).listen_channels == ("side",)
        assert (await service.get_creature_info("alice")).send_channels == (
            "ops",
            "side",
        )
        # Disconnecting alice->bob on ``ops`` drops the only edge between
        # alice/bob; alice<->carol on ``side`` keeps alice+carol together,
        # so bob becomes isolated and auto-splits into its own graph. carol
        # goes on hearing alice on ``ops``.
        await service.wire_creature(gid, "carol", "ops", "listen")
        disc = await service.disconnect("alice", "bob", channel="ops")
        assert "ops" in disc.channels
        alice = await service.get_creature_info("alice")
        assert alice.send_channels == ("ops", "side")
        await service.send_channel_message(alice.graph_id, "ops", "to who is left")
        await _reads(service, "carol", "to who is left")
        for name, times in (("carol", 1), ("bob", 0)):
            said = (await service.chat_history(name))["messages"]
            heard = [m for m in said if "to who is left" in str(m.get("content"))]
            assert len(heard) == times
        await service.disconnect("alice", "carol", channel="ops")
        alice = await service.get_creature_info("alice")
        assert alice.send_channels == ("side",)
        graphs = await service.list_graphs()
        members = sorted(sorted(g.creature_ids) for g in graphs)
        assert members == [["alice", "carol"], ["bob"]]
        # One line pulled off is the same for the graph: carol, whom only ``side``
        # held, goes on in a session of her own, and alice stays on the channel.
        alice_gid = alice.graph_id
        await service.wire_creature(alice_gid, "carol", "side", "listen", enabled=False)
        assert {len(g.creature_ids) for g in await service.list_graphs()} == {1}
        carol = await service.get_creature_info("carol")
        assert carol.listen_channels == ()
        alice = await service.get_creature_info("alice")
        assert alice.send_channels == ("side",)
        # Put on again from there, she is back in the session.
        alice_gid = alice.graph_id
        await service.wire_creature(alice_gid, "carol", "side", "listen", join=True)
        carol = await service.get_creature_info("carol")
        assert (carol.graph_id, carol.listen_channels) == (alice_gid, ("side",))
        # ``remove_channel`` tears ``side`` out of the alice+carol graph.
        # ``side`` is the sole bridge between alice and carol, so removing
        # it auto-splits that component into two singletons.
        alice_gid = (await service.get_creature_info("alice")).graph_id
        rm_delta = await service.remove_channel(alice_gid, "side")
        assert rm_delta.kind == "split"
        graphs = await service.list_graphs()
        # alice / bob / carol each now sit in their own singleton graph.
        members = sorted(sorted(g.creature_ids) for g in graphs)
        assert members == [["alice"], ["bob"], ["carol"]]
        # No graph carries the deleted channel any more.
        for g in graphs:
            assert "side" not in g.channels

        # --- interaction surface: inject_input + chat streaming ----------
        # ``inject_input`` pushes a turn without consuming the stream;
        # ``chat`` injects + streams. Both route through the live agent.
        await service.inject_input("alice", "injected message")
        assert await _reads(service, "alice", "injected message")
        assert (await service.chat_history("alice"))["creature_id"] == "alice"
        # ``chat`` streams the scripted "ack" reply.
        chunks: list[str] = []
        async for chunk in service.chat("bob", "hello bob"):
            chunks.append(chunk)
        assert "".join(chunks) == "ack"

        # --- per-creature control: interrupt + list_jobs -----------------
        # After a plain turn there are no jobs in flight; interrupt is a
        # no-op (idempotent), and list_jobs is empty.
        assert await service.list_jobs("alice") == []
        await service.interrupt("alice")  # no-op, must not raise
        assert await service.list_jobs("alice") == []
        # stop_job / promote_job on a non-existent job return False — never
        # a fabricated success.
        assert await service.stop_job("alice", "job_does_not_exist") is False
        assert await service.promote_job("alice", "job_does_not_exist") is False
        # job_output reads a finished job's result from a cursor on.
        assert await service.job_output("alice", "job_does_not_exist") is None
        executor = service.engine.get_creature("alice").agent.executor
        executor.register_tool(
            FunctionTool(lambda text: text, name="say", description="says it")
        )
        done = await executor.submit("say", {"text": "one two"})
        await executor.wait_for(done)
        output = await service.job_output("alice", done)
        assert (output["text"], output["live"]) == ("one two", False)
        assert (await service.job_output("alice", done, 4))["text"] == "two"

        # --- per-creature state reads through the Protocol --------------
        # ``get_env`` surfaces pwd + redacted env; ``get_working_dir`` and
        # ``get_system_prompt`` round-trip; ``list_triggers`` is a list.
        env_info = await service.get_env("alice")
        assert "pwd" in env_info
        assert not any("API_KEY" in k.upper() for k in env_info["env"])
        assert await service.get_working_dir("alice")
        sp = await service.get_system_prompt("alice")
        assert "alice" in sp["text"]
        assert isinstance(await service.list_triggers("alice"), list)
        # native-tool inventory + options map — scripted creatures have none.
        assert await service.native_tool_inventory("alice") == []
        assert await service.get_native_tool_options("alice") == {}
        # ``list_modules`` returns only known module types; every engine
        # tool (``send_channel`` / ``group_send``) is a ``tool`` with its origin.
        alice_modules = await service.list_modules("alice")
        assert {m["type"] for m in alice_modules} <= MODULE_TYPES
        alice_tools = {m["name"]: m for m in alice_modules if m["type"] == "tool"}
        assert alice_tools["send_channel"]["origin"]["label"] == "builtin"
        assert alice_tools["send_channel"]["enabled"] is True

        # --- output-sink wiring round-trip via the engine escape hatch ---
        # ``wire_output_sink`` attaches a secondary sink, returns its id;
        # ``unwire_output_sink`` removes it (True on hit, False on miss).
        sink_calls: list[str] = []

        class _Sink:
            async def write(self, text: str) -> None:
                sink_calls.append(text)

            async def flush(self) -> None:
                pass

        sink_id = await service.engine.wire_output_sink("alice", _Sink())
        assert sink_id
        assert await service.unwire_output_sink("alice", sink_id) is True
        assert await service.unwire_output_sink("alice", "sink_bogus") is False

        # --- filtered subscribe — EventFilter restricts the event stream.
        # Subscribe with a kind filter, fire a topology change (re-wire a
        # creature edge), and assert only the matching kind arrives.
        filtered: list = []

        async def _collect_filtered() -> None:
            flt = EventFilter(kinds={EventKind.TOPOLOGY_CHANGED})
            async for ev in service.subscribe(flt):
                filtered.append(ev)

        ftask = asyncio.create_task(_collect_filtered())
        await asyncio.sleep(0)
        # alice + carol are singletons now; declare a channel on alice's
        # graph and wire alice onto it — emits TOPOLOGY_CHANGED.
        alice_gid2 = (await service.get_creature_info("alice")).graph_id
        await service.add_channel(alice_gid2, "solo", "alice solo channel")
        await service.wire_creature(alice_gid2, "alice", "solo", "listen")
        await wait_until(lambda: filtered, what="a TOPOLOGY_CHANGED event")
        ftask.cancel()
        assert all(ev.kind == EventKind.TOPOLOGY_CHANGED for ev in filtered)

        await service.shutdown()

    @pytest.mark.timeout(120)
    async def test_privileged_node_evolves_the_graph_mid_run(self, live_chat, tmp_path):
        """A privileged node uses the ``group_*`` tool surface to
        evolve its team mid-run: spawn a worker, wire a channel to it,
        confirm it is in-group via ``group_status``, then remove it.
        Mirrors how an LLM-driven privileged creature mutates topology
        — the tools route through the same engine the service wraps."""
        service, connect = live_chat
        engine = service.engine

        # A privileged "lead" on a user-picked model — the shape Studio
        # "new creature" and lifecycle.start_creature build.
        provider, preset = next(iter(get_all_presets()))
        lead = await service.add_creature(
            replace(_agent_config("lead", tmp_path), model="", provider=""),
            creature_id="lead",
            is_privileged=True,
            llm=f"{provider}/{preset}",
        )
        gid = lead.graph_id
        replies = await connect(gid)
        # Privileged creatures get the full group_* tool surface.
        lead_agent = engine.get_creature("lead").agent
        lead_model = lead_agent.llm_identifier()
        assert lead_model == f"{provider}/{preset}"
        assert "group_add_node" in lead_agent.registry.list_tools()
        assert "group_channel" in lead_agent.registry.list_tools()

        # group_add_node takes a config PATH — write a real file.
        worker_yaml = tmp_path / "worker.yaml"
        worker_yaml.write_text(
            "name: worker\nllm: test/scripted\nmodel: scripted-model\n"
            "provider: test\nsystem_prompt: You are worker.\n"
            "tool_format: bracket\ninput:\n  type: none\n"
            "output:\n  type: stdout\n",
            encoding="utf-8",
        )

        ctx = _ctx_for(service, "lead")

        # 1. spawn — group_add_node drops the worker into the caller's
        # graph as a non-privileged child; the tool mints the id.
        add_res = await GroupAddNodeTool()._execute(
            {"config_path": str(worker_yaml), "name": "worker"}, context=ctx
        )
        assert add_res.error is None, add_res.error
        worker_id = json.loads(add_res.output)["creature_id"]
        worker = engine.get_creature(worker_id)
        assert worker.name == "worker"
        assert worker.graph_id == gid  # joined the lead's graph
        assert worker.is_privileged is False  # tool-spawned workers are NOT privileged
        assert worker.parent_creature_id == "lead"
        # It may grow a team of its own, half as large for each step.
        assert "group_add_node" in worker.agent.registry.list_tools()
        assert json.loads(add_res.output)["spawn_limit"] == 16
        # The worker config names its own model, so it keeps it.
        assert worker.agent._llm_selector is None

        # 2. wire — an undeclared channel is refused and changes nothing;
        # once created, the same wire gives the worker a listen edge.
        channels_before = set(engine.get_graph(gid).channels)
        refused = await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "tasks",
                "creature_id": worker_id,
                "direction": "listen",
            },
            context=ctx,
        )
        assert "channel 'tasks' does not exist" in refused.error
        assert "group_send(to='worker'" in refused.error
        assert set(engine.get_graph(gid).channels) == channels_before
        assert "tasks" not in engine.get_creature(worker_id).listen_channels
        create_res = await GroupChannelTool()._execute(
            {"action": "create", "channel": "tasks"}, context=ctx
        )
        assert create_res.error is None, create_res.error
        wire_res = await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "tasks",
                "creature_id": worker_id,
                "direction": "listen",
            },
            context=ctx,
        )
        assert wire_res.error is None, wire_res.error
        assert "tasks" in engine.get_graph(gid).channels
        assert "tasks" in engine.get_graph(gid).listen_edges[worker_id]
        assert "tasks" in engine.get_creature(worker_id).listen_channels

        # 3. group_status — the caller's snapshot lists itself + the
        # worker it just spawned and wired.
        status_res = await GroupStatusTool()._execute({}, context=ctx)
        assert status_res.error is None
        head, members = status_res.output.split("\n\n")[:2]
        assert head == (
            f"Group {gid}. You are lead (privileged). Creatures below you: 1."
        )
        assert members.splitlines()[0] == "## Members (2)"
        assert "- lead (you): " in members
        assert worker_id in members

        # 4. group_channel(action="create") — declare a fresh broadcast
        # channel, then wire the lead as a sender on it so it can
        # broadcast through ``send_channel``.
        create_res = await GroupChannelTool()._execute(
            {"action": "create", "channel": "orders", "description": "lead orders"},
            context=ctx,
        )
        assert create_res.error is None, create_res.error
        assert json.loads(create_res.output)["created"] == "orders"
        assert "orders" in engine.get_graph(gid).channels
        orders = engine._environments[gid].shared_channels.get("orders")
        meta = {"source_type": "attachment", "source_name": "map.png"}
        picture = {"type": "image_url", "image_url": {"url": _PICTURE}, "meta": meta}
        await orders.send(ChannelMessage("human", [picture]))
        # Wire lead as sender + worker as listener on ``orders``.
        await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "orders",
                "creature_id": "lead",
                "direction": "send",
            },
            context=ctx,
        )
        await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "orders",
                "creature_id": worker_id,
                "direction": "listen",
            },
            context=ctx,
        )
        # 5. send_channel — the privileged lead broadcasts on the wired
        # channel; the message lands in channel history + the worker's
        # subscription queue.
        send_res = await SendChannelTool()._execute(
            {"channel": "orders", "message": "ship it"}, context=ctx
        )
        assert send_res.error is None, send_res.error
        assert orders.history[-1].content == "ship it"
        assert orders.history[-1].sender == "lead"
        # On a channel nobody wired them to, a privileged creature may send and
        # an ordinary one may not.
        worker_ctx = replace(ctx, agent_name="worker", creature_id=worker_id)
        for caller, text in ((ctx, "from the lead"), (worker_ctx, "nope")):
            sent = await SendChannelTool()._execute(
                {"channel": "tasks", "message": text}, context=caller
            )
            assert (sent.error is None) is (caller is ctx)
        assert "not wired as sender" in sent.error
        tasks = engine._environments[gid].shared_channels.get("tasks")
        assert [m.content for m in tasks.history][-1:] == ["from the lead"]

        # 6. group_send — fire-and-forget point-to-point to the worker.
        gs_res = await GroupSendTool()._execute(
            {"to": worker_id, "message": "ping worker"}, context=ctx
        )
        assert gs_res.error is None, gs_res.error
        gs_body = json.loads(gs_res.output)
        assert gs_body["delivered"] is True
        assert gs_body["to"] == worker_id

        async def next_reply(name):
            while True:
                source, text = await replies.get()
                if source == name:
                    return text

        assert await asyncio.wait_for(next_reply("worker"), timeout=30) == "ack"
        worker = engine.get_creature(worker_id)

        def answered_the_ping() -> bool:
            """The first reply may be the one to the words on the channels."""
            talk = _dialogue(worker)
            heard = any("ping worker" in str(one["content"]) for one in talk)
            return heard and not worker.agent.is_processing

        await wait_until(answered_the_ping, what="the answer to the ping")

        # 6a. while the worker writes, six messages reach it: they wait in the
        # order they were sent, cut no reply, and its next round takes them all.
        worker_agent = worker.agent
        usual, writer = worker_agent.controller.llm, FedLLM()
        worker_agent.controller.llm = writer
        plan = writer.feed("write the plan")
        writer.replies["direct 1"] = "all six read"
        shown = ShownInOrder()
        worker_agent.output_router.add_secondary(shown)
        written = asyncio.create_task(worker_agent.run("write the plan"))
        plan.put_nowait('The plan [1]: <ui title="Pl')
        await wait_until(lambda: "text" in shown.kinds("text"), what="the first words")
        for n in (1, 2, 3):
            await GroupSendTool()._execute(
                {"to": worker_id, "message": f"direct {n}"}, context=ctx
            )
            await SendChannelTool()._execute(
                {"channel": "orders", "message": f"news {n}"}, context=ctx
            )
            await wait_until(
                lambda n=n: len(worker_agent.waiting_events) == 2 * n,
                what="both messages to wait",
            )
        previews = [f"{kind} {n}" for n in (1, 2, 3) for kind in ("direct", "news")]
        waiting = worker_agent.waiting_events
        assert [item["preview"] for item in waiting] == previews
        assert [item["kind"] for item in waiting] == ["message", "channel"] * 3
        plan.put_nowait('an"></ui>')
        plan.put_nowait(None)
        assert (await asyncio.wait_for(written, 30)).ok
        assert len(writer.requests) == 2
        places = [writer.requests[1].index(text) for text in previews]
        assert places == sorted(places)
        notices = ["wire_inbound", "trigger_fired"] * 3
        rows = shown.conversation(*notices)
        assert [kind for kind, _ in rows] == ["text", *notices, "text"]
        texts = [value for kind, value in rows if kind == "text"]
        assert texts == ['The plan [1]: <ui title="Plan"></ui>', "all six read"]
        assert worker_agent.waiting_events == []
        # The log replays in the order that was seen, without the waiting list.
        logged = [
            row["type"].removeprefix("activity:")
            for row in worker_agent.session_store.get_events(worker_agent.config.name)
        ]
        assert "event_queue" not in logged
        assert not {"wire_inbound", "trigger_fired"} & set(logged)
        rows = worker_agent.session_store.get_events(worker_agent.config.name)
        seen = [
            as_shown(row)["type"].removeprefix("activity:")
            for row in rows
            if row["type"] in ("text_chunk", "inbound_message")
        ]
        assert seen[-8:] == ["text_chunk", *notices, "text_chunk"]
        worker_agent.output_router.remove_secondary(shown)
        worker_agent.controller.llm = usual

        # 6b. a second spawn — a model-less child joins on the lead's model,
        # linked with no channel; group_send reaches it by name.
        helper_yaml = tmp_path / "helper.yaml"
        helper_yaml.write_text(
            "name: helper\nsystem_prompt: You are helper.\n"
            "tool_format: bracket\ninput:\n  type: none\n"
            "output:\n  type: stdout\n",
            encoding="utf-8",
        )
        channels_before_spawn = set(engine.get_graph(gid).channels)
        spawn_res = await GroupAddNodeTool()._execute(
            {"config_path": str(helper_yaml), "name": "helper", "task": "warm up"},
            context=ctx,
        )
        assert spawn_res.error is None, spawn_res.error
        spawn_body = json.loads(spawn_res.output)
        assert spawn_body["channels"] == []
        assert spawn_body["task_delivered"] is True
        helper_id = spawn_body["creature_id"]
        helper = engine.get_creature(helper_id)
        assert helper.graph_id == gid
        assert helper.parent_creature_id == "lead"
        assert engine.list_output_wiring(helper_id) == []
        assert helper.agent.llm_identifier() == lead_model
        assert helper.listen_channels == [] and helper.send_channels == []
        assert set(engine.get_graph(gid).channels) == channels_before_spawn
        assert engine.get_graph(gid).parent_links[helper_id] == "lead"
        assert await asyncio.wait_for(next_reply("helper"), timeout=30) == "ack"
        helper_send = await GroupSendTool()._execute(
            {"to": "helper", "message": "ping helper"}, context=ctx
        )
        assert helper_send.error is None, helper_send.error
        assert json.loads(helper_send.output)["to"] == helper_id
        assert await asyncio.wait_for(next_reply("helper"), timeout=30) == "ack"

        # 6c. a file is named as the lead sees it: a member in the same folder gets
        # its full path, one elsewhere hears whose folder it is in.
        lead_agent, helper_agent = engine.get_creature("lead").agent, helper.agent
        home = Path(lead_agent.executor._working_dir)
        named = home / "notes" / "plan b.md"
        named.parent.mkdir(exist_ok=True)
        named.write_text("x", encoding="utf-8")
        lead_agent.known_files.load([[str(named), True]])
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        async def sent(text):
            res = await GroupSendTool()._execute(
                {"to": "helper", "message": text}, context=ctx
            )
            assert res.error is None, res.error
            assert await asyncio.wait_for(next_reply("helper"), timeout=30) == "ack"
            said = helper_agent.controller.conversation.get_messages()
            return next(
                m.get_text_content()
                for m in reversed(said)
                if m.role == "user" and text in m.get_text_content()
            )

        async def moves_to(folder):
            await wait_until(
                lambda: not helper_agent.in_turn,
                what="the helper to rest",
            )
            helper_agent.workspace.set(folder, persist=False)

        await moves_to(home)
        same = "[Known files with these names: plan b.md = notes/plan b.md]"
        assert same in await sent("look at plan b.md")
        await moves_to(elsewhere)
        there = f"[Files in the folder of lead: plan b.md = {named.as_posix()}]"
        assert there in await sent("look at plan b.md again")
        assert "[Files" not in await sent(f"open {named.as_posix()}")
        assert "[Files" not in await sent("nothing to open")

        reporter = await GroupAddNodeTool()._execute(
            {"config_path": str(helper_yaml), "name": "reporter"}, context=ctx
        )
        assert reporter.error is None, reporter.error
        reporter_id = json.loads(reporter.output)["creature_id"]
        assert not json.loads(reporter.output)["task_delivered"]
        wire = await GroupWireTool()._execute(
            {"action": "add", "from": "reporter", "to": "lead"}, context=ctx
        )
        assert wire.error is None, wire.error
        sent = await GroupSendTool()._execute(
            {"to": "reporter", "message": "report now"}, context=ctx
        )
        assert sent.error is None, sent.error

        async def wait_for_report():
            while True:
                history = await service.chat_history("lead")
                for message in history["messages"]:
                    if message.get("content") == "[output-wire from reporter] ack":
                        return
                await asyncio.sleep(0.01)

        await asyncio.wait_for(wait_for_report(), timeout=30)
        removed = await GroupWireTool()._execute(
            {
                "action": "remove",
                "from": "reporter",
                "edge_id": json.loads(wire.output)["edge_id"],
            },
            context=ctx,
        )
        assert removed.error is None, removed.error
        assert engine.list_output_wiring(reporter_id) == []
        await engine.remove_creature(reporter_id)

        # --- group_channel error paths — every rejection branch --------
        # At this point ``tasks`` + ``orders`` are both live in the graph.
        # create on an existing channel is rejected.
        dup_create = await GroupChannelTool()._execute(
            {"action": "create", "channel": "tasks"}, context=ctx
        )
        assert dup_create.error is not None
        assert "already exists" in dup_create.error
        # delete a channel that is not in the graph is rejected.
        bad_delete = await GroupChannelTool()._execute(
            {"action": "delete", "channel": "no_such_channel"}, context=ctx
        )
        assert bad_delete.error is not None
        assert "not in your graph" in bad_delete.error
        # wire with a bad direction is rejected.
        bad_dir = await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "tasks",
                "creature_id": worker_id,
                "direction": "sideways",
            },
            context=ctx,
        )
        assert bad_dir.error is not None
        assert "direction must be" in bad_dir.error
        # wire targeting a creature not in the group is rejected.
        bad_target = await GroupChannelTool()._execute(
            {
                "action": "wire",
                "channel": "tasks",
                "creature_id": "ghost_creature",
                "direction": "listen",
            },
            context=ctx,
        )
        assert bad_target.error is not None
        assert "there is no creature 'ghost_creature'" in bad_target.error
        # unwire a channel not in the graph is rejected.
        bad_unwire = await GroupChannelTool()._execute(
            {
                "action": "unwire",
                "channel": "no_such_channel",
                "creature_id": worker_id,
                "direction": "listen",
            },
            context=ctx,
        )
        assert bad_unwire.error is not None
        assert "'no_such_channel' does not exist in your graph" in bad_unwire.error
        # action + channel are both required.
        missing_args = await GroupChannelTool()._execute(
            {"action": "create", "channel": ""}, context=ctx
        )
        assert missing_args.error is not None
        assert "required" in missing_args.error

        # --- group_wire — direct output-wire edge add / remove ----------
        # group_wire adds a round-output edge from the caller; the edge id
        # round-trips back through remove.
        gw_add = await GroupWireTool()._execute(
            {"action": "add", "to": worker_id, "with_content": True}, context=ctx
        )
        assert gw_add.error is None, gw_add.error
        gw_edge_id = json.loads(gw_add.output)["edge_id"]
        assert gw_edge_id
        assert any(e["to"] == worker_id for e in engine.list_output_wiring("lead"))
        gw_rm = await GroupWireTool()._execute(
            {"action": "remove", "edge_id": gw_edge_id}, context=ctx
        )
        assert gw_rm.error is None, gw_rm.error
        assert json.loads(gw_rm.output)["removed"] is True
        assert engine.list_output_wiring("lead") == []
        # group_wire add without ``to`` is rejected; remove without
        # ``edge_id`` is rejected; an unknown action is rejected.
        gw_no_to = await GroupWireTool()._execute({"action": "add"}, context=ctx)
        assert gw_no_to.error is not None and "required" in gw_no_to.error
        gw_no_id = await GroupWireTool()._execute({"action": "remove"}, context=ctx)
        assert gw_no_id.error is not None and "required" in gw_no_id.error
        gw_bad = await GroupWireTool()._execute({"action": "frobnicate"}, context=ctx)
        assert gw_bad.error is not None

        # --- wire_creature "root" resolution + error branches -----------
        # The service's ``wire_creature`` with creature_id="root" resolves
        # to the graph's privileged creature (lead).
        await service.add_channel(gid, "rootchan", "root channel")
        await service.wire_creature(gid, "root", "rootchan", "listen")
        assert "rootchan" in engine.get_creature("lead").listen_channels
        # An unknown direction raises ValueError.
        with pytest.raises(ValueError):
            await service.wire_creature(gid, "lead", "rootchan", "diagonal")
        # Wiring a channel not in the graph raises KeyError.
        with pytest.raises(KeyError):
            await service.wire_creature(gid, "lead", "ghost_chan", "listen")
        # Wiring a creature not in the graph raises KeyError.
        with pytest.raises(KeyError):
            await service.wire_creature(gid, "ghost_creature", "rootchan", "listen")
        # Unwire the rootchan listen edge back off — the disabled branch.
        await service.wire_creature(gid, "lead", "rootchan", "listen", enabled=False)
        assert "rootchan" not in engine.get_creature("lead").listen_channels

        # --- module-options error branches on the privileged lead -------
        # ``get_module_options`` / ``set_module_options`` for an unknown
        # module type are rejected; ``toggle_module`` on a native tool the
        # creature does not have is a KeyError (404), and on an unknown
        # module type a ValueError.
        with pytest.raises(ValueError):
            await service.get_module_options("lead", "not_a_type", "x")
        with pytest.raises(ValueError):
            await service.set_module_options("lead", "bogus", "x", {})
        with pytest.raises(KeyError):
            await service.toggle_module("lead", "native_tool", "anything")
        with pytest.raises(ValueError):
            await service.toggle_module("lead", "bogus", "anything")
        # ``get_module_options`` for a missing native_tool raises KeyError.
        with pytest.raises(KeyError):
            await service.get_module_options("lead", "native_tool", "ghost_tool")

        # 7. group_control_node — pause and resume the
        # worker without removing it from the graph.
        stop_res = await GroupControlNodeTool()._execute(
            {"creature_id": worker_id, "action": "stop"}, context=ctx
        )
        assert stop_res.error is None, stop_res.error
        assert engine.get_creature(worker_id).is_running is False
        # double-stop is rejected.
        again = await GroupControlNodeTool()._execute(
            {"creature_id": worker_id, "action": "stop"}, context=ctx
        )
        assert again.error is not None and "not running" in again.error
        start_res = await GroupControlNodeTool()._execute(
            {"creature_id": worker_id, "action": "start"}, context=ctx
        )
        assert start_res.error is None, start_res.error
        assert engine.get_creature(worker_id).is_running is True
        # Nobody but the user stops a privileged node, itself included.
        deny_stop = await GroupControlNodeTool()._execute(
            {"creature_id": "lead", "action": "stop"}, context=ctx
        )
        assert "cannot stop yourself" in deny_stop.error

        # 7a. the user stops the lead while a new creature is still starting: it
        # goes again, and its name is free for the next try.
        begun = tmp_path / "begun"
        (tmp_path / "slow.py").write_text(
            "import asyncio\nfrom pathlib import Path\n"
            "from kohakuterrarium.modules.plugin.base import BasePlugin\n"
            "class Slow(BasePlugin):\n    name = 'slow'\n"
            "    async def on_load(self, context):\n"
            f"        Path({str(begun)!r}).touch()\n"
            "        await asyncio.Event().wait()\n",
            encoding="utf-8",
        )
        slow_yaml = tmp_path / "slow.yaml"
        slow_yaml.write_text(
            worker_yaml.read_text(encoding="utf-8")
            + "plugins:\n  - {name: slow, type: custom, module: ./slow.py, class: Slow}\n",
            encoding="utf-8",
        )
        members = set(engine.get_graph(gid).creature_ids)
        starting = asyncio.create_task(
            GroupAddNodeTool()._execute(
                {"config_path": str(slow_yaml), "name": "late", "task": "go"},
                context=ctx,
            )
        )
        await wait_until(begun.exists, what="the new creature to load its plugin")
        starting.cancel()
        await asyncio.wait({starting})
        assert starting.cancelled()
        assert set(engine.get_graph(gid).creature_ids) == members

        # 7b. the spawned worker leads its own team: its spawns, their
        # channels and nothing else. Its limits come down the line.
        await engine.set_spawn_budget("lead", first=2, ratio=0.5)
        worker_ctx = _ctx_for(service, worker_id)
        team = {}
        for name, spawner in (("scout", worker_id), ("runner", "scout")):
            made = await GroupAddNodeTool()._execute(
                {"config_path": str(helper_yaml), "name": name},
                context=_ctx_for(service, team.get(spawner, spawner)),
            )
            assert made.error is None, made.error
            team[name] = json.loads(made.output)["creature_id"]
        assert [spawn_limit(engine.get_creature(c)) for c in team.values()] == [1, 0]
        runner_tools = engine.get_creature(team["runner"]).agent.registry
        assert "group_add_node" not in runner_tools.list_tools()
        assert "group_status" in runner_tools.list_tools()
        refused = await GroupControlNodeTool()._execute(
            {"creature_id": helper_id, "action": "stop"}, context=worker_ctx
        )
        assert "not in your team" in refused.error
        assert engine.get_creature(helper_id).is_running is True
        made = await GroupChannelTool()._execute(
            {
                "action": "create",
                "channel": "team-room",
                "creatures": ["scout", "runner"],
                "closed": True,
            },
            context=worker_ctx,
        )
        assert made.error is None, made.error
        room = engine.get_graph(gid).channels["team-room"]
        assert (room.creator, room.closed) == (worker_id, True)
        join = {
            "action": "wire",
            "channel": "team-room",
            "creature_id": helper_id,
            "direction": "listen",
        }
        refused = await GroupChannelTool()._execute(
            join, context=_ctx_for(service, helper_id)
        )
        assert "closed" in refused.error and "`worker`" in refused.error
        # The privileged lead may act on creatures it did not spawn itself.
        joined = await GroupChannelTool()._execute(join, context=ctx)
        assert joined.error is None, joined.error
        gone = await GroupRemoveNodeTool()._execute(
            {"creature_id": team["scout"], "subtree": True}, context=worker_ctx
        )
        assert gone.error is None, gone.error
        assert not {*team.values()} & engine.get_graph(gid).creature_ids
        gone = await GroupChannelTool()._execute(
            {"action": "delete", "channel": "team-room"}, context=worker_ctx
        )
        assert gone.error is None, gone.error
        assert "team-room" not in engine.get_graph(gid).channels

        # 7a. Each of them opens the picture the user showed there, with its own `read`.
        for reader in ("lead", worker_id):
            agent = engine.get_creature(reader).agent
            told = await GroupChannelTool()._execute(
                {"action": "read", "channel": "orders", "limit": 50},
                context=agent.executor._build_tool_context(),
            )
            path = re.search(r"\[image map\.png: (.+)\]", told.output)[1]
            opened = await ReadTool().execute(
                {"path": path}, context=agent.executor._build_tool_context()
            )
            assert opened.error is None, opened.error
            assert _PICTURE in [getattr(part, "url", "") for part in opened.output]

        # 8. group_channel(action="unwire") then (action="delete").
        unwire_res = await GroupChannelTool()._execute(
            {
                "action": "unwire",
                "channel": "orders",
                "creature_id": worker_id,
                "direction": "listen",
            },
            context=ctx,
        )
        assert unwire_res.error is None, unwire_res.error
        assert "orders" not in engine.get_creature(worker_id).listen_channels
        del_res = await GroupChannelTool()._execute(
            {"action": "delete", "channel": "orders"}, context=ctx
        )
        assert del_res.error is None, del_res.error
        assert "orders" not in engine.get_graph(gid).channels
        # Both re-checked connectivity; the channel-less helper stays in the
        # group through its parent link.
        assert engine.get_creature(helper_id).graph_id == gid

        # A designed channel that happens to share the worker's name is a
        # real channel, not the worker's direct alias: the snapshot the
        # Studio sidebar and graph read must not flag it as direct.
        same_name = await GroupChannelTool()._execute(
            {"action": "create", "channel": "worker", "description": "ops talk"},
            context=ctx,
        )
        assert same_name.error is None, same_name.error
        lead_gid = engine.get_creature("lead").graph_id
        snap_graph = next(
            g
            for g in build_runtime_graph_snapshot_for(engine)["graphs"]
            if g["graph_id"] == lead_gid
        )
        snap_channels = {c["name"]: c for c in snap_graph["channels"]}
        assert snap_channels["worker"]["direct"] is False
        assert snap_channels["worker"]["description"] == "ops talk"
        assert not any(c["direct"] for c in snap_graph["channels"])
        await GroupChannelTool()._execute(
            {"action": "delete", "channel": "worker"}, context=ctx
        )

        # 9. remove — the unwires above left the worker channel-less, yet its
        # parent link kept it in the lead's group, so the tool can remove it.
        assert engine.get_creature(worker_id).graph_id == gid
        rm_res = await GroupRemoveNodeTool()._execute(
            {"creature_id": worker_id}, context=ctx
        )
        assert rm_res.error is None, rm_res.error
        assert json.loads(rm_res.output)["removed"] == worker_id
        assert worker_id not in service.engine
        assert {c.creature_id for c in await service.list_creatures()} == {
            "lead",
            helper_id,
        }
        assert engine.get_graph(gid).creature_ids == {"lead", helper_id}
        # The privileged node may NOT be removed via the tool.
        deny = await GroupRemoveNodeTool()._execute(
            {"creature_id": "lead"}, context=ctx
        )
        assert "cannot remove yourself" in deny.error
        # removing a creature not in the group is rejected.
        deny_ghost = await GroupRemoveNodeTool()._execute(
            {"creature_id": "ghost_creature"}, context=ctx
        )
        assert deny_ghost.error is not None

        # 10. permgate follows the spawn line: the lead asks before `write`, so
        # its child and grandchild ask too, each in its own name.
        lead_agent.plugins.enable("permgate")
        await lead_agent.plugins.load_pending()
        lead_agent.plugin_options.set("permgate", {"gated_tools": ["write"]})
        gated_yaml = tmp_path / "gated.yaml"
        gated_yaml.write_text(
            "name: gated\nsystem_prompt: You are gated.\n"
            "tool_format: bracket\ninput:\n  type: none\n"
            "output:\n  type: stdout\ntools:\n  - name: write\n"
            "plugins:\n  - name: permgate\n    options:\n"
            "      gated_tools: [bash]\n      allowlist: [write]\n",
            encoding="utf-8",
        )

        async def asked_by(creature_id):
            while True:
                infos = {c.creature_id: c for c in await service.list_creatures()}
                if infos[creature_id].turn["state"] == "waiting":
                    return infos[creature_id].name
                await asyncio.sleep(0.01)

        kid = await GroupAddNodeTool()._execute(
            {"config_path": str(gated_yaml), "name": "kid"}, context=ctx
        )
        assert kid.error is None, kid.error
        kid_id = json.loads(kid.output)["creature_id"]
        grandkid = await GroupAddNodeTool()._execute(
            {"config_path": str(gated_yaml), "name": "grandkid"},
            context=_ctx_for(service, kid_id),
        )
        assert grandkid.error is None, grandkid.error
        grandkid_id = json.loads(grandkid.output)["creature_id"]
        for creature_id, name, answer in (
            (kid_id, "kid", "deny"),
            (grandkid_id, "grandkid", "allow_once"),
        ):
            agent = engine.get_creature(creature_id).agent
            target = tmp_path / f"{name}.txt"
            agent.llm.script = [
                ScriptEntry(f"[/write]\n@@path={target}\nhello\n[write/]"),
                ScriptEntry("done"),
            ]
            agent.llm.call_count = 0
            turn = asyncio.create_task(
                engine.get_creature(creature_id).inject_input("write it")
            )
            assert await asyncio.wait_for(asked_by(creature_id), timeout=30) == name
            assert not target.exists()
            # Somebody watches the lead's page, so the question can be answered.
            assert agent.output_router.attended is True
            (question,) = agent.output_router.widgets.pending_replies
            agent.output_router.submit_reply(
                UIReply(event_id=question, action_id=answer)
            )
            await asyncio.wait_for(turn, timeout=30)
            assert target.exists() is (answer == "allow_once")
            saved = agent.session_store.state[f"{agent.config.name}:plugin_options"]
            assert saved["permgate"]["gated_tools"] == ["bash", "write"]
            assert saved["permgate"]["allowlist"] == []

        # "Always allow" answered to the child holds for the whole session: the
        # grandchild writes without a question.
        for creature_id, asks in ((kid_id, True), (grandkid_id, False)):
            agent = engine.get_creature(creature_id).agent
            target = tmp_path / f"{creature_id}-again.txt"
            agent.llm.script = [
                ScriptEntry(f"[/write]\n@@path={target}\nhello\n[write/]"),
                ScriptEntry("done"),
            ]
            agent.llm.call_count = 0
            turn = asyncio.create_task(
                engine.get_creature(creature_id).inject_input("write once more")
            )
            if asks:
                await asyncio.wait_for(asked_by(creature_id), timeout=30)
                (question,) = agent.output_router.widgets.pending_replies
                agent.output_router.submit_reply(
                    UIReply(event_id=question, action_id="allow_session")
                )
            await asyncio.wait_for(turn, timeout=30)
            assert target.exists()

        # A gate that asks about commands and files lets a creature read the room and
        # arrange who speaks there without a question.
        for change in (
            {"action": "create"},
            {"action": "wire", "creature_ids": [kid_id], "direction": "listen"},
        ):
            done = await GroupChannelTool()._execute(
                {"channel": "room", **change}, context=ctx
            )
            assert done.error is None, done.error
        kid = engine.get_creature(kid_id).agent
        kid.plugin_options.set(
            "permgate", {"gated_tools": [], "allowlist": [], "skip_unchanging": True}
        )
        for action in ("read", "wire"):
            call = f"@@action={action}\n@@channel=room\n@@direction=send"
            kid.llm.script = [
                ScriptEntry(f"[/group_channel]\n{call}\n[group_channel/]"),
                ScriptEntry("done"),
            ]
            kid.llm.call_count = 0
            await asyncio.wait_for(
                engine.get_creature(kid_id).inject_input(f"{action} the room"),
                timeout=30,
            )
            told = str(kid.controller.conversation.to_messages()[-2])
            assert "blocked" not in told
            assert ("Channel `room`" in told) is (action == "read")
        assert "room" in engine.get_creature(kid_id).send_channels

        await service.shutdown()

    async def test_auto_split_on_bridge_removal_then_auto_merge(
        self, make_service, tmp_path
    ):
        """The load-bearing topology workflow. A linear graph
        alice-bob-carol where bob is the sole bridge: removing bob
        auto-splits the graph into the exact surviving components, each
        with its own fresh environment. Then connecting across two
        graphs auto-merges them — union environment, single merged
        session store, ``parent_session_ids`` lineage recorded."""
        service = make_service()
        engine = service.engine

        # Build a chain: alice <-> bob <-> carol. bob bridges the two.
        alice = await service.add_creature(
            _agent_config("alice", tmp_path), creature_id="alice"
        )
        gid = alice.graph_id
        await service.add_creature(
            _agent_config("bob", tmp_path), graph_id=gid, creature_id="bob"
        )
        await service.add_creature(
            _agent_config("carol", tmp_path), graph_id=gid, creature_id="carol"
        )
        await service.add_channel(gid, "ab", "alice-bob link")
        await service.add_channel(gid, "bc", "bob-carol link")
        await service.connect("alice", "bob", channel="ab")
        await service.connect("bob", "carol", channel="bc")
        assert len(await service.list_graphs()) == 1  # one connected graph
        env_before = engine._environments[gid]
        # The group's cap, a channel carol owns and one bob owns.
        engine.get_graph(gid).max_creatures = 8
        for name, owner in (("notes", "carol"), ("bobs", "bob")):
            await engine.add_channel(gid, name, creator=owner, closed=True)
            await service.wire_creature(gid, "carol", name, "listen")

        def owners(current_store):
            manifest = load_manifest(current_store)
            assert manifest.max_creatures == 8
            return {c.name: c.creator for c in manifest.channels if c.closed}

        # Attach a session store so the split has lineage to copy.
        store = SessionStore(tmp_path / "sessions" / f"{gid}.kohakutr")
        store.init_meta(
            session_id=gid,
            config_type="terrarium",
            config_path="",
            pwd=str(tmp_path),
            agents=["alice", "bob", "carol"],
        )
        store.meta["name"] = "Harbour"
        await service.engine.attach_session(gid, store)

        # --- AUTO-SPLIT: remove the bridge creature -------------------
        for name in ("alice", "carol"):
            store.append_event(
                name, "user_message", {"content": f"before {name}"}, turn_index=1
            )
        canonical = {}
        for name in ("alice", "carol"):
            stamp = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
            _, anchor = store.append_event(name, "assistant_round_start", {}, **stamp)
            store.append_event(
                name, "text_chunk", {"content": "pre-hook display"}, **stamp
            )
            canonical[name] = {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": f"post-hook {name}"},
                    {
                        "type": "file",
                        "file": {
                            "name": f"{name}.txt",
                            "content": f"canonical-only {name}",
                        },
                        "extension": {"nested": [name]},
                    },
                ],
                "provider_state": {"signature": name},
            }
            store.append_event(
                name,
                "assistant_message",
                {"round_start_event_id": anchor, "message": canonical[name]},
                **stamp,
            )

        # Each side keeps the pearls of the creatures it holds.
        for name in ("alice", "carol"):
            artifact = f"canvas_images/{name}/a.png"
            store.write_artifact(artifact, name.encode())
            pearl = new_version(
                f"i_{name}",
                "image",
                f"{name}.png",
                artifact,
                media_type="image/png",
            )
            store.append_event(name, "pearl_version", pearl, **stamp)

        async def assert_pearl_kept(name):
            (pearl,) = (await service.list_pearls(name))["pearls"]
            assert pearl["pearl_id"] == f"i_{name}"
            (version,) = pearl["versions"]
            found = await service.read_pearl_content(
                name, pearl_id=pearl["pearl_id"], version_id=version["version_id"]
            )
            assert found["content"] == name.encode()

        def assert_canonical_replay(current_store, name, after=False):
            raw = current_store.get_events(name)
            starts = [
                event["event_id"]
                for event in raw
                if event["type"] == "assistant_round_start"
            ]
            end = next(event for event in raw if event["type"] == "assistant_message")
            assert end["round_start_event_id"] == starts[0]
            messages = replay_conversation(
                normalize_resumable_events(raw),
                branch_view={1: 1, 2: 1} if after else {1: 1},
            )
            expected = [{"role": "user", "content": f"before {name}"}, canonical[name]]
            if after:
                expected.append({"role": "user", "content": f"after {name}"})
            assert messages == expected

        store.flush()
        events: list = []
        collector = await _events(service, events)
        await service.remove_creature("bob")
        await wait_until(lambda: _has(events, EventKind.TOPOLOGY_CHANGED))
        collector.cancel()

        # bob is gone; the graph fragmented into exactly two graphs:
        # {alice} and {carol}, each a singleton (their bridge left).
        graphs = await service.list_graphs()
        assert len(graphs) == 2
        members = sorted(sorted(g.creature_ids) for g in graphs)
        assert members == [["alice"], ["carol"]]
        alice_info = await service.get_creature_info("alice")
        carol_info = await service.get_creature_info("carol")
        assert alice_info.graph_id != carol_info.graph_id
        await assert_pearl_kept("alice")
        await assert_pearl_kept("carol")
        # Each surviving component got its OWN environment object: one
        # keeps the original graph_id + env, the other is fresh.
        env_alice = engine._environments[alice_info.graph_id]
        env_carol = engine._environments[carol_info.graph_id]
        assert env_alice is not env_carol
        assert env_before in (env_alice, env_carol)  # reused by one survivor
        # A split EngineEvent fired with both new graph ids.
        split_evs = [
            ev
            for ev in events
            if ev.kind == EventKind.TOPOLOGY_CHANGED
            and ev.payload.get("kind") == "split"
        ]
        assert len(split_evs) == 1
        assert set(split_evs[0].payload["new_graph_ids"]) == {
            alice_info.graph_id,
            carol_info.graph_id,
        }
        # Session-store split: each survivor's graph has its own store
        # carrying the pre-split session as a parent.
        store_alice = engine._session_stores[alice_info.graph_id]
        store_carol = engine._session_stores[carol_info.graph_id]
        assert store_alice is not store_carol
        assert store_alice.meta["parent_session_ids"] == [gid]
        assert store_carol.meta["parent_session_ids"] == [gid]
        # The part that keeps the id keeps the name; the other says who is in it.
        parts = {alice_info.graph_id: "alice", carol_info.graph_id: "carol"}
        for part, own in ((alice_info, store_alice), (carol_info, store_carol)):
            called = "Harbour" if part.graph_id == gid else f"Harbour · {part.name}"
            assert own.meta["name"] == called
        rows = (await service.runtime_graph_snapshot())["graphs"]
        away = next(key for key in parts if key != gid)
        shown = {row["graph_id"]: row["name"] for row in rows}
        assert shown[away] == f"Harbour · {parts[away]}"
        # Each half keeps the cap; a channel of the removed bob has no owner.
        assert owners(store_alice) == {}
        assert owners(store_carol) == {"notes": "carol", "bobs": None}
        assert_canonical_replay(store_alice, "alice")
        assert_canonical_replay(store_carol, "carol")
        store_alice.append_event(
            "alice", "user_message", {"content": "after alice"}, turn_index=2
        )
        store_carol.append_event(
            "carol", "user_message", {"content": "after carol"}, turn_index=2
        )

        # --- AUTO-MERGE: connect across the two graphs ----------------
        merge_res = await service.connect("alice", "carol", channel="reunite")
        assert merge_res.delta_kind == "merge"
        # Invariant: graph == connected component → back to ONE graph.
        graphs = await service.list_graphs()
        assert len(graphs) == 1
        assert graphs[0].creature_ids == {"alice", "carol"}
        # Both creatures now share one graph_id and one environment.
        a2 = await service.get_creature_info("alice")
        c2 = await service.get_creature_info("carol")
        assert a2.graph_id == c2.graph_id
        merged_env = engine._environments[a2.graph_id]
        assert engine._environments[c2.graph_id] is merged_env
        assert merged_env.shared_channels.get("reunite") is not None
        # Merged session store: one store on the surviving graph, with
        # lineage pointing back at BOTH pre-merge graphs.  The store may
        # reuse the kept-side's existing wrapper when the kept graph's
        # on-disk file IS the merge target file — opening a fresh
        # wrapper there would duplicate the kept side's rows.  Either
        # way, it must carry merge lineage in its meta.
        merged_store = engine._session_stores[a2.graph_id]
        assert set(merged_store.meta["parent_session_ids"]) == {
            store_alice.session_id,
            store_carol.session_id,
        }
        assert "merged_at" in merged_store.meta
        assert merged_store.meta["name"] == "Harbour"
        assert owners(merged_store) == {"notes": "carol", "bobs": None}
        for name in ("alice", "carol"):
            assert [
                event["content"]
                for event in merged_store.get_events(name)
                if event["type"] == "user_message"
            ] == [f"before {name}", f"after {name}"]
        assert merged_store.meta["format_version"] == FORMAT_VERSION
        for name in ("alice", "carol"):
            assert_canonical_replay(merged_store, name, after=True)
            await assert_pearl_kept(name)

        # --- AUTO-SPLIT via disconnect (the other split trigger) -------
        # The merged graph has exactly one channel (``reunite``) joining
        # alice and carol. ``disconnect`` removes that edge → the
        # component fragments again into two singletons, each with a
        # fresh per-side environment and a per-side session store whose
        # lineage points back at the merged store.
        # Both keep recording while the session is copied off the loop.
        splitting = asyncio.create_task(
            service.disconnect("alice", "carol", channel="reunite")
        )
        during = {"alice": [], "carol": []}
        while not splitting.done():
            for name, notes in during.items():
                notes.append(len(notes))
                engine.get_creature(name).agent.session_store.append_event(
                    name, "probe_note", {"n": notes[-1]}
                )
            await asyncio.sleep(0.001)
        disc = await splitting
        assert disc.delta_kind == "split"
        assert "reunite" in disc.channels
        graphs = await service.list_graphs()
        assert len(graphs) == 2
        members = sorted(sorted(g.creature_ids) for g in graphs)
        assert members == [["alice"], ["carol"]]
        a3 = await service.get_creature_info("alice")
        c3 = await service.get_creature_info("carol")
        assert a3.graph_id != c3.graph_id
        post_store_alice = engine._session_stores[a3.graph_id]
        post_store_carol = engine._session_stores[c3.graph_id]
        assert post_store_alice is not post_store_carol
        assert post_store_alice.meta["parent_session_ids"] == [merged_store.session_id]
        assert post_store_carol.meta["parent_session_ids"] == [merged_store.session_id]
        assert_canonical_replay(post_store_alice, "alice", after=True)
        assert_canonical_replay(post_store_carol, "carol", after=True)
        for name, own in (("alice", post_store_alice), ("carol", post_store_carol)):
            notes = [e["n"] for e in own.get_events(name) if e["type"] == "probe_note"]
            assert len(notes) > 1 and notes == during[name]
        # The post-split environments are distinct, freshly minted.
        assert (
            engine._environments[a3.graph_id] is not engine._environments[c3.graph_id]
        )
        # status_snapshot still sees both creatures, now in two graphs.
        snap = await service.status_snapshot()
        assert set(snap["creatures"]) == {"alice", "carol"}
        assert len(snap["graphs"]) == 2

        # A cold restart through either pre-merge file must restore the newest
        # complete graph, not resurrect a standalone creature's stale snapshot.
        restart_dir = tmp_path / "cold-restart"
        original_paths = []
        expected_histories = {}
        expected_plugin_state = {"reader": 7, "writer": 9}

        def plugin_context(creature, *, owner=None):
            return PluginContext(
                agent_name=owner or creature.name,
                _host_agent=creature.agent,
                _plugin_name="workflow:progress",
            )

        async with Terrarium(session_dir=restart_dir) as before_restart:
            workers = []
            # Ids sort against the order in which the creatures are added.
            for name, cid in (("reader", "z_reader"), ("writer", "a_writer")):
                worker = await before_restart.add_creature(
                    _agent_config(name, tmp_path),
                    start=True,
                    io="headless",
                    creature_id=cid,
                )
                workers.append(worker)
                original_paths.append(
                    before_restart._session_stores[worker.graph_id].path
                )
                await worker.run("before merging", timeout=30)
                user_index = next(
                    index
                    for index, message in enumerate(
                        worker.agent.controller.conversation.to_messages()
                    )
                    if message["role"] == "user"
                )
                assert await worker.agent.edit_and_rerun(
                    user_index, "sibling before merging"
                )
                await worker.agent.inject_input(
                    "original continuation", branch_view={1: 1}
                )
                expected_histories[worker.config.name] = _dialogue(worker)
                plugin_context(worker).set_state("count", expected_plugin_state[name])
            workers[1].agent.session_store.state["plugin:workflow:progress:legacy"] = 99
            connected = await before_restart.connect(*workers, channel="team")
            current_path = before_restart._session_stores[connected.graph_id].path
            for left in set(original_paths) - {current_path}:
                _assert_ended_and_free(left)
            expected_ids = [worker.creature_id for worker in workers]
            merged_graph = before_restart.get_graph(connected.graph_id)
            assert list(merged_graph.creature_ids) == expected_ids
            for worker in workers:
                assert (
                    plugin_context(worker).get_state("count")
                    == expected_plugin_state[worker.name]
                )
                assert plugin_context(worker).get_state("legacy") is None
        for old_path in original_paths:
            assert resolve_resume_path(old_path) == Path(current_path)
            restored = await Terrarium.resume(old_path)
            async with restored:
                assert [
                    c.creature_id for c in restored.list_creatures()
                ] == expected_ids
                resumed_graph = restored.get_graph(connected.graph_id)
                assert list(resumed_graph.creature_ids) == expected_ids
                for worker in restored.list_creatures():
                    assert _dialogue(worker) == expected_histories[worker.config.name]
                    assert worker.agent._turn_index == 2
                    assert plugin_context(worker).get_state("count") == (
                        expected_plugin_state[worker.name]
                    )
                # Repeated resume attaches to the existing canonical graph.
                assert await restored.adopt_session(old_path) == connected.graph_id
                assert len(restored.list_creatures()) == 2
        # The parts go into another folder than the file they come from.
        async with Terrarium(session_dir=tmp_path / "parts") as merged:
            await merged.adopt_session(current_path)
            members = sorted(merged.list_creatures(), key=lambda c: c.config.name)
            for member in members:
                await member.run("latest after merging", timeout=30)
                expected_histories[member.config.name] = _dialogue(member)
            disconnected = await merged.disconnect(*members, channel="team")
            assert disconnected.delta_kind == "split"
            split_paths = {
                member.config.name: merged._session_stores[member.graph_id].path
                for member in members
            }
            _assert_ended_and_free(current_path)
            for member in members:
                assert (
                    plugin_context(member).get_state("count")
                    == expected_plugin_state[member.name]
                )
        for name, path in split_paths.items():
            cold = await Terrarium.resume(path)
            async with cold:
                member = next(c for c in cold.list_creatures() if c.config.name == name)
                assert _dialogue(member) == expected_histories[name]
                assert (
                    plugin_context(member).get_state("count")
                    == expected_plugin_state[name]
                )
                plugin_context(member).set_state(
                    "count", expected_plugin_state[name] * 10
                )
                await member.run("after split resume", timeout=30)
                assert [
                    message["content"]
                    for message in member.agent.controller.conversation.to_messages()
                    if message["role"] == "user"
                ] == [
                    "before merging",
                    "original continuation",
                    "latest after merging",
                    "after split resume",
                ]

        # Where the divided file lies, which nobody may write into any more.
        async with Terrarium(session_dir=restart_dir) as reunited:
            for path in split_paths.values():
                await reunited.adopt_session(path)
            reader, writer = sorted(reunited.list_creatures(), key=lambda c: c.name)
            plugin_context(reader, owner="writer").set_state("count", -1)
            plugin_context(reader, owner="writer").set_state("stale", True)
            plugin_context(writer, owner="reader").set_state("count", -2)
            # What each side recorded beside its events joins the new store.
            for member in (reader, writer):
                own = member.agent.session_store
                own.save_channel_message(
                    f"{member.name}-notes", {"sender": member.name, "content": "kept"}
                )
                run = own.next_subagent_run(member.name, "explore")
                own.save_subagent(
                    member.name,
                    "explore",
                    run,
                    {"job_id": f"{member.name}-job"},
                    [{"role": "user", "content": f"look for {member.name}"}],
                )
                own.write_artifact(f"{member.name}.txt", member.name.encode())
                member.agent.session.scratchpad.set("owner", member.name)
                await member.run("compact what precedes this", timeout=30)
                manager = member.agent.compact_manager
                assert manager.trigger_compact()
                await asyncio.wait_for(manager.wait_for_current(), 30)
                assert manager._compact_count == 1
            compacted_histories = {m.name: _dialogue(m) for m in (reader, writer)}
            assert not any(
                message["content"] == "before merging"
                for history in compacted_histories.values()
                for message in history
            )

            def raw_replay(member):
                recorded = member.agent.session_store.get_events(member.name)
                return replay_conversation(
                    normalize_resumable_events(recorded),
                    branch_view=live_branch_path(member.agent),
                )

            raw_histories = {m.name: raw_replay(m) for m in (reader, writer)}
            result = await reunited.connect(reader, writer, channel="team-again")
            reunited_store = reunited._session_stores[result.graph_id]
            reunited_path = reunited_store.path
            for member in (reader, writer):
                name = member.name
                assert raw_replay(member) == raw_histories[name]
                assert reunited_store.get_channel_messages(f"{name}-notes")
                own = reunited_store.find_subagent_run(f"{name}-job", parent=name)
                assert reunited_store.load_subagent_conversation(
                    name, "explore", own["run"]
                ) == [{"role": "user", "content": f"look for {name}"}]
                artifact = reunited_store.artifacts_dir / f"{name}.txt"
                assert artifact.read_text() == name
            assert plugin_context(reader).get_state("count") == 70
            assert plugin_context(writer).get_state("count") == 90
            assert plugin_context(writer).get_state("stale") is None
        async with await Terrarium.resume(reunited_path) as cold:
            assert [m.name for m in cold.list_creatures()] == ["reader", "writer"]
            for member in cold.list_creatures():
                assert _dialogue(member) == compacted_histories[member.name]
                assert member.agent.session.scratchpad.get("owner") == member.name
                assert member.agent.compact_manager._compact_count == 1
                assert plugin_context(member).get_state("count") == (
                    expected_plugin_state[member.name] * 10
                )

        # Without an autosession directory, only the retained child persists.
        async with Terrarium(
            drive_config=DriveRuntimeConfig(enabled=False)
        ) as explicit:
            pair = [
                await explicit.add_creature(
                    _agent_config(name, tmp_path),
                    start=True,
                    io="headless",
                    session=False,
                )
                for name in ("left", "right")
            ]
            await explicit.connect(*pair, channel="manual")
            await explicit.attach_session(
                pair[0].graph_id, tmp_path / "manual.kohakutr"
            )
            original = pair[0].agent.session_store
            await explicit.disconnect(*pair, channel="manual")
            retained = next(c for c in pair if c.graph_id in explicit._session_stores)
            detached = next(c for c in pair if c is not retained)
            assert detached.agent.session_store is None
            await detached.run("without persistence", timeout=30)
            assert "without persistence" not in str(original.get_events(detached.name))
            await retained.run("with persistence", timeout=30)
            assert any(
                e.get("content") == "with persistence"
                for e in original.get_events(retained.name)
            )
        await exercise_team_notes(tmp_path / "team-notes")

    async def test_split_drive_lifecycle_no_repo_race(
        self, make_service, tmp_path, monkeypatch
    ):
        """Regression: a Drive-default-on split must not open a second store at
        the parent's live path, nor let a barrier-gated reconcile race the
        repository teardown.

        Two lifecycle bugs collided here. (1) The largest split child keeps the
        original graph_id, so its target file equals the parent's still-open
        ``<gid>.kohakutr``; ``apply_split`` used to open a SECOND ``SessionStore``
        there, duplicating events and racing the live connection
        (``SQLite error: disk I/O error`` under WAL). (2) an in-flight
        ``_reconcile_when_ready`` task was not drained before the split rebound
        the graph's Drive repository, so it started a manager on a shut executor
        (``DriveRepositoryClosedError``). This drives a real split with an
        in-flight reconcile forced and asserts NEITHER escapes."""
        service = make_service()
        engine = service.engine

        alice = await service.add_creature(
            _agent_config("alice", tmp_path), creature_id="alice"
        )
        gid = alice.graph_id
        await service.add_creature(
            _agent_config("bob", tmp_path), graph_id=gid, creature_id="bob"
        )
        await service.add_creature(
            _agent_config("carol", tmp_path), graph_id=gid, creature_id="carol"
        )
        await service.add_channel(gid, "ab", "")
        await service.add_channel(gid, "bc", "")
        await service.connect("alice", "bob", channel="ab")
        await service.connect("bob", "carol", channel="bc")

        # Attach the session at exactly ``<gid>.kohakutr`` so the largest split
        # child's target path equals the parent's live path (the collision case).
        store = SessionStore(tmp_path / "sessions" / f"{gid}.kohakutr")
        store.init_meta(
            session_id=gid,
            config_type="terrarium",
            config_path="",
            pwd=str(tmp_path),
            agents=["alice", "bob", "carol"],
        )
        await engine.attach_session(gid, store)
        for _ in range(20):  # settle: managers started, initial reconciles done
            await asyncio.sleep(0)

        # Detect the double-open: a fresh split store minted at the parent's own
        # live path (would duplicate events + race the open connection).
        parent_live = str(store.path)
        collisions: list[str] = []
        orig_split = _session_coord.split_session_store

        def _probe_split(old_store, new_paths, *args):
            for p in new_paths:
                if str(p) == parent_live:
                    collisions.append(str(p))
            return orig_split(old_store, new_paths, *args)

        monkeypatch.setattr(_session_coord, "split_session_store", _probe_split)

        # Capture any orphaned-task crash (the reconcile racing a closed repo).
        loop_errors: list[BaseException] = []
        loop = asyncio.get_running_loop()
        prev_handler = loop.get_exception_handler()

        def _handler(lp, context):
            exc = context.get("exception")
            if exc is not None:
                loop_errors.append(exc)

        loop.set_exception_handler(_handler)

        # Widen the reconcile window: slow the Drive repo's worker hops so a
        # freshly scheduled reconcile is suspended inside ``manager.start`` when
        # the split tears its repository down.
        slow = {"on": False}
        orig_run = SqliteDriveRepository._run

        async def _slow_run(self, fn):
            if slow["on"]:
                await asyncio.sleep(0.02)
            return await orig_run(self, fn)

        monkeypatch.setattr(SqliteDriveRepository, "_run", _slow_run)

        try:
            slow["on"] = True
            engine._drive_runtime.schedule_reconcile(engine.get_creature("alice"))
            engine._drive_runtime.schedule_reconcile(engine.get_creature("carol"))
            await asyncio.sleep(0.005)  # let reconciles suspend inside start()

            await service.remove_creature("bob")

            for _ in range(30):  # let any orphaned task resume + (pre-fix) crash
                await asyncio.sleep(0.01)
        finally:
            loop.set_exception_handler(prev_handler)
            slow["on"] = False

        # Fix A: no second store opened at the parent's live path.
        assert collisions == []
        # Fix A: the child keeping the original graph_id reuses the live parent
        # store object in place (not a re-opened duplicate).
        assert engine._session_stores[gid] is store
        # Fix B: no reconcile crashed against a torn-down repository.
        closed = [e for e in loop_errors if isinstance(e, DriveRepositoryClosedError)]
        assert closed == [], f"reconcile raced repo teardown: {closed}"
        assert loop_errors == [], f"unexpected orphaned-task errors: {loop_errors}"

        # The split still produced the correct topology + lineage.
        graphs = await service.list_graphs()
        assert len(graphs) == 2
        members = sorted(sorted(g.creature_ids) for g in graphs)
        assert members == [["alice"], ["carol"]]
        alice_gid = (await service.get_creature_info("alice")).graph_id
        carol_gid = (await service.get_creature_info("carol")).graph_id
        assert engine._session_stores[alice_gid].meta["parent_session_ids"] == [gid]
        assert engine._session_stores[carol_gid].meta["parent_session_ids"] == [gid]

        def drive_tasks():
            running = [task.get_coro().__qualname__ for task in asyncio.all_tasks()]
            return [name for name in running if "Dispatcher" in name]

        # What still ran after the end would read the Drives of a closed file.
        assert drive_tasks()
        await service.shutdown()
        assert drive_tasks() == []

    @pytest.mark.timeout(120)
    async def test_hotplug_into_running_session_then_stop(self, make_service, tmp_path):
        """Hot-plug workflow: a session is already running with one
        creature; a second is added into the SAME graph at runtime
        (``add_creature(graph_id=...)``), wired in, used, then the
        whole session is stopped via the Protocol."""
        service = make_service()
        engine = service.engine

        # A running solo session.
        host = await service.add_creature(
            _agent_config("host", tmp_path),
            creature_id="host",
            is_privileged=True,
        )
        gid = host.graph_id
        assert engine.get_creature("host").is_running is True

        # Failed replacement must leave the live session writable. Reattaching
        # the same path must retain its writer before another creature joins.
        session_path = tmp_path / "hotplug.kohakutr"
        await engine.attach_session(gid, session_path)
        original_store = engine._session_stores[gid]
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("block", encoding="utf-8")
        with pytest.raises(OSError):
            await engine.attach_session(gid, blocker / "session.kohakutr")
        assert engine._session_stores[gid] is original_store
        assert not original_store._closed
        await engine.attach_session(gid, session_path.resolve().as_uri())
        assert engine._session_stores[gid] is original_store

        # Hot-plug a second creature into the live graph — it joins the
        # existing graph rather than minting a new one.
        helper = await service.add_creature(
            _agent_config("helper", tmp_path),
            graph_id=gid,
            creature_id="helper",
        )
        assert helper.graph_id == gid
        assert engine.get_creature("helper").is_running is True
        graphs = await service.list_graphs()
        assert len(graphs) == 1  # still ONE graph, now two creatures
        assert graphs[0].creature_ids == {"host", "helper"}

        assert engine.get_creature("helper").agent.session_store is original_store
        assert engine.get_creature("host").agent.session_store is original_store
        replacement_path = tmp_path / "hotplug-replaced.kohakutr"
        await engine.attach_session(gid, replacement_path)
        replacement = engine._session_stores[gid]
        assert replacement is not original_store and original_store._closed
        assert gid in engine._owned_sessions
        assert engine.get_creature("helper").agent.session_store is replacement
        assert engine.get_creature("host").agent.session_store is replacement

        # Wire a channel and broadcast — the hot-plugged creature is a
        # first-class graph member, its listen wiring works at once.
        await service.add_channel(gid, "relay", "host-helper relay")
        await service.connect("host", "helper", channel="relay")
        assert (await service.get_creature_info("helper")).listen_channels == ("relay",)
        env = engine._environments[gid]
        relay = env.shared_channels.get("relay")
        await relay.send(ChannelMessage(sender="host", content="ping"))
        assert relay.history[-1].content == "ping"
        assert set(relay._subscribers) == {"helper_relay"}

        # status_snapshot — the engine-wide roll-up the Protocol
        # exposes (matches Terrarium.status() with no args).
        snap = await service.status_snapshot()
        assert snap["running"] is True
        assert set(snap["creatures"]) == {"host", "helper"}
        assert snap["graphs"][gid]["creature_ids"] == ["host", "helper"]
        assert snap["graphs"][gid]["channels"] == ["relay"]

        # stop_creature pauses the helper without removing it — it stays
        # a graph member, just not running. start_creature resumes it.
        await service.stop_creature("helper")
        assert engine.get_creature("helper").is_running is False
        assert {c.creature_id for c in await service.list_creatures()} == {
            "host",
            "helper",
        }  # still in the graph
        await service.start_creature("helper")
        assert engine.get_creature("helper").is_running is True

        # runtime_graph_snapshot — the normalized per-graph editor view.
        # One graph, both creatures, the ``relay`` channel.
        rgs = await service.runtime_graph_snapshot()
        rg_graphs = {g["graph_id"]: g for g in rgs["graphs"]}
        assert gid in rg_graphs
        assert {c["name"] for c in rg_graphs[gid]["creatures"]} == {"host", "helper"}
        assert {c["name"] for c in rg_graphs[gid]["channels"]} == {"relay"}
        # Each graph in the snapshot is tagged with the node id.
        assert rg_graphs[gid]["node_id"] == service.node_id
        # It names the saved session the graph records into, and that name
        # reads back the store's summary through the viewer payload.
        assert rg_graphs[gid]["session_name"] == "hotplug-replaced"
        replacement.meta["summary"] = {"text": "Relaying pings", "source": "llm"}
        digest = build_exchanges_payload(replacement, rg_graphs[gid]["session_name"])
        assert (digest["session_name"], digest["summary"]) == (
            "hotplug-replaced",
            "Relaying pings",
        )

        # attach_policies — what live streams the host advertises. The
        # base policies are always present; with a wired channel in the
        # graph ``observer`` is added.
        host_policies = await service.attach_policies("host")
        assert "log" in host_policies and "trace" in host_policies
        assert "observer" in host_policies
        with pytest.raises(KeyError):
            await service.attach_policies("ghost")
        # session_attach_policies — graph-level; a privileged creature in
        # the graph means ``io`` is offered.
        sess_policies = await service.session_attach_policies(gid)
        assert "io" in sess_policies
        assert "observer" in sess_policies

        # stop_graph stops every creature in the graph in one call
        # (without removing them) — they remain graph members.
        await engine.stop_graph(gid)
        assert engine.get_creature("host").is_running is False
        assert engine.get_creature("helper").is_running is False
        assert len(await service.list_graphs()) == 1

        # Stop the whole session: remove every creature in the graph
        # (what lifecycle.stop_session does); the engine drops the
        # graph once its last creature leaves.
        for cid in list(graphs[0].creature_ids):
            await service.remove_creature(cid)
        assert await service.list_creatures() == ()
        assert await service.list_graphs() == ()

        await service.shutdown()

    async def test_apply_recipe_promotes_privileged_root(
        self, make_service, tmp_path, patched_llm
    ):
        """Recipe workflow: applying a ``TerrariumConfig`` with a
        ``root:`` builds every creature into one graph, auto-declares
        per-creature direct channels + ``report_to_root``, and the
        ``root`` keyword promotes its creature to a privileged node
        wired as listener on every channel — the
        ``lifecycle.start_terrarium`` path (it calls
        ``engine.apply_recipe``)."""
        service = make_service()
        engine = service.engine

        # ``CreatureConfig`` / ``RootConfig`` carry raw agent-config
        # dicts — the in-recipe shape ``load_terrarium_config`` builds.
        def _cfg(name: str) -> dict:
            return {
                "name": name,
                "llm": "test/scripted",
                "model": "scripted-model",
                "provider": "test",
                "system_prompt": f"You are {name}.",
                "tool_format": "bracket",
                "input": {"type": "none"},
                "output": {"type": "stdout"},
            }

        recipe = TerrariumConfig(
            name="research-team",
            creatures=[
                CreatureConfig(
                    name="scout",
                    config_data=_cfg("scout"),
                    base_dir=tmp_path,
                    listen_channels=["findings"],
                    send_channels=["findings"],
                ),
                CreatureConfig(
                    name="writer",
                    config_data=_cfg("writer"),
                    base_dir=tmp_path,
                    listen_channels=["findings"],
                    output_log=True,
                ),
            ],
            channels=[ChannelConfig(name="findings", channel_type="broadcast")],
            root=RootConfig(
                config_data=_cfg("root"), base_dir=tmp_path, output_log=True
            ),
        )

        graph = await engine.apply_recipe(recipe)
        gid = graph.graph_id
        assert engine.get_creature("root").output_log is not None
        assert engine.get_creature("scout").output_log is None

        # Every creature landed in ONE graph: the two workers + root.
        assert graph.creature_ids == {"scout", "writer", "root"}
        # Declared channel + per-creature direct channels + report_to_root.
        assert "findings" in graph.channels
        assert "scout" in graph.channels and "writer" in graph.channels
        assert "report_to_root" in graph.channels
        # Only the per-creature channels are flagged direct, in the engine
        # and in the runtime-graph snapshot the frontend renders from.
        assert {n for n, c in graph.channels.items() if c.direct} == {
            "scout",
            "writer",
        }
        snap_graph = next(
            g
            for g in build_runtime_graph_snapshot_for(engine)["graphs"]
            if g["graph_id"] == gid
        )
        assert {c["name"] for c in snap_graph["channels"] if c["direct"]} == {
            "scout",
            "writer",
        }

        # The ``root:`` keyword promoted its creature to a privileged
        # node — it has the privilege flag AND the group_* surface.
        root_info = await service.get_creature_info("root")
        assert root_info.is_privileged is True
        root_agent = engine.get_creature("root").agent
        assert "group_channel" in root_agent.registry.list_tools()
        assert "group_add_node" in root_agent.registry.list_tools()
        # Workers are NOT privileged.
        assert (await service.get_creature_info("scout")).is_privileged is False
        assert (await service.get_creature_info("writer")).is_privileged is False

        # assign_root wired the root as listener on every channel and
        # gave every other creature a send edge on report_to_root.
        assert "findings" in graph.listen_edges["root"]
        assert "report_to_root" in graph.listen_edges["root"]
        assert "report_to_root" in graph.send_edges["scout"]
        assert "report_to_root" in graph.send_edges["writer"]
        # The recipe's own declared listen/send wiring is honored too.
        assert "findings" in graph.send_edges["scout"]
        assert "findings" in graph.listen_edges["writer"]
        # Every creature was started by the recipe.
        for cid in ("scout", "writer", "root"):
            assert engine.get_creature(cid).is_running is True

        # A broadcast on ``findings`` is read by every listener but its sender
        # (scout + writer by recipe wiring, root by assign_root).
        creatures = {cid: engine.get_creature(cid) for cid in graph.creature_ids}

        def readers(text: str) -> set[str]:
            return {
                cid for cid, c in creatures.items() if text in str(c.agent.llm.call_log)
            }

        async def read_by(text: str) -> set[str]:
            await wait_until(
                lambda: len(readers(text)) == 2
                and not any(c.agent.is_processing for c in creatures.values())
            )
            return readers(text)

        env = engine._environments[gid]
        findings = env.shared_channels.get("findings")
        await findings.send(ChannelMessage(sender="scout", content="@all found it"))
        assert findings.history[-1].content == "@all found it"
        assert await read_by("found it") == {"writer", "root"}

        # The privileged ``root`` has no send edge and sends on each channel at
        # once; only those the recipe wired as listeners get it.
        root = engine.get_creature("root")
        assert graph.send_edges["root"] == set()
        first = await SendChannelTool()._execute(
            {"channel": "findings", "message": "@all look here"},
            context=ToolContext(
                agent_name="root",
                creature_id="root",
                session=None,
                working_dir=tmp_path,
                environment=env,
            ),
        )
        assert first.error is None, first.error
        assert root.send_channels == [] and graph.send_edges["root"] == set()
        assert await read_by("look here") == {"scout", "writer"}
        await engine._runtime_prompt.refresh_creature(root)
        prompt = root.agent.get_system_prompt()
        assert "You may send on every channel of the group" in prompt

        # --- per-creature ops the Protocol exposes to Studio -------------
        # The studio panels (scratchpad / triggers / env / system-prompt /
        # working-dir / plugins / native-tools) all route through these.
        # system prompt — exactly what the recipe declared for scout.
        sp = await service.get_system_prompt("scout")
        assert sp["text"] and "scout" in sp["text"]
        # scratchpad round-trip — patch sets a key, get reads it back,
        # patching to None deletes it.
        assert await service.get_scratchpad("scout") == {}
        patched = await service.patch_scratchpad("scout", {"focus": "area-51"})
        assert patched["focus"] == "area-51"
        assert (await service.get_scratchpad("scout"))["focus"] == "area-51"
        cleared = await service.patch_scratchpad("scout", {"focus": None})
        assert "focus" not in cleared
        # a framework-reserved (``__key__``) scratchpad key is rejected.
        with pytest.raises(ValueError):
            await service.patch_scratchpad("scout", {"__system__": "x"})
        # triggers — scout's recipe wiring (listen on ``findings`` +
        # ``report_to_root`` + its own direct channel) installed live
        # ChannelTriggers, surfaced here for the studio triggers panel.
        scout_triggers = await service.list_triggers("scout")
        assert scout_triggers  # recipe wiring installed channel triggers
        assert all(t["trigger_type"] == "ChannelTrigger" for t in scout_triggers)
        assert all(t["running"] is True for t in scout_triggers)
        assert "channel_scout_findings" in {t["trigger_id"] for t in scout_triggers}
        # env — the working dir is surfaced, secrets are redacted.
        env_info = await service.get_env("scout")
        assert "pwd" in env_info and "env" in env_info
        assert not any("API_KEY" in k.upper() for k in env_info["env"])
        # working dir — get / set round-trip.
        wd = await service.get_working_dir("scout")
        assert wd
        moved = tmp_path / "moved"
        moved.mkdir()
        new_wd = await service.set_working_dir("scout", str(moved))
        assert new_wd == str(moved)
        assert await service.get_working_dir("scout") == str(moved)
        # The saved manifest follows, so a restart rebuilds scout there.
        scout = engine.get_creature("scout")
        assert scout.build_pwd == str(moved)
        scout_store = engine._session_stores[scout.graph_id]
        saved = {c.name: c.pwd for c in load_manifest(scout_store).creatures}
        assert saved["scout"] == str(moved)
        # plugins / modules — every engine creature carries the built-in
        # cross-cutting plugins (sandbox / budget / permgate / compact).
        plugins = await service.list_plugins("scout")
        plugin_names = {p["name"] for p in plugins}
        assert "sandbox" in plugin_names
        assert "budget" in plugin_names
        modules = await service.list_modules("scout")
        assert {m["type"] for m in modules} <= MODULE_TYPES
        # toggle a real built-in plugin on, then back off — the enabled
        # flag is the observable side effect.
        toggled_on = await service.toggle_plugin("scout", "budget", True)
        assert toggled_on == {"plugin": "budget", "enabled": True}
        toggled_off = await service.toggle_plugin("scout", "budget", False)
        assert toggled_off == {"plugin": "budget", "enabled": False}
        # toggling a non-existent plugin raises KeyError (a 404, never a
        # fabricated success).
        with pytest.raises(KeyError):
            await service.toggle_plugin("scout", "ghost_plugin", True)
        # native-tool inventory is a list (scripted creatures have none).
        assert await service.native_tool_inventory("scout") == []
        # native-tool options map — empty when no native tools exist.
        assert await service.get_native_tool_options("scout") == {}
        # execute_command — a built-in slash command runs against the
        # creature; ``/status`` reports state, an unknown command raises.
        status_cmd = await service.execute_command("root", "status")
        assert status_cmd["command"] == "status"
        assert status_cmd["success"] is True
        with pytest.raises(ValueError):
            await service.execute_command("root", "definitely_not_a_command")

        # --- output-wiring round-trip + live delivery --------------------
        # Wire scout → writer as a direct round-output edge, list it.
        # ``wire_output`` returns the stable edge id.
        wired = await service.wire_output(
            "scout", {"to": "writer", "with_content": True}
        )
        edge_id = wired["edge_id"]
        assert edge_id
        listed = await service.list_output_wiring("scout")
        assert any(e["to"] == "writer" for e in listed)
        # With the edge LIVE, a full scout turn fires the wiring resolver
        # at turn-finalisation: writer receives a ``creature_output``
        # event and processes its own turn. Drive scout through chat so
        # the turn completes, then let the delivery task land.
        writer_before = len((await service.chat_history("writer"))["messages"])
        scout_chunks: list[str] = []
        async for chunk in service.chat("scout", "scout reporting"):
            scout_chunks.append(chunk)
        assert "".join(scout_chunks) == "ack"
        # writer's conversation now carries the wired inbound turn —
        # its history grew by it and the answer.
        await wait_for_answer(
            lambda: service.chat_history("writer"),
            lambda told: len(told["messages"]) >= writer_before + 2,
            what="the output in the writer's history",
        )
        await wait_until(lambda: engine.get_creature("writer").status == "idle")
        # Now unwire and confirm it is gone.
        assert await service.unwire_output("scout", edge_id) is True
        assert await service.list_output_wiring("scout") == []
        # unwiring an unknown edge is a clean False, never an exception.
        assert await service.unwire_output("scout", "wire_bogus") is False

        # --- chat streaming through the Protocol -------------------------
        # ``service.chat`` injects a message and streams the creature's
        # text response. The default script answers "ack".
        chunks: list[str] = []
        async for chunk in service.chat("writer", "hello writer"):
            chunks.append(chunk)
        assert "".join(chunks) == "ack"
        # ``chat_history`` then exposes that turn for replay.
        history = await service.chat_history("writer")
        assert history["creature_id"] == "writer"
        assert history["session_id"] == gid
        joined = " ".join(
            m.get("content", "") if isinstance(m.get("content"), str) else ""
            for m in history["messages"]
        )
        assert "hello writer" in joined
        # ``chat_branches`` returns the per-turn branch metadata list.
        assert isinstance(await service.chat_branches("writer"), list)

        # --- branch ops through the Protocol -----------------------------
        # ``regenerate`` re-runs the assistant tail; ``edit_message``
        # rewrites a user message and re-runs from there; ``rewind``
        # drops the tail without re-running. All route to the live agent.
        # Both regen + edit now return ``{status, turn_index, branch_id}``
        # — the freshly-opened branch_id lets the frontend's <N/M>
        # navigator promote before the post-turn resync lands. ``False``
        # is reserved for refused edits.
        # A message sent in the same instant waits behind each rerun and then
        # runs once as its own turn.
        writer = engine.get_creature("writer").agent
        asked = len(writer.llm.call_log)
        turn = writer._turn_index
        regen, _ = await asyncio.gather(
            service.regenerate("writer"),
            service.inject_input("writer", "sent during the rerun"),
        )
        assert regen["status"] == "completed"
        assert (regen["turn_index"], regen["branch_id"]) == (turn, 2)
        told, sent = [log[-1]["content"] for log in writer.llm.call_log[asked:]]
        # The wire from scout, which the turn before was told of, is gone.
        assert told.startswith("[Again as in your system prompt:")
        assert told.endswith("\n\nhello writer")
        assert sent == "sent during the rerun"
        edited_tail, _ = await asyncio.gather(
            service.edit_message("writer", -1, "edited tail", turn_index=turn + 1),
            service.inject_input("writer", "sent during the edit"),
        )
        assert (edited_tail["turn_index"], edited_tail["branch_id"]) == (turn + 1, 2)
        assert edited_tail["parent_branch_path"][-1] == [turn, 2]
        assert [log[-1]["content"] for log in writer.llm.call_log[asked + 2 :]] == [
            "edited tail",
            "sent during the edit",
        ]
        # find the user message index to edit (the "hello writer" turn).
        hist2 = await service.chat_history("writer")
        user_idx = next(
            i for i, m in enumerate(hist2["messages"]) if m.get("role") == "user"
        )
        edited = await service.edit_message("writer", user_idx, "edited writer message")
        assert isinstance(edited, dict)
        assert edited["status"] == "completed"
        assert isinstance(edited["branch_id"], int) and edited["branch_id"] >= 1
        hist3 = await service.chat_history("writer")
        joined3 = " ".join(
            m.get("content", "") if isinstance(m.get("content"), str) else ""
            for m in hist3["messages"]
        )
        assert "edited writer message" in joined3
        # rewind drops every message from index 1 onward (keeps message 0).
        await service.rewind("writer", 1)
        rewound = await service.chat_history("writer")
        assert len(rewound["messages"]) <= 1

        # --- module-options surface --------------------------------------
        # ``get_module_options`` reads one module's schema + values;
        # toggling via the module dispatcher mirrors ``toggle_plugin``.
        budget_opts = await service.get_module_options("scout", "plugin", "budget")
        assert budget_opts["type"] == "plugin"
        assert budget_opts["name"] == "budget"
        toggled_mod = await service.toggle_module("scout", "plugin", "budget")
        assert toggled_mod["name"] == "budget"
        # an unknown module type is rejected.
        with pytest.raises(ValueError):
            await service.get_module_options("scout", "bogus_type", "x")

        # --- a second team, started by a member's declared input ---------
        # The hook hands in one message; its reply travels the output edge.
        (tmp_path / "hook.py").write_text(
            "from kohakuterrarium.core.events import create_user_input_event\n"
            "from kohakuterrarium.modules.input.base import BaseInputModule\n\n\n"
            "class Hook(BaseInputModule):\n"
            "    async def get_input(self):\n"
            "        self.exit_requested = True\n"
            "        return create_user_input_event('a webhook call')\n",
            encoding="utf-8",
        )
        hook = {"type": "custom", "module": "./hook.py", "class": "Hook"}
        patched_llm.set_script("intake", ["filed by intake"])
        hooked = await engine.apply_recipe(
            TerrariumConfig(
                name="hooked-team",
                creatures=[
                    CreatureConfig(
                        name="intake",
                        config_data={
                            **_cfg("intake"),
                            "input": hook,
                            "output_wiring": ["filer"],
                        },
                        base_dir=tmp_path,
                    ),
                    CreatureConfig(
                        name="filer",
                        config_data={**_cfg("filer"), "input": {"type": "cli"}},
                        base_dir=tmp_path,
                    ),
                ],
                channels=[],
            )
        )
        filer = engine.get_creature("filer").agent
        for _ in range(1500):
            if filer.llm.call_log:
                break
            await asyncio.sleep(0.02)
        assert "filed by intake" in str(filer.llm.call_log[0])
        assert "a webhook call" in str(
            engine.get_creature("intake").agent.llm.call_log[0]
        )
        assert type(filer.input) is NoneInput
        for member in sorted(hooked.creature_ids):
            await engine.remove_creature(member)

        # --- runtime-graph prompt block ----------------------------------
        # ``RuntimeGraphPrompt.refresh_creature`` splices a live
        # ``## Live Group`` section into the creature's system prompt —
        # the lifecycle.py / explicit-recompute path. The root is
        # privileged and listens on every channel, so its block names it
        # privileged and lists its listen channels.
        root_creature = engine.get_creature("root")
        await engine._runtime_prompt.refresh_creature(root_creature)
        root_prompt = root_creature.agent.get_system_prompt()
        assert "## Working with the group" in root_prompt
        assert "privileged" in root_prompt
        assert "findings" in root_prompt
        assert "<!-- runtime-graph -->" in root_prompt
        # A second refresh replaces (not stacks) the block.
        await engine._runtime_prompt.refresh_creature(root_creature)
        assert (
            root_creature.agent.get_system_prompt().count("## Working with the group")
            == 1
        )
        # The non-privileged scout's block names its recipe wiring.
        scout_creature = engine.get_creature("scout")
        await engine._runtime_prompt.refresh_creature(scout_creature)
        scout_prompt = scout_creature.agent.get_system_prompt()
        assert "## Working with the group" in scout_prompt
        assert "findings" in scout_prompt
        # The writer's block names its single recipe wire too.
        writer_creature = engine.get_creature("writer")
        await engine._runtime_prompt.refresh_creature(writer_creature)
        assert (
            writer_creature.agent.get_system_prompt().count("## Working with the group")
            == 1
        )

        # --- output-wiring resolver: ROOT_TARGET + delivery edge cases ---
        # The resolver's ``root`` magic target resolves to the graph's
        # privileged creature. Wire scout → root, drive a scout turn, and
        # the root receives a ``creature_output`` event (its history grows).
        root_pre = len((await service.chat_history("root"))["messages"])
        root_wire = await service.wire_output(
            "scout", {"to": "root", "with_content": True}
        )
        root_edge = root_wire["edge_id"]
        scout_chunks2: list[str] = []
        async for chunk in service.chat("scout", "report to root"):
            scout_chunks2.append(chunk)
        assert "".join(scout_chunks2) == "ack"
        await wait_for_answer(
            lambda: service.chat_history("root"),
            lambda told: len(told["messages"]) > root_pre,
            what="the output in the root's history",
        )
        assert await service.unwire_output("scout", root_edge) is True
        # A wire whose target creature is STOPPED is dropped at delivery:
        # stop writer, wire scout → writer, drive a scout turn — writer's
        # history must NOT grow because the resolver skips stopped targets.
        await service.stop_creature("writer")
        assert engine.get_creature("writer").is_running is False
        writer_pre = len((await service.chat_history("writer"))["messages"])
        stopped_wire = await service.wire_output(
            "scout", {"to": "writer", "with_content": True}
        )
        # The root is wired after it: once it has the output, the writer was passed over.
        root_wire = await service.wire_output(
            "scout", {"to": "root", "with_content": True}
        )

        async def told_root() -> int:
            said = (await service.chat_history("root"))["messages"]
            return sum(one["role"] == "user" for one in said)

        before = await told_root()
        async for _ in service.chat("scout", "to a stopped writer"):
            pass
        await wait_for_answer(told_root, lambda now: now > before)
        assert await service.unwire_output("scout", root_wire["edge_id"]) is True
        assert len((await service.chat_history("writer"))["messages"]) == writer_pre
        assert await service.unwire_output("scout", stopped_wire["edge_id"]) is True
        # A user message to the stopped (not removed) writer starts it again
        # and is answered; the wired delivery above never woke it.
        woken = [chunk async for chunk in service.chat("writer", "are you there")]
        assert "".join(woken) == "ack"
        assert engine.get_creature("writer").status == "idle"
        writer_log = (await service.chat_history("writer"))["messages"]
        assert len(writer_log) == writer_pre + 2
        assert "are you there" in str(writer_log[-2])
        # Unknown targets fail closed at wiring time; no dead edge is stored.
        from kohakuterrarium.terrarium.graph.identity import TargetNotFoundError

        with pytest.raises(TargetNotFoundError):
            await service.wire_output(
                "scout", {"to": "no_such_target", "with_content": True}
            )

        # The recipe asked for a log of writer: the turns above are in it, what it
        # did beside what it said.
        writer = engine.get_creature("writer")
        assert writer.get_log_text(last_n=1).endswith("ack")
        kinds = {entry.entry_type for entry in writer.get_log_entries()}
        assert {"stream_flush", "activity"} <= kinds
        assert engine.get_creature("scout").get_log_entries() == []

        # --- renames inside a wired graph ---------------------------------
        # writer becomes editor, then scout takes the free name "writer".
        # Wiring made by name, channel membership and history follow the
        # creature, not the name.
        await service.shutdown()
        service = make_service()
        engine = service.engine
        gid = (await engine.apply_recipe(recipe)).graph_id
        for cid in ("scout", "writer"):
            async for _ in service.chat(cid, f"{cid} starts"):
                pass

        def users(host, creature_id):
            return [m["content"] for m in _dialogue(host.get_creature(creature_id))]

        await service.wire_output("scout", {"to": "writer", "with_content": True})
        writer_before, scout_before = users(engine, "writer"), users(engine, "scout")
        triggers_before = {
            cid: {t["trigger_id"] for t in await service.list_triggers(cid)}
            for cid in ("scout", "writer")
        }
        await rename_creature(service, "writer", "draft")
        await rename_creature(service, "writer", "editor")
        with pytest.raises(ValueError):
            await rename_creature(service, "scout", "editor")
        await rename_creature(service, "scout", "writer")
        assert {c.creature_id: c.name for c in await service.list_creatures()} == {
            "root": "root",
            "scout": "writer",
            "writer": "editor",
        }

        async def wired_turn(svc, host, text):
            """One turn of scout; returns what its wiring gave the writer."""
            before = len(users(host, "writer"))
            async for _ in svc.chat("scout", text):
                pass
            for _ in range(600):
                if len(users(host, "writer")) >= before + 2:
                    break
                await asyncio.sleep(0.05)
            return users(host, "writer")[before:]

        assert len(await wired_turn(service, engine, "after the renames")) == 2
        assert users(engine, "scout") == [*scout_before, "after the renames", "ack"]
        for cid, before in triggers_before.items():
            after = {t["trigger_id"] for t in await service.list_triggers(cid)}
            assert after == before
        snap = build_runtime_graph_snapshot_for(engine)["graphs"][0]
        assert [(e["from"], e["to_creature_id"]) for e in snap["output_edges"]] == [
            ("scout", "writer")
        ]

        # A broadcast reaches the other listeners once and never its sender,
        # also when the sender carries a name a listener used to have.
        async def broadcast(host, text):
            channel = host._environments[
                host.get_creature("scout").graph_id
            ].shared_channels.get("findings")
            scout_len = len(users(host, "scout"))
            sent = await SendChannelTool()._execute(
                {"channel": "findings", "message": text},
                context=_ctx_for(LocalTerrariumService(host), "scout"),
            )
            assert sent.error is None, sent.error
            assert channel.history[-1].sender == "writer"
            for _ in range(600):
                if any(text in str(m) for m in users(host, "writer")):
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.1)
            assert sum(text in str(m) for m in users(host, "writer")) == 1
            assert len(users(host, "scout")) == scout_len

        await broadcast(engine, "found after the renames")
        saved_dialogue = {cid: users(engine, cid) for cid in ("scout", "writer")}
        assert saved_dialogue["writer"][: len(writer_before)] == writer_before
        path = engine._session_stores[gid].path
        await service.shutdown()

        # A cold resume brings back names, whole histories and wiring; a new
        # creature may take a name whose records belong to a renamed one.
        async with await Terrarium.resume(path) as cold:
            cold_service = LocalTerrariumService(cold)
            assert {c.creature_id: c.name for c in cold.list_creatures()} == {
                "root": "root",
                "scout": "writer",
                "writer": "editor",
            }
            assert {cid: users(cold, cid) for cid in saved_dialogue} == saved_dialogue
            assert len(await wired_turn(cold_service, cold, "after the resume")) == 2
            await broadcast(cold, "found after the resume")
            newcomer = await cold.add_creature(
                _agent_config("scout", tmp_path),
                creature_id="newcomer",
                graph=cold.get_creature("scout").graph_id,
            )
            await newcomer.agent.run("first words of the new scout", timeout=30)
            final = {cid: users(cold, cid) for cid in ("scout", "writer", "newcomer")}
            assert final["newcomer"] == ["first words of the new scout", "ack"]
        async with await Terrarium.resume(path) as cold:
            assert cold.get_creature("newcomer").name == "scout"
            assert {cid: users(cold, cid) for cid in final} == final
            # Another graph's creature is recorded under a name this graph
            # already records one under; both histories join the merged session.
            guest = await cold.add_creature(
                _agent_config("writer", tmp_path),
                creature_id="guest",
                session=str(tmp_path / "guest.kohakutr"),
            )
            await guest.agent.run("words of the guest", timeout=30)
            await rename_creature(LocalTerrariumService(cold), "guest", "guest")
            await cold.connect("root", "guest", channel="visit")
            await guest.agent.run("words after joining", timeout=30)
            final["guest"] = ["words of the guest", "ack", "words after joining", "ack"]
            assert {cid: users(cold, cid) for cid in final} == final
            path = cold._session_stores[guest.graph_id].path
        async with await Terrarium.resume(path) as cold:
            assert cold.get_creature("guest").name == "guest"
            assert {cid: users(cold, cid) for cid in final} == final

    @pytest.mark.timeout(60)
    async def test_group_tools_visible_in_prompt_with_drive_off(
        self, patched_llm, tmp_path
    ):
        """UXI-10 blocker: the group_* tools + ``group_status`` guidance must
        reach the model even when Drive is OFF.

        Registration happens AFTER the agent is built, so without a prompt
        rebuild the tools are frozen out of ``## Available Functions`` in
        bracket/text mode. It only ever worked because the Drive plugin
        install rebuilt the prompt — so a Drive-DISABLED privileged creature
        could not spawn/wire graph creatures at all. ``_register_named`` now
        refreshes the prompt; this pins that it holds with Drive off.
        """
        engine = Terrarium(
            pwd=str(tmp_path), drive_config=DriveRuntimeConfig(enabled=False)
        )
        # Prove Drive is genuinely off (so the prompt refresh is NOT coming
        # from the Drive plugin install).
        assert engine.drives is None
        async with engine:
            root = await engine.add_creature(
                _agent_config("root", tmp_path),
                creature_id="root",
                is_privileged=True,
            )
            prompt = root.agent.get_system_prompt()
            # The privileged surface AND the paradigm guidance are live.
            assert "`group_add_node`" in prompt
            assert "send_channel" in prompt
            # An ordinary creature has the same tools until it may not spawn.
            worker = await engine.add_creature(
                _agent_config("worker", tmp_path),
                graph=root.graph_id,
                creature_id="worker",
                parent_creature_id="root",
                spawn_limit=0,
            )
            wprompt = worker.agent.get_system_prompt()
            assert "send_channel" in wprompt
            assert "`group_add_node`" not in wprompt
            assert "group_status" in wprompt

            # ── graph prose is gated on graph state, both directions ──
            # The block is spliced by a debounced, event-driven refresh, so
            # recompute explicitly rather than racing it.
            await engine._runtime_prompt.refresh_creature(root)
            await engine._runtime_prompt.refresh_creature(worker)
            prompt = root.agent.get_system_prompt()
            wprompt = worker.agent.get_system_prompt()
            # Each is told what it may do with the group.
            assert "You are privileged" in prompt
            assert "`root` created you" in wprompt
            assert "Spawn a creature" not in wprompt

            # A creature with no channels and no wires costs zero bytes for
            # either block — a registered send tool is not evidence of a graph.
            solo = await engine.add_creature(
                _agent_config("solo", tmp_path),
                creature_id="solo",
                is_privileged=False,
            )
            await engine._runtime_prompt.refresh_creature(solo)
            sprompt = solo.agent.get_system_prompt()
            assert "## Working with the group" not in sprompt
            assert "## Your team" not in sprompt
            assert "Internal Channels" not in sprompt

            # Wiring it in makes the block appear, without a rebuild by hand.
            await engine.connect("solo", "worker", channel="tasks")
            await engine._runtime_prompt.refresh_creature(solo)
            wired = solo.agent.get_system_prompt()
            assert "## Working with the group" in wired
            assert "`tasks`" in wired

    @pytest.mark.timeout(120)
    async def test_drive_runtime_local_mvp(self, patched_llm, tmp_path):
        """M1 Drive workflow through explicit constructor args.

        A creature calls ``drive_create`` via real LLM tool syntax; the
        engine delivers ``drive_ready`` as an ordinary ``TriggerEvent`` and
        the creature processes it. Stopping the creature defers a
        newly-assigned drive with no admission; restarting reconciles and
        admits it after the restoration barrier. A terminal proposal moves
        the first drive to COMPLETED in the repository. A Drive-disabled
        engine remains Drive-free — no recipe/config change is involved."""
        patched_llm.set_script(
            "worker",
            [
                ScriptEntry(
                    "[/drive_create]\n@@title=deploywatch\n[drive_create/]",
                    match="create please",
                ),
                "drive is created and acknowledged the drive",
                "acknowledged the drive",
                "back again",
                "resumed the drive",
            ],
        )
        engine = Terrarium(
            pwd=str(tmp_path),
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=list(default_registrations()) + [_TwoPartyReviewReg()],
        )
        events: list = []
        async with engine:
            worker = await engine.add_creature(
                _agent_config("worker", tmp_path), creature_id="worker"
            )
            manager = engine.drives.manager

            # Injection: the five self-service tools + generic prompt landed.
            tools = worker.agent.registry.list_tools()
            for name in (
                "drive_create",
                "drive_status",
                "drive_update",
                "drive_report",
                "drive_transition",
            ):
                assert name in tools, f"{name} not injected"
            assert "Drive kind: generic" in worker.agent.get_system_prompt()

            async def _collect():
                async for ev in engine.subscribe():
                    events.append(ev)

            collector = asyncio.create_task(_collect())

            # A subscriber filtered to worker's graph must see only THIS graph's
            # Drive events (Defect 5: Drive events must carry their graph_id so
            # graph-filtered subscribers match and events stay isolated).
            gid_a = worker.graph_id
            graph_a_events: list = []

            async def _collect_graph_a():
                async for ev in engine.subscribe(EventFilter(graph_ids={gid_a})):
                    graph_a_events.append(ev)

            collector_a = asyncio.create_task(_collect_graph_a())
            await asyncio.sleep(0)

            # 1) A real LLM tool turn creates a caller-owned ACTIVE drive.
            await worker.inject_input("create please")
            drive_id = None
            for _ in range(1000):
                drives = await manager.list_drives(DriveQuery())
                if drives:
                    drive_id = drives[0].drive_id
                    break
                await asyncio.sleep(0.03)
            assert drive_id is not None, "drive_create tool turn produced no drive"
            record = await manager.get_drive(drive_id)
            assert record.owner == ActorRef("creature", "worker")
            assert record.scope_type == "creature"
            assert record.status is DriveStatus.ACTIVE

            # 2) drive_ready delivered as an ORDINARY TriggerEvent + processed.
            for _ in range(1000):
                deliveries = await manager.list_deliveries(drive_id)
                if any(d.state == "acknowledged" for d in deliveries):
                    break
                await asyncio.sleep(0.03)
            deliveries = await manager.list_deliveries(drive_id)
            admitted = [
                d for d in deliveries if d.state in ("admitted", "acknowledged")
            ]
            # Exactly one logical admission reached the creature (§5.3 dedupe).
            assert len(admitted) == 1, [d.state for d in deliveries]
            joined = " ".join(
                m.get("content", "") if isinstance(m.get("content"), str) else ""
                for m in worker.agent.conversation_history
            )
            assert "acknowledged the drive" in joined
            # The event says which drive it is and what it is about.
            told = [
                str(m.get("content"))
                for m in worker.agent.conversation_history
                if m.get("role") == "user"
            ][-1]
            assert drive_id in told and "deploywatch" in told
            await wait_until(
                lambda: _has(events, EventKind.DRIVE_READY, EventKind.DRIVE_CREATED)
            )
            # The graph-A-filtered subscriber received graph A's Drive events,
            # each stamped with graph A's id (this collected NOTHING before the
            # fix, when every Drive event carried graph_id=None).
            assert any(ev.kind == EventKind.DRIVE_CREATED for ev in graph_a_events)
            assert graph_a_events and all(ev.graph_id == gid_a for ev in graph_a_events)

            # 3) Stop the worker; a drive assigned while stopped is deferred.
            await engine.stop("worker")
            assert worker.stop_requested
            actor = ActorRef("user", "alice")
            drive2 = await manager.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch2",
                    scope_type="graph",
                    scope_id=worker.graph_id,
                    owner=actor,
                    owner_scope="graph",
                    created_by=actor,
                    assignee_creature_id="worker",
                ),
                actor=actor,
                graph_id=worker.graph_id,
                is_privileged=True,
            )
            for _ in range(20):
                await asyncio.sleep(0.03)
            d2 = await manager.list_deliveries(drive2.drive_id)
            assert d2, "no delivery enqueued for the stopped-worker drive"
            assert not any(x.state in ("admitted", "acknowledged") for x in d2), [
                x.state for x in d2
            ]

            # 4) Restart -> reconcile admits it after the restoration barrier.
            await engine.start("worker")
            assert not worker.stop_requested
            for _ in range(1000):
                d2 = await manager.list_deliveries(drive2.drive_id)
                if any(x.state == "acknowledged" for x in d2):
                    break
                await asyncio.sleep(0.03)
            d2 = await manager.list_deliveries(drive2.drive_id)
            assert any(x.state == "acknowledged" for x in d2), [x.state for x in d2]

            # 4b) A drive a user interrupt paused comes back with the user's
            # next turn and is delivered again.
            current2 = await manager.get_drive(drive2.drive_id)
            await manager.repository.transition_drive(
                drive2.drive_id,
                DriveStatus.PAUSED,
                expected_revision=current2.revision,
                actor=SYSTEM_ACTOR,
                status_reason=USER_INTERRUPTED_REASON,
            )
            await worker.inject_input("hello again")
            for _ in range(1000):
                d2 = await manager.list_deliveries(drive2.drive_id)
                if any(x.reason == "resume" and x.state == "acknowledged" for x in d2):
                    break
                await asyncio.sleep(0.03)
            assert any(
                x.reason == "resume" and x.state == "acknowledged" for x in d2
            ), [(x.reason, x.state) for x in d2]
            resumed2 = await manager.get_drive(drive2.drive_id)
            assert resumed2.status is DriveStatus.ACTIVE
            assert resumed2.status_reason is None

            # 5) Terminal proposal -> repository shows COMPLETED.
            record = await manager.get_drive(drive_id)
            await manager.propose_transition(
                drive_id,
                DriveStatus.COMPLETED,
                actor=ActorRef("creature", "worker"),
                evidence={"ok": True},
                expected_revision=record.revision,
            )
            final = await manager.get_drive(drive_id)
            assert final.status is DriveStatus.COMPLETED

            # 6) Structural events reach a real subscriber (item 5). Stop the
            # worker first so these manager calls don't spawn LLM turns; the
            # observation->EngineEvent bridge is independent of delivery.
            await engine.stop("worker")
            await manager.report_progress(
                drive2.drive_id, summary="halfway", evidence=None, actor=actor
            )
            review = await manager.create_drive(
                CreateDriveRequest(
                    kind="review",
                    title="review-me",
                    scope_type="graph",
                    scope_id=worker.graph_id,
                    owner=actor,
                    owner_scope="graph",
                    created_by=actor,
                    assignee_creature_id="worker",
                ),
                actor=actor,
                graph_id=worker.graph_id,
                is_privileged=True,
            )
            proposal = await manager.propose_transition(
                review.drive_id,
                DriveStatus.COMPLETED,
                actor=actor,
                evidence={"ok": True},
                expected_revision=review.revision,
            )
            # drive_progress and drive_proposal_pending must arrive as EngineEvents
            # (the frontend depends on both; they were silently dropped before).
            both = EventKind.DRIVE_PROGRESS, EventKind.DRIVE_PROPOSAL_PENDING
            await wait_until(lambda: _has(events, *both), what="both events")
            pending = [
                ev for ev in events if ev.kind == EventKind.DRIVE_PROPOSAL_PENDING
            ]
            assert pending, "drive_proposal_pending never reached the subscriber"
            assert pending[0].payload["proposal_id"] == proposal.proposal_id

            # 7) Graph isolation: a Drive in a SECOND graph must not leak into
            # the graph-A-filtered subscriber. A fresh creature (no graph_id)
            # lands in its own singleton graph; it is stopped so its Drive never
            # spawns an (unscripted) LLM turn.
            worker_b = await engine.add_creature(
                _agent_config("worker_b", tmp_path), creature_id="worker_b"
            )
            gid_b = worker_b.graph_id
            assert gid_b != gid_a
            await engine.stop("worker_b")
            drive_b = await engine.drives.manager_for(gid_b).create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch-b",
                    scope_type="graph",
                    scope_id=gid_b,
                    owner=actor,
                    owner_scope="graph",
                    created_by=actor,
                ),
                actor=actor,
                graph_id=gid_b,
                is_privileged=True,
            )
            # The unfiltered subscriber sees graph B's event, stamped with gid_b.
            b_created = await wait_until(
                lambda: [
                    ev
                    for ev in events
                    if ev.kind == EventKind.DRIVE_CREATED
                    and ev.payload.get("drive_id") == drive_b.drive_id
                ]
            )
            assert b_created[0].graph_id == gid_b
            # The graph-A-filtered subscriber never saw any graph B event.
            assert all(ev.graph_id == gid_a for ev in graph_a_events)
            assert not any(
                ev.payload.get("drive_id") == drive_b.drive_id for ev in graph_a_events
            )

            collector_a.cancel()
            collector.cancel()

        legacy_path = tmp_path / "legacy-drive.kohakutr"
        migrated_path = str(legacy_path) + ".drives"
        with closing(sqlite3.connect(legacy_path)) as legacy:
            legacy.execute(
                "CREATE TABLE drives (drive_id TEXT PRIMARY KEY, blob TEXT NOT NULL)"
            )
            legacy.execute(
                "INSERT INTO drives VALUES (?, ?)",
                (drive_b.drive_id, json.dumps(pack_drive_record(drive_b))),
            )
            legacy.commit()
        original_bytes = legacy_path.read_bytes()
        await asyncio.to_thread(
            _migrate_same_file_drives, str(legacy_path), migrated_path
        )
        assert legacy_path.read_bytes() == original_bytes
        admission = try_fast(legacy_path, eligible=True)
        assert admission.lease is not None, admission.reason
        admission.lease.finish(source_released=True)
        migrated = SqliteDriveRepository(migrated_path)
        try:
            restored = await migrated.get(drive_b.drive_id)
            assert restored == drive_b
        finally:
            await migrated.close()
        await asyncio.to_thread(
            _migrate_same_file_drives, str(legacy_path), migrated_path
        )
        reopened = SqliteDriveRepository(migrated_path)
        try:
            assert await reopened.get(drive_b.drive_id) == drive_b
        finally:
            await reopened.close()

        # Bare engines now enable the generic + goal Drive runtime by default.
        assert Terrarium().drives is not None

    @pytest.mark.timeout(60)
    async def test_drive_topology_merge_then_split_moves_rows(
        self, patched_llm, tmp_path
    ):
        """A real-engine graph merge then split moves Drive rows between the
        per-graph repositories (design §6.6-6.7): ``connect`` merges A + B so the
        survivor's manager holds BOTH graphs' Drives (B's rehomed); ``disconnect``
        splits so each assigned Drive follows its assignee's child graph. WAITING
        Drives keep this deterministic — no delivery, pure row movement."""
        svc = ActorRef("service", "ops")

        def _req(graph_id: str, assignee: str) -> CreateDriveRequest:
            return CreateDriveRequest(
                kind="generic",
                title=f"watch-{assignee}",
                scope_type="graph",
                scope_id=graph_id,
                owner=svc,
                owner_scope="service",
                created_by=svc,
                assignee_creature_id=assignee,
                spec={},
            )

        engine = Terrarium(
            pwd=str(tmp_path),
            session_dir=str(tmp_path / "sessions"),
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        async with engine:
            # Graphs without a Drive merge twice, by channels nobody named; the
            # sessions that come of it take Drives and give them out.
            for name in ("dora", "emil", "finn"):
                await engine.add_creature(
                    _agent_config(name, tmp_path), creature_id=name
                )
            joined = [
                await engine.connect("dora", "emil"),
                await engine.connect("dora", "finn"),
                await engine.connect("dora", "emil"),
            ]
            assert [one.delta_kind for one in joined] == ["merge", "merge", "nothing"]
            assert len({one.channel for one in joined}) == 3
            gid = joined[-1].graph_id
            drive = await engine.drives.manager_for(gid).create_drive(
                _req(gid, "emil"),
                actor=svc,
                graph_id=gid,
                is_privileged=True,
                initial_status=DriveStatus.WAITING,
            )
            assert await engine.drives.manager_for(gid).get_drive(drive.drive_id)

            alice = await engine.add_creature(
                _agent_config("alice", tmp_path), creature_id="alice"
            )
            bob = await engine.add_creature(
                _agent_config("bob", tmp_path), creature_id="bob"
            )
            # Separate singleton graphs -> two isolated Drive repositories.
            alice_gid0, bob_gid0 = alice.graph_id, bob.graph_id
            assert alice_gid0 != bob_gid0
            da = await engine.drives.manager_for(alice_gid0).create_drive(
                _req(alice_gid0, "alice"),
                actor=svc,
                graph_id=alice_gid0,
                is_privileged=True,
                initial_status=DriveStatus.WAITING,
            )
            db = await engine.drives.manager_for(bob_gid0).create_drive(
                _req(bob_gid0, "bob"),
                actor=svc,
                graph_id=bob_gid0,
                is_privileged=True,
                initial_status=DriveStatus.WAITING,
            )

            for creature in (alice, bob):
                await creature.agent._session_output.write_stream(
                    f"merge-{creature.name}"
                )

            # MERGE: the real engine drains B's Drive rows into the survivor.
            result = await engine.connect("alice", "bob", channel="ab")
            assert result.delta_kind == "merge"
            survivor = result.graph_id
            smgr = engine.drives.manager_for(survivor)
            assert await smgr.get_drive(da.drive_id) is not None
            moved = await smgr.get_drive(db.drive_id)
            assert moved is not None and moved.scope_id == survivor
            # The non-survivor source graph's manager was dropped (§6.6).
            other = bob_gid0 if survivor == alice_gid0 else alice_gid0
            assert engine.drives.peek_manager(other) is None

            merged_store = engine._session_stores[survivor]
            for creature in (alice, bob):
                events = await merged_store.run(merged_store.get_events, creature.name)
                assert [
                    e["content"]
                    for e in events
                    if e["type"] == "text_chunk"
                    and e["content"].startswith(("merge-", "split-"))
                ] == [f"merge-{creature.name}"]
                await creature.agent._session_output.write_stream(
                    f"split-{creature.name}"
                )

            # SPLIT: each assigned Drive follows its assignee's child graph.
            disc = await engine.disconnect("alice", "bob", channel="ab")
            assert disc.delta_kind == "split"
            agid = engine.get_creature("alice").graph_id
            bgid = engine.get_creature("bob").graph_id
            assert agid != bgid
            amgr = engine.drives.manager_for(agid)
            bmgr = engine.drives.manager_for(bgid)
            assert await amgr.get_drive(da.drive_id) is not None
            assert await amgr.get_drive(db.drive_id) is None
            assert await bmgr.get_drive(db.drive_id) is not None
            assert await bmgr.get_drive(da.drive_id) is None

            for store in (engine._session_stores[agid], engine._session_stores[bgid]):
                for creature in (alice, bob):
                    events = await store.run(store.get_events, creature.name)
                    assert [
                        e["content"]
                        for e in events
                        if e["type"] == "text_chunk"
                        and e["content"].startswith(("merge-", "split-"))
                    ] == [f"merge-{creature.name}", f"split-{creature.name}"]

    @pytest.mark.timeout(120)
    async def test_drive_delivery_waits_for_startup_trigger(
        self, patched_llm, tmp_path
    ):
        """Respect startup restoration, waiting, and pauses that either side ends.

        Chats that wake the saved creature then share nothing with its startup
        turns: not the reply, the history, the resumed session, or a rerun.
        """
        patched_llm.set_script(
            "worker",
            [
                ScriptEntry("STARTUP-DONE-MARKER", match="startup wake"),
                "DRIVE-DONE-MARKER",
                "DRIVE-RESUMED-MARKER",
                ScriptEntry("STARTUP-WOKEN-MARKER", match="startup wake"),
                ScriptEntry("FIRST-REPLY", match="first question"),
                ScriptEntry("SECOND-REPLY", match="second question"),
            ],
        )
        engine = Terrarium(
            pwd=str(tmp_path),
            session_dir=tmp_path / "sessions",
            drive_config=DriveRuntimeConfig(enabled=True, readiness_cooldown_s=60),
            drive_registrations=default_registrations(),
        )
        async with engine:
            cfg = _agent_config("worker", tmp_path)
            cfg.startup_trigger = {"prompt": "startup wake"}
            # start=False so a drive is seeded BEFORE the barrier is crossed.
            worker = await engine.add_creature(
                cfg, creature_id="worker", start=False, is_privileged=False
            )
            actor = ActorRef("user", "alice")
            record = await engine.drives.manager.create_drive(
                CreateDriveRequest(
                    kind="goal",
                    title="watch",
                    spec={
                        "objective": f"Honor explicit waiting. {'Then look. ' * 90}LAST",
                        "success_criteria": [f"proof {i}" for i in range(9)],
                        "constraints": ["wake nobody else"],
                        "autonomy": "continue_when_ready",
                        "budgets": {"max_turns": 2},
                    },
                    scope_type="graph",
                    scope_id=worker.graph_id,
                    owner=actor,
                    owner_scope="graph",
                    created_by=actor,
                    assignee_creature_id="worker",
                ),
                actor=actor,
                graph_id=worker.graph_id,
                is_privileged=True,
            )
            # Start: the startup trigger fires; the drive is deferred behind
            # the barrier and delivered only after startup settles.
            await engine.start("worker")
            for _ in range(1000):
                deliveries = await engine.drives.manager.list_deliveries(
                    record.drive_id
                )
                if any(d.state == "acknowledged" for d in deliveries):
                    break
                await asyncio.sleep(0.03)
            manager = engine.drives.manager
            await manager.stop()
            assert len([d for d in deliveries if d.state == "acknowledged"]) == 1
            result = await worker.agent.registry.get_tool("drive_transition").execute(
                {
                    "drive_id": record.drive_id,
                    "expected_revision": record.revision,
                    "status": "waiting",
                },
                context=_ctx_for(LocalTerrariumService(engine), "worker"),
            )
            assert result.error is None
            waiting = await manager.get_drive(record.drive_id)
            before = await manager.list_deliveries(record.drive_id)
            assert waiting.status is DriveStatus.WAITING
            for _ in range(3):
                await manager._scan_ready()
                await manager.dispatcher.dispatch_once()
                await manager.dispatcher.drain()
                current = await manager.get_drive(record.drive_id)
                assert current.status is DriveStatus.WAITING
                assert current.revision == waiting.revision
            assert await manager.list_deliveries(record.drive_id) == before
            result = await worker.agent.registry.get_tool("drive_transition").execute(
                {
                    "drive_id": record.drive_id,
                    "expected_revision": waiting.revision,
                    "status": "active",
                },
                context=_ctx_for(LocalTerrariumService(engine), "worker"),
            )
            assert result.error is None
            await manager.dispatcher.dispatch_once()
            await manager.dispatcher.drain()
            deliveries = await manager.list_deliveries(record.drive_id)
            assert len([d for d in deliveries if d.state == "acknowledged"]) == 2
            assistant_text = " || ".join(
                m.get("content", "") if isinstance(m.get("content"), str) else ""
                for m in worker.agent.conversation_history
                if m.get("role") == "assistant"
            )
            assert "STARTUP-DONE-MARKER" in assistant_text
            assert "DRIVE-DONE-MARKER" in assistant_text
            assert "DRIVE-RESUMED-MARKER" in assistant_text
            # Each run tells the creature the whole goal, its limits too.
            told = str(
                [m for m in worker.agent.conversation_history if m["role"] == "user"]
            )
            for part in ("LAST", "proof 8", "wake nobody else"):
                assert told.count(part) == 2, part
            # Ordering: startup settled BEFORE the drive turn ran.
            assert assistant_text.index("STARTUP-DONE-MARKER") < assistant_text.index(
                "DRIVE-DONE-MARKER"
            )
            current = await manager.get_drive(record.drive_id)
            paused = await manager.transition(
                record.drive_id,
                DriveStatus.PAUSED,
                expected_revision=current.revision,
                actor=actor,
            )
            # The creature may resume what the user paused; its spent budget
            # still gives it no turn, and the user may pause it again.
            before_resume = await manager.list_deliveries(record.drive_id)
            result = await worker.agent.registry.get_tool("drive_transition").execute(
                {
                    "drive_id": record.drive_id,
                    "expected_revision": paused.revision,
                    "status": "active",
                },
                context=_ctx_for(LocalTerrariumService(engine), "worker"),
            )
            assert result.error is None, result.error
            assert "Resumed by worker, " in result.output
            await manager._scan_ready()
            await manager.dispatcher.dispatch_once()
            await manager.dispatcher.drain()
            assert await manager.list_deliveries(record.drive_id) == before_resume
            resumed = await manager.get_drive(record.drive_id)
            paused = await manager.transition(
                record.drive_id,
                DriveStatus.PAUSED,
                expected_revision=resumed.revision,
                actor=actor,
            )
            assert paused.status_change.by == actor
            before_completion = await manager.list_deliveries(record.drive_id)
            completed = await LocalTerrariumService(engine).propose_drive_transition(
                record.drive_id,
                DriveStatus.COMPLETED,
                actor=actor,
                expected_revision=paused.revision,
                evidence={"confirmed_by": actor.format()},
            )
            assert completed.record.status is DriveStatus.COMPLETED
            assert completed.record.revision == paused.revision + 1
            await manager._scan_ready()
            await manager.dispatcher.dispatch_once()
            await manager.dispatcher.drain()
            assert await manager.list_deliveries(record.drive_id) == before_completion

            # --- a chat that wakes the stopped creature gets only its reply ---
            service = LocalTerrariumService(engine)

            async def ask(runtime, message: str) -> str:
                return "".join([text async for text in runtime.chat("worker", message)])

            async def saved_texts(runtime) -> list[tuple]:
                """Every stored reply in log order, with its turn and branch."""
                page = await runtime.chat_history_page("worker", limit=500)
                return [
                    (e.get("turn_index"), e.get("branch_id"), e["content"])
                    for e in page["events"]
                    if e["type"] == "text_chunk"
                ]

            assert await ask(service, "first question") == "FIRST-REPLY"
            await service.stop_creature("worker")
            assert await ask(service, "second question") == "SECOND-REPLY"
            await worker.agent._startup_settled.wait()
            texts = await saved_texts(service)
            assert texts[:3] == [
                (None, None, "STARTUP-DONE-MARKER"),
                (None, None, "DRIVE-DONE-MARKER"),
                (None, None, "DRIVE-RESUMED-MARKER"),
            ]
            assert sorted(texts[3:], key=str) == [
                (1, 1, "FIRST-REPLY"),
                (2, 1, "SECOND-REPLY"),
                (None, None, "STARTUP-WOKEN-MARKER"),
            ]
            session_path = engine._session_stores[worker.graph_id].path

        # --- the saved session resumes with the same turns and branches ---
        patched_llm.set_script(
            "worker",
            [
                ScriptEntry("THIRD-REPLY", match="third question"),
                ScriptEntry("SECOND-RETRY", match="second question"),
                ScriptEntry("FOURTH-REPLY", match="fourth question"),
                ScriptEntry("STARTUP-RESUMED-MARKER", match="startup wake"),
            ],
        )
        async with await Terrarium.resume(session_path) as resumed_engine:
            resumed = LocalTerrariumService(resumed_engine)
            agent = resumed_engine.get_creature("worker").agent
            assert (agent._turn_index, agent._branch_id) == (2, 1)
            assert (await saved_texts(resumed))[: len(texts)] == texts
            assert await ask(resumed, "third question") == "THIRD-REPLY"
            result = await resumed.regenerate("worker", turn_index=2)
            assert (result["turn_index"], result["branch_id"]) == (2, 2)
            assert await ask(resumed, "fourth question") == "FOURTH-REPLY"
            of_turns = [row for row in await saved_texts(resumed) if row[0]]
            assert of_turns == [
                (1, 1, "FIRST-REPLY"),
                (2, 1, "SECOND-REPLY"),
                (3, 1, "THIRD-REPLY"),
                (2, 2, "SECOND-RETRY"),
                (3, 2, "FOURTH-REPLY"),
            ]
            turns = {row["turn_index"] for row in await resumed.chat_branches("worker")}
            assert turns == {1, 2, 3}

    async def test_recreated_creature_with_same_name_starts_fresh_across_resume(
        self, tmp_path
    ):
        recipe = TerrariumConfig(
            "team", [CreatureConfig("alice", {"name": "alice"}, tmp_path)], []
        )
        shared_cfg = AgentConfig(name="bob")
        async with Terrarium(pwd=str(tmp_path), session_dir=tmp_path) as engine:
            service = LocalTerrariumService(engine)
            host = await engine.add_creature(
                AgentConfig(name="host"), llm=ScriptedLLM(), io="headless"
            )
            await engine.apply_recipe(
                recipe,
                graph=host.graph_id,
                llm=ScriptedLLM(["old reply"]),
                io="headless",
            )
            first = engine.get_creature("alice")
            await agent_change_memory(first.agent, "project", "old note")
            pin_message(first.agent, "old", "user", "old pin")
            await first.run("old request")
            path = Path(first.agent.session_store.path)
            await engine.remove_creature(first)

            await engine.apply_recipe(
                recipe, graph=host.graph_id, llm=ScriptedLLM(), io="headless"
            )
            second = engine.get_creature("alice")
            key = record_key(second)
            assert second.name == "alice" and key == "alice_2"
            assert (await read_memory(second.agent))["notes"] == []
            assert [
                e["content"]
                for e in (await service.chat_history(second.creature_id))["events"]
                if e["type"] == "user_input"
            ] == []

            for _ in range(2):
                bob = await engine.add_creature(
                    shared_cfg, graph=host.graph_id, llm=ScriptedLLM(), io="headless"
                )
                assert bob.name == "bob"
                await engine.remove_creature(bob, split=False)
            assert shared_cfg.name == "bob"

        llm = ScriptedLLM(["new reply"])
        async with await Terrarium.resume(path, llm=llm, io="headless") as resumed:
            second = resumed.get_creature("alice")
            assert (second.name, record_key(second)) == ("alice", key)
            assert second.agent.controller.pinned.pinned() == []
            assert (await read_memory(second.agent))["notes"] == []
            await second.run("new request")
            assert "old request" not in str(llm.last_messages)
            assert "old pin" not in str(llm.last_messages)

        with SessionReader(path) as reader:
            assert [t.user_text for t in reader.turns("alice")] == ["old request"]
            assert [t.user_text for t in reader.turns(key)] == ["new request"]


async def test_a_room_followed_for_days(make_service, tmp_path):
    """The user reads a channel, comes back to it later and looks for what was decided."""

    async def room(service, creature):
        [told] = (await rooms.rooms_of(service))[creature.graph_id].values()
        return told["last"]["text"], told["new"], told["first_new"], told["decisions"]

    async def to_you(service, creature):
        [told] = (await rooms.rooms_of(service))[creature.graph_id].values()
        return told["to_you"]

    async def write(service, creature, channel, text, **more):
        sent = await SendChannelTool()._execute(
            {"channel": channel, "message": text, **more},
            context=_ctx_for(service, creature.creature_id),
        )
        assert sent.success, sent.error
        history = await service.channel_history(creature.graph_id, channel)
        return history[-1]["message_id"]

    async def decided(service, creature, channel):
        found = await rooms.decisions_in(service, creature.graph_id, channel)
        return [row["text"] for row in found]

    service = make_service()
    engine = service.engine
    writer, reader = [
        await engine.add_creature(
            _agent_config(name, tmp_path), creature_id=name, io="headless"
        )
        for name in ("writer", "reader")
    ]
    await engine.connect(writer, reader, channel="shop")
    graph = writer.graph_id
    asked = await service.send_channel_message(graph, "shop", "Which price?")
    answer = await write(
        service, writer, "shop", "Free from **40** euros.", decision=True
    )
    later = await write(service, writer, "shop", "The page has it now.")
    assert await room(service, writer) == ("The page has it now.", 2, answer, 1)
    assert await to_you(service, writer) == 0

    # Read up to a message, then the user marks another one and takes the first mark away.
    assert await rooms.read_up_to(service, graph, "shop", answer)
    assert await room(service, writer) == ("The page has it now.", 1, later, 1)
    assert not await rooms.read_up_to(service, graph, "shop", asked.message_id)
    assert await decided(service, writer, "shop") == ["Free from **40** euros."]
    await rooms.decide(service, graph, "shop", later, True)
    await rooms.decide(service, graph, "shop", answer, False)
    assert await decided(service, writer, "shop") == ["The page has it now."]
    with pytest.raises(NotFoundError):
        await rooms.decide(service, graph, "shop", "msg_unknown", True)
    shown = await service.channel_history(graph, "shop", recorded=True)
    assert [m.get("decided") for m in shown] == [None, False, True]

    # Words of the text and of its writer, the newest first.
    async def find(words, limit=50):
        found = await rooms.find_in(service, writer.graph_id, "shop", words, limit)
        return [row["message_id"] for row in found["messages"]], found["more"]

    assert await find("EUROS writer") == ([answer], False)
    assert await find("the") == ([later], False)
    assert await find("writer", 1) == ([later], True)
    assert await find("nothing like it") == ([], False)

    # What the user wrote is read by them; under a new name the channel is the same.
    await service.send_channel_message(graph, "shop", "Good.")
    assert (await room(service, writer))[1] == 0
    await engine.rename_channel(graph, "shop", "store")
    news = await write(service, reader, "store", "One more thing.")
    assert await room(service, writer) == ("One more thing.", 1, news, 1)

    # What speaks to the user is counted: by name, also far into a text, or as an answer.
    assert await to_you(service, writer) == 0
    named = await write(service, reader, "store", "x " * 400 + "@human, red or blue?")
    await write(
        service, reader, "store", "Mail to shop@human.example, @human-2 or @all."
    )
    assert await to_you(service, writer) == 1
    await write(service, reader, "store", "It is.", reply_to=asked.message_id)
    assert await to_you(service, writer) == 2
    assert await rooms.read_up_to(service, graph, "store", named)
    assert await to_you(service, writer) == 1
    await rooms.read_up_to(service, graph, "store")
    news = await write(service, reader, "store", "One more thing.")

    path = engine._session_stores[graph].path
    await engine.shutdown()
    service = make_service()
    await service.engine.adopt_session(path)
    writer = service.engine.get_creature("writer")
    assert await room(service, writer) == ("One more thing.", 1, news, 1)

    # Another session joins: what was read and decided goes along.
    guest = await service.engine.add_creature(
        _agent_config("guest", tmp_path), creature_id="guest", io="headless"
    )
    await service.engine.connect(guest, writer, channel="store")
    assert guest.graph_id == writer.graph_id
    assert await room(service, writer) == ("One more thing.", 1, news, 1)
    assert await decided(service, writer, "store") == ["The page has it now."]


async def test_a_team_that_is_stopped_stays_quiet_until_the_user_writes(
    make_service, patched_llm, tmp_path
):
    """What one member told another while they were stopped starts nobody again."""
    patched_llm.set_script("lead", [ScriptEntry("Wait for me." * 9, delay_per_chunk=9)])
    patched_llm.set_script("scout", [ScriptEntry("On it." * 9, delay_per_chunk=9)])
    service = make_service()
    engine = service.engine
    lead, scout = [
        await engine.add_creature(
            _agent_config(name, tmp_path), creature_id=name, io="headless"
        )
        for name in ("lead", "scout")
    ]
    await engine.connect(lead, scout, channel="crew")
    graph = lead.graph_id
    assert not await rooms.stop_team(service, graph, "crew")
    asked = asyncio.create_task(scout.inject_input("Look for a boat."))
    await wait_until(lambda: scout.agent.llm.call_log, what="the turn of the scout")
    sent = await SendChannelTool()._execute(
        {"channel": "crew", "message": "Take the red one."},
        context=_ctx_for(service, "lead"),
    )
    assert sent.success, sent.error
    await _settle()

    assert await rooms.stop_team(service, graph, "crew")
    await asked
    await _settle()
    assert not scout.agent.is_processing and not lead.agent.is_processing
    assert len(scout.agent.llm.call_log) == 1
    # The page says of it that the scout reads it later.
    [waits] = scout.agent.waiting_events
    assert "Take the red one." in str(waits) and waits["later"]

    scout.agent.llm.script = [ScriptEntry("Red it is.")]
    await asyncio.wait_for(scout.inject_input("Go on."), timeout=30)
    read = str(scout.agent.llm.call_log[-1])
    assert read.index("Take the red one.") < read.index("Go on.")
    assert not scout.agent.waiting_events

    # What waits is also read when the user says so.
    scout.agent.llm.script = [ScriptEntry("On it." * 9, delay_per_chunk=9)]
    calls = len(scout.agent.llm.call_log)
    asked = asyncio.create_task(scout.inject_input("Look for a sail."))
    await wait_until(lambda: len(scout.agent.llm.call_log) > calls, what="the next")
    sent = await SendChannelTool()._execute(
        {"channel": "crew", "message": "A white one."},
        context=_ctx_for(service, "lead"),
    )
    assert sent.success, sent.error
    await _settle()
    assert await rooms.stop_team(service, graph, "crew")
    await asked
    scout.agent.llm.script = [ScriptEntry("White it is.")]
    assert await rooms.read_now(service, graph, "crew") == ["scout"]
    await wait_until(
        lambda: "A white one." in str(scout.agent.llm.call_log[-1]), what="it is read"
    )
