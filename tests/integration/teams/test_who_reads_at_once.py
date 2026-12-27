"""Who of a team reads a message of its channel at once, and when the others do.

The rule waits an hour for silence here, so that only what the journey does lets a
message be read: a name, enough messages, another turn.
"""

import asyncio
import re
from collections import defaultdict

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.sessions.live_copy import copy_of_live
from tests.helpers.waiting import wait_until

RULE = {"quiet_seconds": 3600, "messages": 3, "pause_seconds": 0}
NAMES = ("ann", "ben", "Big Cem")

TEAM = """
terrarium:
  name: line
  root: {base_config: ./boss}
  creatures:
    - {name: first, base_config: ./worker, channels: {can_send: [work]}}
    - {name: second, base_config: ./worker, channels: {listen: [work]}}
  channels:
    work: {description: The line, attention: {quiet_seconds: 3600, members: {second: named}}}
"""


class _Reader(ScriptedLLM):
    """Notes which messages it was given and in which request each came first."""

    def __init__(self) -> None:
        super().__init__(["ok"])
        self.read: dict[str, int] = {}
        self.given = ""

    async def chat(self, messages, **kwargs):
        call = self.call_count
        self.given = str(self._normalize_messages(messages))
        for text in re.findall(r"M\d+", str(self._normalize_messages(messages))):
            self.read.setdefault(text, call)
        async for piece in super().chat(messages, **kwargs):
            yield piece


def _waits(creature) -> list[str]:
    """The numbers of the messages that ``creature`` reads later."""
    found = [e["preview"] for e in creature.agent.waiting_events if e.get("later")]
    return re.findall(r"M\d+", " ".join(found))


async def _say(engine, graph_id, channel, text, sender=None, **more):
    """What the send tool and the page do: a message of ``sender`` or of the user."""
    message = ChannelMessage(
        sender=sender.name if sender else "human",
        sender_id=sender.creature_id if sender else None,
        content=text,
        **more,
    )
    await engine.environment(graph_id).shared_channels.get(channel).send(message)
    return message


async def test_a_team_reads_what_is_for_it_at_once_and_the_rest_later(tmp_path):
    """Faults: a message lost or read twice; a name not heard; everybody woken by the
    talk of others; what waited gone after the end of KT."""
    models = defaultdict(_Reader)
    async with Terrarium(session_dir=str(tmp_path / "live")) as engine:
        team, graph_id = [], None
        for name in NAMES:
            config = AgentConfig(name=name, system_prompt=f"You are {name}.")
            one = await engine.add_creature(
                config, llm=models[name], io="none", graph=graph_id
            )
            team.append(one)
            graph_id = one.graph_id
        ann, ben, cem = team
        await engine.add_channel(graph_id, "shop", attention=RULE)
        for one, other in ((ann, ben), (ben, cem), (cem, ann)):
            await engine.connect(one, other, channel="shop")

        async def read(text, *names):
            await wait_until(lambda: all(text in models[name].read for name in names))

        async def say(text, sender=None, **more):
            return await _say(engine, graph_id, "shop", text, sender, **more)

        # The user names nobody and nobody was active: it is for everyone.
        await say("M1 good morning")
        await read("M1", *NAMES)
        # Each is told who else has it, as several may take up the same work.
        told = "(Big Cem and ann read this now too.)"
        assert told in models["ben"].given

        # A name wakes that one alone, however it is written.
        await say("M2 @Ben look at it, not a@all.example", ann)
        await read("M2", "ben")
        assert models["ben"].given.count("this now too") == 1
        await wait_until(lambda: _waits(cem) == ["M2"])

        # Without a name it is for nobody at once; its words take along nobody.
        m3 = await say("M3 I am done, `@all` was code", ben)
        await wait_until(lambda: (_waits(ann), _waits(cem)) == (["M3"], ["M2", "M3"]))

        # The user without a name means those at work in the channel: ann and ben.
        await say("M4 how is it going")
        await read("M4", "ann", "ben")
        await read("M3", "ann")

        # That was the third for cem, who reads all of them in one turn.
        await read("M4", "Big Cem")
        assert len({models["Big Cem"].read[text] for text in ("M2", "M3", "M4")}) == 1

        # An answer to a message of ben is for ben; a name with a space is a name.
        await say("M5 thank you", reply_to=m3.message_id)
        await read("M5", "ben")
        await say("M6 @big cem you too", ann)
        await read("M6", "Big Cem")
        await read("M5", "Big Cem")
        await wait_until(lambda: _waits(ben) == ["M6"])

        # Everyone, by the one word for it.
        await say("M7 @all stop", ben)
        await read("M7", "ann", "Big Cem")

        # Set apart in this channel, ben waits for a name only, also in a new name of it.
        apart = {"members": {ben.creature_id: "named"}}
        await engine.update_channel(graph_id, "shop", attention=apart)
        for number in range(8, 12):
            await say(f"M{number}", ann)
        await read("M10", "Big Cem")
        await engine.rename_channel(graph_id, "shop", "market")
        await wait_until(lambda: _waits(ben) == ["M6", "M8", "M9", "M10", "M11"])
        await ben.agent.session_store.run(ben.agent.session_store.secure)
        for one in team:
            await wait_until(lambda: not one.agent.is_processing)
        # KT is killed here: only what is on disk is left.
        copy_of_live(tmp_path / "live", tmp_path / "killed")
        saved = engine.get_graph(graph_id).channels["market"].attention

    [path] = (tmp_path / "killed").glob("*.kohakutr")
    again = _Reader()
    async with await Terrarium.resume(str(path), llm=again) as engine:
        ben = engine.get_creature(ben.creature_id)
        assert engine.get_graph(ben.graph_id).channels["market"].attention == saved
        assert _waits(ben) == ["M6", "M8", "M9", "M10", "M11"]
        assert again.call_count == 0
        # Another turn takes them along.
        await ben.agent.run("and now?")
        assert {"M6", "M8", "M11"} <= again.read.keys() and _waits(ben) == []


