"""A turn that repeats a refused call ends, and the agent goes on living."""

import asyncio
import json

import pytest

from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.builtins.plugins.repeat_guard import RepeatGuardPlugin
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.output.router.turn import TurnObserver
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.subagent import manager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.testing.llm import ScriptedLLM

LIMIT = 4
ROUNDS = 40
VIEWER = SubAgentConfig(name="viewer", description="Looks at things.", tools=["probe"])


class _LLM(ScriptedLLM):
    """Makes the calls ``plan(round)`` gives, and answers when it gives none."""

    def __init__(self, plan, native: bool = True) -> None:
        super().__init__()
        self.plan = plan
        self.native = native
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        number = len(self.call_log)
        await asyncio.sleep(0)
        calls = self.plan(number) if number < ROUNDS else []
        self.last_tool_calls = []
        if not calls:
            yield "answered"
        elif self.native:
            self.last_tool_calls = [
                NativeToolCall(id=f"c{number}_{i}", name=n, arguments=json.dumps(a))
                for i, (n, a) in enumerate(calls)
            ]
            yield ""
        else:
            yield "\n".join(f"[/{n}]look[{n}/]" for n, _a in calls)


class _Probe(BaseTool):
    tool_name = "probe"
    description = "Looks once."
    execution_mode = ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        if args.get("inside"):
            raise PluginBlockError("not this one")
        return ToolResult(error="broken") if args.get("fail") else ToolResult("seen")


class _Slow(_Probe):
    tool_name = "slow"
    execution_mode = ExecutionMode.BACKGROUND


class _Dispatch(BasePlugin):
    name = "dispatch-veto"

    async def pre_tool_dispatch(self, call, context):
        raise PluginBlockError("not this one")

    async def pre_subagent_run(self, task, **kwargs):
        raise PluginBlockError("not this one")


class _Execute(BasePlugin):
    name = "execute-veto"

    async def pre_tool_execute(self, args, **kwargs):
        if not args.get("ok"):
            raise PluginBlockError("not this one")


def _agent(
    tmp_path,
    plan,
    *plugins,
    native=True,
    guard=LIMIT,
    llm=None,
    extra_tools=(),
    **kwargs,
):
    config = AgentConfig(
        name="host",
        tools=[],
        plugins=[],
        fork_enabled=False,
        tool_format="native" if native else "bracket",
        **kwargs.pop("config", {}),
    )
    guards = [] if guard is None else [RepeatGuardPlugin(options=_refusals(guard))]
    return Agent(
        config,
        llm=llm or _LLM(plan, native),
        pwd=str(tmp_path),
        tools=[_Probe(), _Slow(), *extra_tools],
        plugins=[*plugins, *guards],
        subagents=[VIEWER],
        **kwargs,
    )


def _refusals(limit: int) -> dict:
    return {"repeat_refusals": limit}


def _always(name, args=None):
    return lambda number: [(name, args or {"task": "x"})]


KINDS = {
    "tool veto": ("probe", _Dispatch, "not this one"),
    "sub-agent veto": ("viewer", _Dispatch, "not this one"),
    "refused before running": ("probe", _Execute, "not this one"),
    "refused in the background": ("slow", _Execute, "not this one"),
    "unknown tool": ("ghost", None, "ghost"),
    "failed start": ("viewer", None, "no such model"),
    "turned off": ("probe", None, "off. Use another"),
    "turned off in the background": ("slow", None, "off. Use another"),
}


