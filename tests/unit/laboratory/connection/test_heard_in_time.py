"""Who of a team on two machines reads a message at once, and who later."""

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.attention.hearers import listeners_of
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def _waits(creature) -> list[str]:
    found = [e["preview"] for e in creature.agent.waiting_events if e.get("later")]
    return [text.rpartition(" ")[2] for text in found]


async def test_a_name_and_a_rule_hold_on_the_other_machine_too():
    """Faults: the listeners of another machine were not counted, so that a word to
    nobody woke all of them; a rule set for a channel held on one machine only."""
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        made = await service.add_creature(AgentConfig(name="c"), on_node="w2")
        await service.connect(a.creature_id, b.creature_id, channel="news")
        await service.connect(a.creature_id, made.creature_id, channel="news")
        c = engines["w2"].get_creature(made.creature_id)
        await service.update_channel(
            a.graph_id, "news", attention={"quiet_seconds": 3600}
        )
        here = engines["w1"]

        def hears():
            return {one.name for one in listeners_of(here, a.graph_id, "news")}

        await wait_until(lambda: hears() == {"a", "b", "c"}, timeout=15)

        async def say(text):
            message = ChannelMessage(sender="a", sender_id=a.creature_id, content=text)
            channels = here.environment(a.graph_id).shared_channels
            await channels.get("news").send(message)

        await say("nobody-in-particular")
        both = ["nobody-in-particular"]
        await wait_until(lambda: _waits(b) == _waits(c) == both, timeout=15)
        await say("@c for-you")
        await wait_until(lambda: "for-you" in read_by(c), timeout=15)
        assert "nobody-in-particular" in read_by(c), "taken along"
        await wait_until(lambda: _waits(b) == [*both, "for-you"], timeout=15)
        assert "for-you" not in read_by(b)
        # From now on everybody reads at once, what waited included.
        rule = {"mode": "everyone"}
        await service.update_channel(a.graph_id, "news", attention=rule)
        await wait_until(lambda: "for-you" in read_by(b), timeout=15)
