"""Tests for the multi-creature slash commands shipped by topic 08.

Covers ``/stop``, ``/start``, ``/jobs``, ``/channels``, ``/notes``,
``/spawn``. Uses lightweight fakes for the engine + creature so the
tests stay at the command level — engine internals are exercised by
the integration suite.
"""

from datetime import date
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.jobs.job import JobStatus, JobType
from kohakuterrarium.builtins.user_commands import (
    ChannelsCommand,
    JobsCommand,
    MemoryCommand,
    StartCommand,
    StopCommand,
    get_builtin_user_command,
)
from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.builtins.user_commands.spawn import SpawnCommand
from tests.helpers.team import join_team


class _FakeCreature:
    def __init__(self, *, creature_id, name, running=True, privileged=False):
        self.creature_id = creature_id
        self.name = name
        self._running = running
        self.is_privileged = privileged
        self.graph_id = f"graph-of-{creature_id}"
        self.listen_channels = []
        self.send_channels = []
        self.agent = SimpleNamespace(executor=None, scratchpad=None)
        self.start_calls = 0
        self.stop_calls = 0

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self):
        self.start_calls += 1
        self._running = True

    async def stop(self):
        self.stop_calls += 1
        self._running = False


class _FakeEngine:
    def __init__(self, creatures):
        self._by_id = {c.creature_id: c for c in creatures}
        self.added: list[str] = []
        self.add_kwargs: list[dict] = []

    def get_creature(self, cid):
        if cid not in self._by_id:
            raise KeyError(cid)
        return self._by_id[cid]

    def list_creatures(self):
        return list(self._by_id.values())

    async def add_creature(self, recipe, **kwargs):
        self.added.append(recipe)
        self.add_kwargs.append(kwargs)
        new = _FakeCreature(creature_id="spawned", name=recipe)
        self._by_id["spawned"] = new
        return new


def _ctx(*, agent=None, engine=None, creature_id=""):
    return UserCommandContext(
        agent=agent,
        extra={"engine": engine, "creature_id": creature_id},
    )


# ── /stop ────────────────────────────────────────────────────────────


