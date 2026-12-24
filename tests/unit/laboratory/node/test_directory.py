"""Unit tests for :mod:`kohakuterrarium.laboratory.node.directory`."""

import asyncio

import kohakuterrarium.laboratory.node.directory as directory
import kohakuterrarium.terrarium.creature.model_names as model_names
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.node.directory import DirectoryReporter
from kohakuterrarium.studio.node.sessions.known import describe
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


class _Link:
    """The link of a node process that keeps what the host is told."""

    def __init__(self):
        self.told = []
        self.way = asyncio.Event()
        self.way.set()

    async def notify(self, *, to_node, namespace, type, body):
        await self.way.wait()
        await asyncio.sleep(0)
        self.told.append(body)


async def _engine_with(count):
    engine = Terrarium()
    for number in range(count):
        await engine.add_creature(AgentConfig(name=f"a{number}"))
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
