"""A tool the server runs is only taken from a socket whose first request named it."""

import asyncio

import pytest

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from kohakuterrarium.llm.responses import ws as responses_ws
from kohakuterrarium.llm.responses import ws_recovery as responses_ws_recovery
from kohakuterrarium.llm.responses.ws import (
    ResponsesWSError,
    gated_tool_types,
    rejects_hosted_tool,
)
from kohakuterrarium.llm.responses.ws_recovery import WSRecovery
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.manager import SubAgentManager
from tests.helpers.models.native_image_gen import NativeImageGenTool
from tests.helpers.models.response_socket import (
    ASSIST1,
    USER1,
    USER2,
    Ev,
    Session,
    Socket,
    completed,
    turn,
)

pytestmark = [
    pytest.mark.real_llm_provider,
    pytest.mark.usefixtures("native_image_gen"),
]

FUNC = {"type": "function", "name": "read", "parameters": {}}
IMAGE = {"type": "image_generation"}
PLAIN = {"model": "m", "tools": [FUNC]}
HOSTED = {"model": "m", "tools": [FUNC, IMAGE]}
REJECTION = (
    "Hosted tool 'image_generation' requires authorization and metering "
    "that are not supported by rustponsesapi."
)
# The two shapes in which a server says so.
REJECTIONS = [
    Ev(
        type="error",
        status=400,
        error={
            "code": "unsupported_parameter",
            "type": "invalid_request_error",
            "message": REJECTION,
            "param": "tools",
        },
    ),
    Ev(
        type="response.failed",
        response=Ev(error=Ev(code="unsupported_parameter", message=REJECTION)),
    ),
]


@pytest.mark.parametrize(
    ("request_", "gated"),
    [
        (HOSTED, {"image_generation"}),
        (PLAIN, set()),
        ({"model": "m"}, set()),
        ({"tools": [{"type": "web_search"}]}, set()),
    ],
)
def test_which_tools_a_socket_must_know_from_its_start(request_, gated):
    assert gated_tool_types(request_) == gated


@pytest.mark.parametrize(
    ("code", "message", "is_one"),
    [
        ("unsupported_parameter", REJECTION, True),
        ("unsupported_parameter", "Unknown field 'x'", False),
        ("invalid_request_error", REJECTION, False),
    ],
)
def test_what_counts_as_a_refused_tool(code, message, is_one):
    assert rejects_hosted_tool(code, message) is is_one


LOST = ConnectionError("lost")
ENDED = "the socket ended"


@pytest.mark.parametrize(
    ("turns", "scripts", "opened"),
    [
        ([PLAIN, HOSTED], [["r1"], ["r2"]], 2),
        ([PLAIN, {"model": "m"}], [["r1", "r2"]], 1),
        ([HOSTED, PLAIN, HOSTED], [["r1", "r2", "r3"]], 1),
        # What a socket knows goes with it, however it is replaced.
        ([HOSTED, ENDED, PLAIN, HOSTED], [["r1"], ["r2", "stale"], ["r3"]], 3),
        (
            [HOSTED, ENDED, PLAIN, HOSTED],
            [["r1"], [LOST], ["r2", "stale"], ["r3"]],
            4,
        ),
    ],
)
async def test_a_new_socket_is_opened_only_for_a_tool_the_old_one_lacks(
    turns, scripts, opened
):
    sockets = [
        Socket(*([completed(one) if one is not LOST else LOST] for one in script))
        for script in scripts
    ]
    session = Session(*sockets)
    for base in turns:
        if base is ENDED:
            sockets[0].state = Ev(name="CLOSED")
        else:
            await session.run([USER1], base=base)
    assert session.opened == opened
    assert sockets[-1].sent[-1].get("tools") == turns[-1].get("tools")
    if opened > 1:
        assert sockets[-2].closed


async def test_the_new_socket_gets_the_whole_history():
    first, second = Socket([completed("r1")]), Socket([completed("r2")])
    session = Session(first, second)
    await session.run([USER1], base=PLAIN)
    session.ws.record_assistant_echo([ASSIST1])
    history = [USER1, ASSIST1, USER2]
    await session.run(history, base=HOSTED)
    assert second.sent[0]["input"] == ["PAIRED", *history]
    assert "previous_response_id" not in second.sent[0]


