"""A long conversation is compacted for as little as possible: by a request that the
provider reads from its cache, and once while nobody is there, before that is gone.

The model caches as a provider does and the clock is moved by the test.
"""

import asyncio
import time
from datetime import datetime, timezone

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.compact.shown import signed_summary
from kohakuterrarium.core.token_ledger import token_snapshot
from kohakuterrarium.llm.profiles.compaction.idle import set_compact_when_idle
from kohakuterrarium.llm.profiles.compaction.model import set_compact_model
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.models.caching_model import SUMMARY, CachingLLM
from tests.helpers.waiting import wait_until

ASKED = "[From the runtime"
FROM_TEXT = "Summarize this conversation"
KINDS = {"compact_start", "compact_complete", "compact_skipped", "processing_error"}
# About 3,000 tokens; ten turns of it are a conversation worth a summary.
LONG = "The wing of the building has a north side. " * 280

pytestmark = pytest.mark.timeout(120)


class _World:
    """A creature with a long conversation, and the time that passes for it."""

    def __init__(self, engine: Terrarium, clock: FakeClock, creature) -> None:
        self.engine, self.clock, self.creature = engine, clock, creature
        self.agent = creature.agent
        self.llm = self.agent.llm

    async def pass_time(self, seconds: float) -> None:
        """So long nobody says anything; what begins meanwhile comes to its end."""
        await self.clock.advance(seconds, self.settled)
        await self.settled()

    async def settled(self) -> None:
        # The watch works a while before it starts a compaction or waits again, partly in
        # threads: on a computer with much to do both it and this take longer.
        for _ in range(40):
            await asyncio.to_thread(time.sleep, 0.005)
            await self.agent.compact_manager.wait_for_current()

    def compactions(self) -> list[dict]:
        events = self.agent.session_store.get_events("alice")
        return [row for row in events if row["type"] in KINDS]

    def asked(self) -> int:
        """How often the creature's own model was asked for a summary."""
        return sum(ASKED in str(call[-1]["content"]) for call in self.llm.call_log)

    async def drive_waits(self, seconds: float):
        """Give the creature a drive that goes on so long from now; returns its end."""
        manager = self.engine.drives.manager_for(self.creature.graph_id)
        who = ActorRef("creature", self.creature.creature_id)
        when = datetime.fromtimestamp(self.clock.now() + seconds, timezone.utc)
        record = await manager.create_drive(
            CreateDriveRequest(
                kind="generic",
                title="Look at the wing again",
                scope_type="creature",
                scope_id=who.identity,
                owner=who,
                owner_scope="creature",
                created_by=who,
                assignee_creature_id=who.identity,
                not_before=when,
            ),
            actor=who,
            graph_id=self.creature.graph_id,
        )
        told = self.agent.idle_compaction.wakes["drives"]
        await wait_until(lambda: told() == when.timestamp())

        async def end() -> None:
            await manager.transition(
                record.drive_id,
                DriveStatus.CANCELLED,
                expected_revision=record.revision,
                actor=who,
            )
            manager.dispatcher.notify()
            await wait_until(lambda: told() is None)

        return end

    async def talk(self, turns: int = 1) -> None:
        for _ in range(turns):
            await self.agent.run(f"{LONG}\nGo on.")


@pytest.fixture
async def world(tmp_path):
    clock = FakeClock(time.time())
    script = [ScriptEntry(SUMMARY, match=ASKED) for _ in range(9)]
    script += [ScriptEntry(SUMMARY, match=FROM_TEXT) for _ in range(9)]
    llm = CachingLLM(clock, [*script, ScriptEntry("Noted, the serial is K12179.")])
    waits = asyncio.Event()

    @kt_tool
    async def survey() -> str:
        """Measures the building."""
        await waits.wait()
        return "measured"

    async with Terrarium(session_dir=str(tmp_path)) as engine:
        config = AgentConfig(
            name="alice",
            system_prompt="You keep the records.",
            tool_format="native",
            compact={"max_tokens": 200_000},
        )
        creature = await engine.add_creature(config, llm=llm, tools=[survey])
        creature.agent.outage.clock = clock
        yield _World(engine, clock, creature)