async def test_messages_that_crossed_say_so():
    """Fault: a creature took a message written before its own last one for the answer to
    it, and two of them changed one file back and forth."""
    goes_on = asyncio.Event()

    class Slow(_Reader):
        async def chat(self, messages, **kwargs):
            async for piece in super().chat(messages, **kwargs):
                yield piece
            await goes_on.wait()

    async with Terrarium() as engine:
        ann_reads, ben_reads = Slow(), _Reader()
        ann = await engine.add_creature(
            AgentConfig(name="ann", system_prompt="You are ann."), llm=ann_reads
        )
        ben = await engine.add_creature(
            AgentConfig(name="ben", system_prompt="You are ben."),
            llm=ben_reads,
            graph=ann.graph_id,
        )
        for one, other in ((ann, ben), (ben, ann)):
            await engine.connect(one, other, channel="shop")
        by_ann = "(ann had not read your last message here when writing this.)"
        by_ben = "(ben had not read your last message here when writing this.)"

        async def say(text, sender):
            await _say(engine, ann.graph_id, "shop", text, sender)

        # ann writes M2 while M1 waits until her model has answered.
        turn = asyncio.create_task(ann.agent.run("begin"))
        await wait_until(lambda: ann_reads.call_count == 1)
        await say("M1 @ann blue it is", ben)
        await say("M2 @ben red it is", ann)
        await wait_until(lambda: "M2" in ben_reads.read)
        assert ben_reads.given.count(by_ann) == 1
        goes_on.set()
        await turn
        await wait_until(lambda: "M1" in ann_reads.read)
        assert ann_reads.given.count(by_ben) == 1

        # What answers a message that was read is as usual.
        await wait_until(lambda: not ben.agent.is_processing)
        await say("M3 @ann red then", ben)
        await wait_until(lambda: "M3" in ann_reads.read)
        assert ann_reads.given.count(by_ben) == 1
        await wait_until(lambda: not ann.agent.is_processing)
        await say("M4 @ben good", ann)
        await wait_until(lambda: "M4" in ben_reads.read)
        assert ben_reads.given.count(by_ann) == 1