@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize("kind", list(KINDS))
async def test_every_kind_of_refusal_ends_the_turn_and_not_the_agent(
    tmp_path, monkeypatch, kind, native
):
    name, plugin, reason = KINDS[kind]
    if name == "ghost" and not native:
        pytest.skip("a text-format parser reads an unknown name as text")
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = _agent(
        tmp_path, _always(name), *([plugin()] if plugin else []), native=native
    )
    agent.attach_session_store(store)
    observer = TurnObserver()
    agent.output_router.add_secondary(observer)
    frames = asyncio.Queue()
    agent.output_router.add_secondary(StreamOutput("host", frames))
    if kind == "failed start":

        def refuse(*_, **__):
            raise ValueError(reason)

        monkeypatch.setattr(manager, "resolve_subagent_llm", refuse)
    try:
        async with agent:
            if kind.startswith("turned off"):
                agent.registry.set_tool_enabled(name, False)
            turn = await agent.run("go", timeout=20)
            line = f"the same call was refused {LIMIT} times ({name})"
            if "background" not in kind:
                assert (turn.status, turn.ok) == ("stopped", False)
            for _ in range(1000):
                stops = _stops(store)
                if stops and not agent.is_processing:
                    break
                await asyncio.sleep(0.01)
            why = stops[0]["stop_parts"]["why"]
            line = f"{line}: {why}"
            assert why and observer.why == line
            assert "background" in kind or turn.error == f"Stopped: {line}"
            parts = {"code": "repeat_refused", "count": LIMIT, "tool": name, "why": why}
            assert [(e["error"], e["stopped"], e["stop_parts"]) for e in stops] == [
                (line, True, parts)
            ]
            shown = [frames.get_nowait() for _ in range(frames.qsize())]
            assert [
                (f["error"], f["stopped"], f["stop_parts"])
                for f in shown
                if f.get("activity_type") == "processing_error"
            ] == [(line, True, parts)]
            assert observer.outcome == "stopped"
            assert len(agent.llm.call_log) == LIMIT
            assert agent.is_running
            assert not agent.controller.has_pending_events()
            seen = str(agent.controller.conversation.to_messages())
            assert seen.count(reason) >= LIMIT

            agent.llm.plan = lambda number: []
            again = await agent.run("and now?", timeout=20)
            assert again.ok and again.text == "answered"
            assert observer.outcome == "completed"
            assert agent.llm.call_log[-1][-1]["content"].endswith("and now?")
            assert reason in str(agent.llm.call_log[-1])
    finally:
        store.close()


def _stops(store) -> list[dict]:
    return [
        e
        for e in store.get_events("host")
        if e["type"] == "processing_error" and e["error_type"] == "Stopped"
    ]


async def test_the_guards_own_block_counts_too(tmp_path):
    agent = _agent(tmp_path, _always("probe", {"fail": True}))
    async with agent:
        turn = await agent.run("go", timeout=20)
        assert turn.status == "stopped"
        assert len(agent.llm.call_log) == 3 + LIMIT


@pytest.mark.parametrize("name", ["probe", "slow"])
async def test_a_refusal_from_inside_a_running_tool_counts(tmp_path, name):
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = _agent(tmp_path, _always(name, {"inside": True}))
    agent.attach_session_store(store)
    try:
        async with agent:
            await agent.run("go", timeout=20)
            for _ in range(1000):
                if _stops(store) and not agent.is_processing:
                    break
                await asyncio.sleep(0.01)
            assert len(_stops(store)) == 1
            assert len(agent.llm.call_log) == LIMIT
    finally:
        store.close()


async def test_a_command_the_sandbox_does_not_start_counts(tmp_path):
    agent = _agent(
        tmp_path,
        _always("bash", {"command": "echo hi", "run_in_background": False}),
        SandboxPlugin(options={"profile": "READ_ONLY"}),
        extra_tools=[ShellTool()],
    )
    async with agent:
        turn = await agent.run("go", timeout=20)
        assert (
            f"Stopped: the same call was refused {LIMIT} times (bash): " in turn.error
        )
        assert len(agent.llm.call_log) == LIMIT
        assert "SandboxViolation" in str(agent.controller.conversation.to_messages())


async def test_a_used_up_budget_is_named_with_its_number(tmp_path):
    plugin = BudgetPlugin(tool_call_budget={"hard": 2})
    agent = _agent(tmp_path, _always("probe"), plugin, guard=None)
    async with agent:
        turn = await agent.run("go", timeout=20)
        assert "the limit of 2 tool calls" in turn.error
        assert "tool_call_budget" in turn.error and "\n" not in turn.error


async def test_the_default_guard_ends_it_at_ten(tmp_path):
    agent = _agent(tmp_path, _always("probe"), _Execute(), guard=None)
    async with agent:
        turn = await agent.run("go", timeout=20)
        assert "Stopped: the same call was refused 10 times (probe): " in turn.error
        assert len(agent.llm.call_log) == 10


def _alternating(number):
    return [("probe", {"which": number % 2})]


def _different(number):
    return [("probe", {"which": number})]


def _with_success(number):
    return [("probe", {"ok": True} if number % LIMIT == 0 else {})]


@pytest.mark.parametrize(
    "plan, limit, requests",
    [
        (_alternating, LIMIT, 2 * LIMIT - 1),
        (_different, LIMIT, ROUNDS),
        (_with_success, LIMIT, ROUNDS),
        (_always("probe"), 0, ROUNDS),
    ],
    ids=["alternating", "all different", "success between", "off"],
)
async def test_what_counts_as_a_repeat(tmp_path, plan, limit, requests):
    agent = _agent(tmp_path, plan, _Execute(), guard=limit)
    async with agent:
        turn = await agent.run("go", timeout=30)
        assert len(agent.llm.call_log) == requests
        assert turn.ok is (requests == ROUNDS)


