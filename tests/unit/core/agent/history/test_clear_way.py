"""``on_busy="clear"`` flows (contract §2 of issue #692, PR2).

Real agents with ``ScriptedLLM``: the clear flow interrupts the active
turn, settles jobs / compaction, parks the consumer on a hold, installs
the rerun envelope at the inbox FRONT, then releases the hold and awaits
the rerun turn. The default ``on_busy="reject"`` path raises
``HistoryMutationConflictError`` with contract codes and byte-for-byte
keeps today's behaviour.
"""

import asyncio
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
)
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import (
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.errors import (
    HistoryMutationConflictError,
    InvalidRequestError,
)
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

pytestmark = pytest.mark.asyncio


def _cfg(tmp_path, *, ephemeral=False):
    return AgentConfig(
        name="clear_agent",
        llm_profile="openai/gpt-4-test",
        model="gpt-4",
        provider="openai",
        api_key_env="",
        system_prompt="You are a test agent.",
        include_tools_in_prompt=True,
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
        tools=[],
        ephemeral=ephemeral,
    )


def _slow_reply(text, seconds=30.0):
    return ScriptedLLM(
        [ScriptEntry(response=text, delay_per_chunk=seconds, chunk_size=4)]
    )


def _active_run(agent):
    """The agent's in-flight event run; the attribute exists only after a turn."""
    return getattr(agent, "_active_event_run", None)


async def _start_turn_in_background(agent, text):
    """Feed a user input and return once the turn is mid-flight.

    Waits for the user message to land in the conversation so the clear
    flow's mutation has a tail to work on (``_active_event_run`` alone can
    be observed before the append)."""
    task = asyncio.ensure_future(agent._process_event(create_user_input_event(text)))
    for _ in range(400):
        await asyncio.sleep(0.01)
        if _active_run(agent) is not None and any(
            m.role == "user" and m.get_text_content() == text
            for m in agent.controller.conversation.get_messages()
        ):
            return task
    raise AssertionError("turn never started")


async def _drain_turn(agent, timeout_s: float = 10.0) -> None:
    """Wait until the inbox is drained and no turn is in flight."""
    deadline = asyncio.get_running_loop().time() + timeout_s
    while (
        len(agent._event_inbox) > 0
        or agent._turn_in_flight()
        or _active_run(agent) is not None
    ):
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("consumer did not drain")
        await asyncio.sleep(0.01)


class TestRejectPath:
    async def test_turn_active_rejects_with_code(self, tmp_path):
        agent = Agent(_cfg(tmp_path), llm=_slow_reply("long"))
        await agent.start()
        try:
            await _start_turn_in_background(agent, "u1")
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent.regenerate_last_response()
            assert excinfo.value.code == "turn_active"
        finally:
            await agent.stop()

    async def test_input_queued_code_when_inbox_holds_events(self, tmp_path):
        """A queued inbox with no active turn rejects with input_queued."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("u1"))
            agent._consumer_hold = asyncio.Event()
            agent._event_inbox.put(_make_env(create_user_input_event("queued")))
            agent._event_inbox.wake()
            await asyncio.sleep(0)
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent._regenerate_tail_response(request_id=None)
            assert excinfo.value.code == "input_queued"
        finally:
            agent._consumer_hold = None
            await agent.stop()


def _make_env(event):
    from kohakuterrarium.core.event_inbox import EventEnvelope

    return EventEnvelope(event)


class TestJobsGate:
    async def test_jobs_ask_cancels_discarded_jobs_without_refusing(self, tmp_path):
        """Jobs spawned by discarded turns are cancelled, not asked about."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._job_spawn_turn = {"tool_9": 3}
            status = JobStatus(job_id="tool_9", job_type=JobType.TOOL, type_name="bash")
            agent.executor.get_running_jobs = lambda: [status]
            cancelled = []
            agent._cancel_job = lambda job_id, name: cancelled.append(job_id)
            agent._await_jobs_settled = _async_noop
            agent._interrupt_finalizers = []
            await agent._settle_jobs(target_turn_index=1)
            assert cancelled == ["tool_9"]
        finally:
            await agent.stop()


async def _async_noop(*_args, **_kwargs):
    return None


async def _async_noop0():
    return None


class TestHoldDiscipline:
    async def test_no_busy_loop_while_held_with_nonempty_inbox(self, tmp_path):
        """The parked consumer must not drain while the hold is set (b)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "after",
                ]
            ),
        )
        await agent.start()
        try:
            await _start_turn_in_background(agent, "u1")
            agent._event_inbox.put(_make_env(create_user_input_event("later")))
            # Park the clear flow inside its compaction splice wait.
            gate = asyncio.Event()
            real_manager = agent.compact_manager

            class _ParkManager:
                _splicing = True

                @property
                def is_compacting(self):
                    return not gate.is_set()

                async def wait_for_current(self):
                    await gate.wait()

            agent.compact_manager = _ParkManager()
            regen = asyncio.ensure_future(
                agent.regenerate_last_response(on_busy="clear")
            )
            for _ in range(30):
                await asyncio.sleep(0.01)
                assert not regen.done(), "clear flow finished too early"
                assert agent._consumer_hold is not None
                # Non-empty inbox + hold set => consumer must stay parked.
                assert _active_run(agent) is None or all(
                    getattr(env.event, "content", None) != "later"
                    for env in _active_run(agent)
                    if not env.withdrawn
                )
            gate.set()
            agent.compact_manager = real_manager
            agent.interrupt()
            try:
                await asyncio.wait_for(asyncio.shield(regen), timeout=30)
            except asyncio.TimeoutError:
                pass
            await _drain_turn(agent)
        finally:
            await agent.stop()

    async def test_hold_released_on_mutation_exception(self, tmp_path):
        """An exception inside the mutation releases the hold (c)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "after",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")

            async def boom(_staged):
                raise RuntimeError("mutation blew up")

            agent._await_staged_rerun = boom
            with pytest.raises(RuntimeError, match="mutation blew up"):
                await agent.regenerate_last_response(on_busy="clear")
            assert agent._consumer_hold is None
            await asyncio.wait_for(asyncio.shield(task), timeout=10)
            await _drain_turn(agent)
        finally:
            await agent.stop()

    async def test_hold_released_on_client_cancellation(self, tmp_path):
        """Cancelling the caller releases the hold and the turn survives (c)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "after",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            # Park the clear flow inside its compaction splice wait.
            stubborn = asyncio.Event()
            real_manager = agent.compact_manager

            class _StubbornManager:
                _splicing = True

                @property
                def is_compacting(self):
                    return not stubborn.is_set()

                async def wait_for_current(self):
                    await stubborn.wait()

            agent.compact_manager = _StubbornManager()
            regen = asyncio.ensure_future(
                agent.regenerate_last_response(on_busy="clear")
            )
            for _ in range(30):
                await asyncio.sleep(0.01)
                assert not regen.done()
                assert agent._consumer_hold is not None
            regen.cancel()
            with pytest.raises(asyncio.CancelledError):
                await regen
            assert agent._consumer_hold is None
            stubborn.set()
            agent.compact_manager = real_manager
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
            await _drain_turn(agent)
        finally:
            await agent.stop()


class TestClearDuringGeneratingTurn:
    async def test_clear_after_two_settled_runs(self, tmp_path):
        """Quiescence after ≥2 drained runs: the ack still arrives (a).

        A consumer parked in wait_nonempty with an empty inbox must wake
        and acknowledge the hold, so the clear flow proceeds without the
        quiescent timeout."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(["r0", "r1", "r2"]),
        )
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("u0"))
            await _drain_turn(agent)
            await agent._process_event(create_user_input_event("u1"))
            await _drain_turn(agent)
            # Consumer is parked in wait_nonempty; nothing in flight.
            assert not agent._turn_in_flight()
            await asyncio.wait_for(
                agent.regenerate_last_response(on_busy="clear"), timeout=15
            )
            await _drain_turn(agent)
            texts = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert texts == ["r0", "r2"]
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["u0", "u1"]
        finally:
            await agent.stop()

    async def test_clear_interrupts_midflight_turn(self, tmp_path):
        """Interrupt drops the in-flight turn (Stop semantics); no crash.

        The turn's user message survives the interrupt, so the clear flow
        regenerates it; the queued "later" event runs after the rerun."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(response="first", delay_per_chunk=30.0, chunk_size=4),
                    "regen-after",
                    "later-reply",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            agent._event_inbox.put(_make_env(create_user_input_event("later")))
            await agent.regenerate_last_response(on_busy="clear")
            # The mid-flight turn settled as interrupted, not hung.
            assert task.done()
            # The consumer runs again after the clear: the rerun and the
            # queued event both land, in that order.
            await asyncio.wait_for(asyncio.sleep(0), timeout=10)
            await _drain_turn(agent)
            texts = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert texts == ["regen-after", "later-reply"]
        finally:
            await agent.stop()

    async def test_rerun_runs_before_queued_events(self, tmp_path):
        """Regenerate a settled tail: rerun envelope goes to the FRONT.

        The queued "later" event was already in the inbox when the clear
        flow parked the consumer; the rerun must land before it."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    "a0",
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "regen",
                    "later",
                ]
            ),
        )
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("u0"))
            # Keep a generating turn alive while the queued input waits.
            task = await _start_turn_in_background(agent, "u1")
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=10)
            agent._event_inbox.put(_make_env(create_user_input_event("later")))
            await agent.regenerate_last_response(on_busy="clear")
            await _drain_turn(agent)
            msgs = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert msgs.index("regen") < msgs.index("later")
        finally:
            await agent.stop()

    async def test_requeue_in_front_returns_drained_run_to_inbox(self, tmp_path):
        """The exact drained-batch race for ``_requeue_in_front``.

        Two fire-and-forget NON-stackable events land back-to-back so ONE
        drain claims both into a single two-run batch. The first run's turn
        is mid-flight when the clear flow takes the hold; the consumer must
        requeue the not-yet-run second envelope to the inbox FRONT (order
        kept), then process: interrupted first turn → rerun → second run —
        no envelope lost or duplicated."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "regen",
                    "second-reply",
                ]
            ),
        )
        await agent.start()
        try:
            first = create_user_input_event("first")
            first.stackable = False
            second = create_user_input_event("second")
            second.stackable = False
            second_future: asyncio.Future = asyncio.get_running_loop().create_future()
            # Back-to-back without an await: one drain claims both.
            agent._event_inbox.put(_make_env(first))
            agent._event_inbox.put(EventEnvelope(second, future=second_future))
            # The first run's turn is now generating; the batch (with the
            # second, not-yet-run envelope) is held by the consumer.
            for _ in range(400):
                await asyncio.sleep(0.01)
                if _active_run(agent) is not None and any(
                    m.role == "user" and m.get_text_content() == "first"
                    for m in agent.controller.conversation.get_messages()
                ):
                    break
            else:
                raise AssertionError("first turn never started")
            assert len(agent._event_inbox) == 0

            requeued: list[tuple[list, list]] = []
            orig = agent._requeue_in_front

            def spy(batch, run):
                requeued.append(
                    (
                        [env.event.content for env in batch],
                        [env.event.content for env in run],
                    )
                )
                return orig(batch, run)

            agent._requeue_in_front = spy
            await asyncio.wait_for(
                agent.regenerate_last_response(on_busy="clear"), timeout=30
            )
            # (1) The consumer requeued exactly the drained second run.
            assert requeued == [(["first", "second"], ["second"])]
            await _drain_turn(agent)
            # (3) Nothing lost or duplicated; the requeued run's future
            # resolved (the requeued envelope ran exactly once).
            assert len(agent._event_inbox) == 0
            assert second_future.done()
            assert second_future.result().status == "ok"
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["first", "second"]
            # (2) Order: interrupted first run (no reply) → rerun → second.
            assistants = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert assistants == ["regen", "second-reply"]
        finally:
            await agent.stop()


class TestRegenerateClearPaths:
    async def test_regenerate_with_clear_regenerates_user_message(self, tmp_path):
        """regenerate(on_busy="clear") regenerates the tail user message (f).

        With ephemeral=False the interrupted turn leaves the user message
        intact; the clear flow reruns it and the reply lands."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "regenerated",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            await agent.regenerate_last_response(on_busy="clear")
            assert task.done()
            await _drain_turn(agent)
            texts = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert texts == ["regenerated"]
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["u1"]
        finally:
            await agent.stop()

    async def test_regenerate_turn_index_with_clear_reruns_that_turn(self, tmp_path):
        """regenerate(turn_index=..., on_busy="clear") reruns that turn (f).

        The clear flow interrupts the in-flight turn first, then the
        mutation targets the selected turn instead of the tail. Turn 1 is
        the first user message: regenerating it drops everything after its
        reply and branches from there."""
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore(str(tmp_path / "session.kohakutr"))
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    "r0",
                    "r1",
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "r0-branch",
                ]
            ),
        )
        await agent.start()
        try:
            agent.attach_session_store(store)
            await agent._process_event(create_user_input_event("u0"))
            await _drain_turn(agent)
            await agent._process_event(create_user_input_event("u1"))
            await _drain_turn(agent)
            task = await _start_turn_in_background(agent, "u2")
            await agent.regenerate_last_response(turn_index=1, on_busy="clear")
            assert task.done()
            await _drain_turn(agent)
            # The turn-1 rerun branches from u0: later turns are gone.
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["u0"]
            assistants = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert assistants == ["r0-branch"]
        finally:
            await agent.stop()
            store.close()

    async def test_regenerate_target_with_clear_uses_raw_selector(self, tmp_path):
        """regenerate(target=..., on_busy="clear") reruns via the raw selector (f)."""
        from kohakuterrarium.session.history.raw import UserMessageSelector
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore(str(tmp_path / "session.kohakutr"))
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    "r0",
                    "r1",
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "target-branch",
                ]
            ),
        )
        await agent.start()
        try:
            agent.attach_session_store(store)
            await agent._process_event(create_user_input_event("u0"))
            await _drain_turn(agent)
            await agent._process_event(create_user_input_event("u1"))
            await _drain_turn(agent)
            task = await _start_turn_in_background(agent, "u2")
            events = store.get_events(agent.config.name)
            target = next(
                UserMessageSelector(
                    event["event_id"], event["turn_index"], event["branch_id"]
                )
                for event in events
                if event.get("type") == "user_message" and event.get("content") == "u0"
            )
            await agent.regenerate_last_response(target=target, on_busy="clear")
            assert task.done()
            await _drain_turn(agent)
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["u0"]
            assistants = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert assistants == ["target-branch"]
        finally:
            await agent.stop()
            store.close()

    async def test_edit_and_rerun_with_clear_edits_and_reruns(self, tmp_path):
        """edit_and_rerun(on_busy="clear") interrupts, edits and reruns (f)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    "r0",
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "r1-edited",
                ]
            ),
        )
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("u0"))
            await _drain_turn(agent)
            task = await _start_turn_in_background(agent, "u1")
            await agent.edit_and_rerun(
                -1, "u1-edited", user_position=1, on_busy="clear"
            )
            assert task.done()
            await _drain_turn(agent)
            users = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert users == ["u0", "u1-edited"]
            assistants = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "assistant"
            ]
            assert assistants == ["r0", "r1-edited"]
        finally:
            await agent.stop()


class TestQuiescentTimeout:
    async def test_hold_released_after_quiescent_timeout(self, tmp_path, monkeypatch):
        """A quiescent wait that never completes releases the hold (c).

        Drives ``_clear_the_way`` with a consumer that stays busy: the real
        quiescent wait times out, raises ``turn_finishing`` and the hold is
        released by the BaseException handler."""
        import kohakuterrarium.core.agent.history.clear_way as clear_way_mod

        monkeypatch.setattr(clear_way_mod, "_QUIESCENT_TIMEOUT_S", 0.2)
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "after",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            # The consumer is mid-turn; it can never park on the hold.
            agent._turn_in_flight = lambda: True
            agent._running_job_ids = lambda: set()
            agent._settle_active_turn = _async_noop0
            agent._settle_compaction = _async_noop0
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await asyncio.wait_for(
                    agent._clear_the_way(target_turn_index=1),
                    timeout=10,
                )
            assert excinfo.value.code == "turn_finishing"
            assert agent._consumer_hold is None
            agent._turn_in_flight = type(agent)._turn_in_flight.__get__(agent)
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
            await _drain_turn(agent)
        finally:
            await agent.stop()


class TestWaitBound:
    async def test_pass_exhaustion_raises_turn_finishing(self, tmp_path, monkeypatch):
        """Clear passes that never converge raise instead of mutating live."""
        import kohakuterrarium.core.agent.history.clear_way as clear_way_mod

        monkeypatch.setattr(clear_way_mod, "_MAX_CLEAR_PASSES", 2)
        monkeypatch.setattr(clear_way_mod, "_QUIESCENT_TIMEOUT_S", 1.0)
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._turn_in_flight = lambda: True
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await asyncio.wait_for(
                    agent._clear_the_way(target_turn_index=1),
                    timeout=10,
                )
            assert excinfo.value.code == "turn_finishing"
            assert agent._consumer_hold is None
        finally:
            agent._turn_in_flight = type(agent)._turn_in_flight.__get__(agent)
            await agent.stop()

    async def test_cancellation_mid_clear_releases_hold_and_floor(self, tmp_path):
        """Cancelling the clear mid-wait (e.g. client disconnect cancels the
        server task) must release the consumer hold and discard floor —
        the agent stays usable for the next mutation."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            started = asyncio.Event()
            real_manager = agent.compact_manager

            class _SpliceManager:
                _splicing = True

                @property
                def is_compacting(self):
                    return not started.is_set() or not parked_done.is_set()

                async def wait_for_current(self):
                    started.set()
                    await parked_done.wait()

            parked_done = asyncio.Event()
            agent.compact_manager = _SpliceManager()
            task = asyncio.ensure_future(agent._clear_the_way(target_turn_index=5))
            await asyncio.wait_for(started.wait(), timeout=5)
            assert agent._consumer_hold is not None
            assert agent._clear_discard_floor == 5
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(task), timeout=5)
            assert agent._consumer_hold is None
            assert agent._clear_discard_floor is None
            # The agent must still accept a later mutation attempt.
            agent.compact_manager = real_manager
            await agent._clear_the_way(target_turn_index=5)
            agent._release_consumer_hold()
        finally:
            await agent.stop()


