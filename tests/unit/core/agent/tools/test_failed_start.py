"""A call that cannot start gets its error as the result, like any other call."""

import json

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM

VIEWER = SubAgentConfig(name="viewer", description="Looks at things.", tools=[])


class _LLM(ScriptedLLM):
    """Makes ``calls`` (id, name, arguments) once, then answers."""

    def __init__(self, native: bool, calls: list[tuple[str, str, dict]]) -> None:
        super().__init__()
        self.native = native
        self.calls = calls
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        first = not self.call_log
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


def _agent(tmp_path, llm, **kwargs) -> Agent:
    config = AgentConfig(
        name="host",
        tools=[],
        plugins=[],
        fork_enabled=False,
        tool_format="native" if llm.native else "bracket",
    )
    return Agent(config, llm=llm, pwd=str(tmp_path), subagents=[VIEWER], **kwargs)


def _break(agent: Agent, error: Exception, monkeypatch) -> None:
    def refuse(config):
        raise error

    monkeypatch.setattr(agent.subagent_manager, "_resolve_subagent_llm", refuse)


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
            _break(agent, error, monkeypatch)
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
        _break(agent, ValueError("no such model"), monkeypatch)
        assert (await agent.run("call", timeout=20)).ok
        assert "no such model" in str(llm.call_log[1][-1]["content"])


@pytest.mark.parametrize("native", [True, False])
async def test_a_vetoed_subagent_call_ends_with_the_reason(tmp_path, native):
    calls = [("c1", "viewer", {"task": "look"})]
    llm = _LLM(native, calls)
    async with _agent(tmp_path, llm, plugins=[_Veto()]) as agent:
        assert (await agent.run("call", timeout=20)).ok
        assert (await agent.run("and?", timeout=20)).ok
        assert "no viewers today" in str(llm.call_log[1])
        if native:
            assert "no viewers today" in _results(llm)["c1"]


async def test_two_tool_calls_that_cannot_start_both_end(tmp_path):
    llm = _LLM(True, [("c1", "ghost", {}), ("c2", "ghost", {})])
    async with _agent(tmp_path, llm) as agent:
        assert (await agent.run("call", timeout=20)).ok
        results = _results(llm)
        assert set(results) == {"c1", "c2"}
        assert all("ghost" in text for text in results.values())
