"""Unit tests for the typed turn API (E3) —
:mod:`kohakuterrarium.core.turn` + :mod:`kohakuterrarium.core.agent.turn.run`.

Pins the headline contracts:

- ``run()`` returns a full :class:`TurnResult`; a failed provider
  RAISES :class:`TurnError` instead of producing a clean empty reply
  (the old ``chat()`` silent-failure).
- ``timeout=`` interrupts the turn (the agent is idle afterwards).
- ``run_stream()`` yields typed events ending in ``TurnEnded``.
- ``attach()`` streams are non-destructive and multi-consumer.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import (
    AgentNotRunningError,
    TurnError,
    TurnTimeoutError,
)
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.turn import (
    Activity,
    AgentEventStream,
    FollowUpCapture,
    TextChunk,
    TurnCapture,
    TurnEnded,
    TurnResult,
)
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.terrarium.service.service import _completed_branch_result


def _drive_event(delivery_id):
    """A pre-built non-stackable ingress event (a Drive delivery shape)."""
    return TriggerEvent(
        type="drive_ready",
        content="pursue the drive",
        context={"delivery_id": delivery_id},
        stackable=False,
    )


class _ExplodingLLM(ScriptedLLM):
    """LLM whose chat call raises — the silent-failure reproducer."""

    async def chat(self, *args, **kwargs):
        raise RuntimeError("provider exploded")
        yield  # pragma: no cover - makes this an async generator


def _cfg(tmp_path, name="turn_agent"):
    return AgentConfig(
        name=name,
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )


async def _build(tmp_path, llm, **kw):
    agent = await Agent.build(_cfg(tmp_path), llm=llm, **kw)
    await agent.start()
    return agent


class TestRun:

    async def test_a_failed_turn_raises_or_says_so_in_its_result(self, tmp_path):
        # A dead provider must never read as a clean empty answer.
        agent = await _build(tmp_path, _ExplodingLLM([]))
        try:
            with pytest.raises(TurnError, match="provider exploded"):
                await agent.run("hello")
            result = await agent.run("hello", raise_on_error=False)
            assert (result.status, result.text) == ("error", "")
            assert "provider exploded" in result.error
        finally:
            await agent.stop()

    async def test_timeout_interrupts_and_raises(self, tmp_path):
        slow = ScriptEntry(response="x" * 400, delay_per_chunk=0.05, chunk_size=4)
        agent = await _build(tmp_path, ScriptedLLM([slow, "back"]))
        try:
            with pytest.raises(TurnTimeoutError):
                await agent.run("hello", timeout=0.3)
            # The turn was actually unwound — the agent is usable again.
            follow_up = await agent.run("again", raise_on_error=False)
            assert (follow_up.status, follow_up.text) == ("ok", "back")
        finally:
            await agent.stop()

    async def test_not_started_agent_raises_typed(self, tmp_path):
        agent = await Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        with pytest.raises(AgentNotRunningError):
            await agent.run("hello")


class TestRunEvent:
    """``Agent.run_event`` — the additive public ingress the Drive dispatcher
    delivers over (design §5.1-5.2)."""

    async def test_error_turn_raises_when_requested(self, tmp_path):
        agent = await _build(tmp_path, _ExplodingLLM([]))
        try:
            with pytest.raises(TurnError, match="provider exploded"):
                await agent.run_event(_drive_event("d-err"), raise_on_error=True)
            # Without raise_on_error the settled error is returned.
            result = await agent.run_event(_drive_event("d-err2"))
            assert result.status == "error"
            assert result.correlation_id == "d-err2"
        finally:
            await agent.stop()


class TestRunStream:

    async def test_error_surfaces_in_stream_result(self, tmp_path):
        agent = await _build(tmp_path, _ExplodingLLM([]))
        try:
            events = [ev async for ev in agent.run_stream("hi")]
            ended = events[-1]
            assert isinstance(ended, TurnEnded)
            assert ended.result.status == "error"
            assert any(
                isinstance(e, Activity) and e.kind == "processing_error" for e in events
            )
        finally:
            await agent.stop()


class TestAttach:

    async def test_an_observer_ends_with_its_agent(self, tmp_path):
        agent = await _build(tmp_path, ScriptedLLM(["last words"]))
        async with AgentEventStream(agent) as stream:
            await agent.run("hi")
            await agent.stop()
            async with asyncio.timeout(30):
                seen = [ev async for ev in stream]
            assert "last words" in "".join(
                ev.text for ev in seen if isinstance(ev, TextChunk)
            )
            assert [ev async for ev in stream] == []


class TestAcceptedBranchExecutionError:
    """Accepted edit/rerun keeps the branch and reports execution_error."""

    def test_request_id_free_completed_result_omits_unbound_error(self):
        agent = SimpleNamespace(
            _parent_branch_path=(),
            _branch_execution_error=(None, "stale boom"),
            _turn_index=1,
            _branch_id=2,
        )
        out = _completed_branch_result(agent, None)
        assert out["status"] == "completed"
        assert "execution_error" not in out

    @pytest.mark.parametrize(
        "seam, message",
        [
            ("_begin_batch", "begin exploded"),
            ("messages_of", "messages exploded"),
            ("_finalize_processing", "finalize exploded"),
        ],
    )
    async def test_lifecycle_failure_binds_accepted_rerun_request(
        self, tmp_path, seam, message
    ):
        agent = await _build(tmp_path, ScriptedLLM(["ok", "again", "recovered"]))
        store = SessionStore(tmp_path / f"{seam}-error.kohakutr")
        agent.attach_session_store(store)
        try:
            assert (await agent.run("hello")).ok
            accepted_turn = agent._turn_index
            accepted_branch = agent._branch_id
            broken = agent.controller if seam == "messages_of" else agent
            original, breaks = getattr(broken, seam), [True]

            def boom(*args, **kwargs):
                if breaks and breaks.pop():
                    raise RuntimeError(message)
                return original(*args, **kwargs)

            setattr(broken, seam, boom)
            await agent.edit_and_rerun(
                -1, "hello again", turn_index=1, request_id="edit-life"
            )
            outcome = _completed_branch_result(agent, "edit-life")
            assert outcome["status"] == "completed"
            assert message in outcome["execution_error"]
            assert outcome["turn_index"] == accepted_turn
            assert outcome["branch_id"] > accepted_branch
            await agent.edit_and_rerun(
                -1, "hello recovered", turn_index=1, request_id="edit-ok"
            )
            success = _completed_branch_result(agent, "edit-ok")
            assert success.get("execution_error") is None
        finally:
            await agent.stop()
            store.close()


def _follow_up():
    driven = TurnCapture()
    driven.ended = True
    return FollowUpCapture(driven)


class TestFollowUpCapture:
    async def _turn(self, capture, *chunks):
        await capture.on_processing_start()
        for chunk in chunks:
            await capture.write_stream(chunk)
        await capture.on_processing_end()

    async def test_the_last_reply_that_says_something_is_the_text(self):
        capture = _follow_up()
        await self._turn(capture, "tests ", "passed")
        await self._turn(capture, "  \n")
        first = TurnResult(status="ok", text="started the tests", duration_s=1.5)
        result = capture.fold_into(first, None)
        assert (result.status, result.text) == ("ok", "tests passed")
        assert capture.turns == 2
        assert result.duration_s == 1.5

    async def test_what_joined_a_turn_is_answered_as_if_it_had_begun_one(self):
        # The fault: the answer of a task held what was said before it, or not, by
        # whether the message of a helper came before the end of the turn.
        driven = TurnCapture()
        await driven.write_stream("I asked the helper.")
        driven.on_activity("trigger_fired", "from the helper")
        await driven.write_stream("Seven jars.")
        await driven.on_processing_end()
        first = driven.build_result("ok")
        assert first.text.startswith("I asked the helper.")
        assert FollowUpCapture(driven).fold_into(first, None).text == "Seven jars."

    async def test_nothing_is_recorded_before_the_driven_turn_has_ended(self):
        driven = TurnCapture()
        capture = FollowUpCapture(driven)
        await self._turn(capture, "the turn before")
        await self._turn(driven, "the driven turn")
        await self._turn(capture, "a follow-up")
        assert (capture.turns, capture.replies) == (1, ["a follow-up"])
        assert [a.kind for a in capture.activities] == [
            "processing_start",
            "processing_end",
        ]

    async def test_no_follow_up_turn_keeps_the_first_result(self):
        tool_call = Activity(kind="tool_start", detail="bash")
        first = TurnResult(
            status="ok",
            text="only reply",
            tool_calls=[tool_call],
            activities=[tool_call],
            usage={"total_tokens": 7},
            correlation_id="c1",
        )
        result = _follow_up().fold_into(first, None)
        assert (result.status, result.text, result.error) == ("ok", "only reply", None)
        assert result.tool_calls == [tool_call]
        assert result.usage == {"total_tokens": 7}
        assert result.correlation_id == "c1"

    async def test_activities_of_every_turn_are_kept_in_order(self):
        capture = _follow_up()
        await capture.on_processing_start()
        capture.on_activity_with_metadata("tool_done", "bash", {"total_tokens": 9})
        early = Activity(kind="tool_start", detail="bash")
        first = TurnResult(
            status="ok", text="a", tool_calls=[early], activities=[early]
        )
        result = capture.fold_into(first, None)
        assert [a.kind for a in result.activities] == [
            "tool_start",
            "processing_start",
            "tool_done",
        ]
        assert [a.kind for a in result.tool_calls] == ["tool_start", "tool_done"]
        assert result.usage == {"total_tokens": 9}

    async def test_a_failing_follow_up_turn_fails_the_result(self):
        capture = _follow_up()
        await self._turn(capture, "half")
        capture.on_activity("processing_error", "model went away")
        result = capture.fold_into(TurnResult(status="ok", text="first"), None)
        assert (result.status, result.error) == ("error", "model went away")
        assert result.text == "half"


async def test_a_picture_of_the_model_is_part_of_the_turn():
    capture = TurnCapture()
    picture = {"url": "kt-media:fern.png", "revised_prompt": "a fern"}
    await capture.emit(OutputEvent(type="assistant_image", payload=picture))
    (activity,) = capture.build_result("ok").activities
    assert activity.kind == "assistant_image"
    assert activity.metadata["url"] == "kt-media:fern.png"
    assert activity.metadata["revised_prompt"] == "a fern"