class TestPostTurnCompaction:
    async def test_compaction_started_at_interrupted_turn_end_is_waited_out(
        self, tmp_path
    ):
        """Auto-compact fired by the interrupted turn's end gets settled (g).

        The pass loop must re-check compaction after the quiescent wait:
        a round that STARTS after the flow's compaction settle call must
        be cancelled (pre-splice) — not dead-end the mutation in
        ``require_no_active_compact``."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    ScriptEntry(
                        response="inflight", delay_per_chunk=30.0, chunk_size=4
                    ),
                    "after",
                ]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            real_manager = agent.compact_manager

            class _FakeManager:
                def __init__(self):
                    self.rounds = 0
                    self.settled = 0
                    self.cancelled = 0
                    self.waited = 0

                @property
                def _splicing(self):
                    return False

                @property
                def is_compacting(self):
                    return self.rounds > self.settled

                async def cancel_compaction(self):
                    self.cancelled += 1
                    self.settled = self.rounds
                    return "cancelled"

                async def wait_for_current(self):
                    self.waited += 1
                    self.settled = self.rounds

            fake = _FakeManager()
            agent.compact_manager = fake
            settle_calls = 0
            sweep_calls = []
            orig_settle = agent._settle_compaction
            orig_sweep = agent._sweep_discarded_notifications

            def record_sweep(*args, **kwargs):
                # Record that the sweep runs INSIDE the flow, after every
                # settle call has completed (i.e. after the quiescent wait).
                sweep_calls.append(settle_calls)
                return orig_sweep(*args, **kwargs)

            agent._sweep_discarded_notifications = record_sweep

            async def settle_starts_round_sometimes():
                nonlocal settle_calls
                settle_calls += 1
                if settle_calls == 1:
                    # The first settle finds nothing; the interrupted
                    # turn's end fires the auto-compact right after it.
                    await orig_settle()
                    fake.rounds += 1
                    return
                await orig_settle()

            agent._settle_compaction = settle_starts_round_sometimes
            # _settle_active_turn interrupts the turn; patch the real
            # interrupt side so the turn actually stops.
            await asyncio.wait_for(
                agent._clear_the_way(target_turn_index=1),
                timeout=10,
            )
            assert settle_calls >= 2, "compaction re-check never ran"
            assert fake.settled == fake.rounds, "round left unsettled"
            # The sweep ran inside the flow, after the final settle pass.
            assert sweep_calls and sweep_calls[0] >= settle_calls
            agent.compact_manager = real_manager
            agent._settle_compaction = type(agent)._settle_compaction.__get__(agent)
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
            await _drain_turn(agent)
        finally:
            await agent.stop()


class _FakeCompactManager:
    """Deterministic stand-in for the compact manager's cancel surface."""

    def __init__(self, splicing: bool = False):
        self._splicing = splicing
        self._active = True
        self.cancelled = 0
        self.waited = 0
        self.cancel_delay = 0.0
        self.wait_delay = 0.0

    @property
    def is_compacting(self):
        return self._active

    async def cancel_compaction(self):
        if self._splicing:
            raise HistoryMutationConflictError(
                "Compaction is finishing its splice and cannot be cancelled",
                code="compaction_finishing",
            )
        if self.cancel_delay:
            await asyncio.sleep(self.cancel_delay)
        self.cancelled += 1
        self._active = False
        return "cancelled"

    async def wait_for_current(self):
        if self.wait_delay:
            await asyncio.sleep(self.wait_delay)
        self.waited += 1
        self._active = False


