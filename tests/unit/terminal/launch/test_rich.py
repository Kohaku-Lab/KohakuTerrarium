"""What the launcher of the inline terminal does with a creature around its prompt."""

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.core.config.types import AgentConfig, InputConfig
from kohakuterrarium.terminal.launch.rich import RichCLIApp, run_engine_with_rich_cli
from kohakuterrarium.terminal.rich.input import RichCLIInput
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        yield engine


async def _add(engine, name, **more):
    return await engine.add_creature(
        AgentConfig(name=name, input=InputConfig(type="cli")),
        llm=ScriptedLLM([]),
        **more,
    )


async def test_the_input_of_the_terminal_knows_the_commands(engine, monkeypatch):
    """The creature's own input would read the same keys; it is back afterwards."""
    creature = await _add(engine, "alice", start=False)
    own = creature.agent.input
    assert isinstance(own, CLIInput)
    during = []

    async def run(self) -> None:
        there = self.agent.input
        during.append((type(there), await there.try_user_command("/status")))

    monkeypatch.setattr(RichCLIApp, "run", run)
    await run_engine_with_rich_cli(engine, creature.creature_id)
    [(kind, answer)] = during
    assert kind is RichCLIInput and answer.output and not answer.error
    assert creature.agent.input is own and creature.is_running


async def test_resumed_history_shows_the_selected_branch(engine, monkeypatch):
    creature = await _add(engine, "alice")
    creature.agent._turn_index, creature.agent._branch_id = 1, 1
    creature.agent._pending_resume_events = [
        {"type": "user_message", "event_id": b, "turn_index": 1, "branch_id": b}
        for b in (1, 2)
    ]
    shown: list[dict] = []

    async def run(self) -> None:
        pass

    monkeypatch.setattr(RichCLIApp, "run", run)
    monkeypatch.setattr(
        RichCLIApp, "replay_session", lambda self, events: shown.extend(events)
    )
    await run_engine_with_rich_cli(engine, creature.creature_id)
    assert [event["branch_id"] for event in shown] == [1]


async def test_what_was_not_sent_is_said_and_can_be_dropped(engine, monkeypatch):
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    said: list[str] = []

    async def drop(self) -> None:
        self._wire_command_registry()
        await self._handle_slash("/unsent drop")

    monkeypatch.setattr(RichCLIApp, "run", drop)
    monkeypatch.setattr(
        RichCLIApp, "_commit_text", lambda self, markup: said.append(markup)
    )
    monkeypatch.setattr(
        RichCLIApp,
        "on_notification_event",
        lambda self, payload: said.append(payload["text"]),
    )
    alice = await _add(engine, "alice")
    bob = await _add(engine, "bob", graph=alice.graph_id)
    for creature in (alice, bob):
        content = f"for {creature.name}"
        creature.agent.hold_unsent({"id": creature.name, "content": content})
    await run_engine_with_rich_cli(engine, alice.creature_id)
    assert [line.partition("  (")[0] for line in said] == [
        "1 message was not sent: for alice",
        "bob: 1 message was not sent: for bob",
        "Dropped: for alice",
    ]
    assert alice.agent.waiting_events == []
    assert len(bob.agent.waiting_events) == 1
