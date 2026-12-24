"""A call that cannot start gets its error as the result, like any other call."""

import json

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.modules.subagent import manager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM

VIEWER = SubAgentConfig(name="viewer", description="Looks at things.", tools=[])


class _LLM(ScriptedLLM):
    """Makes ``calls`` (id, name, arguments) once, or always, then answers."""

    def __init__(
        self,
        native: bool,
        calls: list[tuple[str, str, dict]],
        always: bool = False,
    ) -> None:
        super().__init__()
        self.always = always
        self.native = native
        self.calls = calls
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        first = self.always or not self.call_log
        self.call_log.append(self._normalize_messages(messages))
        self.last_tool_calls = []
        if not first:
            yield "done"
        elif self.native:
            self.last_tool_calls = [
                NativeToolCall(id=call_id, name=name, arguments=json.dumps(args))
                for call_id, name, args in self.calls
            ]
            yield ""
        else:
            yield "\n".join(f"[/{n}]look[{n}/]" for _id, n, _args in self.calls)


class _Veto(BasePlugin):
    name = "veto"

    async def pre_subagent_run(self, task, **kwargs):
        raise PluginBlockError("no viewers today")

    async def pre_tool_dispatch(self, call, context):
        raise PluginBlockError("no tools today")


class _Probe(BaseTool):
    tool_name = "probe"
    description = "Looks once."
    runs = 0

    async def _execute(self, args, **kwargs):
        type(self).runs += 1
        return ToolResult(output="ran")


def _agent(tmp_path, llm, config=None, **kwargs) -> Agent:
    config = AgentConfig(
        name="host",
        tools=[],
        plugins=[],
        fork_enabled=False,
        tool_format="native" if llm.native else "bracket",
        **(config or {}),
    )
    return Agent(config, llm=llm, pwd=str(tmp_path), subagents=[VIEWER], **kwargs)


def _break(error: Exception, monkeypatch) -> None:
    def refuse(*_, **__):
        raise error

    monkeypatch.setattr(manager, "resolve_subagent_llm", refuse)


def _results(llm: _LLM) -> dict[str, str]:
    """What the model is given for each of its calls in the next request."""
    return {
        m["tool_call_id"]: str(m["content"])
        for m in llm.call_log[1]
        if m["role"] == "tool"
    }


@pytest.mark.parametrize("background", [True, False])
@pytest.mark.parametrize("error", [ValueError("no such model"), OSError("disk gone")])
async def test_native_subagent_calls_end_with_the_error(
    tmp_path, monkeypatch, error, background
):
    args = {"task": "look", "run_in_background": background}
    llm = _LLM(True, [("c1", "viewer", args), ("c2", "viewer", args)])
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = _agent(tmp_path, llm)
    agent.attach_session_store(store)
    try:
        async with agent:
            _break(error, monkeypatch)
            assert (await agent.run("call", timeout=20)).ok
            assert len(llm.call_log) == 2
            results = _results(llm)
            assert set(results) == {"c1", "c2"}
            assert all(str(error) in text for text in results.values())
            assert agent.subagent_manager.get_running_jobs() == []
        events = store.get_events("host")
        started = [e["job_id"] for e in events if e["type"] == "subagent_call"]
        ended = {e["job_id"]: e for e in events if e["type"] == "subagent_result"}
        assert len(set(started)) == 2 and set(started) == set(ended)
        assert all(str(error) in str(e.get("error")) for e in ended.values())
    finally:
        store.close()


async def test_text_subagent_call_ends_with_the_error(tmp_path, monkeypatch):
    llm = _LLM(False, [("", "viewer", {})])
    async with _agent(tmp_path, llm) as agent:
        _break(ValueError("no such model"), monkeypatch)
        assert (await agent.run("call", timeout=20)).ok
        assert "no such model" in str(llm.call_log[1][-1]["content"])


VETOED = {
    "viewer": ("no viewers today", "subagent_call", "subagent_result"),
    "probe": ("no tools today", "tool_call", "tool_result"),
}


@pytest.mark.parametrize("background", [True, False])
@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize("name", list(VETOED))
async def test_a_turn_goes_on_with_the_reason_of_a_veto(
    tmp_path, name, native, background
):
    reason, call_type, result_type = VETOED[name]
    llm = _LLM(native, [("c1", name, {"task": "x", "run_in_background": background})])
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = _agent(tmp_path, llm, tools=[_Probe()], plugins=[_Veto()])
    agent.attach_session_store(store)
    _Probe.runs = 0
    try:
        async with agent:
            turn = await agent.run("call", timeout=20)
            assert turn.ok and turn.text.strip().endswith("done")
            assert len(llm.call_log) == 2
            assert not agent.controller.has_pending_events()
            assert str(llm.call_log[1]).count(reason) == 1
            if native:
                assert reason in _results(llm)["c1"]
        assert _Probe.runs == 0
        events = store.get_events("host")
        (started,) = [e for e in events if e["type"] == call_type]
        (ended,) = [e for e in events if e["type"] == result_type]
        assert reason in str(ended["error"])
        assert started.get("job_id", started.get("call_id")) == ended.get(
            "job_id", ended.get("call_id")
        )
    finally:
        store.close()


async def test_a_veto_without_a_reason_still_fails_the_call(tmp_path):
    class Silent(BasePlugin):
        name = "silent"

        async def pre_subagent_run(self, task, **kwargs):
            raise PluginBlockError("")

    llm = _LLM(True, [("c1", "viewer", {"task": "look"})])
    async with _agent(tmp_path, llm, plugins=[Silent()]) as agent:
        assert (await agent.run("call", timeout=20)).ok
        assert "blocked by a plugin" in _results(llm)["c1"]


@pytest.mark.parametrize("name", list(VETOED))
@pytest.mark.parametrize(
    "limit", [{"max_iterations": 3}, {"termination": {"max_turns": 3}}]
)
async def test_a_repeated_veto_ends_at_the_configured_limit(tmp_path, name, limit):
    llm = _LLM(True, [("c1", name, {"task": "x"})], always=True)
    agent = _agent(tmp_path, llm, limit, tools=[_Probe()], plugins=[_Veto()])
    async with agent:
        await agent.run("call", timeout=20)
        assert 3 <= len(llm.call_log) <= 4
        assert not agent.is_running


async def test_two_tool_calls_that_cannot_start_both_end(tmp_path):
    llm = _LLM(True, [("c1", "ghost", {}), ("c2", "ghost", {})])
    async with _agent(tmp_path, llm) as agent:
        assert (await agent.run("call", timeout=20)).ok
        results = _results(llm)
        assert set(results) == {"c1", "c2"}
        assert all("ghost" in text for text in results.values())