class TestCompactionCancelDuringClear:
    async def test_pre_splice_compaction_cancelled_edit_proceeds(self, tmp_path):
        """A running (pre-splice) round is cancelled, not waited out (1).

        The summarizer would take 10+ minutes; the flow must complete well
        under it because cancelling is immediate."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [ScriptEntry(response="inflight", delay_per_chunk=30.0), "after"]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            fake = _FakeCompactManager()
            real_manager = agent.compact_manager
            agent.compact_manager = fake
            started = time.monotonic()
            await asyncio.wait_for(
                agent._clear_the_way(target_turn_index=1),
                timeout=10,
            )
            elapsed = time.monotonic() - started
            assert fake.cancelled == 1
            assert fake.waited == 0, "pre-splice round must be cancelled, not waited"
            assert elapsed < 5.0, "cancelling must not wait out the summarizer"
            agent.compact_manager = real_manager
            agent._release_consumer_hold()
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
        finally:
            await agent.stop()

    async def test_splicing_compaction_waited_bounded_then_proceeds(self, tmp_path):
        """An in-splice round (atomic, sub-second) is waited, bounded (1)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [ScriptEntry(response="inflight", delay_per_chunk=30.0), "after"]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            fake = _FakeCompactManager(splicing=True)
            fake.wait_delay = 0.05
            real_manager = agent.compact_manager
            agent.compact_manager = fake
            await asyncio.wait_for(
                agent._clear_the_way(target_turn_index=1),
                timeout=10,
            )
            assert fake.waited == 1
            assert fake.cancelled == 0
            agent.compact_manager = real_manager
            agent._release_consumer_hold()
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
        finally:
            await agent.stop()

    async def test_regen_during_pre_splice_compaction_cancels(self, tmp_path):
        """Regenerate with on_busy="clear" follows the same cancel rule (1)."""
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [ScriptEntry(response="inflight", delay_per_chunk=30.0), "after"]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            fake = _FakeCompactManager()
            real_manager = agent.compact_manager
            agent.compact_manager = fake
            await asyncio.wait_for(
                agent._clear_the_way(target_turn_index=1),
                timeout=10,
            )
            assert fake.cancelled == 1
            agent.compact_manager = real_manager
            agent._release_consumer_hold()
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
        finally:
            await agent.stop()

    async def test_splice_timeout_raises_compaction_running(
        self, tmp_path, monkeypatch
    ):
        """A splice that never ends refuses with compaction_running (1)."""
        import kohakuterrarium.core.agent.history.clear_way as clear_way_mod

        monkeypatch.setattr(clear_way_mod, "_COMPACT_SPLICE_TIMEOUT_S", 0.2)
        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [ScriptEntry(response="inflight", delay_per_chunk=30.0), "after"]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            fake = _FakeCompactManager(splicing=True)
            fake.wait_delay = 30.0
            real_manager = agent.compact_manager
            agent.compact_manager = fake
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await asyncio.wait_for(
                    agent._clear_the_way(target_turn_index=1),
                    timeout=10,
                )
            assert excinfo.value.code == "compaction_running"
            agent.compact_manager = real_manager
            agent._release_consumer_hold()
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
        finally:
            await agent.stop()

    async def test_reject_path_still_refuses_compaction_running(self, tmp_path):
        """The default reject path is unchanged (1)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        real_manager = None
        try:
            real_manager = agent.compact_manager
            agent.compact_manager = SimpleNamespace(is_compacting=True)
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent.regenerate_last_response(on_busy="reject")
            assert excinfo.value.code == "compaction_running"
        finally:
            if real_manager is not None:
                agent.compact_manager = real_manager
            await agent.stop()


class TestCancelledCompactionDoesNotBlockNextAuto:
    async def test_cancelled_round_does_not_start_cooldown(self, tmp_path):
        """Cancelling a round must not delay the next auto-compaction (2).

        _last_compact_time is only set by completed rounds; a cancelled one
        leaves it untouched, so should_compact stays purely on the cooldown
        that existed before the round started."""
        from kohakuterrarium.core.compact.manager import CompactManager

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            real_manager = agent.compact_manager
            assert isinstance(real_manager, CompactManager)
            real_manager._last_compact_time = time.time() - 10_000.0
            before = real_manager.should_compact(prompt_tokens=10**9)
            assert before, "fixture must be over threshold and off cooldown"

            real_manager._last_compact_time = time.time() - 10_000.0
            real_manager._compact_task = asyncio.ensure_future(_async_noop())
            await real_manager.cancel()
            assert (
                real_manager._last_compact_time < time.time() - 9_000.0
            ), "cancel must not refresh the last-compact timestamp"
            after = real_manager.should_compact(prompt_tokens=10**9)
            assert after, "next auto-compaction still allowed after a cancel"
        finally:
            await agent.stop()


class TestQueuedNotificationSweep:
    async def test_queued_notification_of_finished_discarded_job_dropped(
        self, tmp_path
    ):
        """A completion notification QUEUED for an already-finished discarded
        job (spawn-turn entry already popped) is dropped by the spawn stamp."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            # The job finished: _job_spawn_turn no longer holds its entry.
            agent._job_spawn_turn = {}
            # Its completion notification is still queued, stamped with the
            # spawn turn by _on_bg_complete before the pop.
            notify = create_tool_complete_event("tool_7", "done")
            notify.context = dict(notify.context or {})
            notify.context["spawned_in_turn"] = 3
            agent._event_inbox.put(_make_env(notify))
            agent._event_inbox.wake()
            await asyncio.sleep(0)
            agent._sweep_discarded_notifications(target_turn_index=3)
            remaining = agent._event_inbox.drain_all()
            assert remaining == []
        finally:
            await agent.stop()

    async def test_sweep_keeps_notifications_of_retained_jobs(self, tmp_path):
        """Notifications for jobs spawned before the discard window survive."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            notify = create_tool_complete_event("tool_7", "done")
            notify.context = dict(notify.context or {})
            notify.context["spawned_in_turn"] = 1
            agent._event_inbox.put(_make_env(notify))
            agent._event_inbox.wake()
            await asyncio.sleep(0)
            agent._sweep_discarded_notifications(target_turn_index=3)
            remaining = agent._event_inbox.drain_all()
            assert [env.event.job_id for env in remaining] == ["tool_7"]
        finally:
            await agent.stop()

    async def test_requeued_batch_notification_dropped_after_quiescent(self, tmp_path):
        """A notification sitting in a requeued batch envelope is dropped by
        the final sweep (after consumer quiescent, before staging)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            notify = create_tool_complete_event("tool_8", "done")
            notify.context = dict(notify.context or {})
            notify.context["spawned_in_turn"] = 2
            agent._event_inbox.put(_make_env(notify))
            # A plain user input queued behind it.
            agent._event_inbox.put(_make_env(create_user_input_event("later")))
            agent._event_inbox.wake()
            await asyncio.sleep(0)
            agent._sweep_discarded_notifications(target_turn_index=2)
            remaining = agent._event_inbox.drain_all()
            assert [env.event.content for env in remaining] == ["later"]
        finally:
            await agent.stop()