async def test_a_conversation_left_alone(world):
    agent, llm = world.agent, world.llm
    await world.talk(10)
    size = llm.last_usage["prompt_tokens"]
    assert size > 25_000

    # Nobody asked for it: nothing happens, however long it lies.
    await world.pass_time(3600)
    assert world.compactions() == [] and world.asked() == 0

    # Turned on, it waits for the next answer and then until shortly before the cache
    # runs out.
    set_compact_when_idle(20_000)
    await world.talk()
    await world.pass_time(200)
    assert world.compactions() == []
    before = agent.controller.conversation.to_messages(slips=True)
    await world.pass_time(60)
    assert world.asked() == 1

    # The request is the conversation as it was with one message behind it, so the
    # provider read it from its cache.
    asked, last = llm.call_log[-1], llm.call_log[-2]
    assert asked[: len(last)] == last
    assert llm.tool_log[-1] == llm.tool_log[-2] != []
    began, ended = world.compactions()
    assert (began["type"], ended["type"]) == ("compact_start", "compact_complete")
    assert began["because"] == ended["because"] == "idle"
    assert ended["summary"].startswith(SUMMARY)
    assert ended["cached_tokens"] > 0.9 * size
    assert "while you were away" in signed_summary(ended).lower()
    now = agent.controller.conversation.to_messages(slips=True)
    assert len(now) < len(before) and now[-1] == before[-1]

    # Once is enough, and whoever comes back finds a small conversation.
    await world.pass_time(7200)
    assert world.asked() == 1
    await agent.run("What is the serial?")
    came_back = llm.last_usage
    assert came_back["cached_tokens"] == 0
    assert came_back["prompt_tokens"] < size / 2
    # What was saved is less than what it cost: the listed prices of Opus 5.6.
    summary = ended["cost_usd"]
    small = came_back["prompt_tokens"] * 5 / 1e6
    assert summary + small < size * 5 / 1e6

    # One that is six times as long as asked for does not keep the more of it.
    await world.talk(40)
    size = llm.last_usage["prompt_tokens"]
    await world.pass_time(600)
    assert world.asked() == 2
    await agent.run("What is the serial?")
    assert llm.last_usage["prompt_tokens"] < size / 8


async def test_one_that_is_due_goes_the_cheaper_way(world):
    """Either way that is wrong costs money or the compaction: the full price for what is
    cached, a second full price where the cache is gone, no summary at all."""
    agent, llm = world.agent, world.llm

    async def compacted() -> tuple[dict, str]:
        """How one ended, and what the model was asked last."""
        await world.talk(10)
        if gone:
            await world.pass_time(600)
        assert agent.compact_manager.trigger_compact()
        await agent.compact_manager.wait_for_current()
        await agent.session_store.run(lambda: None)
        ended = world.compactions()[-1]
        assert ended["type"] == "compact_complete"
        assert ended["summary"].startswith(SUMMARY)
        return ended, str(llm.call_log[-1][-1]["content"])

    gone = False
    ended, asked = await compacted()
    before = llm.call_log[-2]
    assert ASKED in asked and llm.call_log[-1][: len(before)] == before
    assert ended["cached_tokens"] > 25_000

    # Nothing is cached any more: only the older part is sent, as text.
    gone = True
    ended, asked = await compacted()
    assert FROM_TEXT in asked and world.asked() == 1

    # An answer that is no summary: it is written from the text after all, and both
    # requests are counted. This model is not asked that way again.
    gone = False
    llm.script[1] = ScriptEntry("Sure, I go on with the work.", match=ASKED)
    ended, asked = await compacted()
    assert FROM_TEXT in asked and world.asked() == 2
    assert ended["prompt_tokens"] > 2 * llm.last_usage["prompt_tokens"]
    await compacted()
    assert world.asked() == 2


async def test_what_keeps_it_from_happening(world):
    agent, clock, llm = world.agent, world.clock, world.llm
    set_compact_when_idle(20_000)
    await world.talk(10)

    async def lies(seconds: float = 600) -> int:
        """Compactions in an idle time behind one more turn."""
        before = len(world.compactions())
        await world.talk()
        await world.pass_time(seconds)
        return len(world.compactions()) - before

    # The computer sleeps past the end of the cache.
    await world.talk()
    await world.settled()
    clock.sleep(1000)
    await world.settled()
    assert world.compactions() == []

    # A question is open, a wake is due before the cache runs out, the limit is not
    # reached, the creature says no, the provider names no time.
    asked = agent.output_router.widgets
    asked.pending_replies["q"] = asyncio.get_running_loop().create_future()
    assert await lies() == 0
    asked.pending_replies.clear()
    agent.idle_compaction.wakes["someone"] = lambda: clock.now() + 30
    assert await lies() == 0
    del agent.idle_compaction.wakes["someone"]
    timer = TimerTrigger(interval=3600)
    timer.next_at = lambda: clock.now() + 30
    await agent.trigger_manager.add(timer, "soon")
    assert await lies() == 0
    await agent.trigger_manager.remove("soon")
    give_up = await world.drive_waits(270)
    assert await lies(280) == 0
    await give_up()
    set_compact_when_idle(190_000)
    assert await lies() == 0
    set_compact_when_idle(20_000)
    agent.compact_manager.config.when_idle = 0
    assert await lies() == 0
    agent.compact_manager.config.when_idle = None
    llm.cache_promised = None
    assert await lies() == 0
    # Nor when nobody knows what the model costs.
    llm.cache_promised, llm.model = 300, "home-made"
    assert await lies() == 0
    llm.model = "claude-opus-5-6"

    # Nothing of that is left: the same time without a reason against it.
    assert await lies() == 2


