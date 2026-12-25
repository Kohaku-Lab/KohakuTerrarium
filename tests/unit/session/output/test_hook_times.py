"""The calls of plugin hooks are one row a turn; a call that blocked is its own."""

from tests.helpers.creatures.recording import agent_at


def _call(log, hook, ms=1, plugin="p", blocked=False):
    log.tell(
        "plugin_hook_timing",
        hook=hook,
        plugin=plugin,
        duration_ms=ms,
        blocked=blocked,
    )


async def test_calls_are_summed_up_at_the_end_of_the_turn(record):
    log = record()
    kinds = ("plugin_hook_timing", "processing_end")
    _call(log, "on_agent_start")
    await log.out.on_processing_start()
    _call(log, "pre_tool_execute", 2)
    _call(log, "pre_tool_execute", 5)
    _call(log, "on_event", 0.5, plugin="q")
    assert await log.rows(*kinds) == []

    _call(log, "pre_tool_execute", 9, blocked=True)
    await log.out.on_processing_end()
    blocked, summed, ended = await log.rows(*kinds)
    assert (blocked["hook"], blocked["duration_ms"]) == ("pre_tool_execute", 9)
    assert blocked["blocked"] is True
    assert ended["type"] == "processing_end"
    called = {(row["plugin"], row["hook"]): row for row in summed["hooks"]}
    tool = called["p", "pre_tool_execute"]
    assert (tool["count"], tool["total_ms"], tool["longest_ms"]) == (2, 7, 5)
    assert called["q", "on_event"]["count"] == 1
    assert summed["duration_ms"] == 8.5

    _call(log, "on_agent_stop", 3)
    await log.out.stop()
    *_, last = await log.rows(*kinds)
    assert [row["hook"] for row in last["hooks"]] == ["on_agent_stop"]


async def test_the_hooks_of_a_start_are_recorded_when_it_is_over(record):
    log = record(agent_at(2))
    _call(log, "on_agent_start")
    log.tell("session_info", "s", model="m")
    await log.out.on_processing_start()
    assert [row["type"] for row in await log.rows()] == [
        "plugin_hook_timing",
        "activity:session_info",
        "processing_start",
    ]


async def test_calls_stay_with_the_turn_they_were_made_in(record):
    log = record(agent_at(None))
    _call(log, "on_load")
    log.agent._turn_index = 1
    _call(log, "on_event")
    await log.out.on_processing_start()
    _call(log, "on_turn_end")
    await log.out.on_processing_end()
    assert [
        (row.get("turn_index"), [called["hook"] for called in row["hooks"]])
        for row in await log.rows("plugin_hook_timing")
    ] == [(None, ["on_load"]), (1, ["on_event", "on_turn_end"])]