class TestStageRerunGuards:
    async def test_stage_rerun_envelope_after_stop_raises_not_running(self, tmp_path):
        """Staging into a stopped agent raises instead of hanging (3)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        agent._running = False
        with pytest.raises(HistoryMutationConflictError) as excinfo:
            agent._stage_rerun_envelope()
        assert excinfo.value.code == "not_running"

    async def test_stage_rerun_envelope_while_paused_raises_paused(self, tmp_path):
        """Staging into a paused agent raises paused instead of parking (3)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        agent._paused = True
        with pytest.raises(HistoryMutationConflictError) as excinfo:
            agent._stage_rerun_envelope()
        assert excinfo.value.code == "paused"


class TestRejectParity:
    async def test_input_queued_message_and_order_unchanged(self, tmp_path):
        """Reject path keeps the contract message and check order (4).

        compaction (require_no_active_compact) is checked FIRST — a
        compacting agent rejects with compaction_running even while a
        queued input also waits."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("u1"))
            agent._consumer_hold = asyncio.Event()
            agent._event_inbox.put(_make_env(create_user_input_event("queued")))
            agent._event_inbox.wake()
            await asyncio.sleep(0)

            class _FakeManager:
                @property
                def is_compacting(self):
                    return True

            agent.compact_manager = _FakeManager()
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent._regenerate_tail_response(request_id=None)
            assert excinfo.value.code == "compaction_running"
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent._regenerate_tail_response(request_id=None)
            assert excinfo.value.code == "compaction_running"
            agent.compact_manager = None
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent._regenerate_tail_response(request_id=None)
            assert excinfo.value.code == "input_queued"
            assert (
                str(excinfo.value)
                == "Cannot mutate conversation history while a turn is active"
            )
        finally:
            agent._consumer_hold = None
            await agent.stop()


class TestDiscardFloor:
    async def test_floor_outlives_clear_the_way_until_release(self, tmp_path):
        """The floor spans the whole hold: set by _clear_the_way, dropped
        only by _release_consumer_hold (F1: cleared-in-finally reopened the
        mutation-window leak)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent.executor.get_running_jobs = lambda: []
            await agent._clear_the_way(target_turn_index=5)
            # Clear succeeded and returned; the hold (and floor) must still
            # span the caller's mutation window.
            assert agent._clear_discard_floor == 5
            assert agent._consumer_hold is not None
            agent._release_consumer_hold()
            assert agent._clear_discard_floor is None
            assert agent._consumer_hold is None
        finally:
            agent._release_consumer_hold()
            await agent.stop()

    async def test_bg_complete_after_sweep_is_dropped_by_floor(self, tmp_path):
        """A discarded job completing after the sweep (during the mutation
        await) is dropped at enqueue time by the discard floor (1)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._clear_discard_floor = 3
            # Job spawned in a discarded turn (3 >= 3) finishing late.
            event = create_tool_complete_event("tool_late", "done")
            event.context = dict(event.context or {})
            event.context["spawned_in_turn"] = 3
            agent._job_spawn_turn = {"tool_late": 3}
            agent._on_bg_complete(event)
            assert agent._event_inbox.drain_all() == []
            assert "tool_late" not in agent._job_spawn_turn
            agent._clear_discard_floor = None
            # A retained job's late completion still delivers.
            event2 = create_tool_complete_event("tool_keep", "done")
            event2.context = dict(event2.context or {})
            event2.context["spawned_in_turn"] = 1
            agent._job_spawn_turn = {"tool_keep": 1}
            agent._on_bg_complete(event2)
            queued = agent._event_inbox.drain_all()
            assert [env.event.job_id for env in queued] == ["tool_keep"]
        finally:
            agent._clear_discard_floor = None
            await agent.stop()

    async def test_floor_cleared_in_finally_after_clear_flow(self, tmp_path):
        """The floor is reset when the flow ends, success or failure (1)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            # Failing path: ask gate refuses while the floor is up.
            from kohakuterrarium.core.jobs.job import JobStatus, JobType

            agent._job_spawn_turn = {"tool_9": 9}
            status = JobStatus(job_id="tool_9", job_type=JobType.TOOL, type_name="bash")
            agent.executor.get_running_jobs = lambda: [status]
            with pytest.raises(HistoryMutationConflictError):
                await agent._clear_the_way(target_turn_index=5)
            assert agent._clear_discard_floor is None
        finally:
            await agent.stop()

    async def test_sweep_reruns_inside_stage_rerun_envelope(self, tmp_path):
        """_stage_rerun_envelope re-sweeps right before put_front (1b)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            # A late notification lands between the flow's sweep and staging.
            agent._clear_discard_floor = 3
            staged_sweeps = []
            orig_sweep = agent._sweep_discarded_notifications

            def spy_sweep(target_turn_index=None, **kw):
                staged_sweeps.append(target_turn_index)
                return orig_sweep(target_turn_index)

            agent._sweep_discarded_notifications = spy_sweep
            notify = create_tool_complete_event("tool_late", "done")
            notify.context = dict(notify.context or {})
            notify.context["spawned_in_turn"] = 4
            agent._event_inbox.put(_make_env(notify))
            agent._event_inbox.wake()
            await asyncio.sleep(0)
            agent._stage_rerun_envelope()
            # The staged envelope is the ONLY thing left in the inbox: the
            # late notification was dropped by the pre-put_front re-sweep.
            remaining = agent._event_inbox.drain_all()
            types = [env.event.type for env in remaining]
            assert types == ["user_input"]
            assert remaining[0].event.context.get("rerun")
            assert staged_sweeps and staged_sweeps[0] == 3
        finally:
            agent._clear_discard_floor = None
            await agent.stop()

    async def test_discarded_job_cancel_still_silenced(self, tmp_path):
        """Discarded-turn jobs keep being silenced (the contrast case)."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._job_spawn_turn = {"tool_2": 7}
            status = JobStatus(job_id="tool_2", job_type=JobType.TOOL, type_name="bash")
            agent.executor.get_running_jobs = lambda: [status]
            agent._cancel_job = lambda job_id, name: None

            async def settle_now(job_ids, **kw):
                return None

            agent._await_jobs_settled = settle_now
            await agent._settle_jobs(target_turn_index=5)
            assert "tool_2" in agent._cleared_job_ids
        finally:
            await agent.stop()


