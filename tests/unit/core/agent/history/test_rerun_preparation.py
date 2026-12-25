"""Preparing the history before a rerun beside the event loop.

Real agents with ``ScriptedLLM``. ``Preparation`` stops the worker thread that
prepares the history, so what a test does meanwhile lands inside that window.
"""

import asyncio

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.agent.history import messages, raw_history
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.session.history.raw import (
    TargetUserMessageConflictError,
    TargetUserMessageNotFoundError,
    UserMessageSelector,
)
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.protocols.history_preparation import (
    WAIT,
    Preparation,
    no_log_read_on_the_loop,
)

NAME = "probe"


@pytest.fixture
async def agent(tmp_path):
    llm = ScriptedLLM(list("ABCDEFGH"))
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name=NAME, system_prompt="plain"),
            creature_id=NAME,
            io="headless",
            llm=llm,
            session=tmp_path / "probe.kohakutr",
        )
        await creature.wait_restoration_ready()
        await creature.run("FIRST", timeout=WAIT)
        await creature.run("SECOND", timeout=WAIT)
        yield creature.agent


def _selector(agent, turn=1) -> UserMessageSelector:
    [event] = agent.session_store.user_message_events(NAME, turn, 1)
    return UserMessageSelector(event["event_id"], turn, 1)


async def _rerun(agent, turn=1, **kwargs):
    text = {1: "FIRST", 2: "SECOND"}[turn]
    target = _selector(agent, turn)
    await asyncio.wait_for(
        agent.edit_and_rerun(-1, text, target=target, **kwargs), WAIT
    )


def _request(agent, call=-1) -> list[tuple[str, str]]:
    return [(m["role"], m["content"]) for m in agent.llm.call_log[call]]


def _note(agent, name=NAME) -> None:
    agent.session_store.append_event(name, "processing_error", {"error": "late"})


async def test_history_is_prepared_away_from_the_event_loop(agent, monkeypatch):
    preparation = Preparation(monkeypatch)
    await _rerun(agent, turn=2)
    assert (preparation.beside, preparation.in_place) == (1, 0)
    assert _request(agent)[1:] == [
        ("user", "FIRST"),
        ("assistant", "A"),
        ("user", "SECOND"),
    ]
    assert (agent._turn_index, agent._branch_id) == (2, 2)


async def test_a_changed_system_prompt_is_not_lost(agent, monkeypatch):
    async def meanwhile(attempt):
        if attempt == 1:
            agent.update_system_prompt("CHANGED", replace=True)
            # As the engine does a moment after a creature joined.
            agent.refresh_system_prompt()

    preparation = Preparation(monkeypatch, meanwhile)
    await _rerun(agent)
    # The next request brings the change; the history itself did not move.
    assert (preparation.beside, preparation.in_place) == (1, 0)
    assert _request(agent)[0] == ("system", "CHANGED")


async def test_an_event_of_this_creature_prepares_again(agent, monkeypatch):
    async def meanwhile(attempt):
        if attempt == 1:
            _note(agent)

    preparation = Preparation(monkeypatch, meanwhile)
    await _rerun(agent)
    assert (preparation.beside, preparation.in_place) == (2, 0)


async def test_a_history_that_never_rests_is_prepared_in_place(agent, monkeypatch):
    async def meanwhile(_attempt):
        _note(agent)

    preparation = Preparation(monkeypatch, meanwhile)
    await _rerun(agent)
    assert (preparation.beside, preparation.in_place) == (2, 1)
    assert _request(agent)[1:] == [("user", "FIRST")]
    assert (agent._turn_index, agent._branch_id) == (1, 2)


async def test_another_creature_writing_does_not_repeat_the_work(agent, monkeypatch):
    async def meanwhile(_attempt):
        _note(agent, "other")

    preparation = Preparation(monkeypatch, meanwhile)
    await _rerun(agent)
    assert (preparation.beside, preparation.in_place) == (1, 0)