class TestStop:
    @pytest.mark.asyncio
    async def test_stop_focused_creature(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        eng = _FakeEngine([c])
        result = await StopCommand().execute(
            "", _ctx(agent=c.agent, engine=eng, creature_id="c1")
        )
        assert result.success
        assert "Stopped alice" in result.output
        assert c.stop_calls == 1

    @pytest.mark.asyncio
    async def test_stop_named_creature(self):
        c1 = _FakeCreature(creature_id="c1", name="alice")
        c2 = _FakeCreature(creature_id="c2", name="bob")
        eng = _FakeEngine([c1, c2])
        result = await StopCommand().execute(
            "bob", _ctx(agent=c1.agent, engine=eng, creature_id="c1")
        )
        assert result.success
        assert c2.stop_calls == 1
        assert c1.stop_calls == 0

    @pytest.mark.asyncio
    async def test_stop_unknown_name_errors(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        eng = _FakeEngine([c])
        result = await StopCommand().execute(
            "nobody", _ctx(agent=c.agent, engine=eng, creature_id="c1")
        )
        assert not result.success
        assert "unknown" in (result.error or "").lower()

    @pytest.mark.asyncio
    async def test_stop_already_stopped(self):
        c = _FakeCreature(creature_id="c1", name="alice", running=False)
        eng = _FakeEngine([c])
        result = await StopCommand().execute(
            "", _ctx(agent=c.agent, engine=eng, creature_id="c1")
        )
        assert result.success
        assert "already stopped" in result.output


# ── /start ───────────────────────────────────────────────────────────


class TestStart:
    @pytest.mark.asyncio
    async def test_start_a_stopped_creature(self):
        c = _FakeCreature(creature_id="c1", name="alice", running=False)
        eng = _FakeEngine([c])
        result = await StartCommand().execute(
            "", _ctx(agent=c.agent, engine=eng, creature_id="c1")
        )
        assert result.success
        assert c.start_calls == 1
        assert c.is_running

    @pytest.mark.asyncio
    async def test_start_already_running_is_noop(self):
        c = _FakeCreature(creature_id="c1", name="alice", running=True)
        eng = _FakeEngine([c])
        result = await StartCommand().execute(
            "", _ctx(agent=c.agent, engine=eng, creature_id="c1")
        )
        assert result.success
        assert "already running" in result.output
        assert c.start_calls == 0


# ── /jobs ────────────────────────────────────────────────────────────


class TestJobs:
    @pytest.mark.asyncio
    async def test_no_executor_shows_message(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        result = await JobsCommand().execute("", _ctx(agent=c.agent))
        assert result.success
        assert "executor unavailable" in result.output.lower()

    @pytest.mark.asyncio
    async def test_empty_jobs_list(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        c.agent.executor = SimpleNamespace(get_running_jobs=lambda: [])
        result = await JobsCommand().execute("", _ctx(agent=c.agent))
        assert "No running jobs" in result.output

    @pytest.mark.asyncio
    async def test_lists_each_job(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        jobs = [
            JobStatus("j1", JobType.TOOL, "bash"),
            JobStatus("j2", JobType.SUBAGENT, "explore"),
        ]
        c.agent.executor = SimpleNamespace(get_running_jobs=lambda: jobs)
        result = await JobsCommand().execute("", _ctx(agent=c.agent))
        assert "bash" in result.output
        assert "explore" in result.output


# ── /channels ────────────────────────────────────────────────────────


class TestChannels:
    @pytest.mark.asyncio
    async def test_no_channels_message(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        eng = _FakeEngine([c])
        result = await ChannelsCommand().execute("", _ctx(engine=eng, creature_id="c1"))
        assert "no channels" in result.output.lower()

    @pytest.mark.asyncio
    async def test_lists_listen_and_send(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        c.listen_channels = ["alpha", "beta"]
        c.send_channels = ["alpha"]
        eng = _FakeEngine([c])
        result = await ChannelsCommand().execute("", _ctx(engine=eng, creature_id="c1"))
        assert "alpha" in result.output
        assert "beta" in result.output
        assert "listen" in result.output
        assert "send" in result.output


# ── /memory ──────────────────────────────────────────────────────────


class TestMemory:
    @pytest.mark.asyncio
    async def test_a_creature_without_session_state_is_an_error(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        result = await MemoryCommand().execute("", _ctx(agent=c.agent))
        assert result.error == "no focused creature"

    @pytest.mark.asyncio
    async def test_shows_every_note_whole_and_one_by_name(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        c.agent.session = Session(key="notes")
        c.agent.scratchpad = c.agent.session.scratchpad
        command, ctx = MemoryCommand(), _ctx(agent=c.agent)
        assert (await command.execute("", ctx)).output == "The memory is empty"

        long = "\n".join(f"L{i}" for i in range(200))
        notes = c.agent.session.scratchpad.notes
        notes.write("plan", long, CREATURE)
        notes.write("budget", "300 EUR", USER)
        c.agent.session.scratchpad.set("skills.enabled", "{}")

        out = (await command.execute("", ctx)).output
        assert out == f"## budget (you)\n300 EUR\n\n## plan\n{long}"
        assert (await command.execute(" plan ", ctx)).output == long
        assert "no note 'x'" in (await command.execute("x", ctx)).error

    @pytest.mark.asyncio
    async def test_the_user_sets_and_deletes_notes(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        c.agent.session = Session(key="memory")
        c.agent.scratchpad = c.agent.session.scratchpad
        notes, command = c.agent.scratchpad.notes, MemoryCommand()

        async def run(text):
            return await command.execute(text, _ctx(agent=c.agent))

        assert (await run('set "my plan" one\n  two')).success
        note = notes.get("my plan")
        assert (note.text, note.by) == ("one\n  two", USER)
        assert (await run('"my plan"')).output == "one\n  two"
        assert "What should 'x' say" in (await run("set x")).error
        assert "Usage: /memory delete" in (await run("delete")).error
        assert "no note 'x'" in (await run("delete x")).error
        assert (await run("set __x__ y")).error

        assert (await run("delete my")).error and notes.get("my plan")
        assert (await run('delete "my plan"')).success
        assert notes.current() == {}

        c.agent.scratchpad.set("skills.enabled", "{}")
        for name in ("a", "b"):
            notes.write(name, name, CREATURE)
        assert (await run("clear")).output == "Deleted 2 notes"
        assert (notes.current(), c.agent.scratchpad.get("skills.enabled")) == ({}, "{}")

    @pytest.mark.asyncio
    async def test_the_user_keeps_a_note_for_later_sessions(self, tmp_path):
        c = _FakeCreature(creature_id="c1", name="alice")
        agent, command = c.agent, MemoryCommand()
        agent.session = Session(key="memory")
        agent.scratchpad = agent.session.scratchpad
        agent.config = SimpleNamespace(name="alice", memory={}, agent_path=None)
        agent.executor = SimpleNamespace(_working_dir=tmp_path)
        quiet = KeptHost(changed=lambda *_: None, noticed=lambda *_: None)
        agent.kept_notes = KeptNotes(agent, agent.scratchpad.notes, quiet)

        async def run(text):
            return await command.execute(text, _ctx(agent=agent))

        assert "no note 'plan'" in (await run("keep plan")).error
        agent.scratchpad.notes.write("plan", "one", CREATURE)
        assert "later sessions have it too" in (await run("keep plan")).output
        assert (await run("")).output == f"## plan (kept, {date.today()}, you)\none"
        assert (await run("set plan two")).output == "Saved kept note 'plan'"
        assert (await run("plan")).output == "two"
        agent.scratchpad.notes.write("own", "x", CREATURE)
        assert (await run("clear")).output == "Deleted 1 note; 1 kept note stays"
        agent.scratchpad.notes.write("plan", "other", CREATURE)
        assert "says something else already:\ntwo" in (await run("keep plan")).error
        await run("delete plan")
        assert (await run("delete plan")).output == "Deleted kept note 'plan'"
        assert (await run("")).output == "The memory is empty"

    @pytest.mark.asyncio
    async def test_the_user_shares_a_note_with_the_team(self):
        c = _FakeCreature(creature_id="c1", name="alice")
        agent, command = c.agent, MemoryCommand()
        agent.session = Session(key="memory")
        agent.scratchpad = agent.session.scratchpad
        agent.config = SimpleNamespace(name="alice")

        async def run(text):
            return await command.execute(text, _ctx(agent=agent))

        agent.scratchpad.notes.write("plan", "one", CREATURE)
        assert "memory of this creature is off" in (await run("share plan")).error
        assert agent.scratchpad.notes.get("plan").text == "one"
        team = join_team(agent, agent.scratchpad.notes)
        assert "every creature of the graph has it" in (await run("share plan")).output
        assert (await run("")).output == f"## plan (team, {date.today()}, you)\none"
        assert (await run("clear")).output == "Deleted 0 notes; 1 team note stays"
        assert (await run("delete plan")).output == "Deleted team note 'plan'"
        assert team.current() == {}

    def test_the_former_names_still_reach_it(self):
        for name in ("memory", "scratchpad", "pad"):
            assert isinstance(get_builtin_user_command(name), MemoryCommand)


# ── /spawn ───────────────────────────────────────────────────────────


class TestSpawn:
    @pytest.mark.asyncio
    async def test_unprivileged_focus_rejects_spawn(self):
        c = _FakeCreature(creature_id="c1", name="alice", privileged=False)
        eng = _FakeEngine([c])
        result = await SpawnCommand().execute(
            "examples/worker", _ctx(engine=eng, creature_id="c1")
        )
        assert not result.success
        assert "privileged" in (result.error or "").lower()

    @pytest.mark.asyncio
    async def test_privileged_focus_spawns(self):
        c = _FakeCreature(creature_id="c1", name="alice", privileged=True)
        eng = _FakeEngine([c])
        result = await SpawnCommand().execute(
            "examples/worker", _ctx(engine=eng, creature_id="c1")
        )
        assert result.success
        assert eng.added == ["examples/worker"]
        # The focus creature owns the terminal; the spawned one never reads it. It joins the
        # focus creature's graph, where that one can see and message it.
        (added,) = eng.add_kwargs
        assert (added["graph"], added["io"]) == (c.graph_id, "hosted")

    @pytest.mark.asyncio
    async def test_missing_recipe_arg(self):
        c = _FakeCreature(creature_id="c1", name="alice", privileged=True)
        eng = _FakeEngine([c])
        result = await SpawnCommand().execute("", _ctx(engine=eng, creature_id="c1"))
        assert not result.success
        assert "usage" in (result.error or "").lower()


@pytest.mark.parametrize(
    "command", [StopCommand, StartCommand, SpawnCommand, ChannelsCommand]
)
def test_engine_commands_ask_for_the_engine(command):
    """Surfaces hand the engine only to commands that declare they need it."""
    assert command.needs_engine is True
