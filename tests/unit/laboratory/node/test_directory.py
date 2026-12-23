"""Unit tests for :mod:`kohakuterrarium.laboratory.node.directory`."""

import asyncio

import kohakuterrarium.terrarium.creature.model_names as model_names
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.node.directory import DirectoryReporter
from kohakuterrarium.studio.node.sessions.known import describe
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


class _Link:
    """The link of a node process that keeps what the host is told."""

    def __init__(self):
        self.told = []

    async def notify(self, *, to_node, namespace, type, body):
        await asyncio.sleep(0)
        self.told.append(body)


async def _engine_with(count):
    engine = Terrarium()
    for number in range(count):
        await engine.add_creature(AgentConfig(name=f"a{number}"), llm=ScriptedLLM([""]))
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
