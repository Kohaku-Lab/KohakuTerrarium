"""Integration test for the ``external/`` package.

An external creature runs inside a real ``Terrarium`` engine the way Studio
and ``kt run`` host any creature: it is built from a model selector bound by an
installed package, joins a graph, hears a channel, uses a KT tool through its
host, has its output wired to a peer, is interrupted, and is resumed from its
session. The workflow runs once with every interface on and once with only
``converse``, so each core default is exercised end to end.
"""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.core.channel import ChannelMessage, short_id
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.config.types import ToolConfigItem
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.errors import (
    ExternalCreatureUnsupportedError,
    ModelSelectionRestrictedError,
)
from kohakuterrarium.studio.persistence.fork import fork_session_handler
from kohakuterrarium.terrarium.engine.engine import Terrarium

from tests.unit._fakes.package_backend import (
    HARNESS_SOURCE,
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)

pytestmark = pytest.mark.timeout(90)


def _config(name: str, tmp_path: Path, **kwargs) -> AgentConfig:
    return AgentConfig(
        name=name,
        system_prompt=f"You are {name}.",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        **kwargs,
    )


async def _until(condition, steps: int = 500) -> None:
    for _ in range(steps):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition was not reached")


class TestExternalIntegration:
    @pytest.mark.parametrize("full", [True, False], ids=["interfaces-on", "off"])
    async def test_external_creature_lives_in_a_graph_and_resumes(
        self, kt_home, tmp_path, full
    ):
        backend = "fakeh" if full else "plainh"
        install_harness_package(
            kt_home,
            package=f"{backend}-pkg",
            name=backend,
            creature_class="FakeHarness" if full else "NarrowHarness",
            exclusive_models=full,
            locked_creature=full,
        )
        install_backend_package(
            kt_home,
            "echo-pkg",
            [echo_backend()],
            presets=[{"name": "e", "provider": "echo", "model": "m"}],
        )
        (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
        sessions = tmp_path / "sessions"
        sessions.mkdir()

        async with Terrarium(pwd=str(tmp_path), session_dir=str(sessions)) as engine:
            alice = await engine.add_creature(
                _config("alice", tmp_path), creature_id="alice"
            )
            ext = await engine.add_creature(
                _config(
                    "ext",
                    tmp_path,
                    llm_profile=f"{backend}/h-1",
                    tools=[ToolConfigItem(name="glob")],
                    output_wiring=[OutputWiringEntry(to="alice")],
                ),
                creature_id="ext",
                graph=alice.graph_id,
            )
            agent = ext.agent
            # --- built as the bound class, never as a model -------------
            assert type(agent).__name__ == ("FakeHarness" if full else "NarrowHarness")
            assert agent.llm_identifier() == f"{backend}/h-1"
            assert agent.calls == ["open"]
            offered = {t.name for t in agent.host.tools()}
            if full:
                assert {"glob", "send_channel", "group_send"} <= offered
            else:
                assert offered == set()

            # --- channel message in, KT tool through the host, wired out -
            await engine.add_channel(alice.graph_id, "ops", "operations")
            await engine.connect("alice", "ext", channel="ops")
            await engine._runtime_prompt.refresh_creature(ext)
            assert "## Working with the group" in agent.get_system_prompt()
            if full:
                assert "## Working with the group" in agent.host.system_prompt()
                await _until(lambda: agent.prompts[-1:] == [agent.host.system_prompt()])
            else:
                assert agent.host.system_prompt() == "You are ext."
                assert agent.prompts == []
            script = [("text", "report ready")]
            if full:
                script.insert(0, ("tool", "glob", {"pattern": "*.txt"}))
                script.insert(0, ("text", "I look."))
            agent.queue(script)
            env = engine._environments[ext.graph_id]
            ops = env.shared_channels.get("ops")
            await _until(lambda: "ext_ops" in ops._subscribers)
            asked = ChannelMessage(sender="alice", content="status?")
            await ops.send(asked)
            await _until(lambda: len(agent.received) == 1)
            [item] = agent.received[0]
            assert item.kind == "channel_message" and item.sender == "alice"
            assert item.text == (
                "status?"
                if full
                else f"[Channel 'ops' from alice, id {short_id(asked.message_id)}]: status?"
            )
            if full:
                await _until(lambda: agent.results)
                [globbed] = agent.results
                assert not globbed.is_error and "notes.txt" in globbed.text
            else:
                with pytest.raises(ExternalCreatureUnsupportedError):
                    await agent.host.execute_tool("glob", {"pattern": "*"})
            wired = "I look.\n\nreport ready" if full else "report ready"
            await _until(
                lambda: any(
                    wired in str(m.get("content"))
                    for m in alice.agent.conversation_history
                )
            )

            # --- a failed turn is told as such over the wire -------------
            for fails in (("raise", "boom"), ("end", "error", "no quota")):
                agent.queue([("text", "half of it"), fails])
                await agent.run("again", raise_on_error=False)
                await _until(
                    lambda: any(
                        "did not finish" in text and fails[-1] in text
                        for text in (
                            str(m.get("content"))
                            for m in alice.agent.conversation_history
                        )
                    )
                )

            # --- a harness whose program is signed out says what to run ---
            signed_out = RuntimeError("not signed in")
            signed_out.refusal = {"kind": "sign_in", "command": "fake login"}

            async def fails_to_start(_creature, _inputs):
                raise signed_out

            agent.queue([fails_to_start])
            result = await agent.run("again", raise_on_error=False)
            told = result.error_details["refusal"]
            assert (told["kind"], told["command"]) == ("sign_in", "fake login")
            # It never got the message, so there is nothing to go on with.
            assert told["again"] and not ext.turn_status().get("cut_off")

            # --- interrupt ----------------------------------------------
            agent.queue([("wait",), ("text", "late")])
            turn = asyncio.create_task(ext.agent.run("long job"))
            await _until(lambda: agent._external_turn_active)
            agent.interrupt()
            if not full:
                await asyncio.sleep(0.05)
                assert not turn.done()
                agent.release()
            result = await turn
            assert result.interrupted_by_user is True
            assert ("interrupt" in agent.calls) is full
            assert ("late" in result.text) is (not full)
            # --- model switch within the bound backend persists ----------
            # --- backend flags (full: both set) gate every selection ------
            status = ext.get_status()
            assert status["creature_class"].endswith(type(agent).__name__)
            assert status["locked_backend"] == (backend if full else None)
            if full:
                assert agent.switch_model(f"{backend}/h-2") == f"{backend}/h-2"
                await agent.run("on the new model")
                assert agent.models[-1][0] == "m2"
                with pytest.raises(ModelSelectionRestrictedError, match="only use"):
                    agent.switch_model("echo/e")
                with pytest.raises(ModelSelectionRestrictedError, match="only be used"):
                    alice.agent.switch_model(f"{backend}/h-1")
            else:
                with pytest.raises(ExternalCreatureUnsupportedError):
                    agent.switch_model(f"{backend}/h-2")
                with pytest.raises(ExternalCreatureUnsupportedError):
                    agent.switch_model("echo/e")
            assert agent.llm_identifier() == f"{backend}/h-{2 if full else 1}"
            turns_before = agent.counter
            store_path = engine._session_stores[ext.graph_id].path

        # --- resume: harness state round trip (or a fresh harness) -------
        restored = await Terrarium.resume(store_path)
        async with restored:
            again = restored.get_creature("ext").agent
            assert type(again).__name__ == type(agent).__name__
            assert again.llm_identifier() == f"{backend}/h-{2 if full else 1}"
            await again.run("after resume")
            if full:
                assert again.restored == {"counter": turns_before}
                assert again.calls[:2] == ["open", "restore"]
            else:
                assert again.restored is None and "restore" not in again.calls
            history = [m["content"] for m in again.conversation_history]
            assert "long job" in history and "after resume" in history
        assert agent.calls[-1] == "close"


COPIES = HARNESS_SOURCE + """

class Copies(ScriptedExternalCreature):
    pass


class Refuses(ScriptedExternalCreature):
    async def fork_harness(self, state, place):
        raise LookupError("no such message")


class CannotCopy(ScriptedExternalCreature):
    interfaces = ScriptedExternalCreature.interfaces - {"fork"}
"""


@pytest.mark.parametrize("program", ["Copies", "Refuses", "CannotCopy"])
@pytest.mark.parametrize("turn", [2, 3], ids=["earlier answer", "last answer"])
async def test_a_copy_of_the_session_has_a_conversation_of_its_own(
    kt_home, tmp_path, program, turn
):
    """The program copies its conversation as far as the session goes, or is given the text
    and the chat says so. The original goes on with its own beside it."""
    install_harness_package(kt_home, source=COPIES, creature_class=program)
    sessions = tmp_path / "sessions"
    sessions.mkdir()

    async def notes_of(engine, creature) -> list[dict]:
        store = engine._session_stores[creature.graph_id]
        await store.run(store.flush)
        events = store.get_events("ext")
        return [e for e in events if e.get("kind") == "new_conversation"]

    async with Terrarium(pwd=str(tmp_path), session_dir=str(sessions)) as engine:
        config = _config("ext", tmp_path, llm_profile="fakeh/h-1")
        first = await engine.add_creature(config, creature_id="ext")
        for said in ("plum", "pear", "fig"):
            await first.agent.run(said)
        store = engine._session_stores[first.graph_id]
        made = await fork_session_handler(
            Path(store.path), at_turn=turn, agent="ext", store=store
        )
        async with await Terrarium.resume(made["path"]) as other:
            copy = other.get_creature("ext")
            assert "restore" not in copy.agent.calls
            await copy.agent.run("go on")
            [[asked]] = copy.agent.received
            notes = await notes_of(other, copy)
            if program == "Copies":
                assert copy.agent.forked == ({"counter": 3}, f"after {turn}")
                assert (asked.text, notes) == ("go on", [])
            else:
                before, _, new = asked.text.rpartition("\n\n")
                assert new == "go on"
                assert ("[you]: echo: pear" in before) and ("fig" in before) is (
                    turn == 3
                )
                [note] = notes
                assert note["told"] and not note["cut"]
            counter = copy.agent.counter
        await first.agent.run("quince")
        assert first.agent.counter == 4 and await notes_of(engine, first) == []

        async with await Terrarium.resume(made["path"]) as later:
            copy = later.get_creature("ext")
            await copy.agent.run("and on")
            assert copy.agent.restored == {"counter": counter}
            assert copy.agent.received[0][0].text == "and on"
            assert len(await notes_of(later, copy)) == (program != "Copies")
