"""Unit tests for the ``todo`` builtin plugin on a real agent."""

import json

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.plugin_catalog import is_default_on, lookup_plugin
from kohakuterrarium.builtins.plugins.todo import reminders
from kohakuterrarium.builtins.plugins.todo.plugin import TodoPlugin
from kohakuterrarium.builtins.plugins.todo.reminders import HEADER
from kohakuterrarium.builtins.tools.todo import NO_BOARD
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import Skill
from kohakuterrarium.studio.persistence.viewer.export import build_export
from kohakuterrarium.studio.sessions.summary.sources import heuristic_text
from kohakuterrarium.terrarium.creature.ops import agent_toggle_plugin
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder

ON = {"name": "todo", "options": {"interval_tokens": 1000}}
CONFIG_YAML = """name: worker
controller:
  tool_format: native
system_prompt: |
  You are a test agent.
input:
  type: none
output:
  type: none
plugins:
  - name: todo
    options:
      interval_tokens: 1000
"""


def _items(*names, status="pending"):
    return [{"content": name, "status": status} for name in names]


class Script(ScriptedLLM):
    """Plays steps: text, or a list of ``(tool, args)`` calls; logs each request."""

    def __init__(self, *steps):
        super().__init__(["unused"])
        self.steps = list(steps)
        self.last_tool_calls = []

    def fork(self):
        return Script(*self.steps)

    async def chat(self, messages, *, stream=True, **kwargs):
        self.call_log.append(json.loads(json.dumps(messages)))
        step = self.steps.pop(0) if self.steps else "ok"
        self.last_tool_calls = []
        if isinstance(step, str):
            yield step
            return
        self.last_tool_calls = [
            NativeToolCall(f"call_{len(self.call_log)}_{n}", name, json.dumps(args))
            for n, (name, args) in enumerate(step)
        ]
        yield ""

    def reminders(self, request=-1):
        """Text of every message of one request that carries a reminder."""
        texts = [str(m.get("content")) for m in self.call_log[request]]
        return [text for text in texts if HEADER in text]


def _write_config(directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "config.yaml").write_text(CONFIG_YAML, encoding="utf-8")
    return directory


def _open_store(path, tmp_path, config_dir, *agents):
    store = SessionStore(path)
    store.init_meta(
        path.stem, "agent", str(config_dir), str(tmp_path), list(agents) or ["worker"]
    )
    return store


def _config(tmp_path, plugins=(), **extra):
    return AgentConfig(
        name=extra.pop("name", "worker"),
        system_prompt="You are a test agent.",
        tool_format=extra.pop("tool_format", "native"),
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        plugins=list(plugins),
        **extra,
    )


@pytest.fixture
async def make_agent(tmp_path, store):
    """Build and start agents, ``saved=True`` on ``store``; stop them afterwards."""
    started = []

    async def build(*steps, plugins=(ON,), saved=False, backing_store=None, **extra):
        agent = await kt.Agent.build(
            _config(tmp_path, plugins, **extra), llm=Script(*steps)
        )
        if backing_store is not None:
            agent.attach_session_store(backing_store)
        elif saved:
            agent.attach_session_store(store)
        await agent.start()
        started.append(agent)
        return agent

    yield build
    for agent in started:
        await agent.stop()


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "todo.kohakutr")
    opened.init_meta("todo", "agent", str(tmp_path), str(tmp_path), ["worker"])
    yield opened
    opened.close()