class TestRunningJobIdsLive:
    async def test_done_unpromoted_handle_not_counted(self, tmp_path):
        """A handle whose task is done but not yet cleared is not running (3)."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            status = JobStatus(job_id="tool_5", job_type=JobType.TOOL, type_name="bash")
            agent.executor.get_running_jobs = lambda: [status]

            class _Handle:
                def __init__(self, done, promoted):
                    self._done = done
                    self.promoted = promoted

                @property
                def done(self):
                    return self._done

            agent._active_handles = {
                "tool_5": _Handle(done=True, promoted=False),
                "tool_6": _Handle(done=False, promoted=False),
                "tool_7": _Handle(done=True, promoted=True),
            }
            ids = agent._running_job_ids()
            # tool_5 appears via status anyway; tool_6 is live; tool_7 is
            # promoted (result arrives in a later turn). tool_5's handle is
            # done-unpromoted: counted ONLY because the status still lists
            # it, never twice, and never as a bare done handle.
            assert ids == {"tool_5", "tool_6", "tool_7"}
            # Drop the status: a done-unpromoted handle alone is invisible.
            agent.executor.get_running_jobs = lambda: []
            assert agent._running_job_ids() == {"tool_6", "tool_7"}
        finally:
            await agent.stop()


class TestPauseDuringClear:
    async def test_paused_quiescent_wait_raises_paused(self, tmp_path, monkeypatch):
        """Pause during the clear surfaces paused, not turn_finishing (4)."""
        import kohakuterrarium.core.agent.history.clear_way as clear_way_mod

        monkeypatch.setattr(clear_way_mod, "_QUIESCENT_TIMEOUT_S", 0.2)
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            hold = agent._acquire_consumer_hold()
            agent._paused = True
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await asyncio.wait_for(agent._await_consumer_quiescent(hold), timeout=5)
            assert excinfo.value.code == "paused"
            assert agent._consumer_hold is None
        finally:
            agent._paused = False
            agent._consumer_hold = None
            await agent.stop()


class TestBusyOptionValidation:
    async def test_invalid_on_busy_rejected_as_invalid_request(self, tmp_path):
        """on_busy outside {reject, clear} raises InvalidRequestError (5)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            with pytest.raises(InvalidRequestError):
                await agent.regenerate_last_response(on_busy="stop")
            with pytest.raises(InvalidRequestError):
                await agent.edit_and_rerun(1, "x", on_busy="interrupt")
        finally:
            await agent.stop()


