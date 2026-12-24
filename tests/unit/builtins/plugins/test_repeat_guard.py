"""When a call that failed or was refused again and again is stopped."""

import pytest

from kohakuterrarium.builtins.plugins.repeat_guard.plugin import (
    RepeatGuardPlugin,
    call_key,
)
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.modules.tool.base import ToolResult

ERROR = "the conversation holds only 0 image(s); 1 requested"
ARGS = {"prompt": "a lake", "num_last_images_to_include": 1}
FAILED = ToolResult(error=ERROR)
WORKED = ToolResult(output="ok")


async def _refusal(plugin, args=ARGS, tool="image_gen", job="job") -> str:
    try:
        await plugin.pre_tool_execute(dict(args), tool_name=tool, job_id=job)
    except PluginBlockError as refusal:
        return str(refusal)
    return ""


async def _calls(plugin, *results, args=ARGS, tool="image_gen"):
    for number, result in enumerate(results):
        job = f"j{number}"
        assert not await _refusal(plugin, args, tool, job)
        await plugin.post_tool_execute(result, args=args, tool_name=tool, job_id=job)


class _Opaque:
    def __str__(self) -> str:
        return "opaque"


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ({"a": 1, "b": {"y": 2, "x": 1}}, {"b": {"x": 1, "y": 2}, "a": 1}, True),
        ({"a": 1, "run_in_background": True}, {"a": 1}, True),
        ({"allow_concurrent": "true", "a": 1}, {"a": 1}, True),
        ({"_tool_call_id": "c1", "a": 1}, {"a": 1}, True),
        ({"a": _Opaque()}, {"a": _Opaque()}, True),
        (None, {}, True),
        ({"a": 1}, {"a": 2}, False),
        ({"a": 1}, {"a": "1"}, False),
    ],
)
def test_which_calls_are_the_same(one, other, same):
    assert (call_key("t", one) == call_key("t", other)) is same
    assert call_key("t", one) != call_key("u", one)


async def test_the_fourth_try_of_a_failing_call_is_stopped():
    plugin, other = RepeatGuardPlugin(), RepeatGuardPlugin()
    await _calls(plugin, FAILED, FAILED)
    # What else is called in between does not matter.
    await _calls(plugin, WORKED, tool="read", args={"path": "a"})
    await _calls(plugin, FAILED, args={"prompt": "other"})
    await _calls(plugin, FAILED)
    for args in (ARGS, {**ARGS, "run_in_background": True}):
        said = await _refusal(plugin, args)
        assert "to image_gen failed 3 times in a row" in said and ERROR in said
    assert not await _refusal(plugin, {"prompt": "a lake"})
    assert not await _refusal(plugin, tool="video_gen")
    assert not await _refusal(other), "every creature counts for itself"


@pytest.mark.parametrize(
    "results",
    [
        [FAILED, FAILED],
        [FAILED, FAILED, WORKED, FAILED, FAILED],
        [FAILED, FAILED, ToolResult(error="something else")],
        # The same command with another output is another failure.
        [
            ToolResult(output=f"in 0.{n}s", exit_code=1, error="exit 1")
            for n in range(4)
        ],
        ["raw text"] * 4,
    ],
)
async def test_what_is_no_row_of_the_same_failure(results):
    plugin = RepeatGuardPlugin()
    await _calls(plugin, *results)
    assert not await _refusal(plugin)


@pytest.mark.parametrize(
    ("result", "said"),
    [
        (ToolResult(error="first line\n" + "x" * 1000), "first line."),
        (ToolResult(error="y" * 1000), "y" * 200 + "..."),
        (ToolResult(exit_code=1), "exit code 1"),
    ],
)
async def test_the_failure_is_told_in_short(result, said):
    plugin = RepeatGuardPlugin(options={"repeat_failures": 1})
    await _calls(plugin, result)
    refusal = await _refusal(plugin)
    assert said in refusal and len(refusal) < 450


