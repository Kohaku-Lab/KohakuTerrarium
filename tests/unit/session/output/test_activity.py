"""What a routed activity leaves in the log, and in the token counts beside it."""

import json

import pytest

from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.modules.output.event import OutputEvent
from tests.helpers.creatures.recording import agent_at

USED = {"prompt_tokens": 5, "completion_tokens": 3}
VIDEO = [{"type": "file", "file": {"path": "/a/x.mp4", "mime": "video/mp4"}}]
THOUGHT = [
    {"type": "reasoning", "source": "reasoning_content", "text": "think"},
    {"type": "text", "text": "answer"},
]
LABELS = ["bash[6ebd80]", "read[fbce44]"]
CHANGE = {"path": "a.py", "lines": [1, 2]}
FAILED = {"job_id": "j1", "error": "boom", "output": "bad", "exit_code": 2}


def _case(name, activity, detail, metadata, kind, expected):
    return pytest.param(activity, detail, metadata, kind, expected, id=name)


# A value of None: the row does not say it.
@pytest.mark.parametrize(
    ("activity", "detail", "metadata", "kind", "expected"),
    [
        _case(
            "tool",
            "tool_start",
            "[bash] running",
            {"job_id": "j1", "args": {"x": 1}},
            "tool_call",
            {
                "name": "bash",
                "call_id": "j1",
                "args": {"x": 1},
                "tool_call_id": None,
                "background": None,
            },
        ),
        _case(
            "tool-in-the-background",
            "tool_start",
            "[bash[j2]] (bg) x=1",
            {"job_id": "j2", "args": {"x": 1}, "background": True},
            "tool_call",
            {"call_id": "j2", "args": {"x": 1}, "background": True},
        ),
        _case(
            "tool-label-with-id",
            "tool_start",
            "[web_search[abc123]] running",
            {},
            "tool_call",
            {"name": "web_search"},
        ),
        _case(
            "tool-bare-label", "tool_start", "[bash]", {}, "tool_call", {"name": "bash"}
        ),
        _case(
            "tool-no-label",
            "tool_start",
            "running",
            {},
            "tool_call",
            {"name": "unknown"},
        ),
        _case(
            "tool-of-the-provider",
            "tool_start",
            "[unrelated[abc123]] running",
            {
                "job_id": "web_search_abc123ff",
                "tool_name": "web_search",
                "tool_call_id": "call_provider",
                "tool_call_arguments": '{"_option":true}',
            },
            "tool_call",
            {
                "name": "web_search",
                "call_id": "web_search_abc123ff",
                "tool_call_id": "call_provider",
                "tool_call_arguments": '{"_option":true}',
            },
        ),
        _case(
            "tool-done",
            "tool_done",
            "[edit] done",
            {
                "job_id": "j1",
                "result": "ok",
                "tool_metadata": {"backend": "deepseek"},
                "canvas_preview": {"content": "x"},
                "change": CHANGE,
            },
            "tool_result",
            {
                "exit_code": 0,
                "output": "ok",
                "tool_metadata": {"backend": "deepseek"},
                "canvas_preview": {"content": "x"},
                "change": CHANGE,
            },
        ),
        _case(
            "tool-done-with-a-file",
            "tool_done",
            "[video_gen] done",
            {"job_id": "j1", "result": VIDEO},
            "tool_result",
            {"output": VIDEO},
        ),
        _case(
            "tool-done-exit-code",
            "tool_done",
            "[bash] exit=2",
            {"job_id": "j1", "result": "bad", "exit_code": 2},
            "tool_result",
            {"exit_code": 2, "output": "bad"},
        ),
        _case(
            "tool-error",
            "tool_error",
            "[bash] failed",
            {**FAILED, "interrupted": True},
            "tool_result",
            {
                "exit_code": 2,
                "error": "boom",
                "output": "bad",
                "interrupted": True,
                "cancelled": False,
                "final_state": "error",
            },
        ),
        _case(
            "tool-error-in-the-label",
            "tool_error",
            "[bash] failed",
            {"job_id": "j1", "cancelled": True, "final_state": "cancelled"},
            "tool_result",
            {
                "exit_code": 1,
                "error": "failed",
                "cancelled": True,
                "final_state": "cancelled",
            },
        ),
        _case(
            "tool-of-a-sub-agent",
            "subagent_tool_call",
            "[plan] using",
            {"subagent": "plan", "tool": "bash", "change": CHANGE},
            "subagent_tool",
            {
                "activity": "tool_call",
                "subagent": "plan",
                "tool_name": "bash",
                "detail": "using",
                "change": CHANGE,
            },
        ),
        _case(
            "sub-agent-error",
            "subagent_error",
            "[critic] failed",
            {"job_id": "j2", "error": "boom", "result": "nope"},
            "subagent_result",
            {"name": "critic", "success": False, "error": "boom", "output": "nope"},
        ),
        _case(
            "sub-agent-named",
            "subagent_start",
            "[agent_explore[abc12345]] task",
            {"job_id": "agent_explore_abc12345", "subagent": "explore"},
            "subagent_call",
            {"name": "explore", "task": "task"},
        ),
        _case(
            "sub-agent-other-name-key",
            "subagent_start",
            "[agent] task",
            {"subagent_name": "explore"},
            "subagent_call",
            {"name": "explore"},
        ),
        _case(
            "sub-agent-name-in-the-job",
            "subagent_start",
            "[agent] task",
            {"job_id": "agent_memory_read_0"},
            "subagent_call",
            {"name": "memory_read"},
        ),
        _case(
            "sub-agent-tokens",
            "subagent_token_update",
            "[plan] tokens",
            {**USED, "cached_tokens": 1, "cost_usd": 0.05},
            "subagent_token_usage",
            {
                "name": "plan",
                **USED,
                "total_tokens": 8,
                "cached_tokens": 1,
                "cost_usd": 0.05,
            },
        ),
        _case(
            "sub-agent-tokens-in-and-out",
            "subagent_token_update",
            "[plan]",
            {"tokens_in": 4, "tokens_out": 2, "tokens_cached": 1, "total_tokens": 99},
            "subagent_token_usage",
            {
                "prompt_tokens": 4,
                "completion_tokens": 2,
                "cached_tokens": 1,
                "total_tokens": 99,
            },
        ),
        _case(
            "sub-agent-tokens-damaged",
            "subagent_token_update",
            "[plan]",
            {"prompt_tokens": ["bad"], "completion_tokens": 2},
            "subagent_token_usage",
            {"total_tokens": 0, "completion_tokens": 2},
        ),
        _case(
            "tokens",
            "token_usage",
            "[llm]",
            USED,
            "token_usage",
            {**USED, "reasoning_tokens": None, "cost_usd": None},
        ),
        _case(
            "tokens-of-reasoning",
            "token_usage",
            "[llm]",
            {**USED, "reasoning_tokens": 0, "cost_usd": 0.1},
            "token_usage",
            {"reasoning_tokens": 0, "cost_usd": 0.1},
        ),
        _case(
            "tokens-of-a-turn",
            "turn_token_usage",
            "",
            {"turn_index": 1, **USED, "reasoning_tokens": 4},
            "turn_token_usage",
            {**USED, "reasoning_tokens": 4},
        ),
        _case(
            "compaction-starts",
            "compact_start",
            "",
            {"round": 1},
            "compact_start",
            {"round": 1},
        ),
        _case(
            "compaction-done",
            "compact_complete",
            "",
            {"round": 1, "summary": "s", "messages_compacted": 5, "model": "small"},
            "compact_complete",
            {"round": 1, "summary": "s", "messages_compacted": 5, "model": "small"},
        ),
        _case(
            "compaction-skipped",
            "compact_skipped",
            "",
            {"round": 1, "reason": "empty", "failed_model": "small"},
            "compact_skipped",
            {"round": 1, "reason": "empty", "failed_model": "small"},
        ),
        _case(
            "cleared",
            "context_cleared",
            "",
            {"messages_cleared": 10},
            "context_cleared",
            {"messages_cleared": 10},
        ),
        _case(
            "trigger",
            "trigger_fired",
            "[trig]",
            {"trigger_id": "t1", "channel": "ch", "sender": "s", "content": "hi"},
            "trigger_fired",
            {"trigger_id": "t1", "channel": "ch", "sender": "s", "content": "hi"},
        ),
        _case(
            "results-delivered",
            "background_result",
            "",
            {"job_id": "bash_6ebd80", "labels": LABELS, "label": ", ".join(LABELS)},
            "background_result",
            {"labels": LABELS, "label": "bash[6ebd80], read[fbce44]"},
        ),
        _case(
            "reasoning",
            "assistant_reasoning",
            "turn 2",
            {"reasoning_content": "think", "_kt_assistant_segments": THOUGHT},
            "assistant_reasoning",
            {"reasoning_content": "think", "_kt_assistant_segments": THOUGHT},
        ),
        _case(
            "turn-failed",
            "processing_error",
            "boom",
            {"error_type": "RuntimeError"},
            "processing_error",
            {
                "error_type": "RuntimeError",
                "error": "boom",
                "stopped": None,
                "stop_parts": None,
            },
        ),
        _case(
            "turn-stopped",
            "processing_error",
            "",
            {"error": "no", "stopped": True, "stop_parts": {"plugin": "p"}},
            "processing_error",
            {"error": "no", "stopped": True, "stop_parts": {"plugin": "p"}},
        ),
        _case(
            "turn-done",
            "processing_complete",
            "",
            {"trigger_channel": "c", "output_preview": "p", "answered": ["m1"]},
            "processing_complete",
            {"trigger_channel": "c", "output_preview": "p", "answered": ["m1"]},
        ),
        _case(
            "waited",
            "tool_wait",
            "",
            {"tool": "bash", "wait_ms": 50},
            "tool_wait",
            {"tool": "bash", "wait_ms": 50, "reason": "call_order"},
        ),
        _case(
            "cache",
            "cache_stats",
            "",
            {"cache_write": 100, "cache_read": 50},
            "cache_stats",
            {"cache_write": 100, "cache_read": 50, "agent": "alice"},
        ),
        _case(
            "scratchpad",
            "scratchpad_write",
            "[key1]",
            {"action": "delete", "size_bytes": 8},
            "scratchpad_write",
            {"key": "key1", "action": "delete", "size_bytes": 8},
        ),
        _case(
            "unknown",
            "what_is_this",
            "[name] x",
            {"k": 1},
            "activity:what_is_this",
            {"name": "name", "detail": "x", "k": 1},
        ),
    ],
)
async def test_an_activity_is_recorded_under_its_turn(
    record, activity, detail, metadata, kind, expected
):
    log = record(agent_at(2, 3, ((1, 1),)))
    log.tell(activity, detail, **metadata)
    [row] = await log.rows()
    assert row["type"] == kind
    assert {name: row.get(name) for name in expected} == expected
    place = (row["turn_index"], row["branch_id"], row["parent_branch_path"])
    assert place == (2, 3, [[1, 1]])


