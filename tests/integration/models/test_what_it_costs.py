"""Integration test for what KT spends without being asked, and what it tells of it.

The models are scripted and write down what every call took, also one that breaks. What
the session, its report and ``kt usage`` say is held against that bill.
"""

import argparse
import asyncio
import re
from contextlib import closing
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI, Request

import kohakuterrarium.terrarium.budding.bud as budding
from kohakuterrarium.builtins.plugins.budget.command import MoreCommand
from kohakuterrarium.builtins.user_commands.btw import BtwCommand
from kohakuterrarium.cli.history import search_cli
from kohakuterrarium.cli.usage import usage_cli
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.core.token_ledger import token_snapshot
from kohakuterrarium.errors import KTError, UnansweredError
from kohakuterrarium.llm.cost import paid_usd
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.questions import stopped_drives_in
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record
from kohakuterrarium.studio.identity.session_summary import save_settings
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.drives.decide import finish_record, go_on_record
from kohakuterrarium.studio.sessions.search.build import build_index
from kohakuterrarium.studio.sessions.search.search import search_session_history
from kohakuterrarium.studio.sessions.summary import tracking
from kohakuterrarium.studio.usage.spent import spent, used_since
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.budding.asked import BudAsked
from kohakuterrarium.terrarium.creature.modules import agent_toggle_plugin
from kohakuterrarium.terrarium.drive.delivery import held as held_back
from kohakuterrarium.terrarium.drive.goal import build_goal_spec
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DrivePatch
from kohakuterrarium.terrarium.drive.service.calls import create_record
from kohakuterrarium.terrarium.drive.standing import Stop, stop_text
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.logins.fake_chatgpt import PIXEL
from tests.helpers.machines.two_workers import two_workers
from tests.helpers.managers.gem_life import call
from tests.helpers.network.local_server import serving
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

USER = ActorRef("user", "alice")


class Bill:
    """What all scripted models answer, and the tokens each call took."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []
        # What is answered to a message that holds the words.
        self.answers: dict[str, str] = {}
        # So many calls from now on break after their answer.
        self.breaks = 0

    @property
    def tokens(self) -> int:
        return sum(map(sum, self.calls))

    def entry(self, last: str) -> ScriptEntry:
        text = next((a for words, a in self.answers.items() if words in last), "Fine.")
        sent, got = 1000 + 7 * len(self.calls), 10
        self.calls.append((sent, got))
        broken = self.breaks > 0
        self.breaks -= broken
        usage = {"prompt_tokens": sent, "completion_tokens": got}
        usage["total_tokens"] = sent + got
        return ScriptEntry(text, usage=usage, breaks=broken)


class Mind(ScriptedLLM):
    provider_name, model = "openai", "gpt-6-sol"

    def __init__(self, bill: Bill) -> None:
        super().__init__()
        self._bill = bill

    def fork(self) -> "Mind":
        return Mind(self._bill)

    def _find_entry(self, messages: list[dict]) -> ScriptEntry:
        return self._bill.entry(self._last_user(messages))


@pytest.fixture
def bill(monkeypatch):
    bill = Bill()
    install_llm_seam(monkeypatch, lambda: Mind(bill))
    yield bill
    close_session_index()


def _creature(folder: Path, name: str, **more) -> str:
    config = {
        "name": name,
        "system_prompt": f"You are {name}.",
        "tool_format": "bracket",
        "input": {"type": "none"},
        "output": {"type": "none"},
        **more,
    }
    (folder / name).mkdir()
    (folder / name / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    return str(folder / name)


async def _ask_beside(agent, words: str) -> str:
    """Ask with ``/btw`` and wait for the answer; the id of the conversation."""
    asked = await BtwCommand().execute(words, UserCommandContext(agent=agent))
    assert asked.success, asked.error
    await agent.subagent_manager.wait_for(asked.data["job_id"])
    return asked.data["job_id"]


async def test_every_call_of_a_session_counts_once(bill, tmp_path, monkeypatch, capsys):
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    save_settings({"model": "openai/gpt-6-sol"})
    explore = [{"name": "explore", "type": "builtin"}]
    compact = {"keep_recent_turns": 1}
    config = _creature(tmp_path, "ann", subagents=explore, compact=compact)
    async with Terrarium(session_dir=str(sessions)) as engine:
        tracking.track(engine)
        ann = await engine.add_creature(config, pwd=str(tmp_path))
        clock = ann.agent.outage.clock = FakeClock(1_700_000_000.0)
        hook = tracking.hook_of(ann.agent.session_store)

        # The model breaks off in its answer, and is asked again.
        bill.breaks = 1
        turn = asyncio.create_task(ann.agent.run("hello"))
        await wait_until(lambda: (ann.turn_status() or {}).get("outage"), timeout=20)

        async def settled() -> None:
            await asyncio.sleep(0.02)
            await wait_until(lambda: clock.waiters or turn.done(), timeout=20)

        await clock.advance(300, settled)
        assert (await turn).ok
        assert len(bill.calls) >= 2

        # A sub-agent works for it.
        look = call("explore", "count the files", run_in_background="false")
        bill.answers = {"look around": look}
        assert (await ann.agent.run("look around")).ok

        # Its conversation is compacted; the first try breaks.
        bill.answers = {}
        await hook.idle()
        bill.breaks = 1
        for _ in range(2):
            assert ann.agent.compact_manager.trigger_compact()
            await ann.agent.compact_manager.wait_for_current()
        assert (await ann.agent.run("and now?")).ok

        # The user asks beside it, and once more; how full it is does not change.
        filled = token_snapshot(ann.agent)["context_tokens"]
        page = asyncio.Queue()
        ann.agent.output_router.add_secondary(StreamOutput("ann", page))
        side = await _ask_beside(ann.agent, "What was that?")
        frames = [page.get_nowait() for _ in range(page.qsize())]
        costs = [
            one["cost_usd"]
            for one in frames
            if one.get("activity_type") == "subagent_token_update"
        ]
        assert costs and costs[-1] > 0
        await _ask_beside(ann.agent, f"--continue {side} And why?")
        assert token_snapshot(ann.agent)["context_tokens"] == filled
        await hook.idle()

    now = datetime.now().astimezone()
    found = spent([sessions], now)
    assert found.total().tokens == bill.tokens
    assert found.total().cost["cost_usd"] > 0
    what = dict(found.by(lambda _, used: used.what))
    assert what.keys() == {"", "explore", "btw", "compaction", "session_summary"}

    # Of what came since a moment, each session has its part and the sum is the same.
    folders = [(sessions, None)]
    since = used_since(folders, now - timedelta(hours=1), now, 366)
    assert since["tokens"] == bill.tokens == since["sessions"][0]["tokens"]
    assert since["cost_usd"] == found.total().cost["cost_usd"]
    later = used_since(folders, now + timedelta(seconds=1), now, 366)
    assert later["tokens"] == 0 and later["sessions"] == []
    stranger = used_since([(sessions, "bob")], now - timedelta(hours=1), now, 366)
    assert stranger["sessions"] == []

    async def asked(days: str) -> int:
        return await asyncio.to_thread(usage_cli, argparse.Namespace(days=days))

    assert await asked("") == 0
    page = capsys.readouterr().out
    assert re.search(r"^- session summaries: \S+ in", page, re.M)
    assert re.search(r"^- sub-agent explore: \S+ in", page, re.M)
    assert re.search(r"^- side conversations \(/btw\): \S+ in", page, re.M)
    assert await asked("zebra") == 2


PURSE = """
from kohakuterrarium.modules.plugin.base import BasePlugin