class TestSpawnTurnNoLeak:
    async def test_spawn_turn_not_recorded_for_completed_job(self, tmp_path):
        """A job finishing inside _start_tool_async leaves no spawn entry (6)."""
        from kohakuterrarium.parsing import ToolCallEvent

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            # Job completes synchronously inside submit (task done at return).
            async def fast_job(job_id, task, is_direct):
                return "tool_fast", task, True

            agent._start_tool_async = fast_job
            # A done task standing in for the fast job.
            done_task = asyncio.get_running_loop().create_future()
            done_task.set_result(None)
            fast_job_result = ("tool_fast", done_task, True)

            async def fast_start(call):
                return fast_job_result

            agent._start_tool_async = fast_start
            agent._turn_index = 2
            agent._job_spawn_turn = {}
            event = ToolCallEvent(name="echo", args={"text": "hi"})
            job_id, task, is_direct = await agent._start_tool_async(event)
            assert task.done()
            agent._job_spawn_turn[job_id] = agent._turn_index
            # The fix: recording checks whether the job is still tracked.
            agent._record_job_spawn_turn(job_id, task)
            assert agent._job_spawn_turn == {}
        finally:
            await agent.stop()

    async def test_spawn_turn_recorded_for_live_job(self, tmp_path):
        """A live job keeps its spawn entry (the contrast case)."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            pending = asyncio.get_running_loop().create_future()
            agent._turn_index = 2
            agent._job_spawn_turn = {}
            agent._record_job_spawn_turn("tool_live", pending)
            assert agent._job_spawn_turn == {"tool_live": 2}
        finally:
            await agent.stop()


class TestPR3RetainedJobsRunOn:
    """PR3 contract: retained-turn jobs keep running through an edit."""

    async def test_clear_the_way_ignores_retained_jobs(self, tmp_path):
        """A job spawned before the discard window is neither cancelled nor
        waited: the clear completes immediately and the job survives."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [ScriptEntry(response="inflight", delay_per_chunk=30.0), "after"]
            ),
        )
        await agent.start()
        try:
            task = await _start_turn_in_background(agent, "u1")
            agent._job_spawn_turn = {"tool_old": 1}
            status = JobStatus(
                job_id="tool_old", job_type=JobType.TOOL, type_name="bash"
            )
            agent.executor.get_running_jobs = lambda: [status]
            cancelled = []
            agent._cancel_job = lambda job_id, name: cancelled.append((job_id, name))

            async def slow_settle(job_ids, **kwargs):
                raise AssertionError("retained jobs must not be waited out")

            agent._await_jobs_settled = slow_settle
            started = time.monotonic()
            await asyncio.wait_for(
                agent._clear_the_way(target_turn_index=5), timeout=10
            )
            assert time.monotonic() - started < 5.0
            assert cancelled == []
            assert agent._job_spawn_turn.get("tool_old") == 1
            agent.executor.get_running_jobs = lambda: []
            agent.interrupt()
            await asyncio.wait_for(asyncio.shield(task), timeout=30)
        finally:
            await agent.stop()

    async def test_settle_jobs_cancels_only_discarded(self, tmp_path):
        """_settle_jobs cancels discarded-turn jobs and leaves retained ones."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._job_spawn_turn = {"tool_new": 7, "tool_old": 1}
            status_new = JobStatus(
                job_id="tool_new", job_type=JobType.TOOL, type_name="bash"
            )
            status_old = JobStatus(
                job_id="tool_old", job_type=JobType.TOOL, type_name="cat"
            )
            agent.executor.get_running_jobs = lambda: [status_new, status_old]
            cancelled = []
            agent._cancel_job = lambda job_id, name: cancelled.append((job_id, name))

            async def settle_now(job_ids, **kw):
                return None

            agent._await_jobs_settled = settle_now
            await agent._settle_jobs(target_turn_index=5)
            assert cancelled == [("tool_new", "bash")]
            assert "tool_new" in agent._cleared_job_ids
            assert "tool_old" not in agent._cleared_job_ids
        finally:
            await agent.stop()

    async def test_clear_flow_never_raises_jobs_running(self, tmp_path):
        """The clear path proceeds while a retained job runs; the reject
        path still refuses with jobs_running."""
        from kohakuterrarium.core.jobs.job import JobStatus, JobType

        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            agent._job_spawn_turn = {"tool_old": 1}
            status = JobStatus(
                job_id="tool_old", job_type=JobType.TOOL, type_name="bash"
            )
            agent.executor.get_running_jobs = lambda: [status]
            agent._cancel_job = lambda job_id, name: None

            async def settle_now(job_ids, **kw):
                return None

            agent._await_jobs_settled = settle_now
            await agent._clear_the_way(target_turn_index=5)
            agent._release_consumer_hold()

            # Reject path unchanged: still refuses.
            agent.executor.get_running_jobs = lambda: [status]
            with pytest.raises(HistoryMutationConflictError) as excinfo:
                await agent.regenerate_last_response(on_busy="reject")
            assert excinfo.value.code == "jobs_running"
        finally:
            await agent.stop()

    async def test_on_jobs_parameter_removed(self, tmp_path):
        """The agent API no longer accepts on_jobs (TypeError), and busy
        validation only checks on_busy."""
        agent = Agent(_cfg(tmp_path), llm=ScriptedLLM(["ok"]))
        await agent.start()
        try:
            with pytest.raises(TypeError):
                await agent.regenerate_last_response(on_jobs="wait")
            with pytest.raises(InvalidRequestError):
                await agent.regenerate_last_response(on_busy="nope")
        finally:
            await agent.stop()


class TestPR3ResumeAfterBackground:
    """End-to-end: background job completes after its turn; a session reload
    rebuilds exactly one tool message per call and shows the result once."""

    async def test_bg_dispatch_resume_single_tool_message(self, tmp_path):
        """Background-dispatched tool completes after the turn: the
        rebuilt provider message list has one tool message for the call and
        the late result appears once (no placeholder double)."""
        from kohakuterrarium.core.agent.history.message_history import (
            replay_with_settled_tools,
        )
        from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore(str(tmp_path / "session.kohakutr"))
        release = asyncio.Event()

        class SlowTool(BaseTool):
            @property
            def tool_name(self) -> str:
                return "slow_echo"

            @property
            def description(self) -> str:
                return "echoes late"

            def get_parameters_schema(self) -> dict:
                return {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                }

            async def execute(self, args: dict, context=None) -> ToolResult:
                await release.wait()
                return ToolResult(output="late result")

        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(["[/slow_echo]\n@@text=hi\n[slow_echo/]", "done"]),
        )
        await agent.start()
        try:
            agent.attach_session_store(store)
            agent.registry.register_tool(SlowTool())
            agent.executor.register_tool(SlowTool())

            # Drive a turn that dispatches the slow tool in the background.
            task = asyncio.ensure_future(
                agent._process_event(create_user_input_event("run it"))
            )
            for _ in range(400):
                await asyncio.sleep(0.01)
                if any(
                    m.role == "user" and m.get_text_content() == "run it"
                    for m in agent.controller.conversation.get_messages()
                ) and (
                    getattr(agent, "_turn_dispatched_bg", None)
                    or getattr(agent, "_active_handles", None)
                ):
                    break
            else:
                raise AssertionError("turn never dispatched the slow tool")
            handles = dict(getattr(agent, "_active_handles", {}) or {})
            dispatched = set(getattr(agent, "_turn_dispatched_bg", None) or ())
            assert handles or dispatched, "slow tool never dispatched"
            # The turn ends (background dispatch: slot already acked).
            agent.interrupt()
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=30)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass
            await _drain_turn(agent)

            # The background job completes AFTER the turn.
            release.set()
            if handles:
                await asyncio.wait_for(next(iter(handles.values())).wait(), timeout=30)
            for _ in range(50):
                await asyncio.sleep(0.01)
                if not getattr(agent, "_turn_dispatched_bg", None):
                    break
            await _drain_turn(agent)

            # Rebuild the conversation from the session journal (resume path).
            events = store.get_events(agent.config.name)
            assert events, "no events recorded"
            messages = replay_with_settled_tools(events, branch_view=None)
            tool_messages = [m for m in messages if m.get("role") == "tool"]
            late = [m for m in messages if "late result" in str(m.get("content"))]
            assert len(late) == 1, f"late result appears {len(late)} times"
            if tool_messages:
                ids = [m.get("tool_call_id") for m in tool_messages]
                assert len(ids) == len(set(ids)), f"duplicate tool ids: {ids}"
        finally:
            release.set()
            await agent.stop()

    async def test_edit_during_running_bg_job_lands_on_new_branch(self, tmp_path):
        """Edit while the background job runs: no refusal, the job keeps
        running, and its late result lands on the NEW branch (the old
        branch shows only the dispatch ack)."""
        from kohakuterrarium.core.agent.history.message_history import (
            replay_with_settled_tools,
        )
        from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore(str(tmp_path / "session2.kohakutr"))
        release = asyncio.Event()

        class SlowTool(BaseTool):
            @property
            def tool_name(self) -> str:
                return "slow_echo"

            @property
            def description(self) -> str:
                return "echoes late"

            def get_parameters_schema(self) -> dict:
                return {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                }

            async def execute(self, args: dict, context=None) -> ToolResult:
                await release.wait()
                return ToolResult(output="late result")

        agent = Agent(
            _cfg(tmp_path),
            llm=ScriptedLLM(
                [
                    "[/slow_echo]\n@@text=hi\n[slow_echo/]",
                    "edited reply",
                    "post",
                ]
            ),
        )
        await agent.start()
        try:
            agent.attach_session_store(store)
            agent.registry.register_tool(SlowTool())
            agent.executor.register_tool(SlowTool())

            # Turn 1: dispatch the slow background job.
            task = asyncio.ensure_future(
                agent._process_event(create_user_input_event("run it"))
            )
            for _ in range(400):
                await asyncio.sleep(0.01)
                if any(
                    m.role == "user" and m.get_text_content() == "run it"
                    for m in agent.controller.conversation.get_messages()
                ) and getattr(agent, "_turn_dispatched_bg", None):
                    break
            else:
                raise AssertionError("turn never dispatched the slow tool")
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=30)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass
            await _drain_turn(agent)

            # A second turn gives the edit a target whose discard window
            # RETAINS the job's spawning turn (spawn 1 < target 2).
            task2 = asyncio.ensure_future(
                agent._process_event(create_user_input_event("more"))
            )
            try:
                await asyncio.wait_for(asyncio.shield(task2), timeout=30)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass
            await _drain_turn(agent)

            # Edit the SECOND turn while the job from turn 1 still runs
            # (PR3: retained jobs are no obstacle — no dialog, no refusal).
            await agent.edit_and_rerun(
                1,
                "more (edited)",
                user_position=2,
                on_busy="clear",
            )
            await _drain_turn(agent)

            # The job completes onto the new branch.
            release.set()
            for _ in range(100):
                await asyncio.sleep(0.01)
                if not getattr(agent, "_turn_dispatched_bg", None):
                    break
            await _drain_turn(agent)

            events = list(store.get_events(agent.config.name))
            messages = replay_with_settled_tools(events, branch_view=None)
            late = [m for m in messages if "late result" in str(m.get("content"))]
            assert len(late) == 1, f"late result appears {len(late)} times"
            # The job was NEVER cancelled and its result is recorded once.
            cancel_events = [e for e in events if "cancel" in str(e.get("type"))]
            assert not cancel_events, "retained job was cancelled by the edit"
            job_results = [
                e
                for e in events
                if e.get("type") == "tool_result"
                and "slow_echo" in str(e.get("call_id") or "")
            ]
            assert (
                len(job_results) == 1
            ), f"job result recorded {len(job_results)} times"
            assert "late result" in str(job_results[0].get("output"))
        finally:
            release.set()
            await agent.stop()