class TestARefusedTool:
    @pytest.mark.parametrize("refusal", REJECTIONS)
    @pytest.mark.parametrize("paid", [False, True])
    async def test_the_socket_is_left_and_only_free_work_is_asked_again(
        self, refusal, paid
    ):
        first, second = Socket([refusal]), Socket([completed("r1")])
        session = Session(first, second)
        base = HOSTED
        if paid:
            base = {"model": "m", "tools": [{**IMAGE, "request_replay": "forbid"}]}
            with pytest.raises(ResponsesWSError, match="Hosted tool"):
                await session.run([USER1], base=base)
            assert first.closed and session.opened == 1
        events = await session.run([USER1], base=base)
        assert events[-1].response.id == "r1"
        assert session.opened == 2 and first.closed

    @pytest.mark.parametrize("refusal", REJECTIONS)
    @pytest.mark.parametrize("raw_delivery", [False, True])
    async def test_a_picture_that_was_made_is_not_made_again(
        self, refusal, raw_delivery
    ):
        item = Ev(type="image_generation_call", id="ig1")
        made = Ev(type="response.output_item.done", item=item)
        first = Socket([made, refusal])
        session = Session(first, Socket([completed("r1")]))
        policy = RetryPolicy(max_retries=3, base_delay=0)
        recovery = WSRecovery(policy, raw_delivery=raw_delivery)
        with pytest.raises(ResponsesWSError, match="Hosted tool"):
            await session.run([USER1], base=HOSTED, recovery=recovery)
        assert first.closed and session.opened == 1

    async def test_another_refused_field_keeps_the_socket(self):
        error = Ev(code="unsupported_parameter", message="Unknown field 'x'")
        socket = Socket([Ev(type="error", error=error)], [completed("r1")])
        session = Session(socket)
        with pytest.raises(ResponsesWSError):
            await session.run([USER1], base=HOSTED)
        assert not socket.closed
        await session.run([USER1], base=HOSTED)
        assert session.opened == 1


class SlowSocket(Socket):
    """Its close ends only when ``allowed`` is set."""

    def __init__(self, *scripts):
        super().__init__(*scripts)
        self.closing, self.allowed = asyncio.Event(), asyncio.Event()
        self.read_until_allowed: list[bool] = []

    async def recv_bytes(self):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.read_until_allowed.append(self.allowed.is_set())
            raise

    async def close(self):
        self.closing.set()
        await self.allowed.wait()
        await super().close()


class TestASocketThatIsSlowToClose:
    async def test_a_cancelled_turn_does_not_wait_and_the_close_goes_on(
        self, monkeypatch
    ):
        monkeypatch.setattr(responses_ws_recovery, "CANCEL_CLOSE_GRACE", 0.05)
        slow = SlowSocket([completed("r1")])
        session = Session(slow, Socket([completed("r2")]))
        await session.run([USER1], base=PLAIN)
        task = asyncio.create_task(session.run([USER1], base=HOSTED))
        await slow.closing.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=30)
        assert not session.ws.busy and not slow.closed
        assert slow.read_until_allowed == []
        slow.allowed.set()
        await session.ws.close()
        assert slow.closed and slow.read_until_allowed == [True]
        events = await session.run([USER1], base=HOSTED)
        assert events[-1].response.id == "r2"

    async def test_the_end_of_a_session_waits_only_so_long(self, monkeypatch):
        monkeypatch.setattr(responses_ws, "SHUTDOWN_CLOSE_TIMEOUT", 0.05)
        slow = SlowSocket([completed("r1")])
        session = Session(slow)
        await session.run([USER1], base=PLAIN)
        await asyncio.wait_for(session.ws.close(), timeout=10)
        assert not slow.closed
        slow.allowed.set()
        await session.ws.close(grace=1)
        assert slow.closed


class StrictSocket(Socket):
    """Refuses a tool that its first request did not name, as the server does."""

    def __aiter__(self):
        if not gated_tool_types(self.sent[-1]) <= gated_tool_types(self.sent[0]):
            self.scripts.insert(0, [REJECTIONS[0]])
        return super().__aiter__()


@pytest.fixture
def codex():
    """A provider, and the sockets it opened."""
    provider = CodexOAuthProvider(
        api_key="test",
        websocket_mode=True,
        retry_policy={"max_retries": 1, "base_delay": 0, "jitter": 0},
    )
    sockets = []

    def connect(**_options):
        sockets.append(StrictSocket(*([completed(f"r{i}")] for i in range(4))))
        return sockets[-1]

    client = Ev(responses=Ev(connect=connect))
    client.with_options = lambda **_options: client
    provider._client = client
    return provider, sockets


async def test_a_provider_that_gets_the_tool_later_keeps_the_new_socket(codex):
    provider, sockets = codex
    await turn(provider)
    await turn(provider, provider_native_tools=[NativeImageGenTool()])
    await turn(provider)
    plain, hosted = sockets
    assert plain.closed and len(plain.sent) == 1 and "tools" not in plain.sent[0]
    assert len(hosted.sent) == 2
    assert hosted.sent[0]["tools"][0]["type"] == "image_generation"


async def test_a_sub_agent_does_not_disturb_the_socket_of_its_creature(codex):
    parent, sockets = codex
    manager = SubAgentManager(Registry(), parent, tool_format="native")
    manager.register(
        SubAgentConfig(
            name="worker",
            system_prompt="Reply OK.",
            model="inherit",
            tool_format="native",
            max_turns=1,
        )
    )
    await turn(parent, provider_native_tools=[NativeImageGenTool()])
    for _ in range(2):
        job_id = await manager.spawn("worker", "go", background=True)
        result = await manager.wait_for(job_id, timeout=10)
        assert result is not None and result.success, result
    await turn(parent, provider_native_tools=[NativeImageGenTool()])
    own, *of_workers = sockets
    assert not own.closed and len(own.sent) == 2
    assert all(gated_tool_types(sent) for sent in own.sent)
    assert [socket.closed for socket in of_workers] == [True, True]
    assert not any("image_generation" in str(s.sent) for s in of_workers)