class TestOptions:
    def test_catalog_lists_it_off_by_default(self):
        assert lookup_plugin("todo") == {
            "module": "kohakuterrarium.builtins.plugins.todo.plugin",
            "class": "TodoPlugin",
        }
        assert is_default_on("todo") is False

    def test_defaults_constructor_and_runtime_changes(self):
        assert TodoPlugin().get_options() == {
            "interval_tokens": 4000,
            "max_items_shown": 20,
        }
        plugin = TodoPlugin(interval_tokens=0, options={"max_items_shown": 5})
        assert plugin.get_options() == {"interval_tokens": 0, "max_items_shown": 5}
        plugin.set_options({"interval_tokens": "250"})
        assert plugin.options["interval_tokens"] == 250
        plugin.set_options({"interval_tokens": None})
        assert plugin.options["interval_tokens"] == 4000

    @pytest.mark.parametrize(
        "bad",
        [
            {"interval_tokens": -1},
            {"interval_tokens": "often"},
            {"max_items_shown": 0},
            {"max_items_shown": 101},
            {"every": 3},
        ],
    )
    def test_bad_options_are_refused(self, bad):
        with pytest.raises(PluginOptionError, match=next(iter(bad))):
            TodoPlugin(options=bad)
        plugin = TodoPlugin()
        before = plugin.get_options()
        with pytest.raises(PluginOptionError):
            plugin.set_options(bad)
        assert plugin.get_options() == before


class TestOffCostsNothing:
    @pytest.mark.parametrize("tool_format", ["native", "bracket"])
    async def test_prompt_tools_and_request_match_a_build_without_it(
        self, make_agent, tool_format, monkeypatch
    ):
        def payload(agent):
            schemas = [
                [s.name, s.description, s.parameters]
                for s in build_tool_schemas(agent.registry)
            ]
            return json.dumps(
                {"prompt": agent.get_system_prompt(), "tools": schemas},
                sort_keys=True,
            )

        off = await make_agent("hi", plugins=(), tool_format=tool_format)
        assert not off.plugins.is_enabled("todo")
        await off.run("hello")
        on = await make_agent("hi", tool_format=tool_format)
        assert "todo" in on.registry.list_tools()
        assert payload(on) != payload(off)

        monkeypatch.delitem(kt.builtins.plugin_catalog._PLUGINS, "todo")
        without = await make_agent("hi", plugins=(), tool_format=tool_format)
        assert without.plugins.get_plugin("todo") is None
        await without.run("hello")
        assert payload(off) == payload(without)
        assert json.dumps(off.llm.call_log, sort_keys=True) == json.dumps(
            without.llm.call_log, sort_keys=True
        )

        # Turning it on and off again leaves no trace either.
        on.plugins.disable("todo")
        on.refresh_system_prompt()
        assert payload(on) == payload(without)


