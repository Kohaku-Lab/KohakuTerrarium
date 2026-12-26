"""Input that arrives while a rerun is being prepared (issue #717).

Real agents with ``ScriptedLLM``. ``_WriteGate`` holds the mutation at its store
write, after the branch is durable and before the rerun is queued, so competing
input always lands inside that window whatever the scheduler does.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_user_input_event,
)
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.jobs.job import JobStatus, JobType
from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.session.history.raw import (
    UserMessageSelector,
    append_user_event_pair,
)
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import finish_within, wait_until

NAME = "probe"
WAIT = 20.0


class _WriteGate:
    """Hold the next user-message write at its store until released.

    A configured ``error`` raises before the write instead of performing it."""

    def __init__(self, store, error: Exception | None = None) -> None:
        self._write = store.run
        self._error = error
        self.reached = asyncio.Event()
        self.release = asyncio.Event()
        store.run = self._run

    async def _run(self, fn, *args, **kwargs):
        if fn is append_user_event_pair and not self.reached.is_set():
            if self._error is not None:
                self.reached.set()
                await self.release.wait()
                raise self._error
            result = await self._write(fn, *args, **kwargs)
            self.reached.set()
            await self.release.wait()
            return result
        return await self._write(fn, *args, **kwargs)


class _Probe:
    """One persisted creature plus readers for what its model and log saw."""

    def __init__(self, engine, creature, llm) -> None:
        self.engine = engine
        self.creature = creature
        self.agent = creature.agent
        self.llm = llm
        self.service = LocalTerrariumService(engine)

    def dialogue(self, call: int) -> list[tuple[str, str]]:
        """``(role, text)`` of one model request, without the system prompt."""
        return [
            (message["role"], message["content"])
            for message in self.llm.call_log[call]
            if message["role"] != "system"
        ]

    def asked(self) -> list[str]:
        """The user text each model call answered, in call order."""
        return [self.dialogue(i)[-1][1] for i in range(len(self.llm.call_log))]

    def recorded(self) -> list[tuple[int, int, str]]:
        """``(turn, branch, text)`` of every logged user message and reply."""
        return [
            (event["turn_index"], event["branch_id"], event["content"])
            for event in self.agent.session_store.get_events(NAME)
            if event["type"] in ("user_message", "text_chunk")
        ]

    def history(self) -> tuple:
        """Everything a refused mutation must leave untouched."""
        agent = self.agent
        return (
            agent.controller.conversation.to_messages(include_metadata=True),
            (agent._turn_index, agent._branch_id, list(agent._parent_branch_path)),
            [
                event
                for event in agent.session_store.get_events(NAME)
                if event["type"] in ("user_input", "user_message")
            ],
        )

    def selector(self, turn: int) -> UserMessageSelector:
        event = next(
            event
            for event in self.agent.session_store.get_events(NAME)
            if event["type"] == "user_message" and event["turn_index"] == turn
        )
        return UserMessageSelector(event["event_id"], turn, event["branch_id"])


@pytest.fixture
async def probe(tmp_path):
    llm = ScriptedLLM(list("ABCDEFGH"))
    async with Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    ) as engine:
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
        yield _Probe(engine, creature, llm)


# ── the two sides of the race ────────────────────────────────────


OPERATIONS = {
    "tail": lambda p, **kw: p.service.regenerate(NAME, **kw),
    "turn": lambda p, **kw: p.service.regenerate(NAME, turn_index=1, **kw),
    "target": lambda p, **kw: p.service.regenerate(NAME, target=p.selector(1), **kw),
    "edit": lambda p, **kw: p.service.edit_message(
        NAME, -1, "EDITED", turn_index=1, **kw
    ),
}
# The same calls on the agent itself, which nothing starts on demand.
AGENT_OPERATIONS = {
    "tail": lambda p: p.agent.regenerate_last_response(),
    "turn": lambda p: p.agent.regenerate_last_response(turn_index=1),
    "target": lambda p: p.agent.regenerate_last_response(target=p.selector(1)),
    "edit": lambda p: p.agent.edit_and_rerun(-1, "EDITED", turn_index=1),
}
# What the rerun must show the model, and where it must land.
RERUNS = {
    "tail": ([("user", "FIRST"), ("assistant", "A"), ("user", "SECOND")], (2, 2)),
    "turn": ([("user", "FIRST")], (1, 2)),
    "target": ([("user", "FIRST")], (1, 2)),
    "edit": ([("user", "EDITED")], (1, 2)),
}
# Where the next input lands; turn 2 already has a branch from SECOND.
NEXT_TURN = {"tail": (3, 1), "turn": (2, 2), "target": (2, 2), "edit": (2, 2)}


class _ManualTrigger(BaseTrigger):
    """Fire one event when told to."""

    def __init__(self) -> None:
        super().__init__()
        self.fire = asyncio.Event()

    async def wait_for_trigger(self):
        await self.fire.wait()
        self.fire.clear()
        return TriggerEvent(type=EventType.TIMER, content="TICK")


async def _send_input(probe):
    return asyncio.create_task(probe.agent.inject_input("NEW"))


async def _fire_trigger(probe):
    trigger = _ManualTrigger()
    await probe.agent.trigger_manager.add(trigger, trigger_id="tick")
    trigger.fire.set()
    return asyncio.create_task(_answered(probe, "TICK"))


async def _assign_drive(probe):
    actor = ActorRef("user", "alice")
    manager = probe.engine.drives.manager_for(probe.creature.graph_id)
    drive = await manager.create_drive(
        CreateDriveRequest(
            kind="generic",
            title="watch",
            scope_type="graph",
            scope_id=probe.creature.graph_id,
            owner=actor,
            owner_scope="graph",
            created_by=actor,
            assignee_creature_id=NAME,
        ),
        actor=actor,
        graph_id=probe.creature.graph_id,
        is_privileged=True,
    )

    async def settled():
        await _answered(probe, "watch")
        live = {"pending", "claimed", "admitted", "retry_wait"}

        async def wait_settled():
            while True:
                deliveries = await manager.list_deliveries(drive.drive_id)
                states = {item.state for item in deliveries}
                if states and not states & live:
                    return deliveries
                await asyncio.sleep(0.01)

        return await finish_within(wait_settled(), "drive deliveries to settle", WAIT)

    return asyncio.create_task(settled())


async def _answered(probe, marker):
    await wait_until(
        lambda: any(marker in text for text in probe.asked())
        and not probe.agent.is_processing,
        timeout=WAIT,
        what=f"a reply to {marker}",
    )


RIVALS = {
    "input": (_send_input, "NEW"),
    "trigger": (_fire_trigger, "TICK"),
    "drive": (_assign_drive, "watch"),
}


async def _let_consumer_act() -> None:
    """Give a consumer that may claim the rival every chance to do so."""
    for _ in range(20):
        await asyncio.sleep(0)


async def _admitted(probe, calls_before: int) -> None:
    """Wait until the rival is queued, or already claimed by the consumer."""
    agent = probe.agent
    await wait_until(
        lambda: len(agent._event_inbox)
        or agent.in_turn
        or probe.llm.call_count > calls_before,
        timeout=WAIT,
        what="the competing event",
    )
    await _let_consumer_act()


async def _race(probe, operate, compete, *, during=None):
    """Admit ``compete`` between ``operate``'s write and its rerun.

    Returns the operation's task and the rival's task, both already released."""
    calls_before = probe.llm.call_count
    gate = _WriteGate(probe.agent.session_store)
    call = asyncio.create_task(operate(probe))
    await asyncio.wait_for(gate.reached.wait(), WAIT)
    rival = await compete(probe)
    await _admitted(probe, calls_before)
    if during is not None:
        await during(probe, call)
    gate.release.set()
    return call, rival


async def _done(task):
    return await asyncio.wait_for(asyncio.shield(task), WAIT)


# ── ordering and coordinates ─────────────────────────────────────


class TestRerunRunsFirst:
    @pytest.mark.parametrize("rival", sorted(RIVALS))
    @pytest.mark.parametrize("operation", sorted(OPERATIONS))
    async def test_rival_waits_for_the_rerun_and_then_runs_once(
        self, probe, operation, rival
    ):
        compete, marker = RIVALS[rival]
        seen, (turn, branch) = RERUNS[operation]
        call, other = await _race(probe, OPERATIONS[operation], compete)
        result = await _done(call)
        settled = await _done(other)

        assert probe.llm.call_count == 4
        assert probe.dialogue(2) == seen
        rival_request = probe.dialogue(3)
        assert rival_request[:-1] == [*seen, ("assistant", "C")]
        assert marker in rival_request[-1][1]
        assert (result["status"], result["turn_index"], result["branch_id"]) == (
            "completed",
            turn,
            branch,
        )
        assert result["parent_branch_path"] == ([[1, 1]] if turn == 2 else [])
        rows = [row for row in probe.recorded() if row[:2] == (turn, branch)]
        assert [text for *_, text in rows][:2] == [seen[-1][1], "C"]
        if rival == "input":
            assert settled is True
            at = NEXT_TURN[operation]
            assert probe.recorded()[-2:] == [(*at, "NEW"), (*at, "D")]
        if rival == "drive":
            states = [item.state for item in settled]
            assert states.count("acknowledged") == 1
            assert set(states) <= {"acknowledged", "superseded"}
            assert {(item.attempt, item.last_error) for item in settled} == {(0, None)}

    async def test_burst_keeps_its_order_behind_the_rerun(self, probe):
        async def burst(p):
            tasks = []
            for text in ("N1", "N2", "N3"):
                tasks.append(asyncio.create_task(p.creature.run(text, timeout=WAIT)))
                await asyncio.sleep(0)
            return asyncio.gather(*tasks)

        call, rivals = await _race(probe, OPERATIONS["tail"], burst)
        result = await _done(call)
        replies = await _done(rivals)
        assert probe.asked() == ["FIRST", "SECOND", "SECOND", "N1", "N2", "N3"]
        assert [reply.text for reply in replies] == ["D", "E", "F"]
        assert (result["turn_index"], result["branch_id"]) == (2, 2)

    @pytest.mark.parametrize(
        "coalesce_hops",
        [None, 0],
        ids=["coalesce-window", "no-coalesce-window"],
    )
    @pytest.mark.parametrize("after_check", [1, 2], ids=["first", "last"])
    async def test_input_arriving_right_after_the_idle_check(
        self, probe, monkeypatch, coalesce_hops, after_check
    ):
        """The consumer cannot claim input between the check and its hold, with or without the coalesce window."""
        agent = probe.agent
        check = agent._ensure_rerun_available
        if coalesce_hops is not None:
            monkeypatch.setattr(
                "kohakuterrarium.core.agent.turn.intake._COALESCE_HOPS",
                coalesce_hops,
            )

        checks = []

        def check_then_receive(**kwargs):
            check(**kwargs)
            checks.append(kwargs)
            if len(checks) == after_check:
                agent._event_inbox.put(EventEnvelope(create_user_input_event("NEW")))

        monkeypatch.setattr(agent, "_ensure_rerun_available", check_then_receive)
        result = await _done(asyncio.create_task(OPERATIONS["tail"](probe)))
        await _answered(probe, "NEW")
        assert len(checks) == 2
        assert probe.asked()[2:] == ["SECOND", "NEW"]
        assert (result["turn_index"], result["branch_id"]) == (2, 2)

    async def test_second_rerun_is_refused_and_answers_nothing(self, probe):
        async def rerun_again(p):
            return asyncio.create_task(OPERATIONS["turn"](p))

        gate = _WriteGate(probe.agent.session_store)
        first = asyncio.create_task(OPERATIONS["tail"](probe))
        await asyncio.wait_for(gate.reached.wait(), WAIT)
        second = await rerun_again(probe)
        await _let_consumer_act()
        gate.release.set()
        result = await _done(first)
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(second)
        assert refused.value.code in ("input_queued", "turn_active")
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        assert probe.asked()[2:] == ["SECOND"]


class TestRerunCoordinates:
    @pytest.mark.parametrize("operation", sorted(OPERATIONS))
    @pytest.mark.parametrize("on_busy", ["reject", "clear"])
    async def test_result_names_the_rerun_not_the_turn_after_it(
        self, probe, monkeypatch, operation, on_busy
    ):
        """The next input claims a new turn before the caller reads the result."""
        _, (turn, branch) = RERUNS[operation]
        agent, answered = probe.agent, probe.agent._await_staged_rerun

        def place():
            return agent._turn_index, agent._branch_id

        async def wakes_late(future):
            await answered(future)
            await wait_until(lambda: place() == NEXT_TURN[operation], timeout=WAIT)

        monkeypatch.setattr(agent, "_await_staged_rerun", wakes_late)
        call, rival = await _race(
            probe,
            lambda p: OPERATIONS[operation](p, on_busy=on_busy, request_id="r1"),
            _send_input,
        )
        result = await _done(call)
        await _done(rival)
        assert place() == NEXT_TURN[operation]
        assert (result["turn_index"], result["branch_id"]) == (turn, branch)
        assert result["parent_branch_path"] == ([[1, 1]] if turn == 2 else [])
        assert result["request_id"] == "r1"

    async def test_call_that_reruns_nothing_reports_the_live_branch(self, probe):
        """Coordinates of an earlier rerun never answer for a later request."""
        call, rival = await _race(
            probe, lambda p: OPERATIONS["tail"](p, request_id="r1"), _send_input
        )
        await _done(call)
        await _done(rival)
        result = await probe.service.regenerate(NAME, turn_index=99, request_id="r1")
        assert (result["turn_index"], result["branch_id"]) == (3, 1)
        assert probe.llm.call_count == 4


# ── releasing the consumer ───────────────────────────────────────


class TestConsumerIsReleased:
    @pytest.mark.parametrize("operation", ["tail", "edit"])
    async def test_failed_write_leaves_persisted_history_and_releases_consumer(
        self, probe, operation
    ):
        """A write that raises before storage changes nothing durable."""
        agent = probe.agent
        calls_before = probe.llm.call_count
        durable_before = agent.session_store.get_events(NAME)
        gate = _WriteGate(agent.session_store, OSError("disk full"))
        call = asyncio.create_task(OPERATIONS[operation](probe, request_id="failed"))
        await asyncio.wait_for(gate.reached.wait(), WAIT)
        gate.release.set()
        with pytest.raises(OSError, match="disk full"):
            await _done(call)
        assert agent._branch_request_id is None
        assert agent.session_store.get_events(NAME) == durable_before
        assert probe.llm.call_count == calls_before
        assert await asyncio.wait_for(agent.inject_input("NEW"), WAIT) is True
        assert probe.asked()[2:] == ["NEW"]
        assert (await probe.creature.run("AFTER", timeout=WAIT)).ok

    @pytest.mark.parametrize("operation", ["tail", "edit"])
    async def test_cancelled_caller(self, probe, operation):
        async def cancel(_probe, call):
            call.cancel()

        call, rival = await _race(
            probe,
            lambda p: OPERATIONS[operation](p, request_id="cancelled"),
            _send_input,
            during=cancel,
        )
        with pytest.raises(asyncio.CancelledError):
            await _done(call)
        assert probe.agent._branch_request_id is None
        assert await _done(rival) is True
        assert probe.asked()[2:] == ["NEW"]
        assert (await probe.creature.run("AFTER", timeout=WAIT)).ok

    @pytest.mark.parametrize("operation", ["tail", "edit"])
    async def test_paused_before_the_rerun_is_queued(self, probe, operation):
        async def pause(p, _call):
            p.agent.pause()

        call, rival = await _race(
            probe,
            lambda p: OPERATIONS[operation](p, request_id="paused"),
            _send_input,
            during=pause,
        )
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(call)
        assert refused.value.code == "paused"
        assert probe.agent._branch_request_id is None
        await _let_consumer_act()
        assert not rival.done() and probe.llm.call_count == 2
        probe.agent.resume()
        assert await _done(rival) is True
        assert probe.asked()[2:] == ["NEW"]

    @pytest.mark.parametrize("operation", ["tail", "edit"])
    async def test_stopped_before_the_rerun_is_queued(self, probe, operation):
        async def stop(p, _call):
            await asyncio.wait_for(p.agent.stop(), WAIT)

        call, rival = await _race(
            probe,
            lambda p: OPERATIONS[operation](p, request_id="stopped"),
            _send_input,
            during=stop,
        )
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(call)
        assert refused.value.code == "not_running"
        assert probe.agent._branch_request_id is None
        assert await _done(rival) is False
        assert probe.llm.call_count == 2
        await probe.agent.start()
        assert (await probe.creature.run("AFTER", timeout=WAIT)).ok

    async def test_refused_request_keeps_the_staged_request_id(self, probe):
        """A second request refused while a rerun waits leaves its id alone."""
        agent = probe.agent
        boundary = asyncio.Event()

        async def hold_consumer(p, _call):
            p.agent.workspace.move_boundary = boundary.wait

        call, rival = await _race(
            probe,
            lambda p: OPERATIONS["tail"](p, request_id="first"),
            _send_input,
            during=hold_consumer,
        )
        await wait_until(
            lambda: not agent._get_message_mutation_lock().locked(),
            timeout=WAIT,
        )
        await _let_consumer_act()
        assert agent._branch_request_id == "first"
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(
                asyncio.create_task(OPERATIONS["edit"](probe, request_id="second"))
            )
        assert refused.value.code in ("input_queued", "turn_active")
        assert agent._branch_request_id == "first"
        agent.workspace.move_boundary = None
        boundary.set()
        result = await _done(call)
        assert await _done(rival) is True
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        assert agent._branch_request_id is None
        assert probe.asked()[2:] == ["SECOND", "NEW"]

    async def test_late_refusal_after_rerun_finishes_leaves_no_request_id(
        self, probe, monkeypatch
    ):
        """A failing request does not restore the id of a rerun that finished."""
        agent = probe.agent
        boundary = asyncio.Event()

        async def hold_consumer(p, _call):
            p.agent.workspace.move_boundary = boundary.wait

        call, rival = await _race(
            probe,
            lambda p: OPERATIONS["tail"](p, request_id="first"),
            _send_input,
            during=hold_consumer,
        )
        await wait_until(
            lambda: not agent._get_message_mutation_lock().locked(),
            timeout=WAIT,
        )
        await _let_consumer_act()
        assert agent._branch_request_id == "first"

        entered, release = asyncio.Event(), asyncio.Event()
        finalize = agent._wait_for_history_finalization

        async def gate_finalization():
            entered.set()
            await release.wait()
            await finalize()

        monkeypatch.setattr(agent, "_wait_for_history_finalization", gate_finalization)
        second = asyncio.create_task(OPERATIONS["edit"](probe, request_id="second"))
        await asyncio.wait_for(entered.wait(), WAIT)
        agent.workspace.move_boundary = None
        boundary.set()
        result = await _done(call)
        assert await _done(rival) is True
        assert agent._branch_request_id is None
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        agent.pause()
        release.set()
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(second)
        assert refused.value.code == "paused"

        starts: list[object] = []
        emit = agent.output_router.emit

        async def record_start(event):
            if event.type == "processing_start":
                starts.append(event.payload.get("request_id"))
            await emit(event)

        monkeypatch.setattr(agent.output_router, "emit", record_start)
        agent.resume()
        assert await asyncio.wait_for(agent.inject_input("AFTER"), WAIT) is True
        assert starts == [None]
        assert agent._branch_request_id is None

    async def _queued_behind_a_boundary(self, probe):
        """A rerun and its rival, both queued but neither started."""
        boundary = asyncio.Event()

        async def hold_consumer(p, _call):
            p.agent.workspace.move_boundary = boundary.wait

        call, rival = await _race(
            probe, OPERATIONS["tail"], _send_input, during=hold_consumer
        )
        await wait_until(
            lambda: not probe.agent._get_message_mutation_lock().locked(),
            timeout=WAIT,
        )
        await _let_consumer_act()
        assert not call.done() and probe.llm.call_count == 2
        return call, rival, boundary

    async def test_paused_while_the_rerun_waits(self, probe):
        """A queued rerun survives the pause and still runs first."""
        call, rival, boundary = await self._queued_behind_a_boundary(probe)
        probe.agent.pause()
        boundary.set()
        await _let_consumer_act()
        assert not call.done() and probe.llm.call_count == 2
        probe.agent.workspace.move_boundary = None
        probe.agent.resume()
        result = await _done(call)
        assert await _done(rival) is True
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        assert probe.asked()[2:] == ["SECOND", "NEW"]

    async def test_caller_cancelled_while_the_rerun_waits(self, probe):
        """The committed branch is answered even though nobody waits for it."""
        call, rival, boundary = await self._queued_behind_a_boundary(probe)
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await _done(call)
        probe.agent.workspace.move_boundary = None
        boundary.set()
        assert await _done(rival) is True
        assert probe.asked()[2:] == ["SECOND", "NEW"]

    async def test_stopped_while_the_rerun_waits(self, probe):
        """A rerun that never started is reported as refused, not completed."""
        call, rival, _ = await self._queued_behind_a_boundary(probe)
        await asyncio.wait_for(probe.agent.stop(), WAIT)
        with pytest.raises(HistoryMutationConflictError) as refused:
            await _done(call)
        assert refused.value.code == "not_running"
        assert await _done(rival) is False
        assert probe.llm.call_count == 2

    async def test_interrupt_keeps_the_rerun_and_the_rival(self, probe):
        async def interrupt(p, _call):
            p.agent.interrupt()

        call, rival = await _race(
            probe, OPERATIONS["tail"], _send_input, during=interrupt
        )
        result = await _done(call)
        assert await _done(rival) is True
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        assert probe.asked()[2:] == ["SECOND", "NEW"]

    async def test_nothing_to_regenerate(self, probe):
        probe.agent.controller.conversation.truncate_from(1)
        before = probe.history()
        await probe.agent.regenerate_last_response()
        assert probe.history() == before
        assert (await probe.creature.run("AFTER", timeout=WAIT)).ok


# ── refusals stay refusals ───────────────────────────────────────


async def _queue_input(probe):
    probe.agent._event_inbox.put(EventEnvelope(create_user_input_event("QUEUED")))


async def _pause(probe):
    probe.agent.pause()


async def _run_job(probe):
    job = JobStatus(job_id="tool_9", job_type=JobType.TOOL, type_name="bash")
    probe.agent.executor.get_running_jobs = lambda: [job]


async def _compact(probe):
    probe.agent.compact_manager = SimpleNamespace(is_compacting=True)


REFUSALS = {
    "input_queued": _queue_input,
    "paused": _pause,
    "jobs_running": _run_job,
    "compaction_running": _compact,
}


class TestRefusals:
    @pytest.mark.parametrize("operation", sorted(OPERATIONS))
    @pytest.mark.parametrize("code", sorted(REFUSALS))
    async def test_busy_agent_refuses_without_touching_history(
        self, probe, operation, code
    ):
        await REFUSALS[code](probe)
        before = probe.history()
        with pytest.raises(HistoryMutationConflictError) as refused:
            await OPERATIONS[operation](probe)
        assert refused.value.code == code
        assert probe.history() == before

    @pytest.mark.parametrize("operation", sorted(AGENT_OPERATIONS))
    async def test_stopped_agent_refuses_without_touching_history(
        self, probe, operation
    ):
        await probe.agent.stop()
        before = probe.history()
        with pytest.raises(HistoryMutationConflictError) as refused:
            await AGENT_OPERATIONS[operation](probe)
        assert refused.value.code == "not_running"
        assert probe.history() == before
        assert not probe.agent.is_running

    async def test_active_turn_refuses_and_still_finishes(self, probe):
        entered, release = asyncio.Event(), asyncio.Event()
        chat = probe.llm.chat

        async def slow_chat(messages, **kwargs):
            entered.set()
            await release.wait()
            async for chunk in chat(messages, **kwargs):
                yield chunk

        probe.llm.chat = slow_chat
        turn = asyncio.create_task(probe.creature.run("THIRD", timeout=WAIT))
        await asyncio.wait_for(entered.wait(), WAIT)
        before = probe.history()
        for operate in OPERATIONS.values():
            with pytest.raises(HistoryMutationConflictError) as refused:
                await operate(probe)
            assert refused.value.code == "turn_active"
        assert probe.history() == before
        release.set()
        assert (await _done(turn)).text == "C"

    async def test_input_claimed_but_not_started_refuses(self, probe):
        """An input the consumer holds at a workspace boundary is still queued."""
        agent = probe.agent
        reached, boundary = asyncio.Event(), asyncio.Event()

        async def wait_at_boundary():
            reached.set()
            await boundary.wait()

        agent.workspace.move_boundary = wait_at_boundary
        rival = asyncio.create_task(agent.inject_input("NEW"))
        await asyncio.wait_for(reached.wait(), WAIT)
        before = probe.history()
        for operate in OPERATIONS.values():
            with pytest.raises(HistoryMutationConflictError) as refused:
                await asyncio.wait_for(operate(probe), WAIT)
            assert refused.value.code == "input_queued"
        assert probe.history() == before
        agent.workspace.move_boundary = None
        boundary.set()
        assert await _done(rival) is True
        assert probe.asked()[2:] == ["NEW"]

    async def test_rerun_right_after_restart_is_admitted(self, probe):
        """Input the stopped consumer had claimed does not block the next run."""
        agent = probe.agent
        reached = asyncio.Event()

        async def wait_at_boundary():
            reached.set()
            await asyncio.Event().wait()

        agent.workspace.move_boundary = wait_at_boundary
        rival = asyncio.create_task(agent.inject_input("NEW"))
        await asyncio.wait_for(reached.wait(), WAIT)
        await asyncio.wait_for(agent.stop(), WAIT)
        assert await _done(rival) is False
        agent.workspace.move_boundary = None
        await agent.start()
        result = await OPERATIONS["tail"](probe)
        assert (result["turn_index"], result["branch_id"]) == (2, 2)
        assert probe.asked()[2:] == ["SECOND"]