async def test_a_slow_model_has_time_for_two_tries(world):
    """Fault: with an hour of cache it began a minute before the end as well, where a
    slow answer or one refusal came when the cache was gone."""
    clock, llm = world.clock, world.llm
    llm.lasts = llm.cache_promised = 3600
    chat, refused = llm.chat, []

    async def slow(messages, **kwargs):
        clock.sleep(40)
        if ASKED in str(messages[-1]) and not refused:
            refused.append(clock.now())
            raise ConnectionError("The service is overloaded")
        async for chunk in chat(messages, **kwargs):
            yield chunk

    llm.chat = slow
    set_compact_when_idle(20_000)
    await world.talk(10)
    went_out = clock.now() - 40
    await world.pass_time(3400)
    assert not refused
    # The summary itself waits for the clock here, between its two tries.
    await clock.advance(160, lambda: asyncio.sleep(0.3))
    await world.settled()
    ended = world.compactions()[-1]
    assert (world.asked(), ended["type"]) == (1, "compact_complete")
    assert ended["cached_tokens"] > 25_000
    # Whoever comes back within three quarters of an hour finds it as it was.
    assert 2880 < refused[0] - went_out < 3560


async def test_a_task_does_not_pay_for_what_was_under_way(world):
    """Fault: the tokens of a compaction or a sub-agent that a task found running were
    its own."""
    agent, llm, question = world.agent, world.llm, "What is the serial?"
    summing, answering = asyncio.Event(), asyncio.Event()
    chat = llm.chat

    def used() -> dict:
        return token_snapshot(agent)["token_usage"]

    async def in_turns(messages, **kwargs):
        """The summary ends while the model works on the task."""
        if ASKED in str(messages[-1]):
            summing.set()
            await answering.wait()
        elif question in str(messages[-1]):
            answering.set()
            await wait_until(lambda: used() != before, what="the summary")
            await agent.subagent_manager.wait_for(looks, timeout=20)
        async for chunk in chat(messages, **kwargs):
            yield chunk

    class Slow(ScriptedLLM):
        async def chat(self, *args, **kwargs):
            await answering.wait()
            async for chunk in super().chat(*args, **kwargs):
                yield chunk

    agent.subagent_manager.register(SubAgentConfig(name="scout", description="Looks."))
    usage = {"prompt_tokens": 70, "completion_tokens": 7}
    agent.subagent_manager.llm = Slow([ScriptEntry("A jar.", usage=usage)])
    llm.chat = in_turns
    set_compact_when_idle(20_000)
    await world.talk(10)
    before = used()
    idle = asyncio.create_task(world.clock.advance(280, lambda: asyncio.sleep(0.05)))
    await asyncio.wait_for(summing.wait(), 30)
    looks = await agent.subagent_manager.spawn("scout", "look around")
    task = {
        "creature_id": world.creature.creature_id,
        "order": {"text": question},
        "authority": CommandAuthority().identity(),
        "language": "en",
    }
    service = LocalTerrariumService(world.engine)
    done = await asyncio.wait_for(service.node_call("creatures.task", task), 30)
    await idle
    await world.settled()
    summary = world.compactions()[-1]
    assert "K12179" in done["answer"] and summary["type"] == "compact_complete"
    spent = {key: used()[key] - before[key] for key in ("prompt", "cost_usd")}
    tokens = done["tokens"]
    assert agent.subagent_manager.get_result(looks).prompt_tokens == 70
    assert done["all_tokens"] == tokens
    assert 0 < tokens["prompt"] == llm.last_usage["prompt_tokens"] < spent["prompt"]
    own = spent["cost_usd"] - summary["cost_usd"]
    assert tokens["cost_usd"] == pytest.approx(own, abs=1e-5) and own > 0


async def test_a_summary_that_is_none_changes_nothing(world):
    agent, llm = world.agent, world.llm
    llm.script[0] = ScriptEntry("Sure, I go on with the work.", match=ASKED)
    set_compact_when_idle(20_000)
    await world.talk(10)
    before = agent.controller.conversation.to_messages()
    await world.pass_time(600)
    began, ended = world.compactions()
    assert (ended["type"], ended["reason"]) == ("compact_skipped", "summary_failed")
    assert "no summary" in ended["error"]
    assert agent.controller.conversation.to_messages() == before
    # This model is not asked that way again.
    await world.talk()
    await world.pass_time(600)
    assert world.asked() == 1


async def test_another_model_writes_it(world, monkeypatch):
    """A chosen model reads the text at its own price, not the cache of the creature."""
    clock = world.clock
    cheap = CachingLLM(clock, [ScriptEntry(SUMMARY)])
    monkeypatch.setattr(
        "kohakuterrarium.core.compact.writing.create_llm_from_profile_name",
        lambda name: cheap,
    )
    set_compact_when_idle(20_000)
    await world.talk(10)
    set_compact_model("acme/claude-haiku-5-5")
    await world.pass_time(600)
    assert (cheap.call_count, world.asked()) == (1, 0)
    assert world.compactions()[-1]["llm_name"] == "acme/claude-haiku-5-5"
    # One without a known price is not asked: nobody can say that it is cheaper.
    await world.talk(10)
    set_compact_model("acme/home-made")
    await world.pass_time(600)
    assert (cheap.call_count, world.asked()) == (1, 0)