class TestReminders:
    async def test_the_list_comes_back_near_the_latest_message_and_stays_put(
        self, make_agent
    ):
        agent = await make_agent([("todo", {"items": _items("a", "b")})], "saved")
        await agent.run("plan it")
        assert agent.llm.reminders() == [], "the call itself just showed the list"
        await agent.run("short")
        assert agent.llm.reminders() == []
        await agent.run("w" * 5000)
        (text,) = agent.llm.reminders()
        assert text.startswith("www") and text.endswith("- [ ] a\n- [ ] b")
        marked = agent.llm.call_log[-1]
        await agent.run("short again")
        assert agent.llm.call_log[-1][: len(marked)] == marked

    async def test_completing_the_list_posts_one_final_copy_then_stops(
        self, make_agent
    ):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "saved",
            "long reply",
            [("todo", {"items": _items("a", status="completed")})],
            "done",
            "after",
        )
        await agent.run("plan it")
        await agent.run("w" * 5000)
        assert agent.llm.reminders(), "the open list produced a copy"
        await agent.run("finish it")
        reminders = agent.llm.reminders()
        assert "All items are completed." in reminders[-1]
        count = len(reminders)
        await agent.run("w" * 9000)
        later = agent.llm.reminders()
        assert len(later) == count
        assert "All items are completed." in later[-1]
        assert HEADER not in agent.llm.call_log[-1][-1]["content"]

    @pytest.mark.parametrize("transient", ["inject", "skill_hint"])
    async def test_one_off_messages_before_a_request_do_not_move_copies(
        self, make_agent, transient
    ):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "saved",
            "long reply",
            "after",
        )
        await agent.run("plan it")
        if transient == "inject":
            agent.controller._pending_injections.append(
                {"role": "user", "content": "TRANSIENT MESSAGE"}
            )
        else:
            agent.skills.add(
                Skill(
                    "transient_hint",
                    "TRANSIENT SKILL HINT",
                    "Instructions",
                    paths=["*.py"],
                )
            )
        await agent.run("w" * 5000)
        marked = agent.llm.call_log[-1]
        assert any("TRANSIENT" in str(m.get("content")) for m in marked)
        if transient == "skill_hint":
            agent.skills.disable("transient_hint")
        copies = [m["content"] for m in marked if HEADER in str(m.get("content"))]
        assert len(copies) == 1
        await agent.run("short")
        later = agent.llm.call_log[-1]
        later_copies = [m["content"] for m in later if HEADER in str(m.get("content"))]
        assert later_copies == copies
        assert HEADER not in later[-1]["content"]

    async def test_run_in_background_is_refused_and_leaves_the_list_alone(
        self, make_agent
    ):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "saved",
            [("todo", {"items": _items("b"), "run_in_background": True})],
            "hm",
        )
        await agent.run("plan it")
        await agent.run("try background")
        tool_messages = [
            str(m.get("content"))
            for m in agent.controller.conversation.to_messages()
            if m.get("role") == "tool"
        ]
        assert any("run_in_background" in text for text in tool_messages)
        assert agent.plugins.get_plugin("todo").current_items() == _items("a")

    async def test_actual_messages_have_stable_fingerprints(self, make_agent):
        agent = await make_agent([("todo", {"items": _items("a")})], "saved")
        await agent.run("plan it")
        first = agent.controller.conversation.to_messages()
        second = agent.controller.conversation.to_messages()
        assert [reminders._fingerprint(m) for m in first] == [
            reminders._fingerprint(m) for m in second
        ]
        assert all(
            reminders._fingerprint(m)
            == reminders._fingerprint(json.loads(json.dumps(m)))
            for m in first
        )

    async def test_option_changes_apply_to_the_next_request(self, make_agent):
        agent = await make_agent([("todo", {"items": _items("a", "b")})], "saved")
        await agent.run("plan it")
        agent.plugins.set_plugin_options(
            "todo", {"interval_tokens": 0, "max_items_shown": 1}
        )
        await agent.run("short")
        (text,) = agent.llm.reminders()
        assert "- [ ] b" not in text and "(1 more not shown: 1 pending." in text

    async def test_a_rejected_call_leaves_the_list_alone(self, make_agent):
        bad = [{"content": "b", "status": "later"}]
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "saved",
            [("todo", {"items": bad})],
            "hm",
        )
        await agent.run("plan it")
        await agent.run("change it")
        answer = agent.llm.call_log[-1][-1]["content"]
        assert "got 'later'" in answer and "The list was not changed." in answer
        assert agent.plugins.get_plugin("todo").current_items() == _items("a")


class TestNothingLeaks:
    async def test_reminders_exist_only_in_requests(self, make_agent, store):
        recorder = OutputRecorder()
        agent = await make_agent(
            [("todo", {"items": _items("zebraword")})], "saved", saved=True
        )
        agent.output_router.add_secondary(recorder)
        await agent.run("plan the needle release")
        for _ in range(3):
            await agent.run("w" * 5000)
        assert len(agent.llm.reminders()) == 3

        reminder_line = "- [ ] zebraword"
        conversation = json.dumps(agent.controller.conversation.to_messages())
        captured = json.dumps(agent.capture_context().messages)
        assert HEADER not in conversation and reminder_line not in conversation
        assert HEADER not in captured and reminder_line not in captured
        assert (
            HEADER not in recorder.all_text and reminder_line not in recorder.all_text
        )
        store.flush()
        events = json.dumps(store.get_events("worker"), default=str)
        assert HEADER not in events and reminder_line not in events
        stored = store.load_conversation("worker")
        stored_text = json.dumps(stored, default=str)
        assert HEADER not in stored_text and reminder_line not in stored_text
        assert heuristic_text(stored) == "plan the needle release"
        for fmt in ("md", "html", "jsonl"):
            _, body = build_export(store, "todo", fmt, "worker")
            assert HEADER not in body and reminder_line not in body
        assert store.search("reminder") == []
        assert store.search("zebraword") == []
        assert store.search("needle") != []


