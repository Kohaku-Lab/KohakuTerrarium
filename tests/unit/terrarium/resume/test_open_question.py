"""The line about a question that another machine was answering, in a terminal."""

import pytest

from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.conversation.file_note import file_note_text
from kohakuterrarium.session.conversation.continuation import selected_history
from kohakuterrarium.session.machines.unanswered import cut_short
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terminal.ktui.history.replay import replay
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.terminal.ktui.test_messages import _View

LIVE = {"live": True, "boot_id": "of the desk"}
CLOSED = {"live": False, "stop_reason": "user"}


async def _copy(tmp_path, *, node="desk", ended="", lifecycle=LIVE, noted=None):
    """A copy of a session of ``node`` whose second question has no answer."""
    path = tmp_path / "saved.kohakutr"
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name="scout"),
            llm=ScriptedLLM(["Hello."]),
            session=path,
            pwd=str(tmp_path),
            io="headless",
        )
        assert (await creature.run("Hi", timeout=30)).ok
    store = SessionStore(path)
    at = {"turn_index": 2, "branch_id": 1, "parent_branch_path": [(1, 1)]}
    store.append_event("scout", "user_message", {"content": "And now?"}, **at)
    store.append_event("scout", "processing_start", {}, **at)
    if ended:
        store.append_event("scout", ended, {}, **at)
    if noted is not None:
        store.append_event("scout", "file_note", noted)
    store.meta["on_node"] = node
    store.meta["lifecycle"] = lifecycle
    store.close(update_status=False)
    return path


def _was_on(events):
    """The machines on which the session was running, by the line about that."""
    return [e["machine"] for e in events if e.get("kind") == "goes_on_here"]


def _drawn(agent, events):
    """What ktui draws, and the lines of the terminals that write English."""
    view = _View()
    replay(view, events, dividers=False)
    lines = [call[1] for call in view.rendered if call[0] == "open_question"]
    rows = selected_history(agent, events)
    notes = [e for e in rows if e.get("kind") == "answering"]
    return lines, [file_note_text(e) for e in notes]


async def test_a_resumed_copy_names_the_machine_until_something_is_said(tmp_path):
    path = await _copy(tmp_path)
    assert cut_short(path, "desk") == {}
    assert cut_short(path, "_host", ["desk"]) == {"machine": "desk", "waits": False}
    engine = await Terrarium.resume(path, llm=ScriptedLLM(["On the host now."] * 2))
    async with engine:
        [creature] = engine.list_creatures()
        agent = creature.agent
        assert _was_on(agent._pending_resume_events) == ["desk"]
        for [line] in _drawn(agent, agent._pending_resume_events):
            assert "desk" in line and "/regen" in line
        await agent.regenerate_last_response()
        assert (await creature.run("Thanks", timeout=30)).ok
        assert _drawn(agent, agent.session_store.get_events("scout")) == ([], [])


async def test_a_machine_that_only_passed_it_on_was_not_answering(tmp_path):
    note = {"kind": "answering", "machine": "bay", "turn": 2, "branch": 1}
    path = await _copy(tmp_path, noted=note)
    async with await Terrarium.resume(path, llm=ScriptedLLM(["ok"])) as engine:
        [creature] = engine.list_creatures()
        for [line] in _drawn(creature.agent, creature.agent._pending_resume_events):
            assert "bay" in line and "desk" not in line


@pytest.mark.parametrize(
    "case, was_on",
    [
        ({"ended": "processing_end"}, ["desk"]),
        ({"ended": "processing_error"}, ["desk"]),
        ({"ended": "context_cleared"}, ["desk"]),
        ({"lifecycle": CLOSED}, []),
        ({"node": "_host"}, []),
    ],
    ids=["answered", "failed", "cleared", "closed by the user", "of this computer"],
)
async def test_a_question_nobody_was_cut_off_at_has_no_line(tmp_path, case, was_on):
    path = await _copy(tmp_path, **case)
    async with await Terrarium.resume(path, llm=ScriptedLLM(["ok"])) as engine:
        [creature] = engine.list_creatures()
        events = creature.agent._pending_resume_events
        assert events and _drawn(creature.agent, events) == ([], [])
        assert _was_on(events) == was_on
