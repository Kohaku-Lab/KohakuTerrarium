"""``external/host/output.py``: harness sinks feed the router and the session."""

import pytest

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.errors import TurnError

from tests.unit.external.conftest import Plain, build, events_of

PNG = "data:image/png;base64,iVBORw0KGgo="


def _activity(kind, **payload):
    """A step that reports one activity of the harness."""

    async def step(creature, inputs):
        await creature.host.emit_activity(kind, payload)

    return step


@pytest.fixture
def played(store):
    """Play one turn in a session; return the turn's result and its output."""

    async def play(*steps, cls=None):
        creature, out = build(*([cls] if cls else []), turns=[list(steps)])
        creature.attach_session_store(store)
        async with creature:
            return await creature.run("x"), out

    return play


async def test_text_streams_to_the_session(store, played):
    result, _ = await played(("text", "hel"), ("text", "lo"))
    recorded = "".join(e["content"] for e in events_of(store, "text_chunk"))
    assert result.text == recorded == "hello"


async def test_thoughts_flush_as_one_reasoning_record_before_text(store, played):
    _, out = await played(("thought", "let me "), ("thought", "think"), ("text", "ok"))
    [shown] = out.of("assistant_reasoning")
    recorded, text = events_of(store, "assistant_reasoning", "text_chunk")
    assert shown["reasoning_content"] == "let me think"
    assert recorded["reasoning_content"] == "let me think"
    assert text["type"] == "text_chunk"


async def test_thoughts_of_the_startup_trigger_belong_to_no_turn_of_the_user():
    creature, out = build(turns=[[("thought", "mine")], [("thought", "boot")]])
    async with creature:
        await creature.run("x")
        await creature.inject_event(TriggerEvent(type=EventType.STARTUP, content="go"))
    filed = [
        (m["reasoning_content"], m["turn_index"]) for m in out.of("assistant_reasoning")
    ]
    assert filed == [("mine", 1), ("boot", 0)]


async def test_builtin_tool_activity_is_recorded_like_a_kt_tool(store, played):
    _, out = await played(("builtin", "bash", {"command": "ls"}, "a b"))
    [start] = out.of("tool_start")
    [done] = out.of("tool_done")
    assert start["tool_name"] == "bash" and start["args"] == {"command": "ls"}
    assert done["job_id"] == start["job_id"] and done["output"] == "a b"
    call, result = events_of(store, "tool_call", "tool_result")
    assert call["name"] == "bash" and result["output"] == "a b"


async def test_the_id_of_a_harness_is_no_part_of_the_tools_name(played):
    call = {"id": "call_118", "name": "run_command"}
    _, out = await played(
        _activity("tool_start", **call), _activity("tool_done", **call)
    )
    [start], [done] = out.of("tool_start"), out.of("tool_done")
    assert make_job_label(start["job_id"])[0] == "run_command"
    assert done["job_id"] == start["job_id"]


async def test_tool_error_update_and_compaction_are_shown(played):
    web = {"id": "1", "name": "web"}
    _, out = await played(
        _activity("tool_start", **web),
        _activity("tool_update", **web, detail="50%"),
        _activity("tool_error", **web, error="404"),
        _activity("compact_done", detail="shrunk"),
    )
    [update] = out.of("tool_update")
    [error] = out.of("tool_error")
    assert update["detail"] == "50%"
    assert (error["error"], error["final_state"]) == ("404", "error")
    assert out.of("harness_compact_done") == [{"detail": "shrunk"}]


async def test_unknown_activity_kind_fails_the_turn(played):
    with pytest.raises(TurnError, match="Unknown external activity"):
        await played(_activity("token_usage"))


async def test_usage_updates_tokens_and_context_size(store, played):
    usage = {"context_used": 900, "completion_tokens": 20, "context_size": 4000}
    result, out = await played(("usage", usage))
    [shown] = out.of("token_usage")
    assert shown["prompt_tokens"] == shown["context_tokens"] == 900
    assert shown["total_tokens"] == 920
    assert out.of("session_info")[-1]["max_context"] == 4000
    assert result.usage["prompt_tokens"] == 900
    assert len(events_of(store, "token_usage")) == 1


async def test_a_turn_of_many_rounds_is_paid_whole_and_fills_the_context_once(
    store, played
):
    usage = {
        "prompt_tokens": 57_690,
        "cached_tokens": 33_950,
        "completion_tokens": 365,
        "context_used": 19_514,
    }
    result, out = await played(("usage", usage))
    [shown], [kept] = out.of("token_usage"), events_of(store, "token_usage")
    assert shown["totals"]["prompt"] == result.usage["prompt_tokens"] == 57_690
    assert shown["context_tokens"] == kept["context_tokens"] == 19_514


async def test_an_image_reaches_the_session(store, played):
    await played(("image", PNG))
    [image] = events_of(store, "assistant_image")
    assert image["url"] == PNG


@pytest.mark.parametrize(
    "step, event",
    [
        (("thought", "secret"), "assistant_reasoning"),
        (("usage", {"prompt_tokens": 5}), "token_usage"),
        (("image", PNG), "assistant_image"),
        (_activity("tool_start", id="1", name="x"), "tool_call"),
        (_activity("compact_done", detail="c"), "harness_compact_done"),
    ],
    ids=["thoughts", "usage", "images", "activity", "compaction"],
)
async def test_what_is_not_declared_is_dropped(store, played, step, event):
    result, out = await played(step, ("text", "ok"), cls=Plain)
    assert result.text == "ok" and result.usage is None
    assert out.of(event) == [] and out.of("tool_start") == []
    assert events_of(store, event) == []
