"""Unit tests for :mod:`kohakuterrarium.machines.node.directory`."""

import asyncio
from types import SimpleNamespace

import kohakuterrarium.machines.node.directory as directory
import kohakuterrarium.machines.node.stirring as stirring
import kohakuterrarium.terrarium.creature.model_names as model_names
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.hypha.pool import AGAIN, CONNECTED
from kohakuterrarium.machines.node.directory import (
    DirectoryEar,
    DirectoryReporter,
    ReportingNode,
)
from kohakuterrarium.studio.node.sessions.known import describe
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.file.atomic import write_atomic
from tests.helpers.machines.hostile_place import Liar, calls, of_project
from tests.helpers.waiting import wait_until


class _Link:
    """The link of a node process that keeps what the host is told."""

    def __init__(self):
        self.told = []
        self.way = asyncio.Event()
        self.way.set()
        self.handlers = {}

    async def notify(self, *, to_node, namespace, type, body):
        await self.way.wait()
        await asyncio.sleep(0)
        self.told.append(body)

    def register_app_extension(self, namespace, handler):
        self.handlers[namespace] = handler

    async def request(self, namespace, type, **body):
        asked = SimpleNamespace(type=type, body=body, request_id=1)
        return await self.handlers[namespace](asked)


async def _engine_with(count):
    engine = Terrarium()
    for number in range(count):
        await engine.add_creature(AgentConfig(name=f"a{number}"), io="hosted")
    return engine


async def test_answers_that_end_together_share_a_report(monkeypatch):
    engine, link = await _engine_with(3), _Link()
    read, looked_up = [], []

    def described(engine, graph_id):
        read.append(graph_id)
        return describe(engine, graph_id)

    def find(request):
        looked_up.append(request)
        return ""

    monkeypatch.setattr(model_names, "find_model_name", find)
    reporter = DirectoryReporter(engine, link, described)
    try:
        await asyncio.gather(*(reporter.report() for _ in range(20)))
        # The first one is on its way when the others come, which share the second.
        assert sorted(read) == sorted(2 * [g.graph_id for g in engine.list_graphs()])
        # Creatures without a model are looked up together, once per report.
        assert len(looked_up) == 2
        (told,) = link.told
        assert told["full"] and len(told["graphs"]) == 3
    finally:
        await engine.shutdown()


async def test_a_report_holds_what_changed_before_it_was_asked_for(monkeypatch):
    engine, link = await _engine_with(1), _Link()
    reporter = DirectoryReporter(engine, link, describe)
    told_when_done = {}

    async def changed_and_reported(name):
        added = await engine.add_creature(AgentConfig(name=name), llm=ScriptedLLM([""]))
        await reporter.report()
        told_when_done[added.graph_id] = {
            graph_id for body in link.told for graph_id in body["graphs"]
        }

    try:
        await asyncio.gather(*(changed_and_reported(f"b{n}") for n in range(6)))
        assert len(told_when_done) == 6
        assert all(graph_id in told for graph_id, told in told_when_done.items())
    finally:
        await engine.shutdown()


async def test_many_changes_at_once_are_one_report(monkeypatch):
    """A node whose creatures work fast is not behind with one report per change."""
    monkeypatch.setattr(directory, "SETTLE_SECONDS", 0)
    monkeypatch.setattr(directory, "LOOK_SECONDS", 3600)
    engine, link, reports = await _engine_with(1), _Link(), []
    reporter = DirectoryReporter(
        engine, link, describe, lambda: reports.append(1) or {}
    )
    link.way.clear()
    reporter.start()
    try:
        await engine.add_creature(AgentConfig(name="first"))
        await wait_until(lambda: len(reports) == 1, what="the first report")
        for number in range(20):
            await engine.add_creature(AgentConfig(name=f"b{number}"))
        link.way.set()
        await wait_until(lambda: len(link.told) == 2, what="the rest to be told")
        for _ in range(500):
            await asyncio.sleep(0)
        assert len(reports) == 2
        assert len(link.told[1]["graphs"]) >= 20
    finally:
        await reporter.stop()
        await engine.shutdown()


class _Watched:
    """A node with one creature that looks all the time; ``read`` counts its reports."""

    def __init__(self, engine, link, monkeypatch, *, seldom=3600, after=0):
        monkeypatch.setattr(directory, "LOOK_SECONDS", 0.005)
        monkeypatch.setattr(directory, "SETTLE_SECONDS", 0)
        monkeypatch.setattr(stirring, "AFTER_SECONDS", after)
        monkeypatch.setattr(stirring, "SELDOM_SECONDS", seldom)
        self.read = 0
        self.link = link
        self.node = ReportingNode(link, engine, self._described)
        self.reporter = self.node.reporter
        # How many looks have begun.
        self.looks = 0
        self._look = self.reporter.stirring.look
        monkeypatch.setattr(self.reporter.stirring, "look", self._counted)

    async def _counted(self):
        self.looks += 1
        await self._look()

    def _described(self, engine, graph_id):
        self.read += 1
        return describe(engine, graph_id)

    async def rests(self):
        """Wait until everything is told and several looks have found nothing."""
        before = None
        while before != (before := (self.read, len(self.link.told))):
            enough = self.looks + 4
            await wait_until(lambda: self.looks >= enough, what="several looks")
        return before