async def test_input_that_joins_the_turn_is_still_answered(tmp_path):
    agent = _agent(tmp_path, None, _Execute())

    def plan(number):
        if number == LIMIT:
            joined.append(
                asyncio.ensure_future(
                    agent.inject_event(create_user_input_event("leave it"))
                )
            )
        return [("probe", {})] if number <= LIMIT else []

    joined = []
    agent.llm.plan = plan
    async with agent:
        turn = await agent.run("go", timeout=20)
        await asyncio.gather(*joined)
        assert turn.ok and turn.text == "answered"
        assert "leave it" in str(agent.llm.call_log[-1])


@pytest.mark.parametrize("arguments", ["{}", '{"inside": true, "ok": true}'])
async def test_a_subagent_ends_and_its_parent_reads_why(tmp_path, arguments):
    class Both(_LLM):
        """The child repeats the refused call; the parent asks once."""

        child = 0

        async def chat(self, messages, **kwargs):
            text = str(messages)
            if "look around" in text and "ask it" not in text:
                type(self).child += 1
                self.last_tool_calls = [
                    NativeToolCall(
                        id=f"s{self.child}", name="probe", arguments=arguments
                    )
                ]
                yield ""
                return
            async for chunk in super().chat(messages, **kwargs):
                yield chunk

    def plan(number):
        args = {"task": "look around", "run_in_background": False}
        return [("viewer", args)] if number == 1 else []

    class Inherited(_Execute):
        name = "inherited-veto"
        inherit_fork_policy = True

    llm = Both(plan)
    agent = _agent(tmp_path, plan, Inherited(), llm=llm)
    async with agent:
        turn = await agent.run("ask it", timeout=20)
        assert turn.ok and turn.text == "answered"
        assert Both.child == 10
        assert "Stopped: the same call was refused 10 times (probe): " in str(
            llm.call_log[-1]
        )


async def test_any_plugin_can_end_a_turn_and_sees_every_call(tmp_path):
    seen: list[CallEnd] = []
    ended = []

    class Once(BasePlugin):
        name = "once"

        async def on_call_end(self, call):
            seen.append(call)
            if call.name == "probe":
                return StopTurn("one look is enough")

        async def on_turn_end(self, event, interrupted):
            ended.append((event.context.get("turn_stopped"), interrupted))

    agent = _agent(tmp_path, _always("probe", {"a": 1}), Once())
    async with agent:
        turn = await agent.run("go", timeout=20)
        assert turn.error == "Stopped: one look is enough"
        assert seen == [CallEnd("tool", "probe", {"a": 1})]
        assert ended == [("one look is enough", False)]
        assert agent.is_running
        assert agent._open_calls == {} and agent._ended_calls == []


class _Wait(BaseTool):
    """Runs until it is cancelled, and tells when it began."""

    tool_name = "wait"
    description = "Waits."
    execution_mode = ExecutionMode.DIRECT

    def __init__(self) -> None:
        super().__init__()
        self.began = asyncio.Event()

    async def _execute(self, args, **kwargs):
        self.began.set()
        await asyncio.Event().wait()


async def test_a_receiver_is_told_when_the_turn_was_cut_short(tmp_path):
    sent = []

    class Resolver:
        async def emit(self, **kwargs):
            sent.append(kwargs)

    wait = _Wait()
    plans = iter([_always("probe"), _always("wait", {"ok": True}), lambda number: []])
    llm = _LLM(None)
    agent = _agent(tmp_path, None, _Execute(), llm=llm, extra_tools=[wait])
    agent.config.output_wiring = [type("Entry", (), {"with_content": True})()]
    agent._wiring_resolver = Resolver()
    async with agent:
        llm.plan = next(plans)
        await agent.run("go", timeout=20)

        llm.plan = next(plans)
        turn = asyncio.create_task(agent.run("go", timeout=20))
        await asyncio.wait_for(wait.began.wait(), 20)
        agent.interrupt()
        await turn

        llm.plan = next(plans)
        await agent.run("go", timeout=20)
    stopped, interrupted, finished = [call["note"] for call in sent]
    assert "stopped" in stopped and "refused 4 times (probe)" in stopped
    assert "interrupted" in interrupted
    assert finished == ""