class TestPersistence:
    async def test_a_resumed_session_keeps_the_list_and_posts_it_again(self, tmp_path):
        config_dir = _write_config(tmp_path / "creature")
        path = tmp_path / "worker.kohakutr"
        store = _open_store(path, tmp_path, config_dir)
        agent = await kt.Agent.build(
            str(config_dir),
            llm=Script([("todo", {"items": _items("a", "b")})], "saved"),
            pwd=str(tmp_path),
        )
        agent.attach_session_store(store)
        await agent.start()
        try:
            await agent.run("plan the list")
        finally:
            await agent.stop()
        store.flush()
        store.close()

        resumed, reopened = await resume_agent_async(str(path), llm=Script("continued"))
        try:
            await resumed.start()
            todo = resumed.plugins.get_plugin("todo")
            assert todo.current_items() == _items("a", "b")
            await resumed.run("next")
            (text,) = resumed.llm.reminders()
            assert text.startswith("next") and text.endswith("- [ ] a\n- [ ] b")
        finally:
            await resumed.stop()
            reopened.close()

    async def test_compaction_keeps_the_list_and_posts_it_again(self, make_agent):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "planned",
            "ok",
            "after compact",
            compact={
                "max_tokens": 100,
                "threshold": 0.5,
                "target": 0.2,
                "keep_recent_turns": 1,
                "cooldown_seconds": 0.0,
            },
            saved=True,
        )
        todo = agent.plugins.get_plugin("todo")
        await agent.run("start the plan")
        await agent.run("keep going")
        agent.compact_manager._llm = Script("Summary of the plan so far.")
        before = len(agent.controller.conversation.get_messages())
        agent.controller._last_usage = {"prompt_tokens": 5000}
        agent._maybe_trigger_compact(agent.controller)
        await agent.compact_manager.wait_for_current()
        assert agent.compact_manager._compact_count == 1
        assert len(agent.controller.conversation.get_messages()) < before
        assert todo.current_items() == _items("a")
        await agent.run("after compact")
        (text,) = agent.llm.reminders()
        assert text.startswith("after compact") and text.endswith("- [ ] a")


