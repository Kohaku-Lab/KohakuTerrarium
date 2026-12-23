"""Unit tests for :mod:`kohakuterrarium.terrarium.engine.cli.tui`."""

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.engine.cli import tui as engine_tui
from kohakuterrarium.testing.llm import ScriptedLLM


class _Mounted(Exception):
    """Ends the runner once the saved history has been drawn."""


async def test_resumed_history_shows_the_selected_branch(tmp_path, monkeypatch):
    shown: list[dict] = []
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    notices: list[tuple] = []

    async def run_app(self):
        await self._app.run_async(headless=True)

    async def on_resume(self, events):
        assert self._tui._app.is_running
        shown.extend(events)

    def drawn(tui, *_):
        tui._app.exit()
        raise _Mounted

    monkeypatch.setattr(engine_tui.TUISession, "run_app", run_app)
    monkeypatch.setattr(engine_tui.TUIOutput, "on_resume", on_resume)
    monkeypatch.setattr(
        engine_tui.TUISession,
        "add_system_notice",
        lambda self, text, **where: notices.append((text, where["target"])),
    )
    monkeypatch.setattr(engine_tui, "_update_session_info", drawn)
    monkeypatch.setattr(engine_tui, "suppress_logging", lambda: None)
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="alice", system_prompt="plain"),
            llm=ScriptedLLM(["first", "second"]),
            io="headless",
            pwd=str(tmp_path),
            start=True,
        )
        agent = creature.agent
        await creature.run("hello", timeout=8)
        await agent.regenerate_last_response()
        await agent.select_branch(1, 1)
        agent._pending_resume_events = agent.session_store.get_events("alice")

        agent.hold_unsent({"id": "p1", "content": "typed before"})

        with pytest.raises(_Mounted):
            await engine_tui.run_engine_with_tui(engine, creature.creature_id)

    ((note, tab),) = notices
    assert note.startswith("1 message was not sent: typed before")
    assert tab == creature.creature_id
    assert {event["branch_id"] for event in shown if event.get("turn_index") == 1} == {
        1
    }