class Purse(BasePlugin):
    name = "purse"

    @classmethod
    def option_schema(cls):
        return {"budget_usd": {"type": "float", "default": 0}}

    def __init__(self, options=None, **more):
        super().__init__()
        self.options = {"budget_usd": 0, **(options or {}), **more}
"""


@pytest.mark.parametrize(
    "where",
    [
        "config",
        "config of KT 2",
        "session",
        "session over config",
        "settings",
        "own limit",
    ],
)
async def test_a_limit_of_a_plugin_that_is_gone_goes_on_holding(
    bill, tmp_path, monkeypatch, where
):
    """Fault: with the next version of a package a creature spends without an end."""
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    pack = packages_dir() / "purses"
    pack.mkdir(parents=True)
    (pack / "old_purse.py").write_text(PURSE, "utf-8")
    entry = {"name": "purse", "module": "old_purse", "class": "Purse"}

    def release(**more) -> None:
        manifest = {"name": "purses", "plugins": [{**entry, **more}]}
        (pack / "kohaku.yaml").write_text(yaml.safe_dump(manifest), "utf-8")

    release()
    limit = {"budget_usd": 0.005}
    plugins = {
        "config": [{"name": "purse", "options": limit}],
        "config of KT 2": [{"name": "purse", "options": {"options": limit}}],
        "session over config": [{"name": "purse", "options": {"budget_usd": 0.001}}],
        "own limit": [
            {"name": "purse", "options": {"budget_usd": 0.001}},
            {"name": "budget", "options": {"cost_budget": {"hard": 0.005}}},
        ],
    }
    config = _creature(tmp_path, "ann", plugins=plugins.get(where, []))
    written = (Path(config) / "config.yaml").read_text("utf-8")
    settings = {}
    if where == "settings":
        settings["defaults"] = {
            "plugin": {"purse": {"enabled": True, "options": limit}}
        }

    async with Terrarium(session_dir=str(sessions)) as engine:
        ann = await engine.add_creature(config, pwd=str(tmp_path))
        if where.startswith("session"):
            ann.agent.plugin_options.set("purse", limit)
            await agent_toggle_plugin(ann.agent, "purse", True)
        assert (await ann.agent.run("hello")).ok
        file = ann.agent.session_store.path

    release(gone=True, limits={"budget_usd": "budget.cost_budget.hard"})

    def notes(agent) -> list[str]:
        return [note for note in agent.config_notes if "budget_usd" in note]

    async with Terrarium(session_dir=str(sessions)) as engine:
        if where == "settings":
            await engine.add_creature(config, pwd=str(tmp_path), settings=settings)
            [ann] = [one.agent for one in engine.list_creatures()]
            assert (await ann.run("hello")).ok
        else:
            await engine.adopt_session(file)
            [ann] = [one.agent for one in engine.list_creatures()]
        told = "`cost_budget: {soft: 0.004, hard: 0.005}`"
        assert [told in note for note in notes(ann)] == [True] * (where != "own limit")
        ends = [(await ann.run("and now?")).status for _ in range(3)]
        assert ends == ["ok", "ok", "stopped"] and len(bill.calls) == 3 + (
            where == "settings"
        )
        file = ann.session_store.path
        assert (Path(config) / "config.yaml").read_text("utf-8") == written

    # It holds after the next start too, until the user turns it off.
    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(file)
        [ann] = [one.agent for one in engine.list_creatures()]
        assert (await ann.run("and now?")).status == "stopped"
        await agent_toggle_plugin(ann, "budget", False)
        assert (await ann.run("and now?")).ok
    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(file)
        [ann] = [one.agent for one in engine.list_creatures()]
        assert (await ann.run("and now?")).ok


async def test_a_session_stops_at_its_money_limit_until_the_user_allows_more(
    bill, tmp_path, monkeypatch
):
    """What sub-agents cost and what was paid before a resume count; nothing is lost."""
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    explore = [{"name": "explore", "type": "builtin"}]
    budget = [{"name": "budget", "options": {}}]
    config = _creature(tmp_path, "ann", subagents=explore, plugins=budget)

    async def paid(agent) -> float:
        return paid_usd(await agent.whole_cost())

    async with Terrarium(session_dir=str(sessions)) as engine:
        ann = (await engine.add_creature(config, pwd=str(tmp_path))).agent
        assert (await ann.run("hello")).ok
        one = await paid(ann)
        assert one > 0
        # What was spent before the limit is in it. Three requests are above it.
        limit = {"cost_budget": {"soft": one * 1.5, "hard": one * 2.5}}
        ann.plugin_options.set("budget", limit)
        look = call("explore", "count the files", run_in_background="false")
        bill.answers = {"look around": look}
        ended = await ann.run("look around")
        assert ended.status == "stopped" and "/btw" in ended.error
        assert len(bill.calls) == 3
        assert await paid(ann) == pytest.approx(3 * one, rel=0.1)
        assert (await ann.run("what did you find?")).status == "stopped"
        assert len(bill.calls) == 3
        [file] = [ann.session_store.path]

    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(file)
        [ann] = [creature.agent for creature in engine.list_creatures()]
        assert await paid(ann) == pytest.approx(3 * one, rel=0.1)
        assert (await ann.run("and now?")).status == "stopped"
        side = await _ask_beside(ann, "Is it worth it?")
        assert len(bill.calls) == 3
        _, told = ann.subagent_manager.side_conversation(side)
        assert told["stop_parts"]["code"] == "cost_reached"
        assert await ann.allow_more()
        await wait_until(lambda: len(bill.calls) == 4, timeout=20)
        await wait_until(lambda: not ann.is_processing, timeout=20)
        assert not await ann.allow_more()
        # A question beside it is paid from the same money.
        await _ask_beside(ann, "Was it worth it?")
        assert len(bill.calls) == 5
        assert await paid(ann) == pytest.approx(5 * one, rel=0.1)
        said = [str(row) for row in ann.controller.conversation.to_messages()]
        for words in ("what did you find?", "and now?"):
            assert any(words in row for row in said)
        # Where the limit stops only such a question, it goes on once more is allowed,
        # and the creature, which has nothing left to do, is not woken.
        told = {}
        for _ in range(3):
            side = await _ask_beside(ann, "And how much longer?")
            _, told = ann.subagent_manager.side_conversation(side)
            if told.get("stop_parts"):
                break
        assert told["stop_parts"]["more"] and told["way_on"] == "more"
        before = len(bill.calls)
        for command in ("--more", f"--more {side}"):
            went = await BtwCommand().execute(command, UserCommandContext(agent=ann))
            await ann.subagent_manager.wait_for(side)
        assert went.error
        await wait_until(lambda: not ann.is_processing, timeout=20)
        assert len(bill.calls) == before + 1
        said, meta = ann.subagent_manager.side_conversation(side)
        asked = [m for m in said.get_messages() if "how much longer" in str(m.content)]
        assert len(asked) == 1 and said.get_last_message().role == "assistant"
        assert (meta["status"], meta["way_on"]) == ("done", "ask")
        assert told["title"] == meta["title"]
        assert told["ended_at"] <= meta["started_at"] <= meta["ended_at"]


async def test_a_price_of_the_users_counts_from_the_limit_to_the_report(
    bill, tmp_path, monkeypatch, capsys
):
    """What was recorded before the price was given is worked out with it too."""
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    monkeypatch.setattr(Mind, "provider_name", "my-server")
    monkeypatch.setattr(Mind, "model", "big-one-70b")
    # Another server has the same model at a price of its own.
    save_backend(LLMBackend("dear", "openai", base_url="http://127.0.0.1:2/v1"))
    dear = {"input": 9000.0, "output": 0.0}
    save_profile_record("a-big-one", "big-one-70b", "dear", price=dear)
    server = LLMBackend("my-server", "openai", base_url="http://127.0.0.1:1/v1")
    save_backend(server)
    model = ("big-one", "big-one-70b", "my-server")
    save_profile_record(*model)
    limit = {"cost_budget": {"soft": 1.5, "hard": 2.5}}
    budget = [{"name": "budget", "options": limit}]
    config = _creature(tmp_path, "ann", plugins=budget, llm="my-server/big-one")
    async with Terrarium(session_dir=str(sessions)) as engine:
        ann = (await engine.add_creature(config, pwd=str(tmp_path))).agent

        def gaps() -> list[str]:
            listed = ann.plugins.list_plugins_with_options()
            [about] = [plugin for plugin in listed if plugin["name"] == "budget"]
            return [gap["what"] for gap in about["gaps"]]

        for _ in range(3):
            assert (await ann.run("hello")).ok
        assert gaps() == ["cost_price"]
        assert paid_usd(await ann.whole_cost()) == 0

        # A thousand tokens and a little for a dollar.
        price = {"input": 1000.0, "output": 0.0}
        save_profile_record(*model, price=price)
        assert gaps() == []
        # The limit counts from now on: the third goes above it, the fourth is not asked.
        ends = [(await ann.run("and now?")).status for _ in range(4)]
        assert ends == ["ok", "ok", "ok", "stopped"]
        assert len(bill.calls) == 6

    now = datetime.now().astimezone()
    dollars = sum(sent for sent, _got in bill.calls) / 1000
    assert spent([sessions], now).total().cost["cost_usd"] == pytest.approx(dollars)
    asked = argparse.Namespace(days="")
    assert await asyncio.to_thread(usage_cli, asked) == 0
    assert re.search(
        r"^- my-server/big-one \(your price\): ", capsys.readouterr().out, re.M
    )


async def test_a_team_shares_the_limit_of_the_one_that_spawned_it(
    bill, tmp_path, monkeypatch
):
    """Whoever is spawned must not be a way past the limit, and nobody is left behind."""
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    config = _creature(tmp_path, "ann", plugins=[{"name": "budget", "options": {}}])
    async with Terrarium(session_dir=str(sessions)) as engine:
        ann = await engine.add_creature(config, pwd=str(tmp_path))

        async def spawn(name: str, parent, **more):
            place = _creature(tmp_path, name)
            graph, above = ann.graph_id, parent.creature_id
            return await engine.add_creature(
                place, pwd=str(tmp_path), graph=graph, parent_creature_id=above, **more
            )

        ben = await spawn("ben", ann)
        cid = await spawn("cid", ben)
        eva = await spawn("eva", ann, is_privileged=True)
        assert (await ann.agent.run("hello")).ok
        one = paid_usd(await ann.agent.whole_cost())
        limit = {"cost_budget": {"hard": one * 2.5}}
        ann.agent.plugin_options.set("budget", limit)

        assert (await eva.agent.run("hello")).ok
        assert (await ben.agent.run("hello")).ok
        assert (await cid.agent.run("hello")).ok
        assert len(bill.calls) == 4
        # Three of them are above the limit, and that of the user's own is not in it.
        for held in (ben, cid):
            for _ in range(2):
                ended = await held.agent.run("and now?")
                assert ended.status == "stopped" and "of ann is reached" in ended.error
        assert len(bill.calls) == 4
        assert (await eva.agent.run("and now?")).ok

        # A bud of the user begins at zero with the same limit for itself; one that a
        # creature made is its child.
        bud = await engine.bud(ann, name="bud")
        mine = await budding.bud(engine, ann, BudAsked(name="mine"), parent=ann)
        await mine.agent.run("and now?")
        assert len(bill.calls) == 5
        assert (await bud.agent.run("and now?")).ok
        guards = [both.agent.plugins.get_plugin("budget") for both in (ann, bud)]
        (hers, about_her), (its, about_it) = [
            (guard.ui_state(), [(gap["what"], gap["names"]) for gap in guard.gaps()])
            for guard in guards
        ]
        assert (hers["bud_of"], hers["buds"]) == ("", ["bud"])
        assert (its["bud_of"], its["buds"]) == ("ann", [])
        assert its["axes"]["cost"]["hard"] == limit["cost_budget"]["hard"]
        assert about_her == [("cost_buds", ["bud"])]
        assert about_it == [("cost_bud_of", ["ann"])]
        for gone in (bud, mine):
            await engine.remove_creature(gone.creature_id)

        # What is removed was paid all the same.
        await engine.remove_creature(cid.creature_id)
        team = {n: paid_usd(c) for n, c in await ann.agent.team_money.costs()}
        assert team == {name: pytest.approx(one, rel=0.1) for name in ("ben", "cid")}
        said = (await ann.agent.run("and now?")).error
        assert re.search(r"it spawned \((ben|cid) \$[\d.]+, (ben|cid) \$", str(said))
        [file] = [ann.agent.session_store.path]

    before = len(bill.calls)
    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(file)
        team = {one.name: one.agent for one in engine.list_creatures()}
        assert (await team["ann"].run("and now?")).status == "stopped"
        assert len(bill.calls) == before
        assert await team["ann"].allow_more()
        await wait_until(lambda: len(bill.calls) == before + 2, timeout=20)
        for name in ("ann", "ben"):
            await wait_until(lambda: not team[name].is_processing, timeout=20)
            said = str(team[name].controller.conversation.to_messages())
            assert "beyond it" in said
        # A fork has all of them too, and none of what they spent.
        store, copy = team["ann"].session_store, str(tmp_path / "copy.kohakutr")
        cut = {"at_event_id": store.global_max_event_id, "moment": float("inf")}
        await store.run(lambda: store.fork(copy, **cut).close())

    before = len(bill.calls)
    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(copy)
        team = {one.name: one.agent for one in engine.list_creatures()}
        assert paid_usd(await team["ann"].whole_cost()) == 0
        assert not await team["ann"].allow_more()
        assert (await team["ann"].run("and here?")).ok
        assert (await team["ben"].run("and here?")).ok
        assert (await team["ben"].run("and there?")).ok
        assert (await team["ann"].run("and then?")).status == "stopped"
        assert len(bill.calls) == before + 3


async def test_a_goal_goes_on_beyond_a_limit_on_another_machine(
    bill, tmp_path, monkeypatch
):
    """The one with the limit works on ``w1``, the one with the goal on ``w2``."""
    monkeypatch.setattr(held_back, "LOOK_SECONDS", 0.1)
    bill.answers = {"tidy the logs": call("glob", pattern="*.log")}
    tools = [{"name": "glob", "type": "builtin"}]
    guard = [{"name": "budget", "options": {}}]
    who = {"actor": USER, "is_privileged": True}
    async with two_workers() as (service, engines, _w1, _w2):
        config = _creature(tmp_path, "lead", plugins=guard, tools=tools)
        lead = await service.add_creature(config, on_node="w1", is_privileged=True)
        lead = engines["w1"].get_creature(lead.creature_id)
        context = ToolContext(
            agent_name="lead",
            creature_id=lead.creature_id,
            session=None,
            working_dir=None,
            environment=lead.agent.environment,
        )
        place = _creature(tmp_path, "below", tools=tools)
        order = {"config_path": place, "machine": "w2", "name": "below"}
        assert not (await GroupAddNodeTool()._execute(order, context=context)).error
        [below] = engines["w2"].list_creatures()
        assert (await lead.agent.run("hello")).ok
        limit = 4 * paid_usd(await lead.agent.whole_cost())
        lead.agent.plugin_options.set("budget", {"cost_budget": {"hard": limit}})
        body = {
            "kind": "goal",
            "title": "Tidy",
            "scope_type": "graph",
            "spec": build_goal_spec("tidy the logs", autonomy="continue_when_ready"),
            "assignee_creature_id": below.creature_id,
        }
        made = await create_record(
            service, graph_id=below.graph_id, body=body, operator=True, **who
        )
        goal = made["drive_id"]

        async def rests() -> int:
            """Waits until the limit stops the goal; the calls until then."""
            while True:
                stopped = (await service.get_drive(goal, **who)).stopped or {}
                calls = len(bill.calls)
                if stopped.get("reason") == "money" and not below.agent.is_processing:
                    return calls
                await asyncio.sleep(0.1)

        before = await rests()
        await go_on_record(service, goal, **who)
        await wait_until(lambda: len(bill.calls) > before, timeout=20)
        before = await rests()

        await service.leave()
        await below.agent.plugins.before_request()
        tasks = len(asyncio.all_tasks())
        for _ in range(20):
            await below.agent.plugins.before_request()
        assert len(asyncio.all_tasks()) < tasks + 10
        with pytest.raises(UnansweredError, match="w1 is not connected") as away:
            await go_on_record(service, goal, **who)
        assert (away.value.code, away.value.machine) == ("machine_away", "w1")
        typed = UserCommandContext(agent=below.agent, language="de")
        assert "w1 ist" in (await MoreCommand().execute("", typed)).error
        assert len(bill.calls) == before

        await service.come_back()
        assert (await MoreCommand().execute("", typed)).success
        await wait_until(lambda: len(bill.calls) > before, timeout=20)


def _service() -> FastAPI:
    """Draws pictures and makes vectors, and counts tokens for both."""
    app = FastAPI()
    app.state.embedded = 0

    @app.post("/images/generations")
    async def draw(request: Request):
        picture = {"b64_json": PIXEL, "generation_id": "g"}
        parts = {"text_tokens": 100, "image_tokens": 0}
        usage = {"input_tokens": 100, "input_tokens_details": parts}
        return {"data": [picture], "usage": {**usage, "output_tokens": 1000}}

    @app.post("/embeddings")
    async def embed(request: Request):
        texts = (await request.json())["input"]
        rows = [{"index": i, "embedding": [1.0, i + 1.0]} for i in range(len(texts))]
        app.state.embedded += 1000 * len(texts)
        return {"data": rows, "usage": {"prompt_tokens": 1000 * len(texts)}}

    return app


async def test_pictures_and_embeddings_are_told_beside_the_tokens(
    bill, tmp_path, monkeypatch, capsys
):
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    service = _service()
    with serving(service) as url:
        monkeypatch.setenv("EMBED_KEY", "k")
        search = {
            "provider": "api",
            "api_key": "written-in-the-config",
            "api_key_env": "EMBED_KEY",
            "base_url": url,
            "dimensions": 2,
        }
        config = _creature(
            tmp_path,
            "ann",
            tools=[{"name": "image_gen"}],
            history={"embedding": search},
        )
        async with Terrarium(session_dir=str(sessions)) as engine:
            ann = await engine.add_creature(config, pwd=str(tmp_path))
            # The user's own key pays for the pictures.
            ann.agent.llm.image_endpoint = (url, "k")
            tool = ann.agent.registry.get_tool("image_gen")
            for model in ("gpt-image-2.5-flare", "a-new-painter"):
                tool.refresh_runtime_options({"model": model})
                bill.answers = {"draw": call("image_gen", prompt="a red fish")}
                asked = len(bill.calls)
                assert (await ann.agent.run("draw a fish")).ok
                # The picture comes later, and is answered then.
                await wait_until(lambda: len(bill.calls) >= asked + 2, timeout=20)
                await wait_until(lambda: not ann.agent.is_processing, timeout=20)

            path = Path(ann.agent.session_store.path)

            async def by_meaning(engine: Terrarium | None) -> int:
                """Searches once; the tokens of all searches so far."""
                found = await search_session_history(
                    path, q="aquarium", mode="semantic", engine=engine
                )
                assert found["results"] and not found.get("warning"), found
                if engine is not None:
                    # What it counted is in memory for a moment, then in the file.
                    store = ann.agent.session_store
                    await store.run(store.flush)
                rows = _by_purpose(sessions)
                return rows["embedding"].tokens_in

            first = await by_meaning(engine)
            assert first >= 2000 and first % 1000 == 0
            assert await by_meaning(engine) == first + 1000
            # Another program searches it too, while the creature goes on.
            beside = partial(search_cli, str(path), "aquarium", "semantic")
            assert await asyncio.to_thread(beside) == 0
            assert (await ann.agent.run("and now?")).ok
        assert _by_purpose(sessions)["embedding"].tokens_in == first + 2000
        # A copy of what a machine has gets no event that the machine does not know.
        with closing(SessionStore(path)) as store:
            store.meta["on_node"] = "attic"
            counted = store.event_count("ann")
        await by_meaning(None)
        with closing(SessionStore(path)) as store:
            assert store.event_count("ann") == counted
            store.meta["on_node"] = "_host"
        await by_meaning(None)
        await asyncio.to_thread(build_index, path, provider="api", force=True)
        assert _by_purpose(sessions)["embedding"].tokens_in == service.state.embedded

    index = b"".join(one.read_bytes() for one in (sessions / ".kt-search").iterdir())
    assert index and b"written-in-the-config" not in index

    drawn = _by_purpose(sessions)["image_gen"]
    assert drawn.tokens == 0
    assert (drawn.cost["pictures"], drawn.cost["unpriced_media"]) == (2, 1)
    price = (100 * 5 + 1000 * 30) / 1_000_000
    assert drawn.cost["cost_usd"] == pytest.approx(price)
    assert drawn.cost["covered_media"] == 0

    assert await asyncio.to_thread(usage_cli, argparse.Namespace(days="")) == 0
    page = capsys.readouterr().out
    assert re.search(r"^- \S+/gpt-image-2.5-flare, 1x1: 1 picture: \$0.03$", page, re.M)
    assert re.search(r"^- \S+/a-new-painter, 1x1: 1 picture: no price", page, re.M)


def _by_purpose(sessions: Path) -> dict:
    found = spent([sessions], datetime.now().astimezone())
    return dict(found.by(lambda _, used: used.what))


async def test_creatures_wired_in_a_circle_come_to_rest(bill, tmp_path):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        ann = await engine.add_creature(_creature(tmp_path, "ann"))
        bob = await engine.add_creature(_creature(tmp_path, "bob"), graph=ann.graph_id)
        await engine.wire_output(ann, OutputWiringEntry(to=bob.creature_id))
        await engine.wire_output(bob, OutputWiringEntry(to=ann.creature_id))

        async def rested() -> int:
            """How often the model was asked once nobody wakes anybody any more."""
            for _ in range(100):
                asked = len(bill.calls)
                await asyncio.sleep(0.3)
                if len(bill.calls) == asked:
                    return asked
            raise AssertionError("they go on waking each other")

        # Both only say that all is fine, again and again.
        await ann.agent.run("start")
        await wait_until(lambda: len(bill.calls) >= 5, what="five answers")
        assert await rested() <= 8
        # Work that goes on is not cut off: each answer says something new.
        numbers = iter(range(100))
        bill.entry_of, bill.entry = bill.entry, lambda last: _counting(
            bill, last, numbers
        )
        await ann.agent.run("again")
        begun = len(bill.calls)
        await wait_until(lambda: len(bill.calls) >= begun + 14)
        bill.entry = lambda last: _silent(bill, last)
        await rested()


def _counting(bill: Bill, last: str, numbers) -> ScriptEntry:
    entry = bill.entry_of(last)
    entry.response = f"Step {next(numbers)} is done."
    return entry


def _silent(bill: Bill, last: str) -> ScriptEntry:
    entry = bill.entry_of(last)
    entry.response = ""
    return entry


async def test_a_goal_that_stopped_says_so_until_the_user_decides(
    bill, tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    bill.answers = {"watch": "I looked.\n\n**Nothing new** in the `log` today."}
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        ann = await engine.add_creature(_creature(tmp_path, "ann"))
        path = Path(ann.agent.session_store.path)
        spec = build_goal_spec(
            "watch the log",
            autonomy="continue_when_ready",
            completion_policy="user_confirm",
            budgets={"max_turns": 1},
        )
        made = await create_record(
            service,
            graph_id=ann.graph_id,
            actor=USER,
            body={
                "kind": "goal",
                "title": "Watch the log",
                "scope_type": "graph",
                "spec": spec,
                "assignee_creature_id": ann.creature_id,
            },
            is_privileged=True,
            operator=True,
        )
        goal, who = made["drive_id"], {"actor": USER, "is_privileged": True}

        async def told(reason: str | None, used: int | None = None) -> dict:
            """What the lists of sessions say of it, once that is so."""

            def is_so() -> bool:
                found = [(row["reason"], row["used"]) for row in ann.stopped_drives]
                return found == ([(reason, used)] if reason else [])

            await wait_until(is_so, timeout=20)
            return ann.stopped_drives[0] if ann.stopped_drives else {}

        stopped = await told("turns", 1)
        assert (stopped["limit"], stopped["drive_id"]) == (1, goal)
        assert stopped["last"] == "Nothing new in the log today."
        view = await service.get_drive(goal, **who)
        assert view.stopped == stopped_of(stopped)
        assert stop_text(view.stopped) == "stopped: 1 of 1 runs used"

        # More of a used-up budget is needed, then as many turns follow.
        with pytest.raises(KTError):
            await go_on_record(service, goal, **who)
        await go_on_record(service, goal, more=2, **who)
        stopped = await told("turns", 3)
        assert stopped["limit"] == 3
        assert len(bill.calls) == 3

        # After a restart the saved session still says it.
        def saved() -> list[dict]:
            return stopped_drives_in(read_session_meta(path))

        await wait_until(lambda: saved() and saved()[0]["used"] == 3, timeout=20)
        assert saved()[0]["creature"] == "ann"

        # What the user blocked is no news to them; what the creature blocked is.
        async def blocked_by(actor: ActorRef) -> None:
            seen = await service.get_drive(goal, **who)
            await service.transition_drive(
                goal,
                DriveStatus.BLOCKED,
                status_reason="no access",
                expected_revision=seen.record.revision,
                actor=actor,
                is_privileged=True,
            )

        await go_on_record(service, goal, more=9, **who)
        await blocked_by(ActorRef("creature", ann.creature_id))
        assert (await told("blocked"))["text"] == "no access"
        await go_on_record(service, goal, **who)
        await told(None)
        await blocked_by(USER)
        seen = await service.get_drive(goal, **who)
        assert seen.stopped["reason"] == "blocked" and not seen.stopped["asks"]

        # The user says it is done, although nobody proposed it.
        await finish_record(service, goal, **who)
        done = await service.get_drive(goal, **who)
        assert done.record.status is DriveStatus.COMPLETED and done.stopped is None
        await wait_until(lambda: not saved(), timeout=20)


async def test_a_goal_rests_at_the_money_limit_until_more_is_allowed(bill, tmp_path):
    """Fault: it went on getting turns that asked no model, and said nothing of it."""
    budget = [{"name": "budget", "options": {}}]
    tools = [{"name": "glob", "type": "builtin"}]
    bill.answers = {"tidy the logs": call("glob", pattern="*.log")}
    sessions = tmp_path / "sessions"
    who = {"actor": USER, "is_privileged": True}
    async with Terrarium(session_dir=str(sessions)) as engine:
        service = LocalTerrariumService(engine)
        lead = await engine.add_creature(
            _creature(tmp_path, "lead", plugins=budget, tools=tools),
            is_privileged=True,
        )
        # What one below it spends counts for the limit of the lead.
        below = await engine.add_creature(
            _creature(tmp_path, "below", tools=tools),
            graph=lead.graph_id,
            parent_creature_id=lead.creature_id,
        )
        path = Path(lead.agent.session_store.path)
        await lead.run("hello")
        limit = 8 * paid_usd(await lead.agent.whole_cost())
        lead.agent.plugin_options.set("budget", {"cost_budget": {"hard": limit}})
        goals = {}
        for one in (lead, below):
            made = await create_record(
                service,
                graph_id=lead.graph_id,
                actor=USER,
                body={
                    "kind": "goal",
                    "title": f"Work of {one.name}",
                    "scope_type": "graph",
                    "spec": build_goal_spec(
                        "tidy the logs", autonomy="continue_when_ready"
                    ),
                    "assignee_creature_id": one.creature_id,
                },
                is_privileged=True,
                operator=True,
            )
            goals[one.name] = made["drive_id"]

        async def rests(service, name: str, above: bool) -> dict:
            async def look() -> dict:
                view = await service.get_drive(goals[name], **who)
                return view.stopped or {}

            stopped = await look()
            while stopped.get("reason") != "money":
                await asyncio.sleep(0.05)
                stopped = await look()
            assert ("name" in stopped["money"]) is above
            assert "money limit of $" in stop_text(stopped)
            return stopped

        def stops(engine, name: str) -> list[str]:
            [one] = [c for c in engine.list_creatures() if c.name == name]
            events = one.agent.session_store.get_events(name)
            return [e["error"] for e in events if e["type"] == "processing_error"]

        await asyncio.wait_for(rests(service, "lead", False), 30)
        await asyncio.wait_for(rests(service, "below", True), 30)
        calls = len(bill.calls)
        ended = [
            row.acknowledged_at
            for goal in goals.values()
            for row in await engine.drives.manager_for(
                lead.graph_id
            ).repository.list_deliveries(goal)
        ]
        assert sum(at is not None for at in ended) <= calls

        # Allowing more lets the lead and the one below it go on.
        await go_on_record(service, goals["lead"], **who)
        await wait_until(lambda: len(bill.calls) >= calls + 2, timeout=30)
        await wait_until(lambda: len(stops(engine, "lead")) == 2, timeout=30)
        await asyncio.wait_for(rests(service, "lead", False), 30)
        calls = len(bill.calls)
        told = stops(engine, "lead")

    # After a restart it still rests.
    async with Terrarium(session_dir=str(sessions)) as engine:
        await engine.adopt_session(path)
        service = LocalTerrariumService(engine)
        await asyncio.wait_for(rests(service, "lead", False), 30)
        await asyncio.wait_for(rests(service, "below", True), 30)
        assert len(bill.calls) == calls
        # The user was told of this limit before, and is not told again.
        assert stops(engine, "lead") == told


def stopped_of(row: dict) -> dict:
    """The stop in a row of a list, as the view of the Drive has it."""
    return {k: v for k, v in row.items() if k in {f.name for f in fields(Stop)}}


async def test_a_goal_without_work_waits_and_the_user_ends_it(bill, tmp_path):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        ann = await engine.add_creature(_creature(tmp_path, "ann"))
        made = await service.create_drive(
            CreateDriveRequest(
                kind="goal",
                title="Watch the build",
                scope_type="graph",
                scope_id=ann.graph_id,
                owner=USER,
                owner_scope="actor",
                created_by=USER,
                spec=build_goal_spec(
                    "Watch the build",
                    autonomy="continue_when_ready",
                    completion_policy="user_confirm",
                ),
                assignee_creature_id=ann.creature_id,
            ),
            graph_id=ann.graph_id,
            actor=USER,
            operator=True,
        )
        goal = made.record.drive_id

        async def view():
            return await service.get_drive(goal, actor=USER, is_privileged=True)

        async def turns() -> int:
            rows = await service.list_drive_deliveries(goal)
            return sum(row.state == "acknowledged" for row in rows)

        async def rests_after(least: int) -> int:
            """The number of its turns once it waits for a time."""
            for _ in range(1500):
                seen = await view()
                if seen.goes_on_at and await turns() >= least:
                    break
                await asyncio.sleep(0.02)
            assert seen.goes_on_at, "it does not rest"
            wait = datetime.fromisoformat(seen.goes_on_at) - datetime.now(timezone.utc)
            assert timedelta(seconds=30) < wait <= timedelta(seconds=60)
            return await turns()

        # Two turns with nothing done, then it waits; the user's message rouses it.
        assert await rests_after(2) == 2
        assert (await ann.agent.run("the build is red")).ok
        assert await rests_after(4) == 4

        # The creature says it is done: the goal waits for the user, without turns.
        bill.answers = {
            "finish it": call(
                "drive_transition", drive_id=goal, status="completed", reason="green"
            )
        }

        async def proposed():
            assert (await ann.agent.run("finish it")).ok
            for _ in range(1500):
                # A turn of its own may just be ending.
                if (seen := await view()).stopped:
                    break
                await asyncio.sleep(0.02)
            before = await turns()
            assert seen.pending_proposal_id
            assert seen.record.status is DriveStatus.ACTIVE
            assert seen.stopped["reason"] == "proposed" and seen.goes_on_at is None
            await asyncio.sleep(0.2)
            assert await turns() == before
            return seen

        # The user wants more of it, so it goes on.
        record, before = (await proposed()).record, await turns()
        await service.update_drive(
            goal,
            DrivePatch(title="Watch the next build too"),
            expected_revision=record.revision,
            actor=USER,
            is_privileged=True,
        )
        assert await rests_after(before + 2) == before + 2
        seen = await proposed()
        creature = ActorRef("creature", ann.creature_id)
        with pytest.raises(KTError):
            await service.approve_drive_proposal(
                seen.pending_proposal_id, actor=creature, is_privileged=True
            )
        done = await service.approve_drive_proposal(
            seen.pending_proposal_id, actor=USER, is_privileged=True
        )
        assert done.record.status is DriveStatus.COMPLETED
