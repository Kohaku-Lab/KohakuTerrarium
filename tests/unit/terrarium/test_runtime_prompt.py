"""Unit tests for :mod:`kohakuterrarium.terrarium.runtime_prompt`."""

from types import SimpleNamespace

import asyncio


from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.terrarium import runtime_prompt as rp
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from tests.helpers.waiting import wait_until
from tests.unit.terrarium.tools.team import family, link

# ── build_runtime_graph_section ───────────────────────────────


def test_only_a_whole_block_is_taken_out():
    block = f"{rp._BEGIN}\nGRAPH\n{rp._END}"
    out = rp.strip_group_section(f"You are X.\n\n{block}\n\nMore content.")
    assert "GRAPH" not in out and rp._BEGIN not in out and rp._END not in out
    assert out.startswith("You are X.") and out.endswith("More content.")
    hanging = f"You are X.{rp._BEGIN} hanging"
    assert rp.strip_group_section(hanging) == hanging


# ── build_runtime_graph_section ───────────────────────────────


class TestBuildRuntimeGraphSection:

    async def test_it_names_every_channel_to_a_privileged_creature(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_channel("chat")
            .with_connection("alice", "bob", channel="chat")
            .build()
        )
        try:
            bob = t.get_creature("bob")
            await t.add_channel(bob.graph_id, "plans", "what comes next")
            await t.update_channel(bob.graph_id, "chat", description="small talk")
            assert "Sending to" not in rp.build_runtime_graph_section(t, bob)

            bob.is_privileged = True
            out = rp.build_runtime_graph_section(t, bob)
            heard, sends = out.split("You may send on every channel of the group")
            assert "- `chat` — small talk" in heard and "plans" not in heard
            assert "- `plans` — what comes next" in sends
            assert "- `chat`\n" in sends
        finally:
            await t.shutdown()

    async def test_a_new_channel_reaches_the_prompt_of_a_privileged_creature(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            alice = t.get_creature("alice")
            alice.is_privileged = True
            shown = []
            alice.agent.set_system_prompt_section = lambda _name, text: shown.append(
                text
            )
            t._runtime_prompt.attach()
            await t.add_channel(alice.graph_id, "plans")
            await wait_until(
                lambda: any("- `plans`" in text for text in shown), timeout=5
            )
        finally:
            t._runtime_prompt.detach()
            await t.shutdown()

    async def test_a_creature_alone_in_its_graph_has_no_block(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            alice = t.get_creature("alice")
            for privileged in (False, True):
                alice.is_privileged = privileged
                assert rp.build_runtime_graph_section(t, alice) == ""
            await t.add_creature(
                Creature(creature_id="bob", name="bob", agent=_FakeAgent(name="bob")),
                graph=alice.graph_id,
                parent_creature_id="alice",
            )
            out = rp.build_runtime_graph_section(t, alice)
            assert "You are `alice` — privileged." in out
        finally:
            await t.shutdown()

    async def test_only_wires_inside_the_graph_are_told(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_creature("mate").build()
        )
        try:
            far = Creature(creature_id="far", name="far", agent=_FakeAgent(name="far"))
            await t.add_creature(far)
            alice = t.get_creature("alice")
            alice.agent.config.output_wiring = [
                SimpleNamespace(to="far"),
                SimpleNamespace(to="mate"),
            ]
            far.agent.config.output_wiring = [SimpleNamespace(to="alice")]
            out = rp.build_runtime_graph_section(t, alice)
            assert "- outbound to: mate\n" in f"{out}\n" and "inbound" not in out
        finally:
            await t.shutdown()

    async def test_the_team_block_says_whose_team_it_is(self):
        t = await family()
        try:

            def section(name):
                return rp.build_runtime_graph_section(t, t.get_creature(name))

            root = section("root")
            assert "## Your team" in root and "You are privileged" in root
            assert "Each child may have up to 16 below it." in root
            assert "may live below you" not in root
            assert "created you" not in root
            lead = section("lead")
            assert "Creatures outside your team are not yours" in lead
            assert "Up to 16 creatures may live below you" in lead
            assert lead.count("`root` created you. Your result goes once") == 1
            assert "Ask it when" not in lead
            assert "may have up to 4 below it." in section("kid")

            t.get_creature("kid").spawn = SpawnConfig(limit=0)
            kid = section("kid")
            assert kid.count("`lead` created you. Your result goes once") == 1
            assert "Ask it when the work needs another creature." in kid
            assert "Give new work" not in kid and "outside your team" not in kid
            assert "You may join any open channel" in kid
        finally:
            await t.shutdown()

    async def test_another_member_does_not_change_the_block(self):
        """The text stays the same for the prompt cache while the team grows."""
        t = await family()
        try:
            before = {
                name: rp.build_runtime_graph_section(t, t.get_creature(name))
                for name in ("root", "lead")
            }
            link(t, "stranger", "kid")
            await t.remove_creature("aide")
            for name, text in before.items():
                creature = t.get_creature(name)
                assert rp.build_runtime_graph_section(t, creature) == text
        finally:
            await t.shutdown()


# ── RuntimeGraphPrompt ────────────────────────────────────────


class TestRuntimeGraphPrompt:

    async def test_an_event_right_after_attach_is_not_missed(self):
        """A recipe adds its creatures before the listener has had a turn."""
        t = await TestTerrariumBuilder().with_creature("alice").build()
        prompt = rp.RuntimeGraphPrompt(t)
        try:
            prompt.attach()
            t._emit(EngineEvent(kind=EventKind.CREATURE_ADDED, creature_id="alice"))
            for _ in range(3):
                await asyncio.sleep(0)
            assert "alice" in prompt._pending
        finally:
            prompt.detach()
            await t.shutdown()