@pytest.mark.parametrize(
    ("activity", "metadata"),
    [
        ("event_queue", {"waiting": [{"id": 1}]}),
        ("tool_waiting", {}),
        ("tool_window", {}),
        ("session_saved", {}),
        ("user_input_injected", {}),
        ("file_note", {"note": {"kind": "not_saved"}, "recorded": True}),
        ("assistant_reasoning", {"reasoning_content": ""}),
        ("tool_done", {"logged": True}),
    ],
)
async def test_what_is_live_only_or_already_in_the_log_is_not_recorded(
    record, activity, metadata
):
    log = record()
    log.tell(activity, **metadata)
    assert await log.rows() == []


async def test_a_note_about_the_file_belongs_to_no_turn(record):
    log = record(agent_at(2, 1))
    log.tell("file_note", note={"kind": "not_saved", "error": "full"})
    [row] = await log.rows()
    assert (row["type"], row["error"]) == ("file_note", "full")
    assert row.get("turn_index") is None


@pytest.mark.parametrize("captured", [True, False])
async def test_every_way_in_records_alike_and_none_without_capture(record, captured):
    log = record(capture_activity=captured)
    log.out.on_activity("tool_start", "[bash] x")
    log.out.on_activity_with_metadata("tool_start", "[bash] x", {})
    await log.out.emit(OutputEvent(type="tool_start", content="[bash] x", payload={}))
    rows = await log.rows()
    assert [(row["type"], row["name"]) for row in rows] == (
        [("tool_call", "bash")] * 3 if captured else []
    )