class TestBranches:
    async def test_regenerate_and_edit_go_back_to_the_list_of_that_point(
        self, make_agent, store
    ):
        agent = await make_agent(
            [("todo", {"items": _items("from turn 1")})],
            "one",
            [("todo", {"items": _items("from turn 2")})],
            "two",
            saved=True,
        )
        todo = agent.plugins.get_plugin("todo")
        await agent.run("w" * 5000)
        await agent.run("second")
        assert todo.current_items() == _items("from turn 2")

        await agent.regenerate_last_response()
        assert todo.current_items() == _items("from turn 1")
        assert "from turn 2" not in json.dumps(agent.llm.call_log[-1])

        await agent.edit_and_rerun(-1, "start over", turn_index=1, user_position=0)
        assert todo.current_items() == []
        assert agent.llm.reminders() == []

    async def test_editing_to_a_sentence_from_another_branch_drops_its_copy(
        self, make_agent
    ):
        agent = await make_agent(
            [("todo", {"items": _items("turn one")})],
            "one",
            [("todo", {"items": _items("turn two")})],
            "two",
            "noted",
            "edited reply",
            plugins=({"name": "todo", "options": {"interval_tokens": 0}},),
        )
        await agent.run("alpha")
        await agent.run("beta")
        await agent.run("same sentence")
        assert "turn two" in agent.llm.reminders()[-1]

        await agent.edit_and_rerun(-1, "same sentence", turn_index=1, user_position=0)
        request = json.dumps(agent.llm.call_log[-1])
        assert HEADER not in request
        assert "turn two" not in request

    async def test_regenerating_onto_a_sentence_from_another_branch_drops_its_copy(
        self, make_agent
    ):
        agent = await make_agent(
            [("todo", {"items": _items("turn one")})],
            "one",
            [("todo", {"items": _items("turn two")})],
            "two",
            "noted",
            "edited reply",
            "regenerated reply",
            plugins=({"name": "todo", "options": {"interval_tokens": 0}},),
            saved=True,
        )
        await agent.run("alpha")
        await agent.run("beta")
        await agent.run("same sentence")
        await agent.edit_and_rerun(-1, "same sentence", turn_index=1, user_position=0)

        await agent.regenerate_last_response()
        request = json.dumps(agent.llm.call_log[-1])
        assert HEADER not in request
        assert "turn two" not in request

    async def test_a_copy_stays_unchanged_when_the_branch_continues(self, make_agent):
        agent = await make_agent(
            [("todo", {"items": _items("a", "b")})], "saved", "long", "after"
        )
        await agent.run("plan it")
        await agent.run("w" * 5000)
        marked = agent.llm.call_log[-1]
        (text,) = agent.llm.reminders()

        await agent.run("short")
        later = agent.llm.call_log[-1]
        assert later[: len(marked)] == marked
        assert agent.llm.reminders() == [text]

    async def test_a_fork_resumes_with_the_list_of_the_fork_point(self, tmp_path):
        config_dir = _write_config(tmp_path / "creature")
        path = tmp_path / "worker.kohakutr"
        store = _open_store(path, tmp_path, config_dir)
        agent = await kt.Agent.build(
            str(config_dir),
            llm=Script(
                [("todo", {"items": _items("turn one")})],
                "one",
                [("todo", {"items": _items("turn two")})],
                "two",
            ),
            pwd=str(tmp_path),
        )
        agent.attach_session_store(store)
        await agent.start()
        try:
            await agent.run("first task")
            await agent.run("second task")
        finally:
            await agent.stop()
        store.flush()
        events = store.get_events("worker")
        index = next(
            i
            for i, event in enumerate(events)
            if event["type"] == "user_input" and event.get("content") == "second task"
        )
        fork_path = tmp_path / "worker-fork.kohakutr"
        child = store.fork(str(fork_path), at_event_id=events[index - 1]["event_id"])
        child.close()
        store.close()

        resumed, reopened = await resume_agent_async(
            str(fork_path), llm=Script("continued")
        )
        try:
            await resumed.start()
            todo = resumed.plugins.get_plugin("todo")
            assert todo.current_items() == _items("turn one")
            await resumed.run("child task")
            (text,) = resumed.llm.reminders()
            assert "turn one" in text and "turn two" not in text
        finally:
            await resumed.stop()
            reopened.close()


class TestToggle:
    async def test_off_removes_the_tool_and_every_reminder_and_on_restores_the_list(
        self, make_agent, store
    ):
        agent = await make_agent(
            [("todo", {"items": _items("a")})], "saved", saved=True
        )
        await agent.run("plan it")
        await agent.run("w" * 5000)
        assert agent.llm.reminders()

        agent.plugins.disable("todo")
        assert "todo" not in agent.registry.list_tools()
        await agent.run("w" * 5000)
        assert agent.llm.reminders() == []

        await agent_toggle_plugin(agent, "todo", True)
        assert "todo" in agent.registry.list_tools()
        await agent.run("short")
        (text,) = agent.llm.reminders()
        assert text.startswith("short") and text.endswith("- [ ] a")