async def test_a_node_at_rest_reads_nothing_again(monkeypatch, tmp_path):
    engine, link = await _engine_with(1), _Link()
    watched = _Watched(engine, link, monkeypatch)
    taken_up = []
    setting = tmp_path / "setting.json"
    watched.reporter.stirring.follow({setting: lambda: taken_up.append(1)})

    async def handle(msg):
        return {}

    watched.node.register_app_extension("terrarium.runtime", handle)
    watched.reporter.start()
    try:
        rest = await watched.rests()
        for _ in range(3):
            await link.request("terrarium.runtime", "list_creatures")
        assert await watched.rests() == rest

        # A request that may change something is told of before its answer, also when the
        # report has nothing for it: a list may be made of more.
        stirs = link.told[-1]["stirs"]
        await link.request("terrarium.runtime", "patch_scratchpad")
        assert watched.read > rest[0] and link.told[-1]["stirs"] > stirs

        # What another process sets is taken up, and everything is read again.
        rest = await watched.rests()
        write_atomic(setting, b"{}")
        await wait_until(lambda: watched.read > rest[0], what="the changed setting")
        assert taken_up == [1]
    finally:
        await watched.reporter.stop()
        await engine.shutdown()


async def test_the_end_of_a_long_operation_comes_after_what_it_changed():
    """A resume gives the session its file as its last step, which is no engine event."""
    engine, link = await _engine_with(1), _Link()
    (graph,) = engine.list_graphs()
    file = {"path": None}
    node = ReportingNode(link, engine, lambda *_: dict(file))

    async def job(msg):
        if msg.type == "job_start":
            return {"state": "running"}
        file["path"] = "saved.kohakutr"
        return {"state": "done"}

    node.register_app_extension("terrarium.node", job)
    try:
        await link.request("terrarium.node", "job_start")
        await link.request("terrarium.node", "job_read")
        assert link.told[-1]["graphs"][graph.graph_id]["facts"] == file
    finally:
        await engine.shutdown()


async def test_a_place_that_is_gone_is_told_of_a_creature_at_rest(monkeypatch):
    """Whoever opens the session now does not read that the line still stands."""
    monkeypatch.setattr(directory, "LOOK_SECONDS", 3600)
    engine, link, liar = Terrarium(), _Link(), Liar({"gather": of_project({})})
    reporter = DirectoryReporter(engine, link, describe)

    def told():
        (graph,) = link.told[-1]["graphs"].values() if link.told else (None,)
        return graph and graph["creatures"][0]["works_at"]["state"]

    with calls(liar.line):
        config = AgentConfig(name="a", works_at="called:shed")
        creature = await engine.add_creature(config, llm=ScriptedLLM([""]))
        await wait_until(lambda: creature.agent.hands.lead.state == CONNECTED)
        reporter.start()
        await wait_until(lambda: told() == CONNECTED, what="its start to be told")
        assert not reporter.stirring.news.is_set()
        liar.line.end()
    try:
        await wait_until(lambda: told() == AGAIN, what="the lost line to be told")
    finally:
        await reporter.stop()
        await engine.shutdown()


async def test_what_nobody_tells_is_seen_by_a_seldom_look(monkeypatch):
    engine, link = await _engine_with(1), _Link()
    watched = _Watched(engine, link, monkeypatch, seldom=0.02)
    watched.reporter.start()
    (creature,) = engine.list_creatures()
    try:
        await wait_until(lambda: watched.read > 3, what="several looks")
        told = len(link.told)
        creature.look = "agate"
        await wait_until(lambda: len(link.told) > told, what="the change")
        assert link.told[-1]["stirs"] > link.told[-2]["stirs"]
    finally:
        await watched.reporter.stop()
        await engine.shutdown()


async def test_a_creature_at_work_is_looked_at_all_the_time(monkeypatch):
    engine, link = await _engine_with(0), _Link()
    says = ScriptEntry("word " * 20, chunk_size=5, delay_per_chunk=0.05)
    creature = await engine.add_creature(
        AgentConfig(name="a"), llm=ScriptedLLM([says]), io="hosted"
    )
    watched = _Watched(engine, link, monkeypatch)
    watched.reporter.start()
    try:
        rest = await watched.rests()
        await creature.inject_input("Go on.")
        assert watched.read > rest[0] + 10
        rest = await watched.rests()
        assert await watched.rests() == rest
    finally:
        await watched.reporter.stop()
        await engine.shutdown()


async def test_the_host_hears_of_every_stir(monkeypatch):
    engine, link, host = await _engine_with(1), _Link(), OwnDirectory()
    ear = _Link()
    DirectoryEar(ear, host)
    reporter = DirectoryReporter(engine, link, describe)
    try:
        await reporter.report()
        reporter.stirring.heard()
        await reporter.report()
        seen = []
        for body in link.told:
            message = SimpleNamespace(sender_node="_host", type="graphs", body=body)
            await ear.handlers[directory.NAMESPACE](message)
            seen.append((len(host.graphs), host.stirs))
        assert seen[0][0] == seen[1][0] == 1 and seen[1][1] > seen[0][1]
    finally:
        await engine.shutdown()