async def test_a_call_counts_as_it_was_written_by_the_model():
    """Another plugin may change the arguments, or refuse the call, after this one."""
    plugin = RepeatGuardPlugin(repeat_failures=1)
    await plugin.pre_tool_execute(ARGS, tool_name="image_gen", job_id="j")
    changed = {**ARGS, "prompt": "rewritten"}
    await plugin.post_tool_execute(
        FAILED, args=changed, tool_name="image_gen", job_id="j"
    )
    assert await _refusal(plugin) and not await _refusal(plugin, changed)

    plugin = RepeatGuardPlugin(repeat_failures=1)
    await plugin.pre_tool_execute(ARGS, tool_name="image_gen", job_id="j")
    await plugin.on_event(create_user_input_event("next"))
    # The number of the job comes again for another call.
    await plugin.post_tool_execute(
        FAILED, args={"x": 1}, tool_name="image_gen", job_id="j"
    )
    assert await _refusal(plugin, {"x": 1}) and not await _refusal(plugin)


async def test_a_call_without_a_name_counts_too():
    class Tool:
        tool_name = "image_gen"

    for given, name in (({"tool": Tool()}, "image_gen"), ({}, "tool")):
        plugin = RepeatGuardPlugin(repeat_failures=1)
        await plugin.post_tool_execute(FAILED, args=ARGS, **given)
        with pytest.raises(PluginBlockError, match=f"call to {name} failed"):
            await plugin.pre_tool_execute(ARGS, **given)


@pytest.mark.parametrize(
    ("event", "forgets"),
    [
        (create_user_input_event("try again"), True),
        (TriggerEvent(type=EventType.CHANNEL_MESSAGE, content="x"), True),
        (TriggerEvent(type=EventType.TIMER, content="x"), True),
        (create_tool_complete_event("job", "done"), False),
        (TriggerEvent(type=EventType.SUBAGENT_OUTPUT), False),
        (None, False),
    ],
)
async def test_a_new_turn_starts_over(event, forgets):
    plugin = RepeatGuardPlugin(options={"repeat_refusals": 2})
    await _calls(plugin, FAILED, FAILED, FAILED)
    await plugin.on_call_end(_refused())
    await plugin.on_event(event)
    assert bool(await _refusal(plugin)) is not forgets
    assert (await plugin.on_call_end(_refused()) is None) is forgets


async def test_the_limits_can_be_changed_while_it_runs():
    plugin = RepeatGuardPlugin()
    await _calls(plugin, FAILED, FAILED)
    plugin.set_options({"repeat_failures": 2})
    assert "failed 2 times" in await _refusal(plugin)
    plugin.set_options({"repeat_failures": 0})
    await _calls(plugin, *[FAILED] * 10)
    plugin.set_options({"repeat_failures": 3})
    assert not await _refusal(plugin), "nothing was counted while it was off"


@pytest.mark.parametrize("option", ["repeat_failures", "repeat_refusals"])
def test_a_limit_is_a_number_from_zero(option):
    defaults = {"repeat_failures": 3, "repeat_refusals": 10}
    plugin = RepeatGuardPlugin()
    for bad in (-1, "many", True):
        with pytest.raises(PluginOptionError):
            RepeatGuardPlugin(options={option: bad})
        with pytest.raises(PluginOptionError):
            plugin.set_options({option: bad})
    assert plugin.get_options() == defaults
    plugin.set_options({option: 5})
    plugin.set_options({option: None})
    assert plugin.get_options() == defaults


def _refused(name="bash", **args) -> CallEnd:
    return CallEnd("tool", name, args, ran=False, success=False, error="no")


FAILS = CallEnd("tool", "read", {}, success=False, error="gone")
CHILD = CallEnd("subagent", "bash", {}, ran=False, success=False)


@pytest.mark.parametrize(
    ("limit", "calls", "ends_at"),
    [
        (3, [_refused(a=1)] * 4, [2]),
        (3, [_refused(a=1), _refused(a=2)] * 3, [4]),
        (3, [_refused(a=n) for n in range(50)], []),
        (2, [_refused(), CallEnd("tool", "read", {}), _refused()], []),
        (2, [_refused(), FAILS, _refused()], [2]),
        (2, [_refused(), CHILD], []),
        (0, [_refused()] * 30, []),
    ],
)
async def test_the_same_refused_call_ends_the_turn(limit, calls, ends_at):
    plugin = RepeatGuardPlugin(options={"repeat_refusals": limit})
    answers = [await plugin.on_call_end(call) for call in calls]
    assert [n for n, answer in enumerate(answers) if answer] == ends_at
    for number in ends_at:
        parts = {"code": "repeat_refused", "count": limit, "tool": "bash"}
        parts["why"] = "no"
        said = f"the same call was refused {limit} times (bash): no"
        assert answers[number] == StopTurn(said, parts=parts)