class TestSubAgentRuns:
    STARTED = {"job_id": "agent_explore_1", "subagent": "explore", "task": "find x"}

    @pytest.mark.parametrize("done", [True, False])
    async def test_a_run_nobody_kept_is_kept_with_its_task_and_model(
        self, record, done
    ):
        log = record()
        model = {"llm_name": "openai/worker", "model": "gpt-worker"}
        log.tell("subagent_start", **self.STARTED, **model)
        ended = "subagent_done" if done else "subagent_error"
        log.tell(ended, "[explore] ended", job_id="agent_explore_1", result="found")
        for row in await log.rows("subagent_call", "subagent_result"):
            assert (row["llm_name"], row["model"]) == ("openai/worker", "gpt-worker")
        said = json.loads(log.store.load_subagent_conversation("alice", "explore", 0))
        assert [(m["role"], m["content"]) for m in said] == [
            ("user", "find x"),
            ("assistant", "found"),
        ]
        meta = log.store.load_subagent_meta("alice", "explore", 0)
        assert (meta["job_id"], meta["success"]) == ("agent_explore_1", done)
        assert meta["model"] == "gpt-worker"

    async def test_a_run_its_manager_kept_is_left_alone(self, record):
        log = record()
        whole = '{"messages":[{"role":"assistant","content":"full"}]}'
        meta = {"job_id": "agent_explore_1", "task": "find x", "success": True}
        log.store.save_subagent("alice", "explore", 0, meta, conv_json=whole)
        log.tell("subagent_start", **self.STARTED)
        log.tell("subagent_done", **self.STARTED, result="found")
        await log.out.drain()
        runs = log.store.list_subagent_runs(parent="alice", name="explore")
        assert [run["run"] for run in runs] == [0]
        assert log.store.load_subagent_conversation("alice", "explore", 0) == whole


