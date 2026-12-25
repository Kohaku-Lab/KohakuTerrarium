"""Who of a team reads a message of its channel at once, and when the others do.

The rule waits an hour for silence here, so that only what the journey does lets a
message be read: a name, enough messages, another turn.
"""

import re
import shutil
from collections import defaultdict

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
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

    async def chat(self, messages, **kwargs):
        call = self.call_count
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

        # A name wakes that one alone, however it is written.
        await say("M2 @Ben look at it, not a@all.example", ann)
        await read("M2", "ben")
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
        locks = shutil.ignore_patterns("*.lock")
        shutil.copytree(tmp_path / "live", tmp_path / "killed", ignore=locks)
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
        await _say(engine, graph.graph_id, "work", "M2", first)
        await wait_until(lambda: "M2" in model.read)
        await wait_until(lambda: _waits(root) == ["M1", "M2"])
        assert _waits(found["second"]) == []
        # What only the root hears is for the root.
        await _say(engine, graph.graph_id, "report_to_root", "M3", first)
        await wait_until(lambda: "M3" in model.read and _waits(root) == [])