async def test_input_during_the_preparation_runs_after_the_rerun(agent, monkeypatch):
    sent = []

    async def meanwhile(_attempt):
        sent.append(asyncio.create_task(agent.inject_input("NEW")))
        while not len(agent._event_inbox):
            await asyncio.sleep(0)

    preparation = Preparation(monkeypatch, meanwhile)
    await _rerun(agent)
    await asyncio.wait_for(sent[0], WAIT)
    assert preparation.beside == 1
    assert _request(agent, 2)[1:] == [("user", "FIRST")]
    assert _request(agent, 3)[1:] == [
        ("user", "FIRST"),
        ("assistant", "C"),
        ("user", "NEW"),
    ]


async def test_a_compaction_that_starts_meanwhile_refuses_the_rerun(agent, monkeypatch):
    before = agent.controller.conversation.to_messages(include_metadata=True)

    async def meanwhile(_attempt):
        monkeypatch.setattr(
            messages,
            "require_no_active_compact",
            lambda _agent: (_ for _ in ()).throw(
                HistoryMutationConflictError("compacting", code="compaction_running")
            ),
        )

    Preparation(monkeypatch, meanwhile)
    with pytest.raises(HistoryMutationConflictError):
        await _rerun(agent)
    assert agent.controller.conversation.to_messages(include_metadata=True) == before
    assert len(agent.llm.call_log) == 2
    # The creature still answers: nothing holds its input back.
    await asyncio.wait_for(agent.inject_input("NEXT"), WAIT)
    assert _request(agent)[-1] == ("user", "NEXT")


@pytest.mark.parametrize("branch_view", [None, {1: 1}, {1: 1, 2: 1}])
@pytest.mark.parametrize(("turn", "asked"), [(1, "FIRST"), (2, "SECOND")])
async def test_a_turn_in_the_conversation_needs_no_log(
    agent, monkeypatch, turn, asked, branch_view
):
    preparation = Preparation(monkeypatch, step="prepare_recorded_turn")
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    named = {"turn_index": turn, "branch_view": branch_view}
    await asyncio.wait_for(agent.regenerate_last_response(**named), WAIT)
    assert (preparation.beside, preparation.in_place) == (0, 0)
    before = [("user", "FIRST"), ("assistant", "A")] if turn == 2 else []
    assert _request(agent)[1:] == [*before, ("user", asked)]
    assert (agent._turn_index, agent._branch_id) == (turn, 2)


async def test_a_turn_of_another_branch_is_read_beside_the_loop(agent, monkeypatch):
    await _rerun(agent, turn=1)

    async def meanwhile(attempt):
        if attempt == 1:
            _note(agent)

    preparation = Preparation(monkeypatch, meanwhile, step="prepare_recorded_turn")
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    named = {"turn_index": 2, "branch_view": {1: 1, 2: 1}}
    await asyncio.wait_for(agent.regenerate_last_response(**named), WAIT)
    assert (preparation.beside, preparation.in_place) == (2, 0)
    assert _request(agent)[1:] == [
        ("user", "FIRST"),
        ("assistant", "A"),
        ("user", "SECOND"),
    ]
    assert (agent._turn_index, agent._branch_id) == (2, 2)
    assert agent._parent_branch_path == [(1, 1)]


async def test_a_branch_view_edit_reruns_the_selected_branch(agent, monkeypatch):
    await asyncio.wait_for(
        agent.edit_and_rerun(-1, "OTHER", turn_index=1, user_position=0), WAIT
    )

    async def meanwhile(attempt):
        if attempt == 1:
            _note(agent)

    preparation = Preparation(monkeypatch, meanwhile)
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    await asyncio.wait_for(
        agent.edit_and_rerun(-1, "EDITED", turn_index=2, branch_view={1: 1, 2: 1}), WAIT
    )
    assert (preparation.beside, preparation.in_place) == (2, 0)
    assert _request(agent)[1:] == [
        ("user", "FIRST"),
        ("assistant", "A"),
        ("user", "EDITED"),
    ]
    assert (agent._turn_index, agent._branch_id) == (2, 2)
    assert agent._parent_branch_path == [(1, 1)]