class TestTokenCounts:
    async def test_a_new_process_goes_on_from_what_was_counted(self, record):
        first = record()
        for _ in range(3):
            first.tell("token_usage", **USED, cached_tokens=1, cost_usd=0.5)
        await first.out.drain()
        first.end()
        second = record()
        second.tell("token_usage", **USED)
        assert await second.totals() == {
            "total_input_tokens": 20,
            "total_output_tokens": 12,
            "total_cached_tokens": 3,
            "last_prompt_tokens": 5,
            **no_cost(),
            "cost_usd": 1.5,
        }

    async def test_counts_that_cannot_be_read_begin_at_zero(self, record):
        log = record()
        log.store.state["alice:token_usage"] = "damaged"
        await log.out.start()
        log.tell("token_usage", **USED)
        assert (await log.totals())["total_input_tokens"] == 5

    @pytest.mark.parametrize(
        ("namespace", "counted"),
        [(None, (905, 103, 9, 1.5)), ("host:attached:1", (5, 3, 0, 0.1))],
        ids=["own", "attached"],
    )
    async def test_the_agents_totals_count_only_in_its_own_session(
        self, record, namespace, counted
    ):
        log = record(event_key_prefix=namespace)
        totals = {"prompt": 905, "completion": 103, "cached": 9, "cost_usd": 1.5}
        log.tell("token_usage", **USED, cost_usd=0.1, totals=totals, context_tokens=6)
        found = await log.totals()
        names = ("total_input_tokens", "total_output_tokens", "total_cached_tokens")
        assert (*(found[name] for name in names), found["cost_usd"]) == counted
        assert found["last_prompt_tokens"] == 6
        [row] = await log.rows()
        assert row["cost_usd"] == 0.1

    @pytest.mark.parametrize(
        ("activity", "reported", "filled", "read"),
        [
            ("compact_complete", {"context_tokens": 0}, 0, 7000),
            ("compact_complete", {"context_tokens": 40, **USED}, 40, 7005),
            ("compact_skipped", {"context_tokens": 6000, **USED}, 6000, 7005),
            ("context_cleared", {"context_tokens": 0}, 0, 7000),
            ("compact_complete", {}, 7000, 7000),
        ],
    )
    async def test_a_smaller_context_shows_and_the_totals_stay(
        self, record, activity, reported, filled, read
    ):
        log = record()
        log.tell("token_usage", prompt_tokens=7000, completion_tokens=9)
        log.tell(activity, **reported)
        found = await log.totals()
        assert found["last_prompt_tokens"] == filled
        assert found["total_input_tokens"] == read

    async def test_the_end_of_a_turn_leaves_the_counts(self, record):
        log = record()
        log.tell("token_usage", **USED)
        before = await log.totals()
        log.tell("turn_token_usage", turn_index=1, **USED, cached_tokens=1)
        await log.out.on_processing_end()
        assert await log.totals() == before
        turn = log.store.get_turn_rollup("alice", 1)
        used = (turn["tokens_in"], turn["tokens_out"], turn["tokens_cached"])
        assert used == (5, 3, 1)