class TestOwnership:
    @pytest.mark.parametrize("fork_context", [False, True])
    async def test_a_sub_agent_cannot_read_or_change_the_list(
        self, make_agent, fork_context
    ):
        helper = SubAgentConfig(
            name="helper",
            description="Helps. Dispatch it to help.",
            tools=["todo"],
            system_prompt="You help.",
            fork_context=fork_context,
        )
        agent = await make_agent([("todo", {"items": _items("a")})], "saved")
        await agent.run("plan it")
        agent.subagent_manager.register(helper)
        child_llm = Script(
            [("todo", {"items": _items("stolen")}), ("todo", {})], "reported"
        )
        agent.subagent_manager._resolve_subagent_llm = lambda config: child_llm
        job = await agent.subagent_manager.spawn("helper", "help", background=False)
        result = agent.subagent_manager.get_result(job)
        assert result.output == "reported"
        answers = [m for m in child_llm.call_log[-1] if m["role"] == "tool"][-2:]
        assert all(NO_BOARD in m["content"] for m in answers)
        assert child_llm.reminders() == []
        assert agent.plugins.get_plugin("todo").current_items() == _items("a")

    async def test_a_sub_agent_with_its_own_plugin_keeps_its_own_list(self, make_agent):
        helper = SubAgentConfig(
            name="helper",
            description="Helps. Dispatch it to help.",
            tools=["todo"],
            system_prompt="You help.",
            plugins=[{"name": "todo", "options": {"interval_tokens": 0}}],
        )
        agent = await make_agent([("todo", {"items": _items("mine")})], "saved")
        await agent.run("plan it")
        agent.subagent_manager.register(helper)
        child_llm = Script([("todo", {"items": _items("theirs")})], "reported")
        agent.subagent_manager._resolve_subagent_llm = lambda config: child_llm
        job = await agent.subagent_manager.spawn("helper", "help", background=False)
        result = agent.subagent_manager.get_result(job)
        assert result.output == "reported"
        answers = [m["content"] for m in child_llm.call_log[-1] if m["role"] == "tool"]
        assert answers and "To-do list saved: 1 items" in answers[-1]
        child = agent.subagent_manager._jobs[job].subagent
        assert child.plugins.get_plugin("todo").current_items() == _items("theirs")
        assert agent.plugins.get_plugin("todo").current_items() == _items("mine")

    async def test_a_sub_agent_inheriting_the_plugin_keeps_its_own_list(
        self, make_agent
    ):
        helper = SubAgentConfig(
            name="helper",
            description="Helps. Dispatch it to help.",
            tools=["todo"],
            system_prompt="You help.",
        )
        agent = await make_agent(
            [("todo", {"items": _items("mine")})],
            "saved",
            default_plugins=["todo"],
        )
        await agent.run("plan it")
        agent.subagent_manager.register(helper)
        child_llm = Script([("todo", {"items": _items("theirs")})], "reported")
        agent.subagent_manager._resolve_subagent_llm = lambda config: child_llm
        job = await agent.subagent_manager.spawn("helper", "help", background=False)
        result = agent.subagent_manager.get_result(job)
        assert result.output == "reported"
        child = agent.subagent_manager._jobs[job].subagent
        child_plugin = child.plugins.get_plugin("todo")
        assert child_plugin.current_items() == _items("theirs")
        assert agent.plugins.get_plugin("todo").current_items() == _items("mine")
        assert child_plugin._lists._context.host_agent is child
        assert child_plugin._lists._context.host_agent is not agent
        assert child_plugin._lists._context.agent_name == "helper"
        assert child_plugin._lists._context.session_store is None

    async def test_creatures_sharing_a_session_keep_separate_lists(
        self, make_agent, tmp_path
    ):
        shared = SessionStore(tmp_path / "team.kohakutr")
        shared.init_meta("team", "agent", str(tmp_path), str(tmp_path), ["one", "two"])
        one = await make_agent(
            [("todo", {"items": _items("mine")})],
            "ok",
            "done",
            name="one",
            backing_store=shared,
        )
        two = await make_agent(
            [("todo", {"items": _items("theirs")})],
            "ok",
            name="two",
            backing_store=shared,
        )
        await one.run("plan mine")
        await two.run("plan theirs")
        await one.run("w" * 5000)
        (text,) = one.llm.reminders()
        assert text.endswith("- [ ] mine") and "theirs" not in text
        assert one.plugins.get_plugin("todo").current_items() == _items("mine")
        assert two.plugins.get_plugin("todo").current_items() == _items("theirs")
        await one.stop()
        await two.stop()
        shared.flush()
        shared.close()

    async def test_the_tool_configured_without_the_plugin_is_refused(self, make_agent):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "ok",
            plugins=(),
            tools=[ToolConfigItem(name="todo", type="builtin")],
        )
        await agent.run("plan it")
        assert NO_BOARD in agent.llm.call_log[-1][-1]["content"]

    async def test_the_tool_configured_with_the_plugin_registers_once(self, make_agent):
        agent = await make_agent(
            [("todo", {"items": _items("a")})],
            "saved",
            tools=[ToolConfigItem(name="todo", type="builtin")],
        )
        await agent.run("plan it")
        assert agent.registry.list_tools().count("todo") == 1
        await agent.run("w" * 5000)
        assert agent.llm.reminders()