async def test_a_late_result_is_read_beside_the_loop(agent, monkeypatch):
    def record(kind, turn, path, **extra):
        agent.session_store.append_event(
            NAME,
            kind,
            {"name": "read", "call_id": "job1", **extra},
            turn_index=turn,
            branch_id=1,
            parent_branch_path=path,
        )

    conversation = agent.controller.conversation
    call = {
        "id": "provider1",
        "type": "function",
        "function": {"name": "read", "arguments": "{}"},
    }
    conversation.append("assistant", "", tool_calls=[call])
    conversation.append(
        "tool",
        "pending",
        tool_call_id="provider1",
        name="read",
        metadata={"job_id": "job1", "tool_result_phase": "pending"},
    )
    record("tool_call", 2, [(1, 1)], tool_call_id="provider1", args={})
    await asyncio.wait_for(agent.inject_input("THIRD"), WAIT)
    record("tool_result", 3, [(1, 1), (2, 1)], output="settled")
    preparation = Preparation(monkeypatch, step="prepare_mutation_prefix")
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    await asyncio.wait_for(agent.regenerate_last_response(), WAIT)
    assert (preparation.beside, preparation.in_place) == (1, 0)
    contents = [content for _, content in _request(agent)]
    assert "settled" in contents and "pending" not in contents


async def test_a_target_without_a_store_is_refused_by_name(agent, monkeypatch):
    selector = _selector(agent)
    monkeypatch.setattr(agent, "session_store", None)
    with pytest.raises(ValueError, match="raw persisted history is unavailable"):
        await asyncio.wait_for(
            agent.edit_and_rerun(-1, "x", turn_index=1, target=selector), WAIT
        )


async def test_the_target_text_is_found_without_reading_the_log(agent, monkeypatch):
    store = agent.session_store
    selector = _selector(agent)
    with monkeypatch.context() as patch:
        patch.setattr(store, "get_events", lambda *_a: pytest.fail("read the log"))
        assert raw_history.raw_target_content(agent, selector) == "FIRST"
    with pytest.raises(TargetUserMessageNotFoundError):
        raw_history.raw_target_content(agent, UserMessageSelector(9999, 1, 1))
    with pytest.raises(TargetUserMessageConflictError):
        raw_history.raw_target_content(
            agent, UserMessageSelector(selector.event_id, 2, 1)
        )


async def test_the_last_turn_is_looked_up_away_from_the_event_loop(agent, monkeypatch):
    lookup = Preparation(monkeypatch, step="_user_message_content_for_turn")
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    await asyncio.wait_for(agent.regenerate_last_response(), WAIT)
    assert (lookup.beside, lookup.in_place) == (1, 0)
    assert _request(agent)[1:] == [
        ("user", "FIRST"),
        ("assistant", "A"),
        ("user", "SECOND"),
    ]
    assert (agent._turn_index, agent._branch_id) == (2, 2)
    events = agent.session_store.user_message_events(NAME, 2, 2)
    assert [event["content"] for event in events] == ["SECOND"]


@pytest.mark.parametrize(("restless", "in_place"), [(1, 0), (2, 1)])
async def test_the_last_turn_is_looked_up_again_when_history_moved(
    agent, monkeypatch, restless, in_place
):
    lookup = Preparation(monkeypatch, step="_user_message_content_for_turn")
    is_current = messages.PreparedHistorySource.is_current
    asked = []

    def moved(source, live):
        asked.append(source)
        return len(asked) > restless and is_current(source, live)

    monkeypatch.setattr(messages.PreparedHistorySource, "is_current", moved)
    await asyncio.wait_for(agent.regenerate_last_response(), WAIT)
    assert (lookup.beside, lookup.in_place) == (2, in_place)
    assert _request(agent)[-1] == ("user", "SECOND")
    assert (agent._turn_index, agent._branch_id) == (2, 2)