async def test_a_line_is_as_fast_beside_a_root_that_follows_the_team(tmp_path):
    """Fault: the root of a recipe hears every channel, and a line of two had two
    listeners then and waited for silence."""
    for name in ("boss", "worker"):
        (tmp_path / name).mkdir()
        text = f"name: {name}\nsystem_prompt: You are {name}.\n"
        (tmp_path / name / "config.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "terrarium.yaml").write_text(TEAM, encoding="utf-8")
    async with Terrarium() as engine:
        model = _Reader()
        graph = await engine.apply_recipe(
            str(tmp_path / "terrarium.yaml"), llm=model, io="none"
        )
        found = {one.name: one for one in engine.list_creatures()}
        first, root = found["first"], found["root"]
        named = {"members": {found["second"].creature_id: None}}
        assert graph.channels["work"].attention["members"] == {
            "second": {"mode": "named"}
        }
        await _say(engine, graph.graph_id, "work", "M1", first)
        await wait_until(lambda: _waits(found["second"]) == _waits(root) == ["M1"])
        await engine.update_channel(graph.graph_id, "work", attention=named)
        await engine.update_channel(
            graph.graph_id, "work", attention={"members": {"second": None}}
        )
        # A new description leaves the rule as it is.
        rule = engine.get_graph(graph.graph_id).channels["work"].attention
        described = await engine.update_channel(
            graph.graph_id, "work", description="Where the work goes on."
        )
        assert described.attention == rule and rule
        await _say(engine, graph.graph_id, "work", "M2", first)
        await wait_until(lambda: "M2" in model.read)
        await wait_until(lambda: _waits(root) == ["M1", "M2"])
        assert _waits(found["second"]) == []
        # What only the root hears is for the root.
        await _say(engine, graph.graph_id, "report_to_root", "M3", first)
        await wait_until(lambda: "M3" in model.read and _waits(root) == [])


class _Slow(_Reader):
    """Answers once ``may`` is set."""

    def __init__(self) -> None:
        super().__init__()
        self.may = asyncio.Event()

    async def chat(self, messages, **kwargs):
        async for piece in super().chat(messages, **kwargs):
            await self.may.wait()
            yield piece


class _Writes(ScriptedLLM):
    """Writes M3 on the channel in its first turn."""

    def __init__(self, folder) -> None:
        super().__init__(["ok"])
        self.folder, self.engine, self.creature = folder, None, None

    async def chat(self, messages, **kwargs):
        if self.call_count == 0:
            context = _as(self.engine, self.creature, self.folder)
            said = {"channel": "crew", "message": "M3 it is large"}
            sent = await SendChannelTool()._execute(said, context=context)
            assert sent.success, sent.error
        async for piece in super().chat(messages, **kwargs):
            yield piece


def _as(engine, creature, folder):
    """What a tool is called with by ``creature``."""
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=folder,
        environment=engine.environment(creature.graph_id),
    )


async def test_a_creator_hears_of_its_creature_without_waiting_for_silence(tmp_path):
    """Faults: an answer that came to a creature without its name lay unread while its
    creator waited, or heard that it had ended without a word; what others had yet to
    read kept the creator waiting; a word to it on a channel was read later."""
    lead_reads, slow, model = _Reader(), _Slow(), _Reader()
    async with Terrarium(session_dir=str(tmp_path)) as engine:

        async def add(name, llm, **more):
            config = AgentConfig(name=name, system_prompt=f"You are {name}.")
            return await engine.add_creature(config, llm=llm, io="none", **more)

        lead = await add("lead", lead_reads)
        graph_id = lead.graph_id
        helper = await add(
            "helper", model, graph=graph_id, parent_creature_id=lead.creature_id
        )
        ann = await add("ann", slow, graph=graph_id)
        ben = await add("ben", _Reader(), graph=graph_id)
        await engine.add_channel(graph_id, "crew", attention=RULE)
        for one, other in ((ann, helper), (helper, ben), (ben, ann)):
            await engine.connect(one, other, channel="crew")

        at_work = asyncio.create_task(ann.agent.run("Look for the colour."))
        await wait_until(lambda: slow.call_count == 1)
        task = {"to": helper.creature_id, "message": "Ask the crew: M1"}
        context = _as(engine, lead, tmp_path)
        sent = await GroupSendTool()._execute(task, context=context)
        assert sent.success, sent.error
        await wait_until(lambda: "M1" in model.read and helper.agent.turn_over)
        await _say(engine, graph_id, "crew", "M2 it is red", ann)
        await wait_until(lambda: "M2" in model.read and helper.agent.turn_over)
        # Ann, who still works, may write more.
        assert lead_reads.call_count == 0
        slow.may.set()
        await at_work
        await wait_until(lambda: lead_reads.call_count == 1)
        assert _waits(ben) == ["M2"]

        # A second one, that writes its answer on a channel on which others listen too.
        writes = _Writes(tmp_path)
        second = await add(
            "second", writes, graph=graph_id, parent_creature_id=lead.creature_id
        )
        writes.engine, writes.creature = engine, second
        for one, other in ((second, lead), (lead, second)):
            await engine.connect(one, other, channel="crew")
        task = {"to": second.creature_id, "message": "Look for the size."}
        sent = await GroupSendTool()._execute(task, context=context)
        assert sent.success, sent.error
        await wait_until(lambda: "M3" in lead_reads.read)
        assert "M3" in _waits(ben)
