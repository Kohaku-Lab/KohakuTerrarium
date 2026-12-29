"""Node calls, streams and jobs: the same behaviour on this machine and over a link."""

import asyncio

import pytest

from kohakuterrarium import errors
from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    WorkspaceFileError,
    error_text,
)
from kohakuterrarium.terrarium.service.node import registry
from kohakuterrarium.terrarium.service.node.calls import finish_job, follow_job
from kohakuterrarium.terrarium.service.node.jobs import JobCancelledError, jobs_of
from kohakuterrarium.terrarium.service.node.link import (
    CreatureNotHostedHere,
    NodeFailedError,
    NodeLostError,
    unpack_error,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import WAYS, node_under_test


class OddError(Exception):
    """An error class that only the node knows."""


_ERRORS = [
    cls
    for cls in vars(errors).values()
    if isinstance(cls, type)
    and issubclass(cls, errors.KTError)
    and cls is not errors.KTError
]


@pytest.mark.parametrize("cls", _ERRORS, ids=lambda cls: cls.__name__)
def test_every_error_of_kt_comes_back_as_itself(cls):
    sent = {"types": [cls.__name__], "message": "it's so", "state": {"at": 1}}
    found = unpack_error(sent)
    assert (type(found), error_text(found), found.at) == (cls, "it's so", 1)


@pytest.fixture
def offered(monkeypatch):
    """Operations of this test only."""
    monkeypatch.setattr(registry, "_operations", {})
    monkeypatch.setattr(registry, "_streams", {})


@pytest.fixture(params=WAYS)
async def node(request, offered):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    async with node_under_test(engine, request.param) as found:
        yield found


class TestCalls:
    async def test_arguments_and_answers_keep_their_values(self, node):
        @registry.node_op("t.echo")
        async def echo(service, *, data, note):
            return {"back": data[::-1], "note": note, "node": service.node_id}

        note = {"a": [1, 2.5, None, True], "text": "琥珀"}
        answer = await node.service.node_call(
            "t.echo", {"data": b"\x00\xff", "note": note}
        )
        assert answer == {"back": b"\xff\x00", "note": note, "node": node.node}

        @registry.node_op("t.raw")
        async def raw(service):
            return b"\x00raw"

        assert await node.service.node_call("t.raw") == b"\x00raw"

    async def test_errors_arrive_with_their_class_text_and_fields(self, node, caplog):
        @registry.node_op("t.fail")
        async def fail(service, *, kind):
            if kind == "file":
                raise WorkspaceFileError("binary", "a.bin is not a text file.")
            if kind == "key":
                raise KeyError("ghost")
            if kind == "type":
                raise TypeError("typed wrong")
            raise OddError("odd")

        with pytest.raises(WorkspaceFileError, match="not a text file") as info:
            await node.service.node_call("t.fail", {"kind": "file"})
        assert info.value.code == "binary"
        with pytest.raises(KeyError) as missing:
            await node.service.node_call("t.fail", {"kind": "key"})
        assert missing.value.args == ("ghost",)
        with pytest.raises((OddError, NodeFailedError), match="odd"):
            await node.service.node_call("t.fail", {"kind": "odd"})
        with pytest.raises(TypeError, match="typed wrong"):
            await node.service.node_call("t.fail", {"kind": "type"})
        if node.client is not None:
            # The host has no more than the text of a fault, so the node tells the rest.
            told = [one.exc_info[0] for one in caplog.records if one.exc_info]
            assert told == [OddError, TypeError]

    async def test_an_unknown_operation_is_refused(self, node):
        with pytest.raises(registry.NodeOperationError):
            await node.service.node_call("t.nothing")
        with pytest.raises(registry.NodeOperationError):
            await node.service.node_stream("t.nothing")


class TestStreams:
    async def test_frames_go_both_ways_and_the_end_is_the_end(self, node):
        @registry.node_stream("t.double")
        async def double(service, port, *, times):
            port.ready({"times": times})
            while (frame := await port.receive())["n"]:
                for _ in range(times):
                    port.put_nowait({"n": frame["n"] * 2})

        async with await node.service.node_stream("t.double", {"times": 2}) as stream:
            assert stream.setup == {"times": 2}
            for n in (1, 2, 0):
                await stream.send({"n": n})
            assert [frame["n"] async for frame in stream] == [2, 2, 4, 4]

    async def test_a_failure_before_ready_is_raised_by_the_opening(self, node):
        @registry.node_stream("t.refuse")
        async def refuse(service, port):
            raise NotFoundError("no such thing")

        with pytest.raises(NotFoundError, match="no such thing"):
            await node.service.node_stream("t.refuse")

    async def test_a_later_failure_is_raised_after_the_frames_before_it(self, node):
        @registry.node_stream("t.break")
        async def break_later(service, port):
            port.ready()
            port.put_nowait({"n": 1})
            raise InvalidRequestError("broken")

        seen = []
        with pytest.raises(InvalidRequestError, match="broken"):
            async with await node.service.node_stream("t.break") as stream:
                async for frame in stream:
                    seen.append(frame["n"])
        assert seen == [1]

    async def test_leaving_ends_the_handler_after_the_last_input(self, node):
        taken, ended = [], asyncio.Event()

        @registry.node_stream("t.listen")
        async def listen(service, port):
            port.ready()
            try:
                while True:
                    taken.append((await port.receive())["n"])
            finally:
                ended.set()

        stream = await node.service.node_stream("t.listen")
        for n in range(3):
            await stream.send({"n": n})
        await stream.aclose()
        await asyncio.wait_for(ended.wait(), 30)
        assert taken == [0, 1, 2]

    async def test_order_is_kept_under_many_frames(self, node):
        @registry.node_stream("t.count")
        async def count(service, port, *, upto):
            port.ready()
            for n in range(upto):
                await port.send({"n": n})

        async with await node.service.node_stream("t.count", {"upto": 9000}) as stream:
            assert [f["n"] async for f in stream] == list(range(9000))


class TestJobs:
    async def test_progress_and_result_reach_the_one_who_waits(self, node):
        step = asyncio.Event()

        @registry.node_op("t.long", job=True)
        async def long(service, *, progress, size):
            progress(done=1, total=size)
            await step.wait()
            return {"built": size}

        started = await node.service.start_job(
            "t.long", {"size": 3}, about={"session_id": "s1"}
        )
        assert started["job_id"].startswith(f"{node.node}.")
        assert (started["state"], started["session_id"]) == ("running", "s1")
        states = []
        async for state in follow_job(node.service, started):
            states.append(state)
            if state["progress"]:
                step.set()
        assert states[-1]["state"] == "done"
        assert states[-1]["result"] == {"built": 3}
        assert states[-1]["progress"] == {"done": 1, "total": 3}

    async def test_a_call_of_a_long_operation_waits_for_its_result(self, node):
        @registry.node_op("t.sum", job=True)
        async def total(service, *, progress, numbers):
            return sum(numbers)

        assert await node.service.node_call("t.sum", {"numbers": [1, 2, 3]}) == 6

    async def test_a_failed_and_a_cancelled_job_raise(self, node):
        @registry.node_op("t.bad", job=True)
        async def bad(service, *, progress):
            raise WorkspaceFileError("missing", "gone")

        started = await node.service.start_job("t.bad")
        with pytest.raises(WorkspaceFileError, match="gone"):
            await finish_job(node.service, started)

        begun, undone = asyncio.Event(), []

        @registry.node_op("t.wait", job=True)
        async def wait(service, *, progress):
            begun.set()
            try:
                await asyncio.Event().wait()
            finally:
                undone.append(True)

        started = await node.service.start_job("t.wait")
        await asyncio.wait_for(begun.wait(), 30)
        stopped = await node.service.cancel_job(started["job_id"])
        assert (stopped["state"], undone) == ("cancelled", [True])
        with pytest.raises(JobCancelledError):
            await finish_job(node.service, started)

    async def test_the_job_goes_on_when_its_starter_leaves(self, node):
        begun, step, ended = asyncio.Event(), asyncio.Event(), asyncio.Event()

        @registry.node_op("t.keep", job=True)
        async def keep(service, *, progress):
            begun.set()
            await step.wait()
            ended.set()

        waiting = asyncio.create_task(node.service.node_call("t.keep"))
        await asyncio.wait_for(begun.wait(), 30)
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        step.set()
        await asyncio.wait_for(ended.wait(), 30)

    async def test_unknown_numbers_are_not_found(self, node):
        for job_id in ("nonsense", f"{node.node}.ffff"):
            with pytest.raises(NotFoundError):
                await node.service.read_job(job_id)

    async def test_the_end_of_the_engine_stops_its_jobs(self, node):
        @registry.node_op("t.forever", job=True)
        async def forever(service, *, progress):
            await asyncio.Event().wait()

        await node.service.start_job("t.forever")
        await node.engine.shutdown()
        assert [job.state for job in jobs_of(node.engine).list()] == ["cancelled"]


class TestLink:
    """What only a link can show."""

    @pytest.fixture
    async def linked(self, offered):
        engine = await TestTerrariumBuilder().with_creature("alice").build()
        async with node_under_test(engine, "linked") as found:
            yield found

    async def test_a_creature_that_moved_away_is_told_apart(self, linked):
        @registry.node_op("t.ok")
        async def ok(service):
            return "ok"

        alice = linked.engine.get_creature("alice").creature_id
        assert await linked.service.node_call("t.ok", creature=alice) == "ok"
        with pytest.raises(CreatureNotHostedHere):
            await linked.service.node_call("t.ok", creature="ghost")

    async def test_a_lost_node_ends_the_streams_on_both_sides(self, linked):
        ended = asyncio.Event()

        @registry.node_stream("t.hang")
        async def hang(service, port):
            port.ready()
            try:
                await port.receive()
            finally:
                ended.set()

        stream = await linked.service.node_stream("t.hang")
        await linked.client.stop()
        with pytest.raises(NodeLostError):
            await asyncio.wait_for(anext(stream), 30)
        await asyncio.wait_for(ended.wait(), 30)

    async def test_an_answer_cut_off_by_a_lost_node_is_an_error(
        self, linked, monkeypatch
    ):
        alice = linked.engine.get_creature("alice")

        async def answer_half(message, *, source="chat"):
            for handler in alice.agent.output_handlers:
                handler("half")
            await asyncio.Event().wait()

        monkeypatch.setattr(alice.agent, "inject_input", answer_half)
        answer = linked.service.chat(alice.creature_id, "hi")
        assert await asyncio.wait_for(anext(answer), 30) == "half"
        await linked.client.stop()
        with pytest.raises(NodeLostError, match="w1 left"):
            await asyncio.wait_for(anext(answer), 30)

    async def test_one_frame_that_cannot_travel_is_left_out(self, linked):
        @registry.node_stream("t.mixed")
        async def mixed(service, port):
            port.ready()
            for value in (1, object(), 3):
                port.put_nowait({"n": value})

        async with await linked.service.node_stream("t.mixed") as stream:
            assert [frame["n"] async for frame in stream] == [1, 3]
